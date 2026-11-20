"""Static charts (matplotlib) for the README, memo and notebook."""
from __future__ import annotations

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from src import config  # noqa: E402

BLUE, ORANGE, GREEN, GREY, RED = "#2b6cb0", "#c05621", "#2f855a", "#a0aec0", "#c53030"
CAT_COLORS = {"FOODS": BLUE, "HOUSEHOLD": ORANGE, "HOBBIES": GREEN}
plt.rcParams.update({"figure.dpi": 110, "savefig.dpi": 150, "axes.spines.top": False,
                     "axes.spines.right": False, "font.size": 10})


def _save(fig, name: str) -> str:
    config.FIGURES.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(config.FIGURES / name, bbox_inches="tight")
    plt.close(fig)
    return f"reports/figures/{name}"


def daily_units(daily: pd.DataFrame) -> str:
    d = daily.groupby(["date", "cat_id"]).units.sum().unstack()
    d.index = pd.to_datetime(d.index)
    fig, ax = plt.subplots(figsize=(10, 3.6))
    for cat in ["FOODS", "HOUSEHOLD", "HOBBIES"]:
        if cat in d:
            ax.plot(d.index, d[cat].rolling(28).mean() / 1e3, color=CAT_COLORS[cat], lw=1.6, label=cat)
    ax.set_ylabel("Units per day (thousands, 28-day average)")
    ax.set_title("Daily unit sales by category, 10 Walmart stores", fontweight="bold")
    ax.legend(frameon=False, ncol=3)
    return _save(fig, "01_daily_units_by_category.png")


def backtest_scores(scores: pd.DataFrame, reference: dict) -> str:
    models = list(dict.fromkeys(scores.model))
    origins = sorted(scores.origin.unique())
    fig, ax = plt.subplots(figsize=(10, 4))
    width = 0.8 / len(models)
    colors = [GREY, "#718096", "#4a5568", "#2d3748", BLUE]
    for i, m in enumerate(models):
        vals = [scores[(scores.origin == o) & (scores.model == m)].wrmsse.iloc[0] for o in origins]
        x = np.arange(len(origins)) + (i - (len(models) - 1) / 2) * width
        bars = ax.bar(x, vals, width, label=m, color=colors[i % len(colors)])
        ax.bar_label(bars, fmt="%.3f", fontsize=7, padding=1)
    last = len(origins) - 1
    for label, val, style in ((list(reference)[1], reference[list(reference)[1]], ":"),
                              (list(reference)[3], reference[list(reference)[3]], "--")):
        ax.hlines(val, last - 0.45, last + 0.45, colors=RED, linestyles=style, lw=1.2)
        ax.text(last + 0.47, val, f"{label}: {val:.3f}", va="center", fontsize=7, color=RED)
    labels = [f"d_{o + 1}-d_{o + 28}" + ("\n(M5 test period)" if o == config.FINAL_ORIGIN else "") for o in origins]
    ax.set_xticks(range(len(origins)), labels)
    ax.set_ylabel("WRMSSE (lower is better)")
    ax.set_title("Forecast accuracy by backtest fold, official M5 metric", fontweight="bold")
    ax.legend(frameon=False, fontsize=8, ncol=3, loc="upper left")
    ax.set_ylim(0, max(scores.wrmsse.max() * 1.25, 1.0))
    return _save(fig, "02_backtest_wrmsse.png")


def holdout_forecast(keys: pd.DataFrame, units: np.ndarray, forecasts: dict, origin: int) -> str:
    days = np.arange(origin - 27, origin + config.HORIZON + 1)
    dates = pd.Timestamp(config.FIRST_DATE) + pd.to_timedelta(days - 1, unit="D")
    fdates = dates[28:]
    fig, axes = plt.subplots(2, 2, figsize=(11, 6), sharex=True)
    for ax, cat in zip(axes.ravel(), ["Total", "FOODS", "HOUSEHOLD", "HOBBIES"]):
        mask = np.ones(len(keys), bool) if cat == "Total" else (keys.cat_id == cat).to_numpy()
        ax.plot(dates, units[mask][:, days - 1].sum(axis=0) / 1e3, color="black", lw=1.2, label="Actual")
        ax.plot(fdates, forecasts["LightGBM (global, tweedie)"][mask].sum(axis=0) / 1e3, color=BLUE, lw=1.6,
                label="LightGBM forecast")
        ax.plot(fdates, forecasts["Seasonal naive"][mask].sum(axis=0) / 1e3, color=ORANGE, lw=1, ls="--",
                label="Seasonal naive")
        ax.axvline(fdates[0], color=GREY, lw=0.8)
        ax.set_title(cat, fontsize=10, loc="left")
        ax.tick_params(axis="x", labelsize=8, rotation=30)
    axes[0, 0].set_ylabel("Units per day (thousands)")
    axes[1, 0].set_ylabel("Units per day (thousands)")
    axes[0, 0].legend(frameon=False, fontsize=8)
    fig.suptitle(f"Forecast made on {dates[27]:%Y-%m-%d} for the next 28 days versus actual sales",
                 fontweight="bold")
    return _save(fig, "03_holdout_forecast_vs_actual.png")


