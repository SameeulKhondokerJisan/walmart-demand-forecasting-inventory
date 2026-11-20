"""Unit tests for the M5 metric and the baseline forecasts (no data needed)."""
import numpy as np
import pandas as pd
import pytest

from src import forecast


def test_scale_starts_at_first_sale():
    y = np.array([[0, 0, 1, 3, 2.0]])
    # diffs after the first non-zero value: (3-1)^2 = 4 and (2-3)^2 = 1
    assert forecast.scale_from_history(y)[0] == pytest.approx(2.5)


def test_rmsse_is_zero_for_a_perfect_forecast():
    hist = np.array([[1, 2, 0, 3, 1.0]])
    actual = np.array([[2, 1.0]])
    assert forecast.rmsse(actual, actual, hist)[0] == 0


def _toy(n_days=60, horizon=28, seed=0):
    rng = np.random.default_rng(seed)
    keys = pd.DataFrame({"id": [f"I{i}_S{s}" for i in (1, 2) for s in (1, 2)],
                         "item_id": ["I1", "I1", "I2", "I2"], "dept_id": "D", "cat_id": "C",
                         "store_id": ["S1", "S2", "S1", "S2"], "state_id": "X"})
    units = rng.poisson([[1.0], [3.0], [0.5], [2.0]], size=(4, n_days + horizon)).astype(float)
    units[:, n_days - 1] += 1                    # every series has sold before the origin
    return keys, units, n_days


def test_wrmsse_zero_for_perfect_forecast_and_weights_sum_to_one(monkeypatch):
    keys, units, origin = _toy()
    monkeypatch.setattr(forecast.config, "HORIZON", 28)
    ev = forecast.M5Evaluator(keys, units, origin, revenue=np.array([10.0, 30, 5, 20]))
    out = ev.score(units[:, origin:origin + 28])
    assert out["wrmsse"] == pytest.approx(0)
    for level in forecast.LEVELS:
        assert ev.level_weights(level).sum() == pytest.approx(1)


def test_level_1_matches_manual_total_rmsse():
    keys, units, origin = _toy(seed=1)
    ev = forecast.M5Evaluator(keys, units, origin, revenue=np.ones(4))
    pred = np.full((4, 28), 1.5)
    total_hist = units[:, :origin].sum(axis=0)
    scale = np.mean(np.diff(total_hist[np.argmax(total_hist > 0):]) ** 2)
    manual = np.sqrt(np.mean((units[:, origin:origin + 28].sum(axis=0) - pred.sum(axis=0)) ** 2) / scale)
    assert ev.score(pred)["level_1"] == pytest.approx(manual)


def test_baselines():
    hist = np.tile(np.arange(14, dtype=float), (2, 1))
    hist[1] = 5.0
    b = forecast.baselines(hist, horizon=28)
    assert (b["Naive"][0] == 13).all()
    assert list(b["Seasonal naive"][0, :7]) == list(range(7, 14))
    assert list(b["Seasonal naive"][0, 7:14]) == list(range(7, 14))
    assert b["Simple exponential smoothing"][1] == pytest.approx(np.full(28, 5.0))
    assert b["Moving average (28d)"][1] == pytest.approx(np.full(28, 5.0))
