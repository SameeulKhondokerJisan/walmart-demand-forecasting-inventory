"""Paths, model settings and inventory assumptions."""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# M5_RAW_DIR / M5_DB_PATH / M5_EXPECTED_SERIES let the test suite run the pipeline on a sample.
RAW_DIR = Path(os.environ.get("M5_RAW_DIR", ROOT / "data" / "raw" / "m5"))
DB_PATH = Path(os.environ.get("M5_DB_PATH", ROOT / "data" / "processed" / "m5.duckdb"))
EXPECTED_SERIES = int(os.environ.get("M5_EXPECTED_SERIES", 30490))
SQL_DIR = ROOT / "sql"
REPORTS = ROOT / "reports"
FIGURES = REPORTS / "figures"
TABLES = REPORTS / "tables"
RESULTS_JSON = REPORTS / "results.json"
POWERBI_DIR = ROOT / "dashboards" / "powerbi"
POWERBI_DATA = POWERBI_DIR / "data"
EXCEL_PATH = ROOT / "excel" / "inventory_policy_model.xlsx"

FIRST_DATE = "2011-01-29"   # d_1 in the M5 calendar
LAST_DAY = 1941             # last day of sales_train_evaluation.csv (training history)
HOLDOUT_LAST_DAY = 1969     # sales_test_evaluation.csv: the 28 days scored on the M5 private leaderboard
HORIZON = 28                # forecast horizon (days), as in the M5 competition
FOLDS = [1885, 1913, 1941]  # forecast origins: each fold forecasts days origin+1 ... origin+28
FINAL_ORIGIN = 1941         # the inventory policy is set at this origin and checked on d_1942-d_1969
TRAIN_DAYS = 364            # training window per fold
HISTORY_DAYS = 112          # history before the first training day needed by lags and rolling windows
SEED = 42

# Published WRMSSE on the M5 evaluation period d_1942-d_1969 (Makridakis, Spiliotis & Assimakopoulos,
# "M5 accuracy competition: Results, findings, and conclusions", IJF 38(4), 2022: Table B and Table 3).
M5_REFERENCE = {"Naive": 1.752, "Seasonal naive": 0.847, "ES_bu (best M5 benchmark)": 0.671,
                "M5 winner (YJ_STU)": 0.520}
M5_REFERENCE_SNAIVE_LEVEL12 = 1.176

# Inventory assumptions (not in the data; editable in the Excel Inputs sheet)
LEAD_TIME_DAYS = 7
SERVICE_LEVEL = {"A": 0.98, "B": 0.95, "C": 0.90}
HOLDING_COST_RATE = 0.25    # annual holding cost as a share of item price
ORDER_COST = 5.0            # $ per replenishment order line
LOST_MARGIN_RATE = 0.30     # margin lost on each unit short, as a share of price
ABC_CUTS = (0.80, 0.95)     # cumulative revenue share limits for A and B
XYZ_CUTS = (0.5, 1.0)       # coefficient of variation of weekly demand limits for X and Y
