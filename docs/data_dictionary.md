# Data dictionary

## Warehouse tables (`data/processed/m5.duckdb`)

| Table | Grain | Main columns |
|---|---|---|
| calendar | day | date, d_num (1 = 2011-01-29), wm_yr_wk, weekday, wday, month, year, event_name_1/2, event_type_1/2, snap_CA, snap_TX, snap_WI |
| prices | store x item x Walmart week | store_id, item_id, wm_yr_wk, sell_price ($) |
| sales_wide | item-store | id, item_id, dept_id, cat_id, store_id, state_id, d_1 ... d_1941 |
| sales_holdout_wide | item-store | id, keys, d_1942 ... d_1969 |
| sales | item-store x day, from first sale to d_1941 | id, keys, d_num, date, wm_yr_wk, wday, month, year, event_type_1, snap (state of the store), units, sell_price, revenue |
| sales_holdout | item-store x day, d_1942-d_1969 | same columns as sales |
| sales_all (view) | union of sales and sales_holdout | same columns |

## Keys and codes
* `id` = `item_id` + `_` + `store_id`, for example `FOODS_3_090_CA_3`.
* `item_id` = category + department number + item number; `dept_id` (7 departments), `cat_id` (FOODS,
  HOUSEHOLD, HOBBIES), `store_id` (CA_1-CA_4, TX_1-TX_3, WI_1-WI_3), `state_id` (CA, TX, WI).
* `snap` = 1 on days when the store's state pays SNAP (food-stamp) benefits.

## Result tables (`reports/tables/`)

| File | Content |
|---|---|
| backtest_scores.csv | WRMSSE (overall and per level 1-12), WAPE and bias per model and fold |
| feature_importance.csv | LightGBM gain per feature (final model) |
| abc_xyz_summary.csv | item-stores, revenue and units per ABC-XYZ cell |
| service_curve.csv | coverage and expected shortage (sigma units) per safety factor and class, empirical and normal |
| cost_tradeoff.csv | holding cost of safety stock, lost margin and their sum per safety factor and class |
| inventory_class_summary.csv | targets, safety factors, achieved service per method, inventory value and cost per class |
| inventory_policy_top_1000.csv | per item-store policy for the 1,000 item-stores with the highest revenue |
| excel_class_sums.csv | series-level sums pasted into the Excel model |
| snap_effect.csv | SNAP lift per category with 95% CI |
| price_changes.csv | share of item-store weeks with a shelf-price change, by category |
| stockouts_last_52w_by_store.csv | likely stockout runs and estimated lost revenue per store and category |
| series_profile_by_category.csv | item-stores, units and revenue in the last 52 weeks per category |
| quality_checks.csv | data-quality rules and failures |

## Inventory policy columns (`dashboards/powerbi/data/inventory_policy.csv`)

| Column | Meaning |
|---|---|
| abc, xyz | revenue class and demand-variability class |
| price | last shelf price on or before 2016-05-22 ($) |
| mean_daily_forecast | mean LightGBM forecast over d_1942-d_1969 (units per day) |
| sigma_lt | RMS of 7-day forecast error sums in the backtest folds (units) |
| service_level | target share of replenishment cycles without a stockout |
| safety_factor | calibrated factor for the class (multiplies sigma_lt) |
| safety_stock, reorder_point, eoq | units |
| safety_stock_value, cycle_stock_value | $ at shelf price |
| annual_cost | holding + ordering + lost margin per year ($) |
| coverage_calibrated, coverage_normal | share of 7-day windows in d_1942-d_1969 covered by each policy |
| revenue_52w | revenue in the 52 complete weeks before the origin ($) |
