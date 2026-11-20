-- 09_features.sql
-- Model features with window functions. Every demand lag is >= 28 days, so all features are known for
-- the whole 28-day horizon at forecast time (no recursive forecasting). Prices and calendar events are
-- known in advance in M5 (planned prices), so same-day price and event features are allowed.
-- {start} is the first day kept; rows from {start} - 112 feed the longest window (111 + 1 days).
-- Text keys are returned as integer codes (sid = row number of the series ordered by id) so the
-- 14-million-row frame reaches pandas as compact numeric columns.
WITH codes AS (
    SELECT id,
           CAST(row_number() OVER (ORDER BY id) - 1 AS INTEGER) AS sid,
           CAST(dense_rank() OVER (ORDER BY item_id) - 1 AS INTEGER) AS item_code,
           CAST(dense_rank() OVER (ORDER BY dept_id) - 1 AS INTEGER) AS dept_code,
           CAST(dense_rank() OVER (ORDER BY cat_id) - 1 AS INTEGER) AS cat_code,
           CAST(dense_rank() OVER (ORDER BY store_id) - 1 AS INTEGER) AS store_code,
           CAST(dense_rank() OVER (ORDER BY state_id) - 1 AS INTEGER) AS state_code
    FROM sales_wide
), base AS (
    SELECT * FROM sales_all WHERE d_num >= {start} - 112
), f AS (
    SELECT id, d_num, units, sell_price, wday, month, snap,
           CASE event_type_1 WHEN 'Cultural' THEN 1 WHEN 'National' THEN 2 WHEN 'Religious' THEN 3
                             WHEN 'Sporting' THEN 4 ELSE 0 END AS event_code,
           LAG(units, 28) OVER w AS lag_28,
           LAG(units, 35) OVER w AS lag_35,
           LAG(units, 42) OVER w AS lag_42,
           LAG(units, 56) OVER w AS lag_56,
           AVG(units) OVER (PARTITION BY id ORDER BY d_num ROWS BETWEEN 34 PRECEDING AND 28 PRECEDING) AS roll_mean_7,
           AVG(units) OVER (PARTITION BY id ORDER BY d_num ROWS BETWEEN 55 PRECEDING AND 28 PRECEDING) AS roll_mean_28,
           STDDEV_SAMP(units) OVER (PARTITION BY id ORDER BY d_num ROWS BETWEEN 55 PRECEDING AND 28 PRECEDING) AS roll_std_28,
           AVG(units) OVER (PARTITION BY id ORDER BY d_num ROWS BETWEEN 111 PRECEDING AND 28 PRECEDING) AS roll_mean_84,
           sell_price / AVG(sell_price) OVER (PARTITION BY id ORDER BY d_num ROWS BETWEEN 111 PRECEDING AND CURRENT ROW) AS price_rel,
           sell_price / NULLIF(LAG(sell_price, 7) OVER w, 0) AS price_change_7,
           dayofmonth(date) AS day_of_month
    FROM base
    WINDOW w AS (PARTITION BY id ORDER BY d_num)
)
SELECT c.sid, c.item_code, c.dept_code, c.cat_code, c.store_code, c.state_code, f.event_code, f.d_num,
       CAST(f.units AS FLOAT) AS units, CAST(f.wday AS FLOAT) AS wday, CAST(f.month AS FLOAT) AS month,
       CAST(f.day_of_month AS FLOAT) AS day_of_month, CAST(f.snap AS FLOAT) AS snap,
       CAST(f.sell_price AS FLOAT) AS sell_price, CAST(f.price_rel AS FLOAT) AS price_rel,
       CAST(f.price_change_7 AS FLOAT) AS price_change_7,
       CAST(f.lag_28 AS FLOAT) AS lag_28, CAST(f.lag_35 AS FLOAT) AS lag_35,
       CAST(f.lag_42 AS FLOAT) AS lag_42, CAST(f.lag_56 AS FLOAT) AS lag_56,
       CAST(f.roll_mean_7 AS FLOAT) AS roll_mean_7, CAST(f.roll_mean_28 AS FLOAT) AS roll_mean_28,
       CAST(f.roll_std_28 AS FLOAT) AS roll_std_28, CAST(f.roll_mean_84 AS FLOAT) AS roll_mean_84
FROM f JOIN codes c USING (id)
WHERE f.d_num >= {start}
ORDER BY f.d_num, c.sid;     -- fixed row order keeps LightGBM training reproducible
