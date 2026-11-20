"""Inventory policy from the forecast: ABC-XYZ classes, safety stock, reorder point, EOQ and costs,
plus a check of the service level the policy actually delivers on the holdout weeks.

Continuous review (s, Q) policy per item-store with a fixed lead time L:
    reorder point s  = forecast lead-time demand + safety stock
    safety stock     = safety factor x sigma_L (sigma of the L-day forecast error)
    order quantity Q = EOQ = sqrt(2 x annual demand x order cost / (holding rate x price))

sigma_L is the root mean square of L-day sums of backtest forecast errors (it keeps the correlation between
consecutive days). The safety factor is where the methods differ:
    textbook   : z for the target service level, applied to daily RMSE x sqrt(L)
    normal     : z for the target service level, applied to sigma_L
    calibrated : the factor read from the *empirical* distribution of standardized lead-time errors
                 (error / sigma_L) of the ABC class, measured on an earlier backtest fold. Retail demand
                 errors are skewed, so the normal z under-protects. This is the recommended policy.
The empirical distribution also gives the expected shortage per cycle (an empirical version of the
normal loss function), which prices the lost margin.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy.stats import norm

from src import config, data

CLASSES = ["A", "B", "C"]
GRID = np.round(np.arange(0, 6.0001, 0.05), 2)     # safety factors tried, shared with the Excel model


def normal_loss(z: np.ndarray | float) -> np.ndarray | float:
    """Standard normal loss function G(z) = E[(X - z)+]: expected units short per unit of sigma."""
    return norm.pdf(z) - z * (1 - norm.cdf(z))


def classify(profile: pd.DataFrame) -> pd.DataFrame:
    """ABC by cumulative share of 52-week revenue, XYZ by coefficient of variation of weekly units."""
    p = profile.sort_values("revenue_52w", ascending=False).copy()
    share = p.revenue_52w.cumsum() / p.revenue_52w.sum()
    a_cut, b_cut = config.ABC_CUTS
    p["abc"] = np.select([share <= a_cut, share <= b_cut], ["A", "B"], "C")
    x_cut, y_cut = config.XYZ_CUTS
    cv = p.cv_weekly.fillna(np.inf)
    p["xyz"] = np.select([cv < x_cut, cv < y_cut], ["X", "Y"], "Z")
    return p


def rolling_sums(x: np.ndarray, window: int) -> np.ndarray:
    """Sums over every run of `window` consecutive columns (series x (days - window + 1))."""
    c = np.cumsum(np.pad(x, ((0, 0), (1, 0))), axis=1)
    return c[:, window:] - c[:, :-window]


def error_sigmas(errors: list[np.ndarray], lead_time: int = config.LEAD_TIME_DAYS) -> tuple[np.ndarray, np.ndarray]:
    """Daily RMSE and RMS of lead-time error sums per series, pooled over the given backtest folds."""
    daily = np.hstack(errors)
    sigma_daily = np.sqrt((daily ** 2).mean(axis=1))
    sums = np.hstack([rolling_sums(e, lead_time) for e in errors])
    sigma_lt = np.sqrt((sums ** 2).mean(axis=1))
    return sigma_daily, sigma_lt


def service_curve(abc: np.ndarray, sigma_lt: np.ndarray, forecast: np.ndarray, actual: np.ndarray,
                  lead_time: int = config.LEAD_TIME_DAYS) -> pd.DataFrame:
    """Coverage and expected shortage (in sigma units) for each safety factor on GRID, by ABC class.

    sigma_lt must come from folds before the forecast being checked, so the curve is out of sample.
    """
    safe_sigma = np.where(sigma_lt > 0, sigma_lt, np.nan)[:, None]
    std = (rolling_sums(actual, lead_time) - rolling_sums(forecast, lead_time)) / safe_sigma
    rows = []
    for c in CLASSES:
        e = std[(abc == c) & (sigma_lt > 0)].ravel()
        e = np.sort(e[np.isfinite(e)])
        if len(e) == 0:                                    # class not present
            continue
        tail = np.append(np.cumsum(e[::-1])[::-1], 0.0)    # tail[i] = sum of e[i:]
        for f in GRID:
            i = int(np.searchsorted(e, f, side="right"))      # errors <= f are covered
            loss = (tail[i] - f * (len(e) - i)) / len(e)
            rows.append({"abc": c, "safety_factor": float(f), "coverage": i / len(e),
                         "expected_short_sigma": float(loss), "normal_coverage": float(norm.cdf(f)),
                         "normal_short_sigma": float(normal_loss(f))})
    return pd.DataFrame(rows)


def calibrated_factors(curve: pd.DataFrame) -> dict[str, float]:
    """Smallest safety factor whose empirical coverage reaches the class target."""
    out = {}
    for c in CLASSES:
        cc = curve[(curve.abc == c) & (curve.coverage >= config.SERVICE_LEVEL[c] - 1e-12)]
        out[c] = float(cc.safety_factor.min()) if len(cc) else float(GRID[-1])
    return out


def curve_value(curve: pd.DataFrame, abc: str, factor: float, column: str) -> float:
    row = curve[(curve.abc == abc) & np.isclose(curve.safety_factor, factor)]
    return float(row[column].iloc[0])


def last_prices(origin: int) -> pd.DataFrame:
    return data.query(f"SELECT id, arg_max(sell_price, d_num) AS price FROM sales "
                      f"WHERE sell_price IS NOT NULL AND d_num <= {origin} GROUP BY id")


def build_policy(keys: pd.DataFrame, classes: pd.DataFrame, prices: pd.DataFrame, forecast: np.ndarray,
                 sigma_daily: np.ndarray, sigma_lt: np.ndarray, curve: pd.DataFrame,
                 lead_time: int = config.LEAD_TIME_DAYS) -> pd.DataFrame:
    """Per-series policy. `forecast` holds the 28 daily forecasts from the policy origin (series_keys order).

    safety_stock, reorder_point and the costs use the calibrated factor; the other methods are kept for comparison.
    """
    factors = calibrated_factors(curve)
    present = set(curve.abc)
    short = {c: curve_value(curve, c, f, "expected_short_sigma") if c in present else 0.0 for c, f in factors.items()}
    p = keys.copy()
    p["mean_daily_forecast"] = forecast.mean(axis=1)
    p["sigma_daily"], p["sigma_lt"] = sigma_daily, sigma_lt
    p = p.merge(classes[["id", "abc", "xyz", "revenue_52w", "units_52w", "zero_day_share", "cv_weekly"]],
                on="id", how="left")
    p = p.merge(prices, on="id", how="left")
    p["abc"], p["xyz"] = p.abc.fillna("C"), p.xyz.fillna("Z")
    p["price"] = p.price.fillna(classes.avg_price.median())
    p["service_level"] = p.abc.map(config.SERVICE_LEVEL)
    p["z"] = norm.ppf(p.service_level)
    p["safety_factor"] = p.abc.map(factors)
    p["annual_demand"] = p.mean_daily_forecast * 365
    p["lead_time_demand"] = p.mean_daily_forecast * lead_time
    p["safety_stock_textbook"] = p.z * p.sigma_daily * np.sqrt(lead_time)
    p["safety_stock_normal"] = p.z * p.sigma_lt
    p["safety_stock"] = p.safety_factor * p.sigma_lt
    p["reorder_point"] = p.lead_time_demand + p.safety_stock
    h = config.HOLDING_COST_RATE * p.price
    p["eoq"] = np.where((p.annual_demand > 0) & (h > 0),
                        np.sqrt(2 * p.annual_demand * config.ORDER_COST / h.where(h > 0, 1)), 0.0)
    p["orders_per_year"] = np.where(p.eoq > 0, p.annual_demand / p.eoq.where(p.eoq > 0, 1), 0.0)
    p["safety_stock_value"] = p.safety_stock * p.price
    p["safety_stock_value_normal"] = p.safety_stock_normal * p.price
    p["safety_stock_value_textbook"] = p.safety_stock_textbook * p.price
    p["cycle_stock_value"] = p.eoq / 2 * p.price
    p["holding_cost"] = h * (p.eoq / 2 + p.safety_stock)
    p["ordering_cost"] = p.orders_per_year * config.ORDER_COST
    p["expected_short_per_cycle"] = p.sigma_lt * p.abc.map(short)
    p["lost_margin"] = p.orders_per_year * p.expected_short_per_cycle * p.price * config.LOST_MARGIN_RATE
    p["annual_cost"] = p.holding_cost + p.ordering_cost + p.lost_margin
    p["expected_fill_rate"] = np.where(p.eoq > 0, 1 - p.expected_short_per_cycle / p.eoq.where(p.eoq > 0, 1), np.nan)
    return p


def service_check(policy: pd.DataFrame, forecast: np.ndarray, actual: np.ndarray,
                  lead_time: int = config.LEAD_TIME_DAYS) -> pd.DataFrame:
    """For every lead-time window in the holdout, is actual demand covered by forecast + safety stock?

    Adds per-series coverage (share of windows without a stockout) and units served for every method.
    """
    f, a = rolling_sums(forecast, lead_time), rolling_sums(actual, lead_time)
    out = policy.copy()
    for col, label in (("safety_stock", "calibrated"), ("safety_stock_normal", "normal"),
                       ("safety_stock_textbook", "textbook")):
        cover = f + out[col].to_numpy()[:, None]
        out[f"coverage_{label}"] = (a <= cover + 1e-9).mean(axis=1)
        out[f"served_units_{label}"] = np.minimum(a, cover).sum(axis=1)
    out["lt_demand_units"] = a.sum(axis=1)
    out["coverage_forecast_only"] = (a <= f + 1e-9).mean(axis=1)
    return out


def class_summary(checked: pd.DataFrame) -> pd.DataFrame:
    """Targets versus achieved service by ABC class, with inventory value and cost."""
    g = checked.groupby("abc")
    s = pd.DataFrame({
        "series": g.size(),
        "revenue_52w": g.revenue_52w.sum(),
        "target_service_level": g.service_level.first(),
        "z_normal": g.z.first(),
        "safety_factor": g.safety_factor.first(),
        "achieved_forecast_only": g.coverage_forecast_only.mean(),
        "achieved_textbook": g.coverage_textbook.mean(),
        "achieved_normal": g.coverage_normal.mean(),
        "achieved_calibrated": g.coverage_calibrated.mean(),
        "fill_rate_textbook": g.served_units_textbook.sum() / g.lt_demand_units.sum(),
        "fill_rate_normal": g.served_units_normal.sum() / g.lt_demand_units.sum(),
        "fill_rate_calibrated": g.served_units_calibrated.sum() / g.lt_demand_units.sum(),
        "safety_stock_value_textbook": g.safety_stock_value_textbook.sum(),
        "safety_stock_value_normal": g.safety_stock_value_normal.sum(),
        "safety_stock_value": g.safety_stock_value.sum(),
        "cycle_stock_value": g.cycle_stock_value.sum(),
        "holding_cost": g.holding_cost.sum(),
        "ordering_cost": g.ordering_cost.sum(),
        "lost_margin": g.lost_margin.sum(),
        "annual_cost": g.annual_cost.sum(),
    }).reindex(CLASSES).reset_index()
    s["revenue_share"] = s.revenue_52w / s.revenue_52w.sum()
    return s


def excel_class_sums(policy: pd.DataFrame) -> pd.DataFrame:
    """Series-level sums that let the Excel model recompute every cost exactly for any input values.

    With EOQ, each cost splits into (input-dependent factor) x (series-level sum), for example
    cycle stock value = 1/2 x sqrt(2S/h) x sum(sqrt(D x p)) and
    lost margin = m x G(f) x sqrt(h/(2S)) x sum(sigma_L x p^1.5 x D^0.5).
    """
    p = policy.copy()
    d = p.annual_demand.clip(lower=0)
    p["sp"] = p.sigma_lt * p.price
    p["sqrt_dp"] = np.sqrt(d * p.price)
    p["s_p15_d05"] = p.sigma_lt * p.price ** 1.5 * np.sqrt(d)
    p["rev"] = d * p.price
    g = p.groupby("abc")
    return pd.DataFrame({"series": g.size(), "annual_demand_units": g.annual_demand.sum(),
                         "annual_revenue_forecast": g.rev.sum(), "sum_sigma_price": g.sp.sum(),
                         "sum_sqrt_demand_price": g.sqrt_dp.sum(),
                         "sum_sigma_price15_demand05": g.s_p15_d05.sum()}).reindex(CLASSES).reset_index()


def cost_tradeoff(curve: pd.DataFrame, sums: pd.DataFrame, step: float = 0.25) -> pd.DataFrame:
    """Relevant annual cost (holding cost of safety stock + lost margin) by safety factor and class.

    Same formulas as the Excel 'Cost trade-off' sheet, at the default inputs and a 7-day lead time.
    """
    h, s, m = config.HOLDING_COST_RATE, config.ORDER_COST, config.LOST_MARGIN_RATE
    rows = []
    for c in CLASSES:
        cs = sums.set_index("abc").loc[c]
        cc = curve[(curve.abc == c) & np.isclose((curve.safety_factor / step) % 1, 0)]
        for r in cc.itertuples():
            ss_value = r.safety_factor * cs.sum_sigma_price
            lost = m * r.expected_short_sigma * np.sqrt(h / (2 * s)) * cs.sum_sigma_price15_demand05
            rows.append({"abc": c, "safety_factor": r.safety_factor, "coverage": r.coverage,
                         "safety_stock_value": ss_value, "holding_cost_ss": h * ss_value, "lost_margin": lost,
                         "relevant_cost": h * ss_value + lost})
    return pd.DataFrame(rows)
