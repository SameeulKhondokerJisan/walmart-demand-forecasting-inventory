"""Demand driver: the SNAP (food-stamp benefit) effect on daily unit sales, by category.

Two-way fixed-effects regression on daily store-category units:
    log(units) = beta x SNAP day + store effect + date effect.
CA, TX and WI pay SNAP benefits on different days of the month, so on a given date some states are in a
SNAP day and others are not. The date effects remove everything common to that date (weekday, holidays,
weather, national paydays) and the store effects remove level differences, so beta compares the same
date across states. Non-food categories act as a placebo: SNAP benefits can only be spent on food.
Driscoll-Kraay standard errors allow for correlation across stores and over time.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from linearmodels.panel import PanelOLS


def snap_effect(daily: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for cat, df in daily.groupby("cat_id"):
        df = df[df.units > 0].copy()            # drops Christmas Day, when stores are closed
        df["log_units"] = np.log(df.units)
        df["snap"] = df.snap.astype(float)
        df["date"] = pd.to_datetime(df.date)
        df = df.set_index(["store_id", "date"])
        res = PanelOLS(df.log_units, df[["snap"]], entity_effects=True, time_effects=True).fit(cov_type="kernel")
        b, se = float(res.params["snap"]), float(res.std_errors["snap"])
        rows.append({"cat_id": cat, "coef": b, "std_error": se, "lift": float(np.exp(b) - 1),
                     "lift_ci_low": float(np.exp(b - 1.96 * se) - 1), "lift_ci_high": float(np.exp(b + 1.96 * se) - 1),
                     "p_value": float(res.pvalues["snap"]), "n_obs": int(res.nobs),
                     "snap_day_share": float(df.snap.mean())})
    return pd.DataFrame(rows)
