-- 08_daily_store_category.sql
-- Daily units and revenue per store and category, with a 28-day moving average (window function).
SELECT store_id, cat_id, date, SUM(units) AS units, SUM(revenue) AS revenue,
       AVG(SUM(units)) OVER (PARTITION BY store_id, cat_id ORDER BY date ROWS BETWEEN 27 PRECEDING AND CURRENT ROW)
           AS units_ma28
FROM sales
GROUP BY store_id, cat_id, date
ORDER BY store_id, cat_id, date;
