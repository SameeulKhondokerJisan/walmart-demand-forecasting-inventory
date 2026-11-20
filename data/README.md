# Data

Source: the M5 Forecasting competition (University of Nicosia, Makridakis Open Forecasting Center; data
provided by Walmart), https://www.kaggle.com/c/m5-forecasting-accuracy. Kaggle requires a signed-in account,
so `make data` downloads the same files from Nixtla's public mirror,
https://github.com/Nixtla/m5-forecasts/raw/main/datasets/m5.zip (about 50 MB zipped, 470 MB unzipped), into
`raw/m5/` and writes `raw/MANIFEST.json` with the archive's size and SHA-256 checksum. `make pipeline` builds
`processed/m5.duckdb`. Both folders are git-ignored; the files are not redistributed here.

| File | Shape | Grain |
|---|---|---|
| calendar.csv | 1,969 rows | day (2011-01-29 to 2016-06-19), with events and SNAP flags per state |
| sell_prices.csv | 6,841,121 rows | store x item x Walmart week |
| sales_train_evaluation.csv | 30,490 rows x 1,941 day columns | item x store, unit sales d_1 to d_1941 |
| sales_test_evaluation.csv | 30,490 rows x 28 day columns | unit sales d_1942 to d_1969 (the M5 test period) |
| weights_evaluation.csv | 42,840 rows | official M5 series weights, used by the test suite |

The mirror's files differ from the Kaggle originals in two ways that the SQL handles: the calendar has no
`d` column (day numbers are derived from the date) and the sales files have no `id` column
(`id = item_id || '_' || store_id`).
