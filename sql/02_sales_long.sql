-- 02_sales_long.sql
-- Unpivot d_1 ... d_1941 into one row per item, store and day, and attach calendar and price.
-- Days before an item's first sale are dropped (the item was not yet on the shelf).
CREATE OR REPLACE TABLE sales AS
WITH long AS (
    UNPIVOT sales_wide ON COLUMNS('^d_[0-9]+$') INTO NAME d VALUE units
), typed AS (
    SELECT id, item_id, dept_id, cat_id, store_id, state_id,
           CAST(substr(d, 3) AS INTEGER) AS d_num, CAST(units AS INTEGER) AS units
    FROM long
), started AS (
    SELECT *, MIN(CASE WHEN units > 0 THEN d_num END) OVER (PARTITION BY id) AS first_sale_d
    FROM typed
)
SELECT s.id, s.item_id, s.dept_id, s.cat_id, s.store_id, s.state_id, s.d_num, c.date, c.wm_yr_wk,
       c.wday, c.month, c.year, c.event_type_1,
       CASE s.state_id WHEN 'CA' THEN c.snap_CA WHEN 'TX' THEN c.snap_TX ELSE c.snap_WI END AS snap,
       s.units, p.sell_price, s.units * p.sell_price AS revenue
FROM started s
JOIN calendar c USING (d_num)
LEFT JOIN prices p ON p.store_id = s.store_id AND p.item_id = s.item_id AND p.wm_yr_wk = c.wm_yr_wk
WHERE s.d_num >= s.first_sale_d;

-- Holdout days d_1942 ... d_1969 in the same shape, for series already on sale.
CREATE OR REPLACE TABLE sales_holdout AS
WITH long AS (
    UNPIVOT sales_holdout_wide ON COLUMNS('^d_[0-9]+$') INTO NAME d VALUE units
), typed AS (
    SELECT id, item_id, dept_id, cat_id, store_id, state_id,
           CAST(substr(d, 3) AS INTEGER) AS d_num, CAST(units AS INTEGER) AS units
    FROM long
    WHERE id IN (SELECT DISTINCT id FROM sales)
)
SELECT s.id, s.item_id, s.dept_id, s.cat_id, s.store_id, s.state_id, s.d_num, c.date, c.wm_yr_wk,
       c.wday, c.month, c.year, c.event_type_1,
       CASE s.state_id WHEN 'CA' THEN c.snap_CA WHEN 'TX' THEN c.snap_TX ELSE c.snap_WI END AS snap,
       s.units, p.sell_price, s.units * p.sell_price AS revenue
FROM typed s
JOIN calendar c USING (d_num)
LEFT JOIN prices p ON p.store_id = s.store_id AND p.item_id = s.item_id AND p.wm_yr_wk = c.wm_yr_wk;

-- History plus holdout, for forecasting code that filters by forecast origin.
CREATE OR REPLACE VIEW sales_all AS
SELECT * FROM sales UNION ALL BY NAME SELECT * FROM sales_holdout;
