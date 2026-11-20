-- 07_snap_daily.sql
-- Daily units per store and category with that state's SNAP flag (food-stamp benefit days).
SELECT store_id, state_id, cat_id, date, wday, month, year, snap, event_type_1 IS NOT NULL AS is_event,
       SUM(units) AS units
FROM sales
GROUP BY ALL;
