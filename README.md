# Finding patterns in large datasets

A data-mining-models solution in **Power BI** and **Python**. It finds look-alike markets, tests product profiling,
predicts order value under drift, scores first-year churn, combines evidence with Naive Bayes, benchmarks the models
and turns the scores into a costed retention contact plan. Everything runs on the offline extracts in `_Data\raw`.
No database connection is used.

## Deliverables

| Deliverable | Where |
|---|---|
| Power BI project: semantic model (24 tables, 184 measures) and a 12-page leadership report | `PBIReport.pbip`, `PBIReport.SemanticModel`, `PBIReport.Report` |
| Python analytics: 10 notebooks, shared library, exports for Power BI | `_PythonNotebook` ([README](_PythonNotebook/README.md)) |
| DAX validation: every measure re-computed in Python (240,771 cells, 0 failures) | `_DaxValidation` ([README](_DaxValidation/README.md)) |
| Decision-science walkthrough for senior management (.docx, .pdf) | `_doc\Decision_Science_Walkthrough.*` |
| Master documentation: architecture, report walkthrough, analytics, operations, dictionaries (.docx, .pdf) | `_doc\Data_Mining_Models_Solution_Documentation.*` |
| Living plan: decisions, open questions, delivery log | `_doc\Solution_Plan_Data_Mining_Models.docx` |

## Folder map

| Folder | Contents |
|---|---|
| `_Data` | `raw\` offline TSV extracts and `_manifest.csv` (rows, SHA-256); `run_extract.cmd` / `extract_sqlbook.ps1` re-extract from the source; `build_manifest.py` |
| `_PythonNotebook` | `src\` notebook sources, executed `.ipynb`, `dmlib\`, `images\`, `outputs\`, `run_notebooks.py`, `requirements.txt` |
| `_DaxValidation` | `export_reference.py`, `queries.dax`, `daxval\` (pipeline, DAX engine replica, reconciliation), `00_dax_validation.ipynb`, `reference\`, `results\` |
| `_staging` | `build_report.py` (generates every report page), `extract_tmdl_catalog.py`, `theme\`, `catalog\` |
| `_doc` | Documents, `images\` (report pages, single visuals, diagrams), `build\` (document generators) |
| `_backup` | Backups taken before each phase changed the model or report (git-ignored) |
| `Techniques-Reference` | Reference SQL patterns the solution re-implements |

## Requirements

* Power BI Desktop (PBIP / PBIR / TMDL enabled).
* Python 3.12 with `pip install -r _PythonNotebook/requirements.txt`. The DAX validation also needs pythonnet and ADOMD.NET.
* Node.js with the `docx` package (`_doc\build`). Microsoft Word is used to update fields and export the PDFs.
* For report generation: the `powerbi-report-author` CLI (validation and live preview).

## Handover runbook

| Task | How | When |
|---|---|---|
| Refresh source data | Run `_Data\run_extract.cmd`, then `py -3.12 _Data\build_manifest.py`. Compare rows and SHA-256 with the previous manifest. | When new data is loaded |
| Refresh the model | Open `PBIReport.pbip`, Refresh in Desktop, save (Ctrl+S). Refresh large tables in Desktop, not through a modelling tool. | After every extract |
| Refresh Python results | `py -3.12 _PythonNotebook\run_notebooks.py --clean` (01–10, fresh kernels). Check the hypothesis registers. Refresh the four Python tables in Desktop (Zip Analytics, Segment Scores, Model Results, Hypothesis Results). | Monthly or quarterly |
| Re-validate measures | With Desktop open: `py -3.12 _DaxValidation\export_reference.py`, then `py -3.12 _DaxValidation\build_notebook.py`. `results\summary.json` must read `PASS`. | After any refresh or measure change |
| Change the model | Back up to `_backup`. Edit live and save immediately, or edit TMDL with Desktop closed. Add new measures to `_DaxValidation\daxval\dax_engine.py`. Get approval for logic changes. | As needed |
| Change the report | Edit `_staging\build_report.py`, then `py -3.12 _staging\build_report.py`. Install with Desktop closed (`--install`), or into a live window (`--install --live`, then `powerbi-report-author preview PBIReport.Report --host desktop --reload`). | As needed |
| Rebuild the documents | In `_doc\build`: `build_master_content.py`, `make_diagrams.py`, `crop_visuals.py`, `build_walkthrough_content.py`, then `node build_master.js` and `node build_walkthrough.js`. Finish with `finalize_master.ps1` (add `-Name Decision_Science_Walkthrough` for the walkthrough). | After report or result changes |

### Gotchas

* Save in Desktop after live edits, and close Desktop before editing TMDL or PBIR files on disk. Otherwise the next save overwrites your edits.
* Saving in Desktop rewrites the PBIR files in its own format (newer schema versions). The diffs are harmless.
* Slicers act only on their own page. Pages that depend on a selection (scoring key, target zip, What-if values) have their own pre-set slicers.
* Stops are recorded only from 2004, and 2016 orders run to 20 September. Churn models use 2004/2005 starts; year-on-year order comparisons use January to September.
* Save rate, offer cost and months of fee saved are assumptions. Replace them with test results before scaling the retention programme.

## Licence

MIT. See [LICENSE](LICENSE).
