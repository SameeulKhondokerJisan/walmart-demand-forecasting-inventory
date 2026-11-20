"""Demand forecasting: four baselines and a LightGBM global model, compared by rolling-origin backtest.

Scoring uses the official M5 accuracy metric: WRMSSE over 42,840 series in 12 aggregation levels
(total, state, store, category, department, their combinations, item, item-state and item-store).
Each series' error is scaled by the in-sample one-step naive error from its first non-zero day and
weighted by its dollar sales in the 28 days before the forecast origin; each level counts 1/12.
At origin 1941 this reproduces the published seasonal-naive benchmark (0.847), which tests the code.
"""
from __future__ import annotations

import time

import lightgbm as lgb
import numpy as np
import pandas as pd
from scipy import sparse

from src import config, data

LEVELS = {1: [], 2: ["state_id"], 3: ["store_id"], 4: ["cat_id"], 5: ["dept_id"], 6: ["state_id", "cat_id"],
          7: ["state_id", "dept_id"], 8: ["store_id", "cat_id"], 9: ["store_id", "dept_id"], 10: ["item_id"],
          11: ["item_id", "state_id"], 12: ["item_id", "store_id"]}
CATEGORICAL = ["item_code", "dept_code", "cat_code", "store_code", "state_code", "event_code"]
NUMERIC = ["wday", "month", "day_of_month", "snap", "sell_price", "price_rel", "price_change_7", "lag_28", "lag_35",
           "lag_42", "lag_56", "roll_mean_7", "roll_mean_28", "roll_std_28", "roll_mean_84"]
FEATURES = CATEGORICAL + NUMERIC
PARAMS = dict(objective="tweedie", tweedie_variance_power=1.1, learning_rate=0.05, num_leaves=127,
              min_data_in_leaf=100, feature_fraction=0.8, bagging_fraction=0.8, bagging_freq=1, lambda_l2=0.1,
              verbose=-1, seed=config.SEED, num_threads=0, deterministic=True, force_row_wise=True)
ROUNDS = 500
LGBM = "LightGBM (global, tweedie)"
BASELINES = ["Naive", "Seasonal naive", "Moving average (28d)", "Simple exponential smoothing"]


# ---------------------------------------------------------------- data access
def series_keys() -> pd.DataFrame:
    """One row per series, ordered by id; the row number is the series code `sid` used everywhere."""
    return data.query("SELECT id, item_id, dept_id, cat_id, store_id, state_id FROM sales_wide ORDER BY id")


def wide_units() -> np.ndarray:
    """Units matrix (series x day) for d_1 ... d_1969: history plus holdout, rows in series_keys() order."""
    with data.connect(read_only=True) as con:
        parts = []
        for tbl in ("sales_wide", "sales_holdout_wide"):
            cols = con.execute(f"SELECT * FROM {tbl} LIMIT 0").df().columns
            dcols = sorted((c for c in cols if c.startswith("d_")), key=lambda c: int(c[2:]))
            arrays = con.execute(f"SELECT {', '.join(dcols)} FROM {tbl} ORDER BY id").fetchnumpy()
            parts.append(np.column_stack([arrays[c] for c in dcols]).astype(np.float64))
    return np.hstack(parts)


def revenue_28d(origin: int, keys: pd.DataFrame) -> np.ndarray:
    """Dollar sales per series in the 28 days up to the origin (the M5 weighting base)."""
    rev = data.query(f"SELECT id, SUM(COALESCE(revenue, 0)) AS revenue FROM sales_all "
                     f"WHERE d_num BETWEEN {origin - 27} AND {origin} GROUP BY id")
    return keys[["id"]].merge(rev, on="id", how="left").revenue.fillna(0).to_numpy(float)


def feature_frame(start: int) -> pd.DataFrame:
    sql = (config.SQL_DIR / "09_features.sql").read_text().replace("{start}", str(start))
    with data.connect(read_only=True) as con:
        con.execute("SET preserve_insertion_order = false")
        return con.execute(data.split_statements(sql)[0]).df()


# ---------------------------------------------------------------- metric
def scale_from_history(y: np.ndarray) -> np.ndarray:
    """Mean squared one-step naive error per row, counted from the row's first non-zero value."""
    started = np.maximum.accumulate(y > 0, axis=1)
    mask = started[:, :-1]
    d2 = np.diff(y, axis=1) ** 2
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where(mask, d2, 0).sum(axis=1) / mask.sum(axis=1)


def _indicator(keys: pd.DataFrame, cols: list[str]) -> sparse.csr_matrix | None:
    n = len(keys)
    if not cols:
        return sparse.csr_matrix(np.ones((1, n)))
    codes, uniques = pd.factorize(keys[cols].astype(str).agg("|".join, axis=1))
    if len(uniques) == n:
        return None                                    # bottom level: identity
    return sparse.csr_matrix((np.ones(n), (codes, np.arange(n))), shape=(len(uniques), n))


