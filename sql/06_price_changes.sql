-- 06_price_changes.sql
-- How often do shelf prices change? Week-over-week price changes per item-store over the last 104
-- complete Walmart weeks (d_1212 to d_1939), by category. Used to judge whether price elasticity can be
-- estimated from this data (see docs/methodology.md).
WITH weekly AS (
    SELECT id, cat_id, wm_yr_wk, MAX(sell_price) AS price
    FROM sales
    WHERE sell_price IS NOT NULL AND d_num BETWEEN 1212 AND 1939
    GROUP BY id, cat_id, wm_yr_wk
), changes AS (
    SELECT *, price / LAG(price) OVER (PARTITION BY id ORDER BY wm_yr_wk) - 1 AS pct_change
    FROM weekly
)
SELECT cat_id,
       COUNT(pct_change) AS item_store_weeks,
       COUNT(*) FILTER (WHERE ABS(pct_change) > 0.001) AS weeks_with_change,
       COUNT(*) FILTER (WHERE ABS(pct_change) > 0.001) / COUNT(pct_change) AS change_share,
       COUNT(*) FILTER (WHERE pct_change > 0.001) / NULLIF(COUNT(*) FILTER (WHERE ABS(pct_change) > 0.001), 0)
           AS increase_share,
       MEDIAN(ABS(pct_change)) FILTER (WHERE ABS(pct_change) > 0.001) AS median_abs_change
FROM changes
GROUP BY cat_id
ORDER BY cat_id;
