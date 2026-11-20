# Memo: forecast-driven inventory policy for 10 Walmart stores

**To:** VP Supply Chain · **Data:** M5 Walmart sales, 30,490 item-stores, 2011-01-29 to 2016-06-19

**What we found**

- **The scoring code matches the official M5 metric.** On the M5 test period (2016-05-23 to 2016-06-19), the seasonal naive benchmark scores 0.847 WRMSSE and the naive benchmark 1.752; the published values are 0.847 and 1.752 (Makridakis et al., 2022). Every model below is scored with the same code over all 42,840 series of the 12-level hierarchy.
- **LightGBM cuts forecast error by 26%.** One global LightGBM model (tweedie loss, 21 features) scores 0.625 WRMSSE on the test period, against 0.847 for the best baseline here, seasonal naive. For reference, the best M5 benchmark (ES_bu) scored 0.671 and the competition winner 0.520. On the two earlier folds it averages 0.608, so the gain is not specific to one period.
- **The forecast is close to unbiased:** total forecast units are 0.2% below actual on the test period. Item-store daily WAPE is 76.7%, high because most item-store days sell zero to two units. The features with the most gain are roll_mean_84 (43%), roll_mean_28 (35%) and item (10%).
- **Demand is intermittent.** The median item-store sells nothing on 63% of days and 66% of item-stores have zero sales on more than half of all days. Revenue is concentrated: 11,541 class A item-stores (38% of all) make 80% of 52-week revenue.
- **The textbook safety-stock formula misses its service targets.** With normal-theory z values, the share of 7-day lead-time windows without a stockout on the test period was 94.8% for class A (target 98%), 91.1% for class B (target 95%), 84.5% for class C (target 90%). Forecast errors are skewed, so the normal z under-protects in classes A, B and C.
- **Calibrated safety factors meet the targets.** Factors read from the empirical error distribution of an earlier fold (A: 3.75 vs z = 2.05, B: 2.60 vs z = 1.64, C: 2.00 vs z = 1.28) achieved 99.0% (A), 96.8% (B), 92.0% (C) on the test period. The extra protection costs $0.68M more safety stock ($1.57M in total, at shelf prices).
- **SNAP benefit days lift food sales by 11.6%** (95% CI 10.5% to 12.8%), comparing the same date across states with different SNAP calendars. Household and hobby items show no lift, as expected for benefits that only buy food.
- **Likely stockouts cost an estimated $3.28M in the last 52 weeks** (7.3% of revenue): 13,668 runs of 7+ days with no sales on items that normally sell at least one unit a day and had a shelf price. The largest totals are in CA_1 ($0.48M), WI_2 ($0.42M) and TX_2 ($0.40M).

**What to do**

1. Use the global LightGBM model for replenishment forecasts, retrained weekly on a rolling 52-week window, and track WRMSSE and bias by department every week (Power BI page 1).
2. Set safety stock from the empirical error distribution per ABC class (factors 3.75 / 2.60 / 2.00 for A / B / C) instead of normal z, and re-measure the factors each quarter.
3. Review the service targets with the Excel cost trade-off: at a 30% lost margin and 25% holding rate, the cost-minimizing factor for class A is 2.00 (coverage 92.5%), against 3.75 needed for the 98% target.
4. Schedule FOODS deliveries ahead of each state's SNAP days, when demand rises by 12%.
5. Alert store teams when an item that sells at least one unit a day shows 7 zero-sales days, starting with CA_1, WI_2 and TX_2.

**Caveats:** cost inputs are assumptions; stockouts are inferred from sales; inventory valued at shelf price.
