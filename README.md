# Walmart M5: Demand Forecasting and Inventory Policy

[![CI](https://github.com/SameeulKhondokerJisan/walmart-demand-forecasting-inventory/actions/workflows/ci.yml/badge.svg)](https://github.com/SameeulKhondokerJisan/walmart-demand-forecasting-inventory/actions/workflows/ci.yml)

**How much stock should 10 Walmart stores hold for 3,049 products, and how much does a better
forecast change that?** This project forecasts daily unit sales for 30,490 item-store series (Walmart's
M5 data, 2011-01-29 to 2016-06-19), scores the forecasts with the official M5 metric on the
competition's test period, and turns the forecast into reorder points, safety stock and order quantities whose
service level is checked against what actually sold.

**Tools:** SQL (DuckDB: unpivot, window functions, gaps-and-islands) · Python (pandas, LightGBM, SciPy,
linearmodels) · Statistics (rolling-origin backtest, two-way fixed effects, Driscoll-Kraay errors, empirical
quantiles) · Excel (inventory policy model with formulas) · Power BI (TMDL semantic model, DAX, PBIR report)

![Forecast versus actual on the M5 test period](reports/figures/03_holdout_forecast_vs_actual.png)

## Findings

1. **The scoring code matches the official M5 metric.** On the M5 test period (2016-05-23 to 2016-06-19), the seasonal naive benchmark scores 0.847 WRMSSE and the naive benchmark 1.752; the published values are 0.847 and 1.752 (Makridakis et al., 2022). Every model below is scored with the same code over all 42,840 series of the 12-level hierarchy.
2. **LightGBM cuts forecast error by 26%.** One global LightGBM model (tweedie loss, 21 features) scores 0.625 WRMSSE on the test period, against 0.847 for the best baseline here, seasonal naive. For reference, the best M5 benchmark (ES_bu) scored 0.671 and the competition winner 0.520. On the two earlier folds it averages 0.608, so the gain is not specific to one period.
3. **The forecast is close to unbiased:** total forecast units are 0.2% below actual on the test period. Item-store daily WAPE is 76.7%, high because most item-store days sell zero to two units. The features with the most gain are roll_mean_84 (43%), roll_mean_28 (35%) and item (10%).
4. **Demand is intermittent.** The median item-store sells nothing on 63% of days and 66% of item-stores have zero sales on more than half of all days. Revenue is concentrated: 11,541 class A item-stores (38% of all) make 80% of 52-week revenue.
5. **The textbook safety-stock formula misses its service targets.** With normal-theory z values, the share of 7-day lead-time windows without a stockout on the test period was 94.8% for class A (target 98%), 91.1% for class B (target 95%), 84.5% for class C (target 90%). Forecast errors are skewed, so the normal z under-protects in classes A, B and C.
6. **Calibrated safety factors meet the targets.** Factors read from the empirical error distribution of an earlier fold (A: 3.75 vs z = 2.05, B: 2.60 vs z = 1.64, C: 2.00 vs z = 1.28) achieved 99.0% (A), 96.8% (B), 92.0% (C) on the test period. The extra protection costs $0.68M more safety stock ($1.57M in total, at shelf prices).
7. **SNAP benefit days lift food sales by 11.6%** (95% CI 10.5% to 12.8%), comparing the same date across states with different SNAP calendars. Household and hobby items show no lift, as expected for benefits that only buy food.
8. **Likely stockouts cost an estimated $3.28M in the last 52 weeks** (7.3% of revenue): 13,668 runs of 7+ days with no sales on items that normally sell at least one unit a day and had a shelf price. The largest totals are in CA_1 ($0.48M), WI_2 ($0.42M) and TX_2 ($0.40M).

![Backtest scores](reports/figures/02_backtest_wrmsse.png)

![Service level check](reports/figures/06_service_level_check.png)

## Recommendations

1. Use the global LightGBM model for replenishment forecasts, retrained weekly on a rolling 52-week window, and track WRMSSE and bias by department every week (Power BI page 1).
2. Set safety stock from the empirical error distribution per ABC class (factors 3.75 / 2.60 / 2.00 for A / B / C) instead of normal z, and re-measure the factors each quarter.
3. Review the service targets with the Excel cost trade-off: at a 30% lost margin and 25% holding rate, the cost-minimizing factor for class A is 2.00 (coverage 92.5%), against 3.75 needed for the 98% target.
4. Schedule FOODS deliveries ahead of each state's SNAP days, when demand rises by 12%.
5. Alert store teams when an item that sells at least one unit a day shows 7 zero-sales days, starting with CA_1, WI_2 and TX_2.

## Deliverables

| Deliverable | Where |
|---|---|
| Power BI project: TMDL model (7 tables, 6 relationships, 18 DAX measures), 2 report pages | `dashboards/powerbi/WalmartInventory.pbip` |
| CSV extracts used by Power BI | `dashboards/powerbi/data/` |
| Excel inventory model (policy by class, service curve, cost trade-off, 1,000-row item policy) | `excel/inventory_policy_model.xlsx` |
| Analysis notebook with outputs | `notebooks/m5_forecast_inventory.ipynb` |
| One-page memo | `reports/memo.md` |
| SQL: load, unpivot, 14 quality rules, profiles, stockout runs, features | `sql/` |
| Result tables and figures | `reports/tables/`, `reports/figures/` |

![Power BI inventory page preview](dashboards/powerbi/report_preview.png)

The Power BI project was generated from code and its report files validate against Microsoft's published
PBIR JSON schemas. Power BI Desktop runs on Windows only, so the preview above is a Python rendering of the
Inventory health page from the same CSVs. To open the real report on Windows: open `WalmartInventory.pbip` in
Power BI Desktop, set the `DataFolder` parameter (Transform data > Edit parameters) to the full path of
`dashboards/powerbi/data/`, and click Refresh. See `dashboards/powerbi/README.md`.

## How it works

1. **Warehouse** (`sql/01-03`): DuckDB loads the calendar, 6,841,121 weekly prices and the
   wide sales files, unpivots them to 46,796,220 item-store-day rows (days before an item's
   first sale removed), keeps the 28 test days in a separate table, and runs 14 quality rules
   ([`docs/data_quality_log.md`](docs/data_quality_log.md)).
2. **Profiles** (`sql/04-08`): 52-week revenue and weekly variability per item-store (ABC-XYZ), likely stockout
   runs (gaps-and-islands), price-change frequency, SNAP and daily store-category series.
3. **Forecasting** (`src/forecast.py`, `sql/09`): naive, seasonal naive, 28-day moving average and exponential
   smoothing baselines against one LightGBM model trained on all series (11,076,380 rows per fold, lags of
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

The unit tests run without the data download (`make test`, a few seconds). GitHub Actions runs them, with `ruff check .`, on every push and pull request.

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

* Lead time (7 days), service targets, holding rate (25%), order cost
  ($5.00) and lost margin (30%) are assumptions; edit them in the Excel model.
* The data has sales, not inventory: stockouts are inferred from zero-sales runs, and lost sales are estimates.
* Inventory values use shelf prices, so they overstate stock at cost.
* Price elasticity is not estimated: shelf prices change in only 1.4% of food item-store
  weeks and the changes coincide with seasonal demand shifts (see `docs/methodology.md`).
* The SNAP effect is identified from timing differences between three states; it is an association with strong
  controls, not a randomized estimate.

## License

Code, SQL and documentation are released under the [MIT License](LICENSE). The data is not covered by this license: it belongs to the publishers listed under Data and remains under their terms.
