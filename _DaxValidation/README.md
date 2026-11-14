# _DaxValidation — every DAX measure re-computed in Python

Phase 2 of the Data Mining Models solution (extended in Phase 4). Proves that each of the 184 measures in `PBIReport.SemanticModel`
returns the same values as an independent Python implementation working only from the offline extracts in `_Data\raw`.

## Contents

| Path | Role |
|---|---|
| `00_dax_validation.ipynb` | Procedural notebook: references → pipeline → engine → reconciliation → scorecards (executed, outputs embedded) |
| `queries.dax` | Reference queries (26 grains, incl. the Phase 4 Python-fed tables); the grand total of all measures is generated from the catalogue |
| `export_reference.py` | Runs the queries against the open Power BI Desktop model through ADOMD.NET and writes `reference\` |
| `daxval/adomd.py` | ADOMD.NET client (pythonnet); exact Fixed Decimal strings, BLANK kept distinct from empty text |
| `daxval/pipeline.py` | Rebuilds every table with the model's Power Query rules (`fnLoadTsv`, added columns, look-alike columns) |
| `daxval/dax_engine.py` | Python replica of all 184 measures with DAX filter-context, BLANK, Fixed Decimal and time-intelligence semantics |
| `daxval/reconcile.py` | Generates SUMMARIZECOLUMNS row sets and compares every cell (tolerance 1e-9) |
| `daxval/report.py` | Scorecards, coverage, discrepancy and remediation logs |
| `build_notebook.py` | Generates and executes the notebook with a project-local Python 3.12 kernel |
| `reference\` | DAX outputs (`q00`–`q26`), measure / column / table / relationship catalogues, `_manifest.csv` (rows, SHA-256) |
| `results\` | `summary.json`, `scorecard_by_query.csv`, `scorecard_by_measure.csv`, `scorecard_by_folder.csv`, `discrepancy_log.csv`, `row_set_issues.csv`, `remediation_log.csv`, `cell_results.csv.gz` |

## Re-run after a measure change

1. Save the model in Power BI Desktop (Ctrl+S) and keep it open.
2. `py -3.12 _DaxValidation/export_reference.py` — refreshes the catalogue and every reference CSV.
3. Add or update the measure in `daxval/dax_engine.py` (and a grain in `queries.dax` if needed).
4. `py -3.12 _DaxValidation/build_notebook.py` — rebuilds and executes the notebook; check `results/summary.json`.

Requirements: Python 3.12 with pandas, numpy, pyarrow, nbformat, nbclient, ipykernel and pythonnet; ADOMD.NET
(installed with SQL Server client tools or DAX Studio). `_cache\` holds parquet copies of the rebuilt tables and is
git-ignored; delete it to force a rebuild from `_Data\raw`.

## Engine rules worth knowing

* VertiPaq stores text case-insensitively (the first spelling loaded wins) — 15,596 raw zip spellings are 15,579 values.
* bcp writes SQL empty strings as a NUL byte; they load as empty text, which is not BLANK.
* Fixed Decimal ÷ integer is rounded to 4 dp (AOV and the order-value lookups).
* Calendar is a marked date table: time-intelligence filters on `Calendar[Date]` clear other Calendar filters.
* AUC is Mann-Whitney with ties counted ½, computed exactly from lookup cells.
