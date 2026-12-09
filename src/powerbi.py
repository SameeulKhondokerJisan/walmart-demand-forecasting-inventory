"""Power BI deliverable: star-schema CSV extracts + a generated Power BI project (.pbip).

Writes dashboards/powerbi/data/*.csv, dashboards/powerbi/WalmartInventory.pbip (TMDL semantic model +
PBIR report) and a Python-rendered preview of the Inventory health page.
"""
from __future__ import annotations

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

from src import config, data  # noqa: E402
from src.pbip import Measure, Page, Relationship, Table, Visual, validate, write_project  # noqa: E402

SCHEMA_ROOT = config.ROOT.parent / "_tools" / "json-schemas" / "fabric"
POLICY_COLS = ["id", "item_id", "dept_id", "cat_id", "store_id", "abc", "xyz", "price", "mean_daily_forecast",
               "sigma_lt", "service_level", "safety_factor", "safety_stock", "reorder_point", "eoq",
               "safety_stock_value", "cycle_stock_value", "annual_cost", "coverage_calibrated", "coverage_normal",
               "revenue_52w"]


def _iso(s: pd.Series) -> pd.Series:
    return pd.to_datetime(s).dt.strftime("%Y-%m-%d")


def export(daily: pd.DataFrame, forecast_rows: pd.DataFrame, policy: pd.DataFrame, runs: pd.DataFrame,
           scores: pd.DataFrame) -> dict:
    d = config.POWERBI_DATA
    d.mkdir(parents=True, exist_ok=True)
    cal = data.table("calendar")
    cal["date"] = _iso(cal.date)
    cal["year_month"] = cal.date.str[:7]
    cal["is_holdout"] = (cal.d_num > config.LAST_DAY).astype(int)
    cal[["date", "d_num", "year", "month", "year_month", "weekday", "wday", "event_name_1", "event_type_1",
         "snap_CA", "snap_TX", "snap_WI", "is_holdout"]].to_csv(d / "dim_date.csv", index=False)
    stores = policy[["store_id"]].drop_duplicates().sort_values("store_id")
    stores["state_id"] = stores.store_id.str[:2]
    stores.to_csv(d / "dim_store.csv", index=False)

    fd = daily.copy()
    fd["date"] = _iso(fd.date)
    fd[["store_id", "cat_id", "date", "units", "revenue", "units_ma28"]].to_csv(d / "fact_daily_store_category.csv",
                                                                               index=False)
    ff = forecast_rows.copy()
    ff["fold"] = ff.origin.map(lambda o: f"d_{o + 1}-d_{o + config.HORIZON}" +
                               (" (holdout)" if o == config.FINAL_ORIGIN else ""))
    ff[["fold", "origin", "store_id", "cat_id", "date", "d_num", "actual_units", "lgbm_units",
        "snaive_units"]].to_csv(d / "fact_forecast_store_category.csv", index=False)
    policy[POLICY_COLS].to_csv(d / "inventory_policy.csv", index=False)
    r = runs.copy()
    r["start_date"], r["end_date"] = _iso(r.start_date), _iso(r.end_date)
    r["open_at_end"] = r.open_at_end.astype(int)
    r[["id", "store_id", "dept_id", "cat_id", "start_date", "end_date", "days", "rate_before", "price",
       "lost_units", "lost_revenue", "open_at_end"]].to_csv(d / "stockout_runs.csv", index=False)
    scores[["test_days", "holdout", "model", "wrmsse", "level_12", "wape", "bias"]].assign(
        holdout=lambda x: x.holdout.astype(int)).to_csv(d / "backtest_scores.csv", index=False)
    return build_project()


