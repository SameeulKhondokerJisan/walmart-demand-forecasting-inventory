-- 03_quality_checks.sql
-- failures = rows breaking each rule; 'hard' rules stop the pipeline.
-- {n_series} is the expected number of series (30,490 for the full M5 data).
-- Rules are numbered so the log keeps a stable order.
SELECT rule, severity, failures FROM (
SELECT 1 AS n, 'sales_wide has {n_series_fmt} item-store series' AS rule, 'hard' AS severity,
       ABS(COUNT(*) - {n_series}) AS failures FROM sales_wide
UNION ALL SELECT 2 AS n, 'series id is unique', 'hard', COUNT(*) - COUNT(DISTINCT id) FROM sales_wide
UNION ALL SELECT 3 AS n, 'calendar covers 1,969 consecutive days', 'hard',
       ABS(COUNT(*) - 1969) + ABS(date_diff('day', MIN(date), MAX(date)) + 1 - COUNT(*)) FROM calendar
UNION ALL SELECT 4 AS n, 'calendar NA values read as NULL (no literal ''NA'' events)', 'hard', COUNT(*)
       FROM calendar WHERE event_type_1 = 'NA' OR event_name_1 = 'NA'
UNION ALL SELECT 5 AS n, 'sales history covers days 1 to 1,941', 'hard', ABS(MAX(d_num) - 1941) + ABS(MIN(d_num) - 1) FROM sales
UNION ALL SELECT 6 AS n, 'holdout has 28 days (1,942 to 1,969) for every series on sale', 'hard',
       ABS(COUNT(*) - 28 * (SELECT COUNT(DISTINCT id) FROM sales)) + ABS(MIN(d_num) - 1942) + ABS(MAX(d_num) - 1969)
       FROM sales_holdout
UNION ALL SELECT 7 AS n, 'holdout file lists the same {n_series_fmt} series', 'hard', COUNT(*)
       FROM (SELECT id FROM sales_wide EXCEPT SELECT id FROM sales_holdout_wide)
UNION ALL SELECT 8 AS n, 'units are never negative', 'hard', COUNT(*) FROM sales_all WHERE units < 0
UNION ALL SELECT 9 AS n, 'prices are positive', 'hard', COUNT(*) FROM prices WHERE sell_price <= 0
UNION ALL SELECT 10 AS n, 'price rows are unique per store, item and week', 'hard',
       COUNT(*) - COUNT(DISTINCT store_id || item_id || CAST(wm_yr_wk AS VARCHAR)) FROM prices
UNION ALL SELECT 11 AS n, 'every price week exists in the calendar', 'hard', COUNT(*)
       FROM (SELECT DISTINCT wm_yr_wk FROM prices EXCEPT SELECT wm_yr_wk FROM calendar)
UNION ALL SELECT 12 AS n, 'sales with no price for that week', 'soft', COUNT(*) FROM sales WHERE units > 0 AND sell_price IS NULL
UNION ALL SELECT 13 AS n, 'item-store days after first sale with no price (not on sale)', 'soft', COUNT(*)
       FROM sales WHERE sell_price IS NULL
UNION ALL SELECT 14 AS n, 'series that never sold in the history', 'soft', COUNT(*)
       FROM (SELECT id FROM sales_wide EXCEPT SELECT DISTINCT id FROM sales)
) ORDER BY n;
