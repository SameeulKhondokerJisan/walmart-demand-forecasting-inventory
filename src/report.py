"""Render README.md and reports/memo.md from reports/results.json (numbers never typed by hand)."""
from __future__ import annotations

from src import config


def _p(x: float, d: int = 1) -> str:
    return f"{x * 100:.{d}f}%"


def _usd(x: float, d: int = 0) -> str:
    if abs(x) >= 1e5:
        return f"${x / 1e6:,.2f}M"
    if abs(x) >= 1e4:
        return f"${x / 1e3:,.0f}k"
    return f"${x:,.{d}f}"


def render(results: dict) -> None:
    b, h, inv = results["business"], results["holdout"], results["inventory"]
    a, ref = results["assumptions"], h["reference"]
    lg = "LightGBM (global, tweedie)"
    cls = {r["abc"]: r for r in inv["class_summary"]}
    opt = {r["abc"]: r for r in inv["cost_optimal"]}
    snap = {r["cat_id"]: r for r in results["snap_effect"]}
    pc = {r["cat_id"]: r for r in results["price_changes"]}
    st = results["stockouts"]
    earlier = results["backtest"]["mean_wrmsse_earlier_folds"]
    ws3 = [f"{s['store_id']} ({_usd(s['lost_revenue'])})" for s in st["by_store"][:3]]
    worst_stores = ", ".join(ws3[:2]) + " and " + ws3[2]
    imp = results["feature_importance_top10"]
    top_feats = ", ".join(f"{f['feature']} ({_p(f['share'], 0)})" for f in imp[:2]) + \
        f" and {imp[2]['feature']} ({_p(imp[2]['share'], 0)})"
    foods, others = snap["FOODS"], [snap[c] for c in ("HOUSEHOLD", "HOBBIES") if c in snap]
    placebo_ok = all(o["p_value"] > 0.05 or abs(o["lift"]) < 0.02 for o in others)
    under = [c for c in "ABC" if cls[c]["achieved_normal"] < cls[c]["target_service_level"]]
    met = [c for c in "ABC" if cls[c]["achieved_calibrated"] >= cls[c]["target_service_level"]]
    extra_ss = inv["safety_stock_value"] - inv["safety_stock_value_normal"]
    a_cls = cls["A"]
    lg_beats = h["lgbm_wrmsse"] < h["best_baseline_wrmsse"]
    bias_word = "under" if h["lgbm_bias"] < 0 else "over"
    plain = {"Naive": "naive", "Seasonal naive": "seasonal naive", "Moving average (28d)": "a 28-day moving average",
             "Simple exponential smoothing": "exponential smoothing"}
    total_series = sum(cls[c]["series"] for c in "ABC")
    a_share = cls["A"]["series"] / total_series

    def join(items: list[str]) -> str:
        return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]
    factor_txt = ", ".join("{}: {:.2f} vs z = {:.2f}".format(c, cls[c]["safety_factor"], cls[c]["z_normal"]) for c in "ABC")
    missed = sorted(set("ABC") - set(met))
    n_feat = len(results["settings"]["features"])
    n_rules = results["quality"]["rules"]

    metric_line = (
        f"**The scoring code matches the official M5 metric.** On the M5 test period ({h['dates']}), the seasonal "
        f"naive benchmark scores {h['snaive_wrmsse']:.3f} WRMSSE and the naive benchmark {h['naive_wrmsse']:.3f}; "
        f"the published values are {ref['Seasonal naive']:.3f} and {ref['Naive']:.3f} (Makridakis et al., 2022). "
        f"Every model below is scored with the same code over all 42,840 series of the 12-level hierarchy."
        if h["metric_reproduces_reference"] else
        f"**Metric check.** Seasonal naive scores {h['snaive_wrmsse']:.3f} WRMSSE on the M5 test period against "
        f"{ref['Seasonal naive']:.3f} published; see `docs/methodology.md` for the difference.")
    findings = [
        metric_line,
        (f"**LightGBM cuts forecast error by {_p(h['improvement_vs_best_baseline'], 0)}.** One global LightGBM model "
         f"(tweedie loss, {n_feat} features) scores {h['lgbm_wrmsse']:.3f} WRMSSE on the test period, against "
         f"{h['best_baseline_wrmsse']:.3f} for the best baseline here, {plain[h['best_baseline']]}"
         + ("" if h["best_baseline"] == "Seasonal naive" else f", and {h['snaive_wrmsse']:.3f} for seasonal naive")
         + f". For reference, the best M5 benchmark (ES_bu) scored "
         f"{ref['ES_bu (best M5 benchmark)']:.3f} and the competition winner {ref['M5 winner (YJ_STU)']:.3f}. "
         f"On the two earlier folds it averages {earlier[lg]:.3f}, so the gain is not specific to one period."
         if lg_beats else
         f"**LightGBM does not beat the baselines on the test period** ({h['lgbm_wrmsse']:.3f} against "
         f"{h['best_baseline_wrmsse']:.3f} for {plain[h['best_baseline']]})."),
        ((f"**The forecast is close to unbiased:** total forecast units are {_p(abs(h['lgbm_bias']))} "
          f"{'below' if h['lgbm_bias'] < 0 else 'above'} actual on the test period"
          if abs(h["lgbm_bias"]) < 0.01 else
          f"**The forecast {bias_word}-forecasts total units by {_p(abs(h['lgbm_bias']))}** on the test period")
         + f". Item-store daily WAPE is {_p(h['lgbm_wape'])}, high because most item-store days sell zero to two "
           f"units. The features with the most gain are {top_feats}."),
        (f"**Demand is intermittent.** The median item-store sells nothing on {_p(b['median_zero_day_share'], 0)} of days "
         f"and {_p(b['share_series_over_half_zero_days'], 0)} of item-stores have zero sales on more than half of all "
         f"days. Revenue is concentrated: {cls['A']['series']:,} class A item-stores ({_p(a_share, 0)} of all) make "
         f"80% of 52-week revenue."),
        (f"**The textbook safety-stock formula misses its service targets.** With normal-theory z values, the "
         f"share of 7-day lead-time windows without a stockout on the test period was "
         + ", ".join(f"{_p(cls[c]['achieved_normal'])} for class {c} (target {_p(cls[c]['target_service_level'], 0)})"
                     for c in "ABC")
         + f". Forecast errors are skewed, so the normal z under-protects"
         + ((" in class " if len(under) == 1 else " in classes ") + join(under) + "." if under else ".")),
        (f"**Calibrated safety factors {'meet' if len(met) == 3 else 'move closer to'} the targets.** Factors read "
         f"from the empirical error distribution of an earlier fold ({factor_txt}) achieved "
         + ", ".join(f"{_p(cls[c]['achieved_calibrated'])} ({c})" for c in "ABC")
         + f" on the test period. The extra protection costs {_usd(extra_ss)} more safety stock "
         f"({_usd(inv['safety_stock_value'])} in total, at shelf prices)."
         + ("" if not missed else (" Still short: class " if len(missed) == 1 else " Still short: classes ")
                                     + join(missed) + ".")),
        (f"**SNAP benefit days lift food sales by {_p(foods['lift'])}** (95% CI {_p(foods['lift_ci_low'])} to "
         f"{_p(foods['lift_ci_high'])}), comparing the same date across states with different SNAP calendars. "
         + ("Household and hobby items show no lift, as expected for benefits that only buy food."
            if placebo_ok else "Non-food categories also move, so part of the effect may not be SNAP.")),
        (f"**Likely stockouts cost an estimated {_usd(st['lost_revenue_last_52w'])} in the last 52 weeks** "
         f"({_p(st['lost_revenue_share_of_52w_revenue'])} of revenue): {st['runs_last_52w']:,} runs of 7+ days with no "
         f"sales on items that normally sell at least one unit a day and had a shelf price. The largest totals are in "
         f"{worst_stores}."),
    ]
    recs = [
        f"Use the global LightGBM model for replenishment forecasts, retrained weekly on a rolling 52-week window, "
        f"and track WRMSSE and bias by department every week (Power BI page 1).",
        f"Set safety stock from the empirical error distribution per ABC class (factors {cls['A']['safety_factor']:.2f} / "
        f"{cls['B']['safety_factor']:.2f} / {cls['C']['safety_factor']:.2f} for A / B / C) instead of normal z, "
        f"and re-measure the factors each quarter.",
        f"Review the service targets with the Excel cost trade-off: at a {_p(a['lost_margin_rate'], 0)} lost margin and "
        f"{_p(a['holding_cost_rate'], 0)} holding rate, the cost-minimizing factor for class A is "
        f"{opt['A']['safety_factor']:.2f} (coverage {_p(opt['A']['coverage'])}), against {a_cls['safety_factor']:.2f} "
        f"needed for the {_p(a_cls['target_service_level'], 0)} target.",
        f"Schedule FOODS deliveries ahead of each state's SNAP days, when demand rises by {_p(foods['lift'], 0)}.",
        f"Alert store teams when an item that sells at least one unit a day shows 7 zero-sales days, starting with "
        f"{join([s['store_id'] for s in st['by_store'][:3]])}.",
    ]
    fits = results["backtest"]["fits"]
    train_rows = fits[str(config.FINAL_ORIGIN)]["train_rows"]
    pbi = results.get("powerbi", {})
    readme = f"""# Walmart M5: Demand Forecasting and Inventory Policy

**How much stock should 10 Walmart stores hold for {b['items']:,} products, and how much does a better
forecast change that?** This project forecasts daily unit sales for {b['series']:,} item-store series (Walmart's
M5 data, {b['first_date']} to {b['holdout_last_date']}), scores the forecasts with the official M5 metric on the
competition's test period, and turns the forecast into reorder points, safety stock and order quantities whose
service level is checked against what actually sold.

**Tools:** SQL (DuckDB: unpivot, window functions, gaps-and-islands) · Python (pandas, LightGBM, SciPy,
linearmodels) · Statistics (rolling-origin backtest, two-way fixed effects, Driscoll-Kraay errors, empirical
quantiles) · Excel (inventory policy model with formulas) · Power BI (TMDL semantic model, DAX, PBIR report)

![Forecast versus actual on the M5 test period](reports/figures/03_holdout_forecast_vs_actual.png)

## Findings

""" + "\n".join(f"{i}. {t}" for i, t in enumerate(findings, 1)) + """

![Backtest scores](reports/figures/02_backtest_wrmsse.png)

![Service level check](reports/figures/06_service_level_check.png)

## Recommendations

""" + "\n".join(f"{i}. {t}" for i, t in enumerate(recs, 1)) + f"""

## Deliverables

| Deliverable | Where |
|---|---|
| Power BI project: TMDL model ({pbi.get('tables', 7)} tables, {pbi.get('relationships', 6)} relationships, {pbi.get('measures', 18)} DAX measures), 2 report pages | `dashboards/powerbi/WalmartInventory.pbip` |
| CSV extracts used by Power BI | `dashboards/powerbi/data/` |
| Excel inventory model (policy by class, service curve, cost trade-off, 1,000-row item policy) | `excel/inventory_policy_model.xlsx` |
| Analysis notebook with outputs | `notebooks/m5_forecast_inventory.ipynb` |
| One-page memo | `reports/memo.md` |
| SQL: load, unpivot, {n_rules} quality rules, profiles, stockout runs, features | `sql/` |
| Result tables and figures | `reports/tables/`, `reports/figures/` |

![Power BI inventory page preview](dashboards/powerbi/report_preview.png)

The Power BI project was generated from code and its report files validate against Microsoft's published
PBIR JSON schemas. Power BI Desktop runs on Windows only, so the preview above is a Python rendering of the
Inventory health page from the same CSVs. To open the real report on Windows: open `WalmartInventory.pbip` in
Power BI Desktop, set the `DataFolder` parameter (Transform data > Edit parameters) to the full path of
`dashboards/powerbi/data/`, and click Refresh. See `dashboards/powerbi/README.md`.

## How it works

1. **Warehouse** (`sql/01-03`): DuckDB loads the calendar, {results['row_counts']['prices']:,} weekly prices and the
   wide sales files, unpivots them to {results['row_counts']['sales']:,} item-store-day rows (days before an item's
   first sale removed), keeps the 28 test days in a separate table, and runs {n_rules} quality rules
   ([`docs/data_quality_log.md`](docs/data_quality_log.md)).
2. **Profiles** (`sql/04-08`): 52-week revenue and weekly variability per item-store (ABC-XYZ), likely stockout
   runs (gaps-and-islands), price-change frequency, SNAP and daily store-category series.
3. **Forecasting** (`src/forecast.py`, `sql/09`): naive, seasonal naive, 28-day moving average and exponential
   smoothing baselines against one LightGBM model trained on all series ({train_rows:,} rows per fold, lags of
   28+ days so no recursive forecasting). Rolling-origin backtest with three 28-day folds; the last fold is the
   M5 test period, used once.
4. **Inventory** (`src/inventory.py`): sigma of 7-day forecast errors from the first two folds; safety factors
   from the empirical error distribution of fold 1 errors on fold 2; reorder point, EOQ and costs per item-store;
   service level checked on every 7-day window of the test period.
5. **Demand drivers** (`src/effects.py`): SNAP effect by category with store and date fixed effects.
6. **Business tools**: Excel formulas over class-level sums (exact for any inputs); Power BI model and report
   generated by `src/powerbi.py`.

Details: [`docs/methodology.md`](docs/methodology.md) · data dictionary: [`docs/data_dictionary.md`](docs/data_dictionary.md)

## Run it

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
make all        # download data, build warehouse, backtest, policy, notebook, tests (about 15 minutes)
```

## Project structure

```
├── data/                 raw/ and processed/ (git-ignored); README with source
├── sql/                  DuckDB SQL: load, unpivot, quality rules, profiles, stockouts, features
├── src/                  pipeline: data, forecast, inventory, effects, figures, Excel, Power BI, report
├── notebooks/            executed analysis notebook
├── excel/                inventory policy model
├── dashboards/powerbi/   .pbip project (SemanticModel + Report), CSV extracts, preview
├── reports/              results.json, memo, figures, tables
├── docs/                 methodology, data dictionary, data quality log
└── tests/                pytest suite
```

## Data

M5 Forecasting competition data (University of Nicosia MOFC, data provided by Walmart): daily unit sales for
3,049 products in 10 stores across California, Texas and Wisconsin, with prices, calendar events and SNAP days.
Downloaded from Nixtla's public mirror of the original competition files
([github.com/Nixtla/m5-forecasts](https://github.com/Nixtla/m5-forecasts)); the competition page is
[kaggle.com/c/m5-forecasting-accuracy](https://www.kaggle.com/c/m5-forecasting-accuracy). Raw files are not
stored in this repository.

## Assumptions and limits

* Lead time ({a['lead_time_days']} days), service targets, holding rate ({_p(a['holding_cost_rate'], 0)}), order cost
  ({_usd(a['order_cost'], 2)}) and lost margin ({_p(a['lost_margin_rate'], 0)}) are assumptions; edit them in the Excel model.
* The data has sales, not inventory: stockouts are inferred from zero-sales runs, and lost sales are estimates.
* Inventory values use shelf prices, so they overstate stock at cost.
* Price elasticity is not estimated: shelf prices change in only {_p(pc['FOODS']['change_share'])} of food item-store
  weeks and the changes coincide with seasonal demand shifts (see `docs/methodology.md`).
* The SNAP effect is identified from timing differences between three states; it is an association with strong
  controls, not a randomized estimate.
"""
    (config.ROOT / "README.md").write_text(readme)
    memo = ("# Memo: forecast-driven inventory policy for 10 Walmart stores\n\n**To:** VP Supply Chain · **Data:** "
            f"M5 Walmart sales, {b['series']:,} item-stores, {b['first_date']} to {b['holdout_last_date']}\n\n"
            "**What we found**\n\n" + "\n".join(f"- {t}" for t in findings) + "\n\n**What to do**\n\n"
            + "\n".join(f"{i}. {t}" for i, t in enumerate(recs, 1))
            + "\n\n**Caveats:** cost inputs are assumptions; stockouts are inferred from sales; inventory valued at "
              "shelf price.\n")
    (config.REPORTS / "memo.md").write_text(memo)
