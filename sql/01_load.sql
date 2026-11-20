-- 01_load.sql
-- Load the M5 files. {raw} is replaced with the absolute path of data/raw/m5.
-- The mirror's calendar has no "d" column, so d_num is derived from the date (d_1 = 2011-01-29),
-- and the sales files have no "id" column, so id = item_id || '_' || store_id.
CREATE OR REPLACE TABLE calendar AS
SELECT CAST(date AS DATE) AS date,
       CAST(date_diff('day', DATE '2011-01-29', CAST(date AS DATE)) + 1 AS INTEGER) AS d_num,
       wm_yr_wk, weekday, wday, month, year,
       event_name_1, event_type_1, event_name_2, event_type_2, snap_CA, snap_TX, snap_WI
FROM read_csv('{raw}/calendar.csv', header = true, nullstr = 'NA');

CREATE OR REPLACE TABLE prices AS
SELECT store_id, item_id, wm_yr_wk, CAST(sell_price AS DOUBLE) AS sell_price
FROM read_csv('{raw}/sell_prices.csv', header = true);

-- History: d_1 ... d_1941 (the M5 training file).
CREATE OR REPLACE TABLE sales_wide AS
SELECT item_id || '_' || store_id AS id, *
FROM read_csv('{raw}/sales_train_evaluation.csv', header = true);

-- Holdout: d_1942 ... d_1969, the M5 private-leaderboard period, released after the competition.
-- Used only to score forecasts made at origin 1941; never used for training or model choice.
CREATE OR REPLACE TABLE sales_holdout_wide AS
SELECT item_id || '_' || store_id AS id, *
FROM read_csv('{raw}/sales_test_evaluation.csv', header = true);
