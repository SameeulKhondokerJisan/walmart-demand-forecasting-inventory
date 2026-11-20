"""Build excel/inventory_policy_model.xlsx: safety stock, reorder points, EOQ and inventory cost.

Every calculated cell is a formula over the Inputs, Class data and Service curve sheets, so a planner can
change lead time, service targets or cost assumptions and see the effect. With the default inputs the
workbook reproduces the pipeline's totals exactly (checked by tests/test_excel.py after recalculation).
Colour code: blue = typed input or pasted analysis result, black = formula, green = link to another
sheet, yellow fill = assumption to review.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from openpyxl import Workbook
from openpyxl.comments import Comment
from openpyxl.formatting.rule import CellIsRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from src import config
from src.inventory import CLASSES, GRID

ARIAL = "Arial"
BLUE, BLACK, GREEN, WHITE = "0000FF", "000000", "008000", "FFFFFF"
HEADER = PatternFill("solid", fgColor="1F3864")
YELLOW = PatternFill("solid", fgColor="FFFF00")
THIN = Side(style="thin", color="BFBFBF")
BOX = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
USD = '"$"#,##0;("$"#,##0);"-"'
USD2 = '"$"#,##0.00;("$"#,##0.00);"-"'
PCT = '0.0%;(0.0%);"-"'
NUM = '#,##0;(#,##0);"-"'
NUM1 = '#,##0.0;(#,##0.0);"-"'
NUM2 = '0.00'
SRC = "Source: reports/results.json (src/run_pipeline.py), M5 Walmart data, policy origin d_1941 (2016-05-22)"
CURVE_ROWS = len(GRID)                       # 121 safety factors, 0.00 to 6.00
C0, C1 = 5, 5 + CURVE_ROWS - 1               # first and last data row on the Service curve sheet


def _c(ws, ref, value, color=BLACK, fmt=None, bold=False, fill=None, note=None, italic=False, size=10):
    cell = ws[ref]
    cell.value = value
    cell.font = Font(name=ARIAL, color=color, bold=bold, italic=italic, size=size)
    if fmt:
        cell.number_format = fmt
    if fill:
        cell.fill = fill
    if note:
        cell.comment = Comment(note, "pipeline")
    return cell


def _head(ws, row, labels, col=1):
    for i, text in enumerate(labels):
        cell = ws.cell(row=row, column=col + i, value=text)
        cell.font = Font(name=ARIAL, color=WHITE, bold=True)
        cell.fill = HEADER
        cell.border = BOX
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)


def _title(ws, text, sub=None):
    _c(ws, "A1", text, bold=True, size=14)
    if sub:
        _c(ws, "A2", sub, italic=True)


def _widths(ws, widths: dict[str, float]) -> None:
    for col, w in widths.items():
        ws.column_dimensions[col].width = w


def build(results: dict, policy: pd.DataFrame) -> str:
    inv = results["inventory"]
    summary = {r["abc"]: r for r in inv["class_summary"]}
    sums = {r["abc"]: r for r in inv["excel_class_sums"]}
    curve = pd.DataFrame(inv["service_curve"])
    wb = Workbook()

    # ---------------------------------------------------------------- README
    ws = wb.active
    ws.title = "README"
    _title(ws, "Walmart M5: inventory policy model", "Safety stock, reorder points, order quantities and cost by ABC class")
    for i, text in enumerate([
        "Purpose: turn the 28-day demand forecast into an inventory policy and show what service targets cost.",
        "Inputs: lead time, service targets and cost assumptions (yellow). Everything else recalculates.",
        "Class data: sums over the 30,490 item-stores computed by the Python pipeline (blue).",
        "Service curve: share of 7-day lead-time windows covered for each safety factor, measured on a backtest "
        "fold (empirical), next to the normal-distribution values.",
        "Policy: safety factor needed for each target, safety stock and cycle stock value, holding, ordering "
        "and lost-margin cost per year.",
        "Cost trade-off: relevant cost for each safety factor and the cost-minimizing factor per class.",
        "Item policy: reorder point, safety stock and EOQ for the 1,000 item-stores with the highest revenue.",
        "Method: continuous review (s, Q). s = forecast lead-time demand + safety factor x sigma of lead-time "
        "forecast error; Q = EOQ. Costs separate into input terms x series sums, so class totals are exact.",
        "Changing lead time scales sigma by SQRT(L / 7): sigma was measured on 7-day windows.",
        "Colour code: blue = input or pasted result; black = formula; green = link to another sheet; "
        "yellow fill = assumption to review.",
        SRC,
    ], start=4):
        _c(ws, f"A{i}", text)
    ws.column_dimensions["A"].width = 120

    # ---------------------------------------------------------------- Inputs
    inp = wb.create_sheet("Inputs")
    _title(inp, "Inputs", "Edit the yellow cells; everything else recalculates.")
    _head(inp, 4, ["Assumption", "Value", "Note"])
    rows = [("Lead time (days)", config.LEAD_TIME_DAYS, "0", True, "Supplier lead time. Assumption."),
            ("Target cycle service level, class A", config.SERVICE_LEVEL["A"], PCT, True,
             "Share of replenishment cycles without a stockout"),
            ("Target cycle service level, class B", config.SERVICE_LEVEL["B"], PCT, True, ""),
            ("Target cycle service level, class C", config.SERVICE_LEVEL["C"], PCT, True, ""),
            ("Holding cost rate (per year, share of price)", config.HOLDING_COST_RATE, PCT, True,
             "Capital, space, shrink. Assumption."),
            ("Order cost per order line ($)", config.ORDER_COST, USD2, True, "Handling cost per replenishment. Assumption."),
            ("Lost margin per unit short (share of price)", config.LOST_MARGIN_RATE, PCT, True,
             "Gross margin lost when a sale is missed. Assumption."),
            ("Window used to measure sigma (days)", config.LEAD_TIME_DAYS, "0", False,
             "Fixed: sigma_L was measured on 7-day error sums")]
    for i, (label, value, fmt, editable, note) in enumerate(rows, start=5):
        _c(inp, f"A{i}", label)
        _c(inp, f"B{i}", value, BLUE, fmt, fill=YELLOW if editable else None)
        _c(inp, f"C{i}", note, italic=True)
    _widths(inp, {"A": 46, "B": 14, "C": 60})
    L, SL, H, S, M, L0 = "Inputs!$B$5", {"A": "Inputs!$B$6", "B": "Inputs!$B$7", "C": "Inputs!$B$8"}, \
        "Inputs!$B$9", "Inputs!$B$10", "Inputs!$B$11", "Inputs!$B$12"

    # ---------------------------------------------------------------- Class data
    cd = wb.create_sheet("Class data")
    _title(cd, "Class data (pasted from the pipeline)", SRC)
    _head(cd, 4, ["Metric", "A", "B", "C", "Total", "Definition"])
    drows = [
        ("Item-stores", "series", NUM, "ABC by cumulative share of 52-week revenue: A = top 80%, B = next 15%, C = rest"),
        ("Annual demand forecast (units)", "annual_demand_units", NUM, "Mean daily LightGBM forecast for d_1942-d_1969 x 365"),
        ("Annual revenue forecast ($)", "annual_revenue_forecast", USD, "Annual demand x last shelf price"),
        ("Sum of sigma_L x price ($)", "sum_sigma_price", USD, "sigma_L = RMS of 7-day forecast error sums, backtest folds 1885 and 1913"),
        ("Sum of SQRT(annual demand x price)", "sum_sqrt_demand_price", NUM1, "Drives EOQ cycle stock and ordering cost"),
        ("Sum of sigma_L x price^1.5 x demand^0.5", "sum_sigma_price15_demand05", NUM1, "Drives the lost-margin cost"),
    ]
    for i, (label, key, fmt, note) in enumerate(drows, start=5):
        _c(cd, f"A{i}", label)
        for j, c in enumerate(CLASSES):
            _c(cd, f"{'BCD'[j]}{i}", float(sums[c][key]), BLUE, fmt)
        _c(cd, f"E{i}", f"=SUM(B{i}:D{i})", BLACK, fmt)
        _c(cd, f"F{i}", note, italic=True)
    mrows = [("Holdout coverage, calibrated policy", "achieved_calibrated"),
             ("Holdout coverage, normal z on sigma_L", "achieved_normal"),
             ("Holdout coverage, textbook (daily sigma x SQRT(L))", "achieved_textbook")]
    for i, (label, key) in enumerate(mrows, start=11):
        _c(cd, f"A{i}", label)
        for j, c in enumerate(CLASSES):
            _c(cd, f"{'BCD'[j]}{i}", float(summary[c][key]), BLUE, PCT)
        _c(cd, f"E{i}", f"=SUMPRODUCT(B{i}:D{i},$B$5:$D$5)/$E$5", BLACK, PCT)
        _c(cd, f"F{i}", "Share of 7-day windows in d_1942-d_1969 with demand <= forecast + safety stock "
                        "(measured at the default targets)", italic=True)
    _c(cd, "A14", "Safety factor chosen by the pipeline")
    for j, c in enumerate(CLASSES):
        _c(cd, f"{'BCD'[j]}14", float(summary[c]["safety_factor"]), BLUE, NUM2)
    _c(cd, "F14", "For reference: the Policy sheet derives the same value from the Service curve", italic=True)
    _widths(cd, {"A": 46, "B": 15, "C": 15, "D": 15, "E": 15, "F": 90})

    # ---------------------------------------------------------------- Service curve
    sc = wb.create_sheet("Service curve")
    _title(sc, "Service curve: coverage and expected shortage by safety factor",
           "Empirical = standardized 7-day errors of fold d_1914-d_1941 (sigma from fold d_1886-d_1913)")
    _head(sc, 4, ["Safety factor", "Coverage A", "Coverage B", "Coverage C", "Shortage A (sigma)",
                  "Shortage B (sigma)", "Shortage C (sigma)", "Normal coverage", "Normal shortage (sigma)"])
    pivot_cov = curve.pivot(index="safety_factor", columns="abc", values="coverage")
    pivot_short = curve.pivot(index="safety_factor", columns="abc", values="expected_short_sigma")
    for i, f in enumerate(GRID):
        r = C0 + i
        _c(sc, f"A{r}", float(f), BLUE, NUM2)
        for j, c in enumerate(CLASSES):
            _c(sc, f"{'BCD'[j]}{r}", float(pivot_cov.loc[f, c]), BLUE, PCT)
            _c(sc, f"{'EFG'[j]}{r}", float(pivot_short.loc[f, c]), BLUE, "0.0000")
        _c(sc, f"H{r}", f"=NORMSDIST(A{r})", BLACK, PCT)
        _c(sc, f"I{r}", f"=NORMDIST(A{r},0,1,FALSE)-A{r}*(1-NORMSDIST(A{r}))", BLACK, "0.0000")
    _widths(sc, {c: 14 for c in "ABCDEFGHI"})
    sc.freeze_panes = "B5"

    # ---------------------------------------------------------------- Policy
    po = wb.create_sheet("Policy")
    _title(po, "Policy by ABC class", "Recalculates from Inputs, Class data and Service curve")
    _head(po, 4, ["Line", "A", "B", "C", "Total", "How it is calculated"])
    cov_col, short_col = dict(zip(CLASSES, "BCD")), dict(zip(CLASSES, "EFG"))
    lines = [
        (5, "Target cycle service level", lambda c, k: f"={SL[c]}", PCT, GREEN, None, "Inputs"),
        (6, "Normal-theory z", lambda c, k: f"=NORMSINV({k}5)", NUM2, BLACK, None, "NORMSINV(target)"),
        (7, "Service curve row", lambda c, k: f"=MIN(COUNTIF('Service curve'!${cov_col[c]}${C0}:${cov_col[c]}${C1},"
                                              f"\"<\"&{k}5)+1,{CURVE_ROWS})", "0", BLACK, None,
         "First curve row whose empirical coverage reaches the target"),
        (8, "Calibrated safety factor", lambda c, k: f"=INDEX('Service curve'!$A${C0}:$A${C1},{k}7)", NUM2, BLACK, None,
         "Safety factor at that row"),
        (9, "Expected shortage per cycle (sigma units)",
         lambda c, k: f"=INDEX('Service curve'!${short_col[c]}${C0}:${short_col[c]}${C1},{k}7)", "0.0000", BLACK, None,
         "Empirical loss function at that factor"),
        (10, "Lead-time scale on sigma", lambda c, k: f"=SQRT({L}/{L0})", NUM2, BLACK, None, "SQRT(L / 7)"),
        (11, "Safety stock value ($)", lambda c, k: f"={k}8*{k}10*'Class data'!{k}8", USD, BLACK, "sum",
         "factor x scale x sum(sigma_L x price)"),
        (12, "Cycle stock value ($)", lambda c, k: f"=0.5*SQRT(2*{S}/{H})*'Class data'!{k}9", USD, BLACK, "sum",
         "sum(price x EOQ / 2)"),
        (13, "Average inventory value ($)", lambda c, k: f"={k}11+{k}12", USD, BLACK, "sum", "Safety + cycle stock"),
        (14, "Holding cost per year ($)", lambda c, k: f"={H}*{k}13", USD, BLACK, "sum", "Holding rate x average inventory"),
        (15, "Ordering cost per year ($)", lambda c, k: f"=SQRT({S}*{H}/2)*'Class data'!{k}9", USD, BLACK, "sum",
         "sum(orders per year x order cost)"),
        (16, "Lost margin per year ($)", lambda c, k: f"={M}*{k}9*{k}10*SQRT({H}/(2*{S}))*'Class data'!{k}10", USD,
         BLACK, "sum", "margin x shortage per cycle x cycles per year x price"),
        (17, "Total inventory cost per year ($)", lambda c, k: f"={k}14+{k}15+{k}16", USD, BLACK, "sum", ""),
        (18, "Inventory turns (at selling price)", lambda c, k: f"=IFERROR('Class data'!{k}7/{k}13,0)", NUM1, BLACK,
         "turns", "Annual revenue forecast / average inventory value"),
        (19, "Safety stock value with normal z ($)", lambda c, k: f"={k}6*{k}10*'Class data'!{k}8", USD, BLACK, "sum",
         "What the textbook normal formula would hold"),
        (20, "Extra safety stock to reach the target ($)", lambda c, k: f"={k}11-{k}19", USD, BLACK, "sum",
         "Calibrated minus normal"),
        (21, "Holdout coverage, calibrated policy", lambda c, k: f"='Class data'!{k}11", PCT, GREEN, None,
         "Measured on d_1942-d_1969 at the default targets"),
        (22, "Gap to target (points)", lambda c, k: f"={k}21-{k}5", PCT, BLACK, None, "Negative = below target"),
    ]
    for r, label, fn, fmt, color, total, note in lines:
        _c(po, f"A{r}", label, bold=r in (11, 17))
        for j, c in enumerate(CLASSES):
            k = "BCD"[j]
            _c(po, f"{k}{r}", fn(c, k), color, fmt)
        if total == "sum":
            _c(po, f"E{r}", f"=SUM(B{r}:D{r})", BLACK, fmt)
        elif total == "turns":
            _c(po, f"E{r}", f"=IFERROR('Class data'!E7/E13,0)", BLACK, fmt)
        _c(po, f"F{r}", note, italic=True)
    po.conditional_formatting.add("B22:D22", CellIsRule(operator="lessThan", formula=["0"],
                                                        font=Font(name=ARIAL, color="C00000", bold=True)))
    for j in range(3):
        po[f"{'BCD'[j]}4"].value = CLASSES[j]
    _widths(po, {"A": 44, "B": 15, "C": 15, "D": 15, "E": 16, "F": 58})

    # ---------------------------------------------------------------- Cost trade-off
    ct = wb.create_sheet("Cost trade-off")
    _title(ct, "Cost trade-off: safety stock holding cost versus lost margin",
           "Relevant cost = holding cost of safety stock + lost margin; ordering and cycle stock do not depend on the factor")
    _head(ct, 4, ["Class", "Safety factor", "Coverage (backtest)", "Safety stock value ($)",
                  "Holding cost of safety stock ($/yr)", "Lost margin ($/yr)", "Relevant cost ($/yr)"])
    factors = np.round(np.arange(0, 6.0001, 0.25), 2)
    blocks = {}
    r = 5
    for c in CLASSES:
        k = "BCD"[CLASSES.index(c)]
        first = r
        for f in factors:
            _c(ct, f"A{r}", c)
            _c(ct, f"B{r}", float(f), BLUE, NUM2)
            match = f"MATCH(B{r},'Service curve'!$A${C0}:$A${C1},0)"
            _c(ct, f"C{r}", f"=INDEX('Service curve'!${cov_col[c]}${C0}:${cov_col[c]}${C1},{match})", BLACK, PCT)
            _c(ct, f"D{r}", f"=B{r}*Policy!${k}$10*'Class data'!${k}$8", BLACK, USD)
            _c(ct, f"E{r}", f"={H}*D{r}", BLACK, USD)
            _c(ct, f"F{r}", f"={M}*INDEX('Service curve'!${short_col[c]}${C0}:${short_col[c]}${C1},{match})"
                            f"*Policy!${k}$10*SQRT({H}/(2*{S}))*'Class data'!${k}$10", BLACK, USD)
            _c(ct, f"G{r}", f"=E{r}+F{r}", BLACK, USD)
            r += 1
        blocks[c] = (first, r - 1)
    _head(ct, 4, ["Class", "Cost-minimizing factor", "Coverage at that factor", "Relevant cost at minimum ($/yr)",
                  "Relevant cost at target policy ($/yr)"], col=9)
    for i, c in enumerate(CLASSES):
        a, b = blocks[c]
        k = "BCD"[i]
        row = 5 + i
        _c(ct, f"I{row}", c)
        _c(ct, f"J{row}", f"=INDEX($B${a}:$B${b},MATCH(MIN($G${a}:$G${b}),$G${a}:$G${b},0))", BLACK, NUM2)
        _c(ct, f"K{row}", f"=INDEX($C${a}:$C${b},MATCH(MIN($G${a}:$G${b}),$G${a}:$G${b},0))", BLACK, PCT)
        _c(ct, f"L{row}", f"=MIN($G${a}:$G${b})", BLACK, USD)
        _c(ct, f"M{row}", f"={H}*Policy!{k}11+Policy!{k}16", BLACK, USD)
    _c(ct, "I9", "A cost-minimizing factor below the target factor means the margin assumption does not justify "
                 "the target on cost alone; the target also protects customer experience.", italic=True)
    _widths(ct, {"A": 8, "B": 12, "C": 14, "D": 18, "E": 20, "F": 16, "G": 18, "H": 3, "I": 10, "J": 16, "K": 16,
                 "L": 20, "M": 22})
    ct.freeze_panes = "A5"

    # ---------------------------------------------------------------- Item policy
    ip = wb.create_sheet("Item policy")
    _title(ip, "Item policy: 1,000 item-stores with the highest 52-week revenue",
           "Blue = pipeline values; black = formulas over Inputs and Policy")
    heads = ["Item-store", "Store", "Department", "ABC", "XYZ", "Price ($)", "Mean daily forecast (units)",
             "sigma_L (units)", "Safety factor", "Safety stock (units)", "Reorder point (units)", "EOQ (units)",
             "Safety stock value ($)", "Cycle stock value ($)", "Annual cost ($)"]
    _head(ip, 4, heads)
    top = policy.sort_values("revenue_52w", ascending=False).head(1000).reset_index(drop=True)
    lookup = "MATCH(D{r},Policy!$B$4:$D$4,0)"
    for i, row in top.iterrows():
        r = 5 + i
        lk = lookup.format(r=r)
        _c(ip, f"A{r}", row.id)
        _c(ip, f"B{r}", row.store_id)
        _c(ip, f"C{r}", row.dept_id)
        _c(ip, f"D{r}", row.abc)
        _c(ip, f"E{r}", row.xyz)
        _c(ip, f"F{r}", float(row.price), BLUE, USD2)
        _c(ip, f"G{r}", float(row.mean_daily_forecast), BLUE, "0.00")
        _c(ip, f"H{r}", float(row.sigma_lt), BLUE, "0.00")
        _c(ip, f"I{r}", f"=INDEX(Policy!$B$8:$D$8,{lk})", BLACK, NUM2)
        _c(ip, f"J{r}", f"=I{r}*H{r}*Policy!$B$10", BLACK, NUM1)
        _c(ip, f"K{r}", f"=G{r}*{L}+J{r}", BLACK, NUM1)
        _c(ip, f"L{r}", f"=IF(G{r}>0,SQRT(2*G{r}*365*{S}/({H}*F{r})),0)", BLACK, NUM1)
        _c(ip, f"M{r}", f"=J{r}*F{r}", BLACK, USD)
        _c(ip, f"N{r}", f"=L{r}/2*F{r}", BLACK, USD)
        _c(ip, f"O{r}", f"={H}*F{r}*(L{r}/2+J{r})+IF(L{r}>0,G{r}*365/L{r},0)*({S}+H{r}*Policy!$B$10"
                        f"*INDEX(Policy!$B$9:$D$9,{lk})*F{r}*{M})", BLACK, USD)
    _widths(ip, {"A": 24, "B": 8, "C": 13, "D": 6, "E": 6, "F": 10, "G": 14, "H": 11, "I": 10, "J": 12, "K": 12,
                 "L": 11, "M": 14, "N": 14, "O": 13})
    ip.freeze_panes = "B5"

    for sheet in wb.worksheets:
        sheet.sheet_view.showGridLines = sheet.title in ("Service curve", "Cost trade-off", "Item policy")
    config.EXCEL_PATH.parent.mkdir(parents=True, exist_ok=True)
    wb.save(config.EXCEL_PATH)
    return str(config.EXCEL_PATH.relative_to(config.ROOT))


def expected_totals(results: dict) -> dict:
    """Values the recalculated workbook must show with default inputs (used by tests/test_excel.py)."""
    s = {r["abc"]: r for r in results["inventory"]["class_summary"]}
    return {"Policy!E11": sum(s[c]["safety_stock_value"] for c in CLASSES),
            "Policy!E12": sum(s[c]["cycle_stock_value"] for c in CLASSES),
            "Policy!E14": sum(s[c]["holding_cost"] for c in CLASSES),
            "Policy!E15": sum(s[c]["ordering_cost"] for c in CLASSES),
            "Policy!E16": sum(s[c]["lost_margin"] for c in CLASSES),
            "Policy!E17": sum(s[c]["annual_cost"] for c in CLASSES),
            **{f"Policy!{'BCD'[i]}8": s[c]["safety_factor"] for i, c in enumerate(CLASSES)}}