def feature_importance(importance: pd.DataFrame) -> str:
    top = importance.head(15).iloc[::-1]
    fig, ax = plt.subplots(figsize=(7, 4.5))
    ax.barh(top.feature, top.share * 100, color=BLUE)
    ax.set_xlabel("Share of total gain (%)")
    ax.set_title("LightGBM feature importance (final model)", fontweight="bold")
    return _save(fig, "04_feature_importance.png")


def abc_xyz(classes: pd.DataFrame) -> str:
    counts = classes.pivot_table(index="abc", columns="xyz", values="id", aggfunc="count").reindex(
        index=["A", "B", "C"], columns=["X", "Y", "Z"]).fillna(0)
    rev = classes.pivot_table(index="abc", columns="xyz", values="revenue_52w", aggfunc="sum").reindex(
        index=["A", "B", "C"], columns=["X", "Y", "Z"]).fillna(0)
    share = rev / rev.to_numpy().sum()
    fig, ax = plt.subplots(figsize=(6, 4))
    im = ax.imshow(share.to_numpy() * 100, cmap="Blues")
    for i in range(3):
        for j in range(3):
            v = share.iat[i, j] * 100
            ax.text(j, i, f"{int(counts.iat[i, j]):,} series\n{v:.1f}% of revenue", ha="center", va="center",
                    fontsize=8, color="white" if v > share.to_numpy().max() * 60 else "black")
    ax.set_xticks(range(3), ["X (steady)", "Y (variable)", "Z (erratic)"])
    ax.set_yticks(range(3), ["A (top 80% rev.)", "B (next 15%)", "C (last 5%)"])
    ax.set_title(f"ABC-XYZ classification of {len(classes):,} item-stores", fontweight="bold")
    fig.colorbar(im, ax=ax, label="% of 52-week revenue", shrink=0.8)
    return _save(fig, "05_abc_xyz_matrix.png")


def service_levels(summary: pd.DataFrame) -> str:
    fig, ax = plt.subplots(figsize=(9, 3.9))
    x = np.arange(len(summary))
    cols = [("achieved_forecast_only", "Forecast only (no safety stock)", GREY),
            ("achieved_textbook", "Textbook: z x daily sigma x sqrt(L)", ORANGE),
            ("achieved_normal", "Normal z on lead-time sigma", "#9ae6b4"),
            ("achieved_calibrated", "Calibrated (recommended)", BLUE)]
    w = 0.2
    for i, (col, label, color) in enumerate(cols):
        bars = ax.bar(x + (i - 1.5) * w, summary[col] * 100, w, label=label, color=color)
        ax.bar_label(bars, fmt="%.1f", fontsize=7, padding=1)
    for i, t in enumerate(summary.target_service_level):
        ax.hlines(t * 100, i - 0.45, i + 0.45, colors=RED, lw=1.5, label="Target" if i == 0 else None)
    ax.set_xticks(x, [f"Class {c}" for c in summary.abc])
    ax.set_ylabel("Lead-time windows without stockout (%)")
    ax.set_ylim(0, 108)
    ax.set_title("Service level achieved on the holdout weeks (d_1942-d_1969)", fontweight="bold")
    ax.legend(frameon=False, fontsize=8, loc="upper center", bbox_to_anchor=(0.5, -0.1), ncol=3)
    return _save(fig, "06_service_level_check.png")


def snap_effect(snap: pd.DataFrame) -> str:
    fig, ax = plt.subplots(figsize=(6, 3.4))
    s = snap.set_index("cat_id").reindex(["FOODS", "HOUSEHOLD", "HOBBIES"])
    bars = ax.bar(s.index, s.lift * 100, color=[CAT_COLORS[c] for c in s.index],
                  yerr=[(s.lift - s.lift_ci_low) * 100, (s.lift_ci_high - s.lift) * 100], capsize=4)
    ax.bar_label(bars, labels=[f"{v * 100:+.1f}%" for v in s.lift], fontsize=8, padding=6)
    ax.axhline(0, color="black", lw=0.8)
    ax.set_ylabel("Change in units on SNAP days (%)")
    ax.set_title("Sales lift on SNAP benefit days (95% CI)", fontweight="bold")
    return _save(fig, "07_snap_effect.png")


def stockouts(runs: pd.DataFrame) -> str:
    recent = runs[runs.start_d > config.LAST_DAY - 364]
    t = recent.pivot_table(index="store_id", columns="cat_id", values="lost_revenue", aggfunc="sum").fillna(0)
    t = t.reindex(columns=[c for c in ["FOODS", "HOUSEHOLD", "HOBBIES"] if c in t.columns])
    fig, ax = plt.subplots(figsize=(9, 3.6))
    bottom = np.zeros(len(t))
    for cat in t.columns:
        ax.bar(t.index, t[cat] / 1e3, bottom=bottom, color=CAT_COLORS[cat], label=cat)
        bottom += t[cat].to_numpy() / 1e3
    ax.set_ylabel("Estimated lost revenue ($ thousands)")
    ax.set_title("Likely stockouts in the last 52 weeks: estimated lost revenue by store", fontweight="bold")
    ax.legend(frameon=False, ncol=3, fontsize=8)
    return _save(fig, "08_stockout_lost_revenue.png")
