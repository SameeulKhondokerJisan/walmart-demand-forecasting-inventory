"""Create notebooks/m5_forecast_inventory.ipynb (executed by `make notebook`)."""
import nbformat as nbf

from src import config

CELLS = [
    ("md", "# Walmart M5: demand forecasting and inventory policy\nWalk-through of the analysis behind the README. "
           "SQL runs live against the DuckDB warehouse built by `src/run_pipeline.py`; model results are read from "
           "`reports/` (the backtest takes several minutes, so it is not re-run here)."),
    ("code", "import os, sys, json, pathlib\nROOT = pathlib.Path.cwd().parent if pathlib.Path.cwd().name == 'notebooks' "
             "else pathlib.Path.cwd()\nos.chdir(ROOT); sys.path.insert(0, str(ROOT))\nimport pandas as pd\n"
             "from IPython.display import Image, Markdown, display\nfrom src import config, data\n"
             "pd.set_option('display.float_format', lambda x: f'{x:,.4f}')\npd.set_option('display.width', 160)\n"
             "results = json.loads(config.RESULTS_JSON.read_text())\nT = lambda name: pd.read_csv(f'reports/tables/{name}.csv')"),
    ("md", "## 1. Data quality and row counts\nHard rules stop the pipeline; all passed."),
    ("code", "display(T('quality_checks'))\ndata.row_counts()"),
    ("md", "## 2. Demand at a glance\nFifty-two complete Walmart weeks before the policy origin (2016-05-22)."),
    ("code", "display(T('series_profile_by_category'))\n"
             "{k: results['business'][k] for k in ('median_zero_day_share', 'share_series_over_half_zero_days')}"),
    ("code", "display(Image(filename='reports/figures/01_daily_units_by_category.png'))"),
    ("md", "Window function example: 28-day moving average of daily units per store and category (`sql/08`)."),
    ("code", "data.query('08_daily_store_category.sql').tail(5)"),
    ("md", "## 3. Forecast backtest (official M5 WRMSSE, 42,840 series)\nThree 28-day folds; the last one is the "
           "M5 test period d_1942-d_1969, scored once."),
    ("code", "scores = T('backtest_scores')\nscores.pivot(index='model', columns='test_days', values='wrmsse').round(3)"),
    ("code", "h = results['holdout']\n{k: h[k] for k in ('snaive_wrmsse', 'naive_wrmsse', 'metric_reproduces_reference', "
             "'lgbm_wrmsse', 'improvement_vs_best_baseline')} | {'published': h['reference']}"),
    ("code", "display(Image(filename='reports/figures/02_backtest_wrmsse.png'))\n"
             "display(Image(filename='reports/figures/03_holdout_forecast_vs_actual.png'))"),
    ("code", "display(T('feature_importance').head(10))\ndisplay(Image(filename='reports/figures/04_feature_importance.png'))"),
    ("md", "## 4. Inventory policy\nABC by revenue share, XYZ by weekly demand variability."),
    ("code", "display(T('abc_xyz_summary'))\ndisplay(Image(filename='reports/figures/05_abc_xyz_matrix.png'))"),
    ("md", "Service curve: share of 7-day windows covered by each safety factor (empirical, from an earlier fold) "
           "next to what the normal distribution promises."),
    ("code", "curve = T('service_curve')\ncurve[curve.safety_factor.isin([1.0, 1.5, 2.0, 2.5, 3.0])].round(3)"),
    ("code", "cols = ['abc', 'target_service_level', 'z_normal', 'safety_factor', 'achieved_textbook', 'achieved_normal', "
             "'achieved_calibrated', 'safety_stock_value_normal', 'safety_stock_value', 'annual_cost']\n"
             "display(T('inventory_class_summary')[cols])\ndisplay(Image(filename='reports/figures/06_service_level_check.png'))"),
    ("code", "T('inventory_policy_top_1000').head(10)"),
    ("md", "## 5. SNAP benefit days\nTwo-way fixed effects (store, date) on daily store-category units."),
    ("code", "display(T('snap_effect'))\ndisplay(Image(filename='reports/figures/07_snap_effect.png'))"),
    ("md", "Why no price elasticity: shelf prices rarely change (`sql/06`)."),
    ("code", "T('price_changes')"),
    ("md", "## 6. Likely stockouts (gaps-and-islands)"),
    ("code", "data.query('05_stockout_runs.sql').head(10)"),
    ("code", "display(T('stockouts_last_52w_by_store').groupby('store_id')[['runs', 'lost_revenue']].sum()"
             ".sort_values('lost_revenue', ascending=False))\ndisplay(Image(filename='reports/figures/08_stockout_lost_revenue.png'))"),
    ("md", "## 7. Memo"),
    ("code", "display(Markdown(open('reports/memo.md').read()))"),
]


def main() -> None:
    nb = nbf.v4.new_notebook()
    nb.cells = [nbf.v4.new_markdown_cell(s) if k == "md" else nbf.v4.new_code_cell(s) for k, s in CELLS]
    nb.metadata["kernelspec"] = {"display_name": "Python 3", "language": "python", "name": "python3"}
    nbf.write(nb, config.ROOT / "notebooks" / "m5_forecast_inventory.ipynb")


if __name__ == "__main__":
    main()
