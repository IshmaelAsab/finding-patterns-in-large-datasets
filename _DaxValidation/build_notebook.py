"""Generate and execute 00_dax_validation.ipynb (procedural DAX validation notebook).

    py -3.12 _DaxValidation/build_notebook.py           build + execute (outputs embedded)
    py -3.12 _DaxValidation/build_notebook.py --no-run  build only

Execution uses a project-local kernel spec (_DaxValidation/.kernel) bound to the interpreter running this
script, so no global Jupyter configuration is changed.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import nbformat as nbf

HERE = Path(__file__).resolve().parent
NB = HERE / "00_dax_validation.ipynb"
KERNEL = "dm312"


def md(s):
    return nbf.v4.new_markdown_cell(s.strip())


def code(s):
    return nbf.v4.new_code_cell(s.strip())


cells = [
    md("""
# 00 · DAX Validation — every measure re-computed in Python

**Purpose.** Prove programmatically that every DAX measure in the semantic model calculates identically from the raw
offline data. The notebook is procedural: reference values exported from the model → data pipeline rebuilt from
`_Data\\raw` with the model's Power Query rules → each measure re-implemented in Python (`daxval/dax_engine.py`) →
cell-by-cell reconciliation → audit outputs in `results\\`.

**Pass rule.** For every reference cell: BLANK equals BLANK; numbers agree within **1 × 10⁻⁹** absolute (or 1 × 10⁻¹²
relative for magnitudes above 1,000, where double summation order alone moves the 10th decimal); text and dates match
exactly. Row sets must also match: Python must produce exactly the rows that `SUMMARIZECOLUMNS` returns.

| Step | What happens | Code |
|---|---|---|
| 1 | Reference values and measure catalogue exported from the open model | `export_reference.py`, `queries.dax` |
| 2 | Offline data rebuilt with the Power Query rules; counts and totals checked | `daxval/pipeline.py` |
| 3 | DAX engine behaviours replicated (filter context, BLANK, Fixed Decimal, time intelligence, case-insensitive text) | `daxval/dax_engine.py` |
| 4 | Automated reconciliation of every cell | `daxval/reconcile.py` |
| 5 | Diagnosis and remediation log | `daxval/report.py` |
| 6 | Scorecards, discrepancy and coverage reports exported | `results\\` |
"""),
    code("""
import sys, json, platform, time
from pathlib import Path
import pandas as pd
HERE = Path.cwd() if (Path.cwd() / "daxval").exists() else Path.cwd() / "_DaxValidation"
sys.path.insert(0, str(HERE))
from daxval import pipeline, dax_engine as E, reconcile as R, report
pd.set_option("display.max_colwidth", 80, "display.width", 160)
RUN_EXPORT = False   # True re-exports the DAX references (needs Power BI Desktop open on PBIReport.pbip)
print("Python", platform.python_version(), "| pandas", pd.__version__, "| folder", HERE.name)
"""),
    md("""
## Step 1 · Reference values from the model

`export_reference.py` parses the saved TMDL into the measure catalogue, generates a grand-total query of **all**
measures, and runs the 26 grain queries in `queries.dax` (time, state, zip, target zip, product group, order zip,
confusion matrix, lookup keys, market × channel, fee band × model set, what-if grids, gender, rate plan × start month,
and from Phase 4 the Python-fed tables: prospect flag, census segment, contact segments, model results, hypotheses)
through ADOMD.NET. Each CSV records the engine data type of every column; the manifest records rows and SHA-256.
"""),
    code("""
if RUN_EXPORT:
    import subprocess
    subprocess.run([sys.executable, str(HERE / "export_reference.py")], check=True)
manifest = pd.read_csv(HERE / "reference" / "_manifest.csv")
catalog = pd.read_csv(HERE / "reference" / "measures_catalog.csv")
print(f"{len(catalog)} measures in {catalog['display_folder'].nunique()} folders; {len(manifest)} reference queries, "
      f"{manifest['rows'].sum():,} reference rows")
manifest[["query", "description", "rows", "columns", "seconds", "exported_utc"]]
"""),
    code("""
catalog.groupby("display_folder").size().rename("measures").to_frame()
"""),
    md("""
## Step 2 · Rebuild the data with the model's Power Query rules

`pipeline.build()` mirrors `fnLoadTsv` and every table partition: empty field → null, bcp NUL marker → empty text,
en-US typing, Currency.Type held exactly in units of 1/10,000, the Power Query columns (OrderYear, IsJanSep,
Is1YrStop, ModelSet, FeeBand, TenureValid, IsProfiled …) and the static look-alike columns of ZipCensus
(LA Households, penetration, competition rank, NTILE(3) tertile, z-scores with sample SD). Text is canonicalised
case-insensitively, as VertiPaq stores it.
"""),
    code("""
t0 = time.time()
m = pipeline.build()            # cached as parquet in _cache after the first run
model = E.Model(m); E.init(model)
print(f"pipeline + engine model ready in {time.time() - t0:.0f}s")
raw = pd.read_csv(HERE.parent / "_Data" / "raw" / "_manifest.csv")
counts = pipeline.row_counts(m).merge(raw[["table", "rows"]].rename(columns={"rows": "raw_rows"}), on="table", how="left")
counts["matches_raw"] = counts.apply(lambda r: "n/a (helper)" if pd.isna(r["raw_rows"]) else ("yes" if r["rows"] == r["raw_rows"] else "NO"), axis=1)
counts
"""),
    code("""
