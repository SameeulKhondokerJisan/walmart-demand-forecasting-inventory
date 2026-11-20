"""Unit tests for the inventory formulas (no data needed)."""
import numpy as np
import pandas as pd
import pytest

from src import config, inventory


def test_normal_loss_function():
    assert inventory.normal_loss(0.0) == pytest.approx(0.398942, abs=1e-6)
    assert inventory.normal_loss(4.0) < 1e-5


def test_rolling_sums():
    x = np.array([[1, 2, 3, 4.0]])
    assert inventory.rolling_sums(x, 2).tolist() == [[3, 5, 7]]


def test_abc_xyz_classification():
    prof = pd.DataFrame({"id": list("abcde"), "revenue_52w": [70, 15, 8, 5, 2], "cv_weekly": [0.2, 0.7, 1.5, None, 0.4]})
    c = inventory.classify(prof).set_index("id")
    assert c.abc.tolist() == ["A", "B", "B", "C", "C"]       # cumulative shares 0.70, 0.85, 0.93, 0.98, 1.00
    assert c.xyz.tolist() == ["X", "Y", "Z", "Z", "X"]


def test_service_curve_matches_normal_for_normal_errors():
    rng = np.random.default_rng(0)
    n, days = 600, 28
    fc = np.zeros((n, days))
    act = rng.normal(0, 1, size=(n, days))                   # iid daily errors with sigma 1
    sigma_lt = np.full(n, np.sqrt(config.LEAD_TIME_DAYS))
    curve = inventory.service_curve(np.array(["A"] * n), sigma_lt, fc, act)
    row = curve[(curve.abc == "A") & np.isclose(curve.safety_factor, 1.65)].iloc[0]
    assert row.coverage == pytest.approx(0.95, abs=0.01)
    assert row.expected_short_sigma == pytest.approx(inventory.normal_loss(1.65), abs=0.005)


def test_calibrated_factor_is_smallest_reaching_target():
    curve = pd.DataFrame({"abc": ["A"] * 3 + ["B"] * 3 + ["C"] * 3, "safety_factor": [1.0, 2.0, 3.0] * 3,
                          "coverage": [0.90, 0.97, 0.99, 0.94, 0.951, 0.99, 0.85, 0.91, 0.95]})
    assert inventory.calibrated_factors(curve) == {"A": 3.0, "B": 2.0, "C": 2.0}


def test_policy_costs_split_exactly_for_the_excel_model():
    keys = pd.DataFrame({"id": ["x", "y"], "item_id": ["i", "j"], "dept_id": "d", "cat_id": "c", "store_id": "s",
                         "state_id": "t"})
    classes = pd.DataFrame({"id": ["x", "y"], "abc": ["A", "B"], "xyz": ["X", "Y"], "revenue_52w": [100.0, 50.0],
                            "units_52w": [10, 5], "zero_day_share": [0.1, 0.2], "cv_weekly": [0.3, 0.6],
                            "avg_price": [2.0, 4.0]})
    prices = pd.DataFrame({"id": ["x", "y"], "price": [2.0, 4.0]})
    curve = pd.DataFrame([{"abc": c, "safety_factor": f, "coverage": min(1.0, 0.5 + f / 4),
                           "expected_short_sigma": float(inventory.normal_loss(f))}
                          for c in "ABC" for f in inventory.GRID])
    fc = np.array([np.full(28, 3.0), np.full(28, 1.0)])
    p = inventory.build_policy(keys, classes, prices, fc, np.array([1.0, 0.5]), np.array([2.0, 1.0]), curve)
    d, price = np.array([3.0, 1.0]) * 365, np.array([2.0, 4.0])
    h, s = config.HOLDING_COST_RATE, config.ORDER_COST
    assert p.eoq.tolist() == pytest.approx(np.sqrt(2 * d * s / (h * price)).tolist())
    sums = inventory.excel_class_sums(p).set_index("abc").fillna(0)
    assert p.cycle_stock_value.sum() == pytest.approx(0.5 * np.sqrt(2 * s / h) * sums.sum_sqrt_demand_price.sum())
    assert p.ordering_cost.sum() == pytest.approx(np.sqrt(s * h / 2) * sums.sum_sqrt_demand_price.sum())
    lost_a = config.LOST_MARGIN_RATE * inventory.curve_value(curve, "A", p.safety_factor[0], "expected_short_sigma") \
        * np.sqrt(h / (2 * s)) * sums.loc["A", "sum_sigma_price15_demand05"]
    assert p.lost_margin[0] == pytest.approx(lost_a)
    assert (p.reorder_point == p.lead_time_demand + p.safety_stock).all()
