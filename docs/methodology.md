# Methodology

## Data and scope
M5 Walmart data: 30,490 item-store series (3,049 items x 10 stores in CA, TX and WI), daily unit sales from
2011-01-29 (d_1) to 2016-05-22 (d_1941), weekly shelf prices, calendar events and SNAP days. The 28 days after
the history (d_1942 to d_1969, 2016-05-23 to 2016-06-19) are the M5 private-leaderboard period; their actuals
were released after the competition. They sit in a separate table and are only used to score forecasts made
at d_1941. Days before an item-store's first sale are removed (the item was not on the shelf yet), which is
also how M5 defines the start of each series. Every rule and its row count is in `data_quality_log.md`.

## Forecasting
* **Baselines:** naive (last value), seasonal naive (same weekday last week), 28-day moving average, and
  simple exponential smoothing with the smoothing constant chosen per series from {0.02, ..., 0.5} by
  in-sample one-step error.
* **LightGBM:** one global model over all series, tweedie objective (suits many zeros and a long right tail),
  500 rounds, learning rate 0.05, 127 leaves, fixed seed, deterministic mode. Features (`sql/09_features.sql`):
  item, department, category, store, state and event type as categorical codes; weekday, month, day of month,
  SNAP flag, shelf price, price relative to its trailing 16-week mean, week-over-week price change; demand
  lags of 28, 35, 42 and 56 days; rolling means over 7, 28 and 84 days and a 28-day rolling standard
  deviation, all ending 28 days back. Because no demand feature looks back fewer than 28 days, one model
  forecasts all 28 horizons directly. Shelf prices and calendar events are known in advance, as in M5.
  Hyperparameters were fixed before the backtest, not tuned on the test period.
* **Backtest:** rolling origin with three folds (origins d_1885, d_1913, d_1941), each trained on the
  preceding 364 days and forecasting the next 28. The last fold is the M5 test period and was scored once.

## Metric
The official M5 accuracy metric, WRMSSE, over 42,840 series in 12 levels (total; state; store; category;
department; state x category; state x department; store x category; store x department; item;
item x state; item x store). For each series, RMSSE = sqrt(mean squared forecast error over the 28 days /
mean squared one-step naive error in the history from the series' first non-zero value). Weights are each
series' dollar sales in the 28 days before the origin, normalized within each level; each level counts 1/12.
Forecasts are made at the item-store level and summed up the hierarchy (bottom-up).

Two checks tie the code to the published competition results: at origin d_1941 the seasonal naive and naive
benchmarks reproduce the WRMSSE values in Makridakis, Spiliotis & Assimakopoulos (2022, Table B), and the
28-day dollar sales used as weights equal the `Dollar_Sales` column of the official `weights_evaluation.csv`
for every item-store (`tests/test_warehouse.py`). WAPE (sum of absolute errors / sum of actuals) and bias
(sum of forecast minus actual / sum of actuals) are reported at item-store level.

## Inventory policy
* **Classes:** ABC by cumulative share of revenue in the 52 complete Walmart weeks before the origin
  (A = first 80%, B = next 15%, C = last 5%); XYZ by the coefficient of variation of weekly units
  (X < 0.5, Y < 1.0, Z otherwise).
* **Policy:** continuous review (s, Q). Reorder point s = mean daily forecast x lead time + safety stock;
  Q = EOQ = sqrt(2DS / (hp)) with annual demand D = mean daily forecast x 365, order cost S, holding rate h and
  shelf price p.
* **Forecast error:** sigma_L per item-store is the root mean square of 7-day sums of LightGBM errors in the
  folds before the policy origin (d_1886-d_1941). Summing errors over 7 days keeps their correlation from day
  to day; the textbook alternative, daily RMSE x sqrt(7), assumes independence (the median ratio of the two
  is reported in `results.json` as `sigma_ratio_median`).
* **Safety factors:** the textbook policy uses the normal z for the class target. The calibrated policy
  reads the factor from the empirical distribution of standardized 7-day errors (error / sigma_L) of the class:
  sigma_L from the d_1886-d_1913 fold, errors from the d_1914-d_1941 fold, so the curve is out of sample.
  The factor is the smallest value on a 0.05 grid whose coverage reaches the target. The same distribution
  gives the expected shortage per cycle (an empirical loss function), which prices lost margin.
* **Check:** on the test period, every 7-day window (22 per item-store) counts as covered when actual demand
  is at most the forecast for that window plus safety stock. Achieved service = share of covered windows.
* **Costs:** holding = h x p x (Q/2 + safety stock); ordering = D/Q x S; lost margin = D/Q x expected shortage
  x p x margin rate. Each cost separates into an input-dependent factor times a sum over item-stores, which
  is why the Excel class model reproduces the item-level totals exactly for any inputs.

## SNAP effect
Daily units per store and category, log scale, regressed on the store's state SNAP flag with store and date
fixed effects (`linearmodels.PanelOLS`), Driscoll-Kraay standard errors. CA, TX and WI pay benefits on
different days of the month, so the date effects absorb weekday, holiday and national payday patterns and
the coefficient compares the same date across states. Christmas Day (stores closed) is dropped. Household
and hobby items serve as a placebo, since SNAP benefits only buy food.

## Price elasticity: tested, not reported
Three designs were tried during development on the price history: two-way fixed effects (item-store and
week), first differences with week effects, and an event study around single price changes with
no-change items as controls. All three gave positive coefficients (higher prices with higher sales). Shelf
prices change in few item-store weeks (`reports/tables/price_changes.csv`) and the changes coincide with
item-specific seasonal demand, so these estimates are not causal elasticities. A pricing analysis would
need promotion calendars or price tests.

## Likely stockouts
Runs of 7 or more consecutive zero-sales days (gaps-and-islands in SQL) on items that sold at least one unit
per day on average in the 28 days before the run and had a shelf price every day of the run. Lost units =
run length x that prior rate; lost revenue uses the run's average price. Without inventory records these
are estimates; runs still open at the end of the data may be delistings.
