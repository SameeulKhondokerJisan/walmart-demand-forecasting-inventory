-- 05_stockout_runs.sql
-- Likely stockouts: runs of 7+ consecutive zero-sales days (gaps-and-islands) while the item had a shelf
-- price every day, on items that sold at least 1 unit per day on average in the 28 days before the run.
-- Lost units = run length x that rate. Without inventory data these are estimates, not confirmed stockouts.
WITH flagged AS (
    SELECT id, store_id, dept_id, cat_id, d_num, date, units, sell_price,
           AVG(units) OVER (PARTITION BY id ORDER BY d_num ROWS BETWEEN 28 PRECEDING AND 1 PRECEDING) AS trailing_rate,
           d_num - row_number() OVER (PARTITION BY id, units = 0 ORDER BY d_num) AS grp
    FROM sales
), runs AS (
    SELECT id, ANY_VALUE(store_id) AS store_id, ANY_VALUE(dept_id) AS dept_id, ANY_VALUE(cat_id) AS cat_id,
           MIN(date) AS start_date, MAX(date) AS end_date, MIN(d_num) AS start_d, MAX(d_num) AS end_d,
           COUNT(*) AS days, COUNT(sell_price) AS priced_days,
           arg_min(trailing_rate, d_num) AS rate_before, AVG(sell_price) AS price
    FROM flagged WHERE units = 0
    GROUP BY id, grp
)
SELECT id, store_id, dept_id, cat_id, start_date, end_date, start_d, end_d, days, rate_before, price,
       days * rate_before AS lost_units, days * rate_before * price AS lost_revenue,
       end_d = 1941 AS open_at_end
FROM runs
WHERE days >= 7 AND rate_before >= 1 AND priced_days = days
ORDER BY lost_revenue DESC;
