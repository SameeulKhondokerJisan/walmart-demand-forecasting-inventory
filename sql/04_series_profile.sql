-- 04_series_profile.sql
-- One row per item-store over the 52 complete Walmart weeks (Saturday to Friday) ending on day {end_d}:
-- volume, revenue, intermittency and weekly demand variability (inputs to the ABC-XYZ classification).
-- For the policy origin d_1941 the window is d_1576 to d_1939 (2015-05-23 to 2016-05-20).
WITH last_year AS (
    SELECT * FROM sales WHERE d_num BETWEEN {end_d} - 363 AND {end_d}
), weekly AS (
    SELECT id, wm_yr_wk, SUM(units) AS units FROM last_year GROUP BY 1, 2
), w AS (
    SELECT id, COUNT(*) AS weeks, AVG(units) AS mean_weekly, STDDEV_SAMP(units) AS sd_weekly FROM weekly GROUP BY 1
)
SELECT l.id, ANY_VALUE(l.item_id) AS item_id, ANY_VALUE(l.dept_id) AS dept_id, ANY_VALUE(l.cat_id) AS cat_id,
       ANY_VALUE(l.store_id) AS store_id, ANY_VALUE(l.state_id) AS state_id,
       SUM(l.units) AS units_52w, COALESCE(SUM(l.revenue), 0) AS revenue_52w, AVG(l.units) AS mean_daily_units,
       AVG(CASE WHEN l.units = 0 THEN 1.0 ELSE 0.0 END) AS zero_day_share,
       AVG(l.sell_price) AS avg_price, ANY_VALUE(w.weeks) AS weeks,
       ANY_VALUE(w.sd_weekly) / NULLIF(ANY_VALUE(w.mean_weekly), 0) AS cv_weekly
FROM last_year l JOIN w USING (id)
GROUP BY l.id;