class M5Evaluator:
    """WRMSSE for one forecast origin. Forecasts are arrays (series x 28 days) in series_keys() order."""

    def __init__(self, keys: pd.DataFrame, units: np.ndarray, origin: int, revenue: np.ndarray):
        self.origin = origin
        hist = units[:, :origin]
        self.actual = units[:, origin:origin + config.HORIZON]
        self.levels = []
        for level, cols in LEVELS.items():
            g = _indicator(keys, cols)
            agg = (lambda m: m) if g is None else (lambda m, g=g: np.asarray(g @ m))
            scale = scale_from_history(agg(hist))
            weight = agg(revenue[:, None]).ravel()
            ok = np.isfinite(scale) & (scale > 0)
            weight = np.where(ok, weight, 0)
            self.levels.append((level, agg, scale, weight / weight.sum(), ok, agg(self.actual)))

    def score(self, pred: np.ndarray) -> dict:
        out = {}
        for level, agg, scale, weight, ok, actual in self.levels:
            mse = ((actual - agg(pred)) ** 2).mean(axis=1)
            rmsse = np.zeros_like(mse)
            rmsse[ok] = np.sqrt(mse[ok] / scale[ok])
            out[f"level_{level}"] = float((weight * rmsse).sum())
        out["wrmsse"] = float(np.mean([out[f"level_{k}"] for k in LEVELS]))
        a = self.actual
        out["wape"] = float(np.abs(a - pred).sum() / a.sum())
        out["bias"] = float((pred - a).sum() / a.sum())
        return out

    def level_weights(self, level: int) -> np.ndarray:
        return self.levels[level - 1][3]


def rmsse(actual: np.ndarray, pred: np.ndarray, history: np.ndarray) -> np.ndarray:
    """Per-series RMSSE (used by the tests and for per-series diagnostics)."""
    scale = scale_from_history(history)
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.sqrt(((actual - pred) ** 2).mean(axis=1) / scale)


# ---------------------------------------------------------------- models
def baselines(hist: np.ndarray, horizon: int = config.HORIZON) -> dict[str, np.ndarray]:
    """Benchmarks from the history window (series x days): last value, last week, last 28 days, SES."""
    naive = np.repeat(hist[:, -1:], horizon, axis=1)
    snaive = np.tile(hist[:, -7:], int(np.ceil(horizon / 7)))[:, :horizon]
    ma28 = np.repeat(hist[:, -28:].mean(axis=1, keepdims=True), horizon, axis=1)
    best_sse, best_level = np.full(len(hist), np.inf), np.zeros(len(hist))
    for alpha in (0.02, 0.05, 0.1, 0.2, 0.3, 0.5):        # simple exponential smoothing, alpha chosen per series
        level, sse = hist[:, 0].copy(), np.zeros(len(hist))
        for t in range(1, hist.shape[1]):
            sse += (hist[:, t] - level) ** 2
            level = alpha * hist[:, t] + (1 - alpha) * level
        better = sse < best_sse
        best_sse[better], best_level[better] = sse[better], level[better]
    ses = np.repeat(best_level[:, None], horizon, axis=1)
    return dict(zip(BASELINES, (naive, snaive, ma28, ses)))


def fit_lgbm(frame: pd.DataFrame, origin: int, n_series: int) -> tuple[lgb.Booster, np.ndarray, dict]:
    train = frame[(frame.d_num > origin - config.TRAIN_DAYS) & (frame.d_num <= origin)]
    test = frame[(frame.d_num > origin) & (frame.d_num <= origin + config.HORIZON)]
    t0 = time.time()
    ds = lgb.Dataset(train[FEATURES], label=train.units, categorical_feature=CATEGORICAL, free_raw_data=True)
    booster = lgb.train(PARAMS, ds, num_boost_round=ROUNDS)
    pred = np.zeros((n_series, config.HORIZON))
    pred[test.sid.to_numpy(), (test.d_num - origin - 1).to_numpy()] = booster.predict(test[FEATURES])
    info = {"train_rows": int(len(train)), "train_seconds": round(time.time() - t0, 1)}
    return booster, pred, info


def backtest() -> dict:
    """Score every model at every origin. Returns scores, forecasts, actuals and the final model."""
    keys = series_keys()
    units = wide_units()
    frame = feature_frame(min(config.FOLDS) - config.TRAIN_DAYS + 1)
    rows, forecasts, actuals, fits, evaluators, booster = [], {}, {}, {}, {}, None
    for origin in config.FOLDS:
        ev = M5Evaluator(keys, units, origin, revenue_28d(origin, keys))
        preds = baselines(units[:, origin - config.TRAIN_DAYS:origin])
        booster, preds[LGBM], fits[origin] = fit_lgbm(frame, origin, len(keys))
        np.clip(preds[LGBM], 0, None, out=preds[LGBM])
        for name, pred in preds.items():
            rows.append({"origin": origin, "test_days": f"d_{origin + 1}-d_{origin + config.HORIZON}",
                         "holdout": origin == config.FINAL_ORIGIN, "model": name, **ev.score(pred)})
        forecasts[origin], actuals[origin], evaluators[origin] = preds, ev.actual, ev
    importance = pd.DataFrame({"feature": [f.replace("_code", "") for f in booster.feature_name()],
                               "gain": booster.feature_importance("gain")})
    importance["share"] = importance.gain / importance.gain.sum()
    return {"keys": keys, "units": units, "scores": pd.DataFrame(rows), "forecasts": forecasts, "actuals": actuals,
            "fits": fits, "evaluators": evaluators, "booster": booster,
            "importance": importance.sort_values("gain", ascending=False).reset_index(drop=True)}
