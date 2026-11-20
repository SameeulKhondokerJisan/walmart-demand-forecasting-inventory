# Power BI report

`WalmartInventory.pbip` is a Power BI project (PBIP) written by `src/powerbi.py`:

* `WalmartInventory.SemanticModel/`: TMDL model with 7 tables loaded from `data/*.csv` (daily store-category
  sales, forecasts by fold, inventory policy, likely stockouts, backtest scores, a marked date table and a store
  table), 6 relationships and 18 DAX measures in display folders (Sales, Forecast, Inventory, Stockouts).
* `WalmartInventory.Report/`: PBIR report with two pages. *Demand and forecast*: revenue and accuracy cards,
  forecast versus actual by day, revenue by year and category, daily units by category, backtest scores.
  *Inventory health*: inventory value and service cards, ABC x XYZ matrix, target versus achieved service,
  safety stock by store, estimated stockout losses by store, item-store policy table.

## Open it (Windows, Power BI Desktop)
1. Open `WalmartInventory.pbip`.
2. Transform data > Edit parameters > set **DataFolder** to the full path of this folder's `data\` subfolder,
   ending with a backslash, for example `C:\Users\you\walmart-demand-forecasting-inventory\dashboards\powerbi\data\`.
3. Close & Apply (or Refresh).

## Checks done here
The report's JSON files validate against Microsoft's PBIR schemas (`visualContainer/2.4.0`, `page/2.0.0`,
`report/3.0.0`). Power BI Desktop is not available on macOS, so the report has not been opened in Desktop;
`report_preview.png` is a Python rendering of the Inventory health page from the same CSVs.

## If you prefer to build it by hand
Load the CSVs in `data/`; relate `date` in both fact tables to `dim_date[date]` and `store_id` in all four
fact tables to `dim_store[store_id]`; mark `dim_date` as a date table; copy the measures from
`WalmartInventory.SemanticModel/definition/tables/*.tmdl`.