def build_project() -> dict:
    d = config.POWERBI_DATA
    FD, FF, P, R = "fact_daily_store_category", "fact_forecast_store_category", "inventory_policy", "stockout_runs"
    sales = [
        Measure("Units", f"SUM({FD}[units])", "#,0", "Sales"),
        Measure("Revenue ($)", f"SUM({FD}[revenue])", "\\$#,0", "Sales"),
        Measure("Revenue last 52 weeks ($)", f"VAR last = MAX({FD}[date]) RETURN CALCULATE([Revenue ($)], "
                                             f"DATESINPERIOD(dim_date[date], last, -364, DAY))", "\\$#,0", "Sales"),
        Measure("Revenue YoY %", "VAR prev = CALCULATE([Revenue ($)], SAMEPERIODLASTYEAR(dim_date[date])) "
                                 "RETURN DIVIDE([Revenue ($)] - prev, prev)", "0.0%", "Sales"),
    ]
    fc = [
        Measure("Actual units (forecast days)", f"SUM({FF}[actual_units])", "#,0", "Forecast"),
        Measure("LightGBM forecast", f"SUM({FF}[lgbm_units])", "#,0", "Forecast"),
        Measure("Seasonal naive forecast", f"SUM({FF}[snaive_units])", "#,0", "Forecast"),
        Measure("Forecast WAPE (store-category-day)",
                f"DIVIDE(SUMX({FF}, ABS({FF}[actual_units] - {FF}[lgbm_units])), [Actual units (forecast days)])",
                "0.0%", "Forecast"),
        Measure("Forecast bias %", "DIVIDE([LightGBM forecast] - [Actual units (forecast days)], "
                                   "[Actual units (forecast days)])", "0.0%", "Forecast"),
    ]
    inv = [
        Measure("Item-stores", f"COUNTROWS({P})", "#,0", "Inventory"),
        Measure("Safety stock value ($)", f"SUM({P}[safety_stock_value])", "\\$#,0", "Inventory"),
        Measure("Cycle stock value ($)", f"SUM({P}[cycle_stock_value])", "\\$#,0", "Inventory"),
        Measure("Annual inventory cost ($)", f"SUM({P}[annual_cost])", "\\$#,0", "Inventory"),
        Measure("Holdout service level", f"AVERAGE({P}[coverage_calibrated])", "0.0%", "Inventory"),
        Measure("Holdout service level (normal z)", f"AVERAGE({P}[coverage_normal])", "0.0%", "Inventory"),
        Measure("Target service level", f"AVERAGE({P}[service_level])", "0.0%", "Inventory"),
    ]
    stock = [
        Measure("Likely stockouts", f"COUNTROWS({R})", "#,0", "Stockouts"),
        Measure("Estimated lost revenue ($)", f"SUM({R}[lost_revenue])", "\\$#,0", "Stockouts"),
    ]
    tables = [
        Table(FD, d / f"{FD}.csv", sales, formats={"revenue": "\\$#,0", "units_ma28": "#,0.0"}),
        Table(FF, d / f"{FF}.csv", fc),
        Table(P, d / f"{P}.csv", inv, formats={"price": "\\$#,0.00", "safety_stock_value": "\\$#,0",
                                               "cycle_stock_value": "\\$#,0", "annual_cost": "\\$#,0.00",
                                               "coverage_calibrated": "0.0%", "coverage_normal": "0.0%"}),
        Table(R, d / f"{R}.csv", stock, formats={"lost_revenue": "\\$#,0"}),
        Table("backtest_scores", d / "backtest_scores.csv",
              formats={"wrmsse": "0.000", "level_12": "0.000", "wape": "0.0%", "bias": "0.0%"}),
        Table("dim_date", d / "dim_date.csv", key="date", is_date_table=True),
        Table("dim_store", d / "dim_store.csv", key="store_id"),
    ]
    rels = [Relationship(FD, "date", "dim_date", "date"), Relationship(FD, "store_id", "dim_store", "store_id"),
            Relationship(FF, "date", "dim_date", "date"), Relationship(FF, "store_id", "dim_store", "store_id"),
            Relationship(P, "store_id", "dim_store", "store_id"), Relationship(R, "store_id", "dim_store", "store_id")]
    m = lambda t, n: ("measure", t, n)  # noqa: E731
    col = lambda t, n: ("column", t, n)  # noqa: E731
    cards1 = [m(FD, "Revenue last 52 weeks ($)"), m(FD, "Revenue YoY %"), m(FF, "Forecast WAPE (store-category-day)"),
              m(FF, "Forecast bias %")]
    demand = Page("Demand and forecast", [Visual("card", 10 + i * 318, 10, 306, 90, {"Values": [c]})
                                          for i, c in enumerate(cards1)] + [
        Visual("lineChart", 10, 110, 830, 290, {"Category": [col("dim_date", "date")],
                                                "Y": [m(FF, "Actual units (forecast days)"), m(FF, "LightGBM forecast"),
                                                      m(FF, "Seasonal naive forecast")]},
               "Forecast versus actual units, three 28-day backtest folds"),
        Visual("clusteredColumnChart", 850, 110, 420, 290, {"Category": [col("dim_date", "year")],
                                                            "Series": [col(FD, "cat_id")], "Y": [m(FD, "Revenue ($)")]},
               "Revenue by year and category"),
        Visual("lineChart", 10, 410, 830, 300, {"Category": [col("dim_date", "date")], "Series": [col(FD, "cat_id")],
                                                "Y": [m(FD, "Units")]}, "Daily units by category"),
        Visual("tableEx", 850, 410, 420, 300, {"Values": [col("backtest_scores", c) for c in
                                                         ("test_days", "model", "wrmsse", "wape")]},
               "Backtest scores (M5 WRMSSE, lower is better)"),
    ])
    cards2 = [m(P, "Safety stock value ($)"), m(P, "Cycle stock value ($)"), m(P, "Annual inventory cost ($)"),
              m(P, "Holdout service level")]
    health = Page("Inventory health", [Visual("card", 10 + i * 318, 10, 306, 90, {"Values": [c]})
                                       for i, c in enumerate(cards2)] + [
        Visual("pivotTable", 10, 110, 400, 290, {"Rows": [col(P, "abc")], "Columns": [col(P, "xyz")],
                                                 "Values": [m(P, "Item-stores")]}, "Item-stores by ABC and XYZ class"),
        Visual("clusteredColumnChart", 420, 110, 420, 290, {"Category": [col(P, "abc")],
                                                            "Y": [m(P, "Target service level"), m(P, "Holdout service level"),
                                                                  m(P, "Holdout service level (normal z)")]},
               "Service level: target versus holdout"),
        Visual("clusteredBarChart", 850, 110, 420, 290, {"Category": [col("dim_store", "store_id")],
                                                         "Y": [m(P, "Safety stock value ($)")]}, "Safety stock value by store"),
        Visual("clusteredBarChart", 10, 410, 620, 300, {"Category": [col("dim_store", "store_id")],
                                                        "Series": [col(R, "cat_id")],
                                                        "Y": [m(R, "Estimated lost revenue ($)")]},
               "Likely stockouts: estimated lost revenue by store"),
        Visual("tableEx", 640, 410, 630, 300, {"Values": [col(P, c) for c in
                                                         ("id", "abc", "reorder_point", "safety_stock", "eoq",
                                                          "safety_stock_value")]}, "Item-store policy"),
    ])
    pbip = write_project(config.POWERBI_DIR, "WalmartInventory", tables, rels, [demand, health],
                         data_folder_hint="C:\\path\\to\\walmart-demand-forecasting-inventory\\dashboards\\powerbi\\data\\")
    problems = validate(config.POWERBI_DIR, SCHEMA_ROOT) if SCHEMA_ROOT.exists() else ["schemas not available"]
    render_preview()
    n_measures = sum(len(t.measures) for t in tables)
    return {"pbip": str(pbip.relative_to(config.ROOT)), "schema_problems": problems, "measures": n_measures,
            "tables": len(tables), "relationships": len(rels), "pages": 2}