ref_total = R.read_reference("q00_total_all_measures")
tot = dict(zip([h[1:-1] for h in ref_total[0]], ref_total[2][0]))
from daxval.dax_engine import Ctx, MEASURES
base = pd.DataFrame([
    (k, tot[k], str(MEASURES[k](Ctx()))) for k in
    ["Orders", "Order Lines", "Revenue", "Customers", "Households", "Subscriber Starts", "Stops", "First-Year Stops",
     "Look-Alike Zips", "Eligible Census Zips", "Profiled Lines", "Invalid Tenure Rows"]
], columns=["baseline", "DAX", "Python"])
base["match"] = base["DAX"] == base["Python"]
base
"""),
    md("""
## Step 3 · DAX engine behaviours replicated

| Behaviour | How `dax_engine.py` reproduces it |
|---|---|
| Filter context and relationships | Column filters propagate one → many (Calendar, ZipCensus, Campaigns, Customers → Orders → OrderLines; Products → OrderLines; Calendar → Subscribers on StartDate, StopDate via USERELATIONSHIP) |
| Blank row | Unmatched keys (CustomerId 0, zips not in the census, null StartDate) map to the dimension's blank row |
| CALCULATE modifiers | `REMOVEFILTERS` (all / table / column), filter replacement, `KEEPFILTERS` intersection, `REMOVEFILTERS()` for full-population lookups |
| BLANK arithmetic | `None`; BLANK + x = x, `DIVIDE` by BLANK or 0 = BLANK, empty aggregations = BLANK, `+ 0` forces zero |
| Fixed Decimal | `decimal.Decimal`, 4 dp; Decimal ÷ integer rounded half away from zero to 4 dp (AOV, lookup predictions) |
| Time intelligence | Marked date table: a Calendar[Date] filter clears other Calendar filters; `DATEADD(-1, YEAR)` with month-end extension; PY window capped at the last order date |
| Ranking and ties | `TOPN` with explicit tie-breakers; AUC as Mann-Whitney with ties = ½; competition rank in Power Query |
| Text | Case-insensitive storage; empty string distinct from BLANK; `FORMAT` patterns used by the narrative measures |
"""),
    md("""
## Step 4 · Automated reconciliation

For each query the reconciler rebuilds the filter context, generates the grouping rows exactly as `SUMMARIZECOLUMNS`
would (cross join across tables, existing combinations within a table, blank row where it exists, all-blank rows
removed), evaluates every measure in Python and compares every cell.
"""),
    code("""
t0 = time.time()
cells, issues, timing = report.run_all()
print(f"\\nreconciled {len(cells):,} cells in {time.time() - t0:.0f}s")
"""),
    md("""
## Step 5 · Diagnose and remediate

Any failing cell would be classified as a **Python engine defect** (fix the replica) or a **DAX logic bug** (fix the
measure via TMDL with approval, refresh the references, rerun). The remediation log records every issue found while
building the validation, including the DAX bugs already fixed during Phase 1 testing.
"""),
    code("""
summary, by_query, coverage, by_folder = report.write_outputs(cells, issues, timing)
print(json.dumps(summary, indent=2))
"""),
    code("""
disc = pd.read_csv(HERE / "results" / "discrepancy_log.csv")
print("discrepancies:", len(disc), "| row-set issues:", len(issues))
pd.read_csv(HERE / "results" / "remediation_log.csv")
"""),
    md("""
## Step 6 · Scorecards and coverage
"""),
    code("""
by_query[["query", "cells", "passed", "failed", "row_issues", "pass_rate", "seconds"]]
"""),
    code("""
by_folder
"""),
    code("""
cov = coverage[["display_folder", "measure", "grains", "cells", "failed", "max_abs_diff", "status"]]
print("measures:", len(cov), "| PASS:", (cov["status"] == "PASS").sum(), "| NOT TESTED:", (cov["status"] == "NOT TESTED").sum())
cov.sort_values(["display_folder", "measure"]).reset_index(drop=True)
"""),
    md("""
## Conclusion

The summary above is the gate for Phase 2: **every measure in the model is covered by at least one reference grain,
every compared cell agrees within tolerance, and the Python row sets equal the DAX row sets.** The Python replica
(`daxval/`) is now the independent check for any future measure change: re-export the references, rerun this notebook.

Outputs in `results\\`: `summary.json`, `scorecard_by_query.csv`, `scorecard_by_measure.csv` (coverage),
`scorecard_by_folder.csv`, `discrepancy_log.csv`, `row_set_issues.csv`, `remediation_log.csv`, `cell_results.csv.gz`.
"""),
]


def build():
    nb = nbf.v4.new_notebook()
    nb["cells"] = cells
    nb["metadata"] = {"kernelspec": {"name": KERNEL, "display_name": "Python 3.12 (data mining)", "language": "python"},
                      "language_info": {"name": "python"}}
    nbf.write(nb, NB)
    return nb


def kernel_dir():
    d = HERE / ".kernel" / "kernels" / KERNEL
    d.mkdir(parents=True, exist_ok=True)
    (d / "kernel.json").write_text(json.dumps({
        "argv": [sys.executable, "-m", "ipykernel_launcher", "-f", "{connection_file}"],
        "display_name": "Python 3.12 (data mining)", "language": "python"}, indent=1), encoding="utf-8")
    return HERE / ".kernel"


def run():
    from nbclient import NotebookClient
    os.environ["JUPYTER_PATH"] = str(kernel_dir()) + os.pathsep + os.environ.get("JUPYTER_PATH", "")
    nb = nbf.read(NB, as_version=4)
    NotebookClient(nb, timeout=3600, kernel_name=KERNEL, resources={"metadata": {"path": str(HERE)}}).execute()
    nbf.write(nb, NB)


if __name__ == "__main__":
    build()
    if "--no-run" not in sys.argv:
        run()
    print("written", NB)
