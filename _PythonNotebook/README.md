# _PythonNotebook — data mining models in Python

Phase 3 of the Data Mining Models solution. Ten numbered notebooks reproduce and extend the 27 reference SQL patterns
(chapter 11, *Data Mining Models in SQL*) on the project's own offline data, test hypotheses H1-H11 against decision
rules written before the analysis, and export the results for Power BI.

## Notebooks

| # | Notebook | Techniques | Hypotheses |
|---|---|---|---|
| 01 | `01_data_preparation` | Analysis layers from `_Data\raw`; 13 figures reconciled to DAX; data dictionary | gate |
| 02 | `02_method_crosschecks` | Every statistic two ways and against Power BI (40 checks) | gate |
| 03 | `03_market_lookalike` | Penetration (T01-T02), raw vs z-score look-alikes (T03-T04), leave-one-out k-NN, prospects (T05), census segments (T06) | H1, H2 |
| 04 | `04_product_profiling` | Dominant group (T07), out-of-time classification matrix, κ (T08), BOOK vs not-BOOK (T09), volume gating | H3, H4 |
| 05 | `05_order_value_models` | Drift test (T12), eight lookups (T10-T11, T14), average value charts (T13), drift-adjusted bias | H5, H6 |
| 06 | `06_churn_lookup_models` | First-year stop lookups (T15-T16), gains/ROC (T17), DeLong AUC (T18), 3-attribute lookup with min cell (T19) | H7, H8 |
| 07 | `07_naive_bayes` | Odds and likelihood ratios (T22), independence test (T23), 4- and 5-attribute scoring (T24), recalibration (T25) | H9 |
| 08 | `08_robustness_benchmarks` | Cell sparsity (T20-T21), logistic / tree / gradient boosting benchmarks (T26), stability by market | H10 |
| 09 | `09_targeting_economics` | Lift, realised net value by depth, expected-value ordering, sensitivity, segment target list (T27) | H11 |
| 10 | `10_powerbi_exports` | `zip_analytics`, `segment_scores`, `model_results`, `hypothesis_results` + dictionary + manifest | gate |

Every technique notebook follows: Introduction & Hypotheses → Review → Methodology → Analysis → Conclusion
(hypothesis register) → Recommendations, with a data-caveats paragraph.

## Layout

| Path | Contents |
|---|---|
| `src\NN_*.py` | Notebook sources (`# %%` cells); `run_notebooks.py` turns them into executed `.ipynb` files |
| `dmlib\` | Shared library: `config` (paths, seed, palette, decision constants), `io` (layers, exports, manifests), `prep`, `stats` (bootstrap, DeLong, Mann-Kendall, κ, gains, calibration, Holm), `models` (lookup with min cell + fallback, Naive Bayes odds, k-NN), `viz` (palette, direct labels, clipping/overlap check), `report` (hypothesis register) |
| `_Data\` | Parquet analysis layers (git-ignored, rebuilt by notebook 01), `_manifest.csv`, `data_dictionary.csv`, `crosscheck_register.csv` |
| `outputs\` | CSV exports for Power BI, `data_dictionary.csv`, `_manifest.csv` (rows, SHA-256) |
| `images\` | Figures `NN_<name>.png` (checked automatically for clipped or overlapping text, then inspected by eye) |

## Run

```
py -3.12 _PythonNotebook\run_notebooks.py --clean     # delete layers, outputs and images; run 01-10 in fresh kernels
py -3.12 _PythonNotebook\run_notebooks.py 06 07       # selected notebooks
```

A notebook fails the run if any cell raises or writes to stderr (warnings count as failures). Notebooks execute in a
project-local Python 3.12 kernel (`.kernel\`, git-ignored); no global Jupyter configuration is changed. Full run:
about 10 minutes.

## Standards

* Data: only the offline extracts in `_Data\raw`, rebuilt with the Power Query rules validated in Phase 2.
* Design: model on 2004 starts, score on 2005 starts; order value trained Jan-Sep 2015, scored Jan-Sep 2016;
  profiling built before 2016, scored on 2016. Fixed seed 20261114.
* Statistics: effect sizes with every test, 1,000-replicate bootstrap or DeLong intervals, Holm for follow-ups,
  verdicts only against the pre-written decision rules.
* Figures: Okabe-Ito colour-blind-safe palette (corporate red only for alerts), one value axis, direct labels for up
  to four series, automatic clipping/overlap check.

## Deviations recorded

* The 9 `#N/A` product lines are excluded from profiling with FREEBIE (the reference excludes FREEBIE only).
* The exploratory five-attribute Naive Bayes uses Jeffreys smoothing ((stops + ½) / (n + 1)) because some fee values
  have one or two starts; the four-attribute model is unsmoothed, exactly as in the chapter and the DAX measures.