def render_preview() -> None:
    """Python rendering of the Inventory health page layout, for the README (not a Power BI screenshot)."""
    d = config.POWERBI_DATA
    p = pd.read_csv(d / "inventory_policy.csv")
    r = pd.read_csv(d / "stockout_runs.csv")
    kpis = {"Safety stock value ($)": f"{p.safety_stock_value.sum() / 1e6:,.2f}M",
            "Cycle stock value ($)": f"{p.cycle_stock_value.sum() / 1e6:,.2f}M",
            "Annual inventory cost ($)": f"{p.annual_cost.sum() / 1e6:,.2f}M",
            "Holdout service level": f"{p.coverage_calibrated.mean() * 100:.1f}%"}
    fig = plt.figure(figsize=(16, 9), facecolor="#f3f2f1")
    for i, (label, value) in enumerate(kpis.items()):
        ax = fig.add_axes([0.01 + i * 0.2475, 0.86, 0.237, 0.12])
        ax.set_facecolor("white")
        ax.set_xticks([])
        ax.set_yticks([])
        ax.text(0.5, 0.58, value, ha="center", va="center", fontsize=22, fontweight="bold", color="#252423")
        ax.text(0.5, 0.2, label, ha="center", va="center", fontsize=10, color="#605e5c")
    mat = p.pivot_table(index="abc", columns="xyz", values="id", aggfunc="count").reindex(
        index=["A", "B", "C"], columns=["X", "Y", "Z"]).fillna(0)
    ax = fig.add_axes([0.03, 0.47, 0.27, 0.33])
    ax.axis("off")
    ax.set_title("Item-stores by ABC and XYZ class", loc="left", fontsize=11)
    tbl = ax.table(cellText=[[f"{int(v):,}" for v in row] for row in mat.to_numpy()], rowLabels=mat.index,
                   colLabels=mat.columns, loc="center", cellLoc="center")
    tbl.scale(1, 2.2)
    svc = p.groupby("abc")[["service_level", "coverage_calibrated", "coverage_normal"]].mean() * 100
    ax = fig.add_axes([0.35, 0.47, 0.28, 0.33])
    x = range(len(svc))
    for j, (c, color) in enumerate([("service_level", "#a0aec0"), ("coverage_calibrated", "#118DFF"),
                                    ("coverage_normal", "#E66C37")]):
        ax.bar([i + (j - 1) * 0.27 for i in x], svc[c], 0.27, color=color,
               label=["Target", "Holdout (calibrated)", "Holdout (normal z)"][j])
    ax.set_xticks(list(x), svc.index)
    ax.set_ylim(50, 100)
    ax.legend(fontsize=8, frameon=False, loc="upper center", bbox_to_anchor=(0.5, -0.08), ncol=3)
    ax.set_title("Service level: target versus holdout (%)", loc="left", fontsize=11)
    ss = p.groupby("store_id").safety_stock_value.sum().sort_values() / 1e3
    ax = fig.add_axes([0.70, 0.47, 0.28, 0.33])
    ax.barh(ss.index, ss.values, color="#118DFF")
    ax.set_title("Safety stock value by store ($ thousands)", loc="left", fontsize=11)
    lost = r.groupby("store_id").lost_revenue.sum().sort_values() / 1e6
    ax = fig.add_axes([0.05, 0.05, 0.42, 0.34])
    ax.barh(lost.index, lost.values, color="#118DFF")
    ax.set_title("Likely stockouts: estimated lost revenue by store, all years ($ millions)", loc="left", fontsize=11)
    top = p.sort_values("revenue_52w", ascending=False).head(8)
    ax = fig.add_axes([0.52, 0.05, 0.46, 0.34])
    ax.axis("off")
    ax.set_title("Item-store policy (top revenue)", loc="left", fontsize=11)
    t = ax.table(cellText=[[row.id, row.abc, f"{row.reorder_point:,.0f}", f"{row.safety_stock:,.0f}", f"{row.eoq:,.0f}",
                            f"{row.safety_stock_value:,.0f}"] for row in top.itertuples()],
                 colLabels=["id", "abc", "reorder_point", "safety_stock", "eoq", "safety_stock_value"],
                 loc="center", cellLoc="center")
    t.auto_set_font_size(False)
    t.set_fontsize(8)
    t.scale(1, 1.6)
    for a in fig.axes[4:]:
        a.spines[["top", "right"]].set_visible(False)
    fig.text(0.99, 0.005, "Python preview of the Power BI 'Inventory health' page layout (same data and measures)",
             ha="right", fontsize=8, color="#605e5c")
    fig.savefig(config.POWERBI_DIR / "report_preview.png", dpi=110)
    plt.close(fig)
