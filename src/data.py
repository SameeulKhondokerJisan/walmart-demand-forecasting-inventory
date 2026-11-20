"""Build the DuckDB warehouse from the raw CSVs and expose query helpers."""
from __future__ import annotations

import re

import duckdb
import pandas as pd

from src import config


class DataQualityError(RuntimeError):
    """Raised when a hard data-quality rule fails."""


def split_statements(sql: str) -> list[str]:
    no_comments = re.sub(r"--[^\n]*", "", sql)
    return [s.strip() for s in no_comments.split(";") if s.strip()]


def connect(read_only: bool = False) -> duckdb.DuckDBPyConnection:
    config.DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    return duckdb.connect(str(config.DB_PATH), read_only=read_only)


def run_sql(con, filename: str, **params) -> pd.DataFrame | None:
    """Run every statement of a SQL file; {name} placeholders are filled from params."""
    sql = (config.SQL_DIR / filename).read_text()
    for key, value in params.items():
        sql = sql.replace("{" + key + "}", str(value))
    sql = (sql.replace("{raw}", config.RAW_DIR.as_posix()).replace("{n_series}", str(config.EXPECTED_SERIES))
           .replace("{n_series_fmt}", f"{config.EXPECTED_SERIES:,}"))
    result = None
    for statement in split_statements(sql):
        result = con.execute(statement)
    try:
        return result.df() if result is not None else None
    except duckdb.Error:
        return None


def build_warehouse() -> pd.DataFrame:
    """Load, unpivot and check the data. Returns the quality-check report."""
    if not (config.RAW_DIR / "sales_train_evaluation.csv").exists():
        raise FileNotFoundError(f"{config.RAW_DIR} is empty. Run `python -m src.download_data` first.")
    with connect() as con:
        con.execute("SET preserve_insertion_order = false")
        run_sql(con, "01_load.sql")
        run_sql(con, "02_sales_long.sql")
        checks = run_sql(con, "03_quality_checks.sql")
    failed = checks[(checks.severity == "hard") & (checks.failures > 0)]
    if not failed.empty:
        raise DataQualityError("Hard data-quality rules failed:\n" + failed.to_string(index=False))
    return checks


def query(filename_or_sql: str, **params) -> pd.DataFrame:
    with connect(read_only=True) as con:
        if filename_or_sql.endswith(".sql"):
            return run_sql(con, filename_or_sql, **params)
        return con.execute(filename_or_sql).df()


def last_full_week_end(day: int) -> int:
    """Last Friday (end of a Walmart Saturday-Friday week) on or before `day` (d_1 is a Saturday)."""
    return day - ((day - 7) % 7)


def table(name: str) -> pd.DataFrame:
    return query(f"SELECT * FROM {name}")


def row_counts() -> dict[str, int]:
    with connect(read_only=True) as con:
        return {n: int(con.execute(f"SELECT COUNT(*) FROM {n}").fetchone()[0])
                for n in ("calendar", "prices", "sales_wide", "sales", "sales_holdout")}
