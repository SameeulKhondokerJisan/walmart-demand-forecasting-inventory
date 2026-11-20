"""Warehouse, metric and results checks on the real data (skipped until `make data pipeline` has run)."""
import json

import numpy as np
import pandas as pd
import pytest

from src import config, data, forecast

pytestmark = pytest.mark.skipif(not config.DB_PATH.exists(), reason="run `make pipeline` first")
FULL = config.EXPECTED_SERIES == 30490


def test_row_counts_match_the_m5_shape():
    counts = data.row_counts()
    assert counts["sales_wide"] == config.EXPECTED_SERIES
    assert counts["calendar"] == 1969
    n_series = data.query("SELECT COUNT(DISTINCT id) n FROM sales").n[0]
    assert counts["sales_holdout"] == 28 * n_series


def test_revenue_weights_match_official_m5_weights():
    """Our 28-day dollar sales per item-store equal the Level 12 weights base published with M5."""
    official = pd.read_csv(config.RAW_DIR / "weights_evaluation.csv")
    official = official[official.Level_id == "Level12"]
    official["id"] = official.Agg_Level_1 + "_" + official.Agg_Level_2
    keys = forecast.series_keys()
    ours = pd.DataFrame({"id": keys.id, "ours": forecast.revenue_28d(config.FINAL_ORIGIN, keys)})
    m = ours.merge(official[["id", "Dollar_Sales"]], on="id", how="inner")
    assert len(m) == len(keys)
    assert np.abs(m.ours - m.Dollar_Sales).max() < 0.01


def test_lag_features_look_back_28_days_or_more():
    sql = (config.SQL_DIR / "09_features.sql").read_text().replace("{start}", "1800")
    with data.connect(read_only=True) as con:
        f = con.execute(f"SELECT * FROM ({data.split_statements(sql)[0]}) WHERE sid = 0 ORDER BY d_num").df()
        sid0 = con.execute("SELECT id FROM sales_wide ORDER BY id LIMIT 1").fetchone()[0]
        u = con.execute(f"SELECT d_num, units FROM sales_all WHERE id = '{sid0}'").df().set_index("d_num").units
    f = f[f.d_num - 56 >= u.index.min()]
    assert np.allclose(f.lag_28.to_numpy(), u.loc[f.d_num - 28].to_numpy())
    assert np.allclose(f.lag_56.to_numpy(), u.loc[f.d_num - 56].to_numpy())


@pytest.mark.skipif(not FULL, reason="published benchmark applies to the full 30,490 series")
def test_metric_reproduces_published_benchmarks():
    r = json.loads(config.RESULTS_JSON.read_text())["holdout"]
    assert r["snaive_wrmsse"] == pytest.approx(config.M5_REFERENCE["Seasonal naive"], abs=0.0015)
    assert r["naive_wrmsse"] == pytest.approx(config.M5_REFERENCE["Naive"], abs=0.0015)
    assert r["snaive_level12"] == pytest.approx(config.M5_REFERENCE_SNAIVE_LEVEL12, abs=0.0015)


def test_results_are_consistent():
    r = json.loads(config.RESULTS_JSON.read_text())
    inv = r["inventory"]
    summary = pd.DataFrame(inv["class_summary"])
    assert summary.series.sum() == r["business"]["series"]
    assert inv["safety_stock_value"] == pytest.approx(summary.safety_stock_value.sum())
    assert (summary.safety_factor >= 0).all()
    assert r["holdout"]["lgbm_wrmsse"] > 0
