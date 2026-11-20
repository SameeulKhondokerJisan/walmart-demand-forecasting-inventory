"""The recalculated Excel model reproduces the pipeline's totals (skipped until the workbook has cached values)."""
import json

import pytest
from openpyxl import load_workbook

from src import config, excel_model

pytestmark = pytest.mark.skipif(not config.EXCEL_PATH.exists() or not config.RESULTS_JSON.exists(),
                                reason="run `make pipeline` first")


def test_policy_sheet_matches_pipeline_totals():
    wb = load_workbook(config.EXCEL_PATH, data_only=True)
    if wb["Policy"]["E11"].value is None:
        pytest.skip("workbook not recalculated yet (open and save it in Excel, or run LibreOffice recalc)")
    expected = excel_model.expected_totals(json.loads(config.RESULTS_JSON.read_text()))
    for ref, value in expected.items():
        sheet, cell = ref.split("!")
        assert wb[sheet][cell].value == pytest.approx(value, rel=1e-6), ref


def test_item_policy_matches_pipeline_rows():
    import pandas as pd
    wb = load_workbook(config.EXCEL_PATH, data_only=True)
    ws = wb["Item policy"]
    if ws["J5"].value is None:
        pytest.skip("workbook not recalculated yet")
    top = pd.read_csv(config.TABLES / "inventory_policy_top_1000.csv")
    for i in range(0, 1000, 97):
        r = 5 + i
        row = top[top.id == ws[f"A{r}"].value].iloc[0]
        assert ws[f"J{r}"].value == pytest.approx(row.safety_stock, rel=1e-6)
        assert ws[f"K{r}"].value == pytest.approx(row.reorder_point, rel=1e-6)
        assert ws[f"L{r}"].value == pytest.approx(row.eoq, rel=1e-6)
        assert ws[f"O{r}"].value == pytest.approx(row.annual_cost, rel=1e-6)
