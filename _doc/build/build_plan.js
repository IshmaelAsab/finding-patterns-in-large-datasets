// Generates the living Solution Plan (.docx) for the Data Mining Models solution.
// Run: node build_plan.js   (from _doc\build)  ->  ..\Solution_Plan_Data_Mining_Models.docx
const fs = require("fs");
const path = require("path");
const {
  Document, Packer, Paragraph, TextRun, Table, TableRow, TableCell, WidthType, ShadingType,
  AlignmentType, HeadingLevel, LevelFormat, BorderStyle, PageBreak, Header, Footer, PageNumber,
  TableOfContents, PageOrientation, VerticalAlign,
} = require("docx");

// ---------- Brand palette (corporate red theme, no brand names) ----------
const RED = "E60000", DARK = "4A4D4E", INK = "25282B", TEAL = "007C92", LIGHT = "F4F4F4", MID = "BEBEBE", WHITE = "FFFFFF";
const FONT = "Arial";
const VERSION = "1.0", ISSUED = "14 November 2026", STATUS = "Phase 7 complete — solution handed over, awaiting sponsor sign-off";

// ---------- helpers ----------
const C = [];
const W = 9360; // content width (DXA) for A4/Letter with 1" margins approx (Letter 12240-2*1440)
const runs = (t, o = {}) => {
  // supports **bold** inline markup
  const parts = String(t).split(/(\*\*[^*]+\*\*)/g).filter(Boolean);
  return parts.map(p => p.startsWith("**") ? new TextRun({ text: p.slice(2, -2), bold: true, font: FONT, ...o })
                                           : new TextRun({ text: p, font: FONT, ...o }));
};
const P = (t, o = {}) => new Paragraph({ children: runs(t, o.run || {}), spacing: { after: 120, line: 276 }, ...o.para });
const H1 = t => new Paragraph({ heading: HeadingLevel.HEADING_1, children: [new TextRun({ text: t, font: FONT })], pageBreakBefore: true });
const H2 = t => new Paragraph({ heading: HeadingLevel.HEADING_2, children: [new TextRun({ text: t, font: FONT })] });
const H3 = t => new Paragraph({ heading: HeadingLevel.HEADING_3, children: [new TextRun({ text: t, font: FONT })] });
const B = (t, lvl = 0) => C.push(new Paragraph({ numbering: { reference: "bul", level: lvl }, children: runs(t), spacing: { after: 60 } }));
const N = (t, ref = "num") => C.push(new Paragraph({ numbering: { reference: ref, level: 0 }, children: runs(t), spacing: { after: 60 } }));
const spacer = () => new Paragraph({ children: [], spacing: { after: 60 } });

const border = { style: BorderStyle.SINGLE, size: 4, color: MID };
const borders = { top: border, bottom: border, left: border, right: border };
function table(headers, rows, widths, opts = {}) {
  const total = widths.reduce((a, b) => a + b, 0);
  const hdr = new TableRow({
    tableHeader: true,
    children: headers.map((h, i) => new TableCell({
      borders, width: { size: widths[i], type: WidthType.DXA },
      shading: { fill: opts.headFill || RED, type: ShadingType.CLEAR, color: "auto" },
      margins: { top: 60, bottom: 60, left: 90, right: 90 }, verticalAlign: VerticalAlign.CENTER,
      children: [new Paragraph({ children: [new TextRun({ text: h, bold: true, color: WHITE, font: FONT, size: 18 })] })],
    })),
  });
  const body = rows.map((r, ri) => new TableRow({
    cantSplit: true,
    children: r.map((c, i) => {
      let fill = ri % 2 ? LIGHT : WHITE;
      let color;
      const s = String(c);
      if (opts.flag && i === opts.flag.col) {
        if (/^High|^Must/.test(s)) { fill = "FDE5E5"; }
        if (/^Medium|^Should/.test(s)) { fill = "E5F2F4"; }
      }
      return new TableCell({
        borders, width: { size: widths[i], type: WidthType.DXA },
        shading: { fill, type: ShadingType.CLEAR, color: "auto" },
        margins: { top: 50, bottom: 50, left: 90, right: 90 },
        children: s.split("\n").map(line => new Paragraph({ children: runs(line, { size: 17, color }) })),
      });
    }),
  }));
  return new Table({ width: { size: total, type: WidthType.DXA }, columnWidths: widths, rows: [hdr, ...body] });
}
const caption = t => new Paragraph({ children: [new TextRun({ text: t, italics: true, size: 16, color: DARK, font: FONT })], spacing: { before: 60, after: 200 } });
function callout(title, lines, fill = "FDE5E5", bar = RED) {
  return new Table({
    width: { size: W, type: WidthType.DXA }, columnWidths: [W],
    rows: [new TableRow({ children: [new TableCell({
      width: { size: W, type: WidthType.DXA },
      borders: { top: { style: BorderStyle.NONE, size: 0, color: "auto" }, bottom: { style: BorderStyle.NONE, size: 0, color: "auto" },
                 right: { style: BorderStyle.NONE, size: 0, color: "auto" }, left: { style: BorderStyle.SINGLE, size: 36, color: bar } },
      shading: { fill, type: ShadingType.CLEAR, color: "auto" },
      margins: { top: 120, bottom: 120, left: 200, right: 160 },
      children: [new Paragraph({ children: [new TextRun({ text: title, bold: true, color: bar, font: FONT })], spacing: { after: 80 } }),
                 ...lines.map(l => new Paragraph({ children: runs(l, { size: 19 }), spacing: { after: 60 } }))],
    })] })],
  });
}

// ---------- Phase 2 verified results (read from _DaxValidation/results) ----------
const RES = path.join(__dirname, "..", "..", "_DaxValidation", "results");
function readCsv(f) {
  const t = fs.readFileSync(path.join(RES, f), "utf8").trim().split(/\r?\n/);
  const h = t[0].split(",");
  return t.slice(1).map(l => { const v = l.split(","); const o = {}; h.forEach((k, i) => o[k] = v[i]); return o; });
}
const P2 = fs.existsSync(path.join(RES, "summary.json")) ? JSON.parse(fs.readFileSync(path.join(RES, "summary.json"), "utf8")) : null;
const P2Q = P2 ? readCsv("scorecard_by_query.csv") : [];
const P2F = P2 ? readCsv("scorecard_by_folder.csv") : [];
const fmtN = n => Number(n).toLocaleString("en-GB");
function parseCsv(text) {
  const rows = []; let row = [], f = "", q = false;
  for (let i = 0; i < text.length; i++) {
    const c = text[i];
    if (q) { if (c === '"' && text[i + 1] === '"') { f += '"'; i++; } else if (c === '"') q = false; else f += c; }
    else if (c === '"') q = true; else if (c === ",") { row.push(f); f = ""; }
    else if (c === "\n" || c === "\r") { if (c === "\r" && text[i + 1] === "\n") i++; row.push(f); rows.push(row); row = []; f = ""; }
    else f += c;
  }
  if (f.length || row.length) { row.push(f); rows.push(row); }
  const h = rows[0];
  return rows.slice(1).filter(r => r.length === h.length).map(r => Object.fromEntries(h.map((k, i) => [k, r[i]])));
}
const HYPF = path.join(__dirname, "..", "..", "_PythonNotebook", "outputs", "hypothesis_results.csv");
const P3H = fs.existsSync(HYPF) ? parseCsv(fs.readFileSync(HYPF, "utf8")) : [];

// =====================================================================
// CONTENT
// =====================================================================

// ---------- Title page ----------
C.push(new Paragraph({ children: [], spacing: { before: 1800 } }));
C.push(new Paragraph({ border: { bottom: { style: BorderStyle.SINGLE, size: 48, color: RED, space: 8 } }, children: [] }));
C.push(new Paragraph({ spacing: { before: 400, after: 200 }, children: [new TextRun({ text: "Finding Patterns in Large Datasets", font: FONT, size: 56, bold: true, color: INK })] }));
C.push(new Paragraph({ spacing: { after: 400 }, children: [new TextRun({ text: "Data Mining Models Solution — Review and Implementation Plan", font: FONT, size: 32, color: RED })] }));
C.push(P("Look-alike markets  ·  Profiling and lookup models  ·  Order-value prediction  ·  Churn-risk scoring  ·  Naive Bayes evidence models  ·  Targeting decisions", { run: { color: DARK, size: 22 } }));
C.push(new Paragraph({ children: [], spacing: { before: 1400 } }));
C.push(table(["Item", "Detail"], [
  ["Document type", "Living plan — single source of truth for scope, decisions, open questions and the phase delivery log"],
  ["Version / date", `v${VERSION} — ${ISSUED}`],
  ["Status", STATUS],
  ["Covers", "Steps 1–2 (review, audit, profiling, techniques catalogue, roadmap). Updated at the end of every phase."],
  ["Decision sought", "Approval of scope, hypotheses, techniques catalogue and roadmap; answers to the open questions in Section 8"],
], [2400, 6960]));

// ---------- Document control ----------
C.push(new Paragraph({ children: [new PageBreak()] }));
C.push(new Paragraph({ children: [new TextRun({ text: "Contents", font: FONT, size: 32, bold: true, color: RED })], spacing: { after: 200 } }));
C.push(new TableOfContents("Contents", { hyperlink: true, headingStyleRange: "1-2" }));
C.push(P("Right-click the table and choose Update Field (or press F9) in Word to refresh page numbers.", { run: { italics: true, size: 16, color: DARK } }));

C.push(H1("Plan at a Glance"));
C.push(callout("Decision this solution supports", [
  "Where should the business invest acquisition and retention effort, and how far can simple, explainable data-mining models be trusted to rank markets, products, orders and customers before committing budget?",
  "Every finding ends in an action: a list of look-alike markets to prospect, a product-to-market assignment, an order-value tier, a first-year churn-risk score with a contact cut-off, and a model choice backed by out-of-time evidence.",
]));
C.push(spacer());
C.push(table(["Dimension", "Plan"], [
  ["Business lines in the data", "(1) A multi-channel retail business: 192,983 orders, 286,017 order lines, £13.71M revenue, Oct-2009 to 20-Sep-2016. (2) A subscription (mobile) business: 5,068,035 subscribers, three markets, four channels, three rate plans, starts to Dec-2006."],
  ["Method family", "Data mining models in the reference chapter: look-alike / nearest-neighbour, profiling lookup models, numeric lookup models, binary-response lookup models, Naive Bayes; evaluated with confusion matrices, average-value charts, cumulative gains, ROC and AUC."],
  ["Pillars", "P1 Market Look-Alike · P2 Product Profiling · P3 Order-Value Prediction · P4 Churn-Risk Scoring · P5 Bayesian Evidence · P6 Model Robustness & Benchmarking · P7 Targeting Decision"],
  ["Deliverables", "Governed semantic model with _Measures; DAX validation in Python (100% pass at 1e-9); numbered Python notebooks; Python outputs integrated into Power BI; board-level report (corporate-red theme); master documentation and a decision-science walkthrough (.docx + .pdf)."],
  ["Constraints", "Strict phase gates with approval. Both the Power BI model and Python read only the offline extracts in _Data\\raw (no database connection). Backups before every model or report change. No brand names, logos or meta-references."],
  ["Status", P2 && P2.measures_in_model > 150 ? `Phases 0-6 approved and committed. Phase 7 (decision-science walkthrough and handover) complete: _doc\\Decision_Science_Walkthrough.docx and .pdf (41 pages, 63 figures: 38 single-visual screenshots, the header and KPI strip of every page, and the semantic model; plus a section on each dataset) and the repository README with the handover runbook; final checks passed (report 0 errors, model unchanged since validation, all manifest checksums match, DAX validation PASS). Awaiting sponsor sign-off. Phase 6 (documentation): master documentation _doc\\Data_Mining_Models_Solution_Documentation.docx and .pdf (75 pages, 31 figures, 79 tables, every field and list updated in Word, no broken references) generated from the saved model, validation results and Python outputs. Awaiting approval for Phase 7 (handover). Phase 5 (leadership report): 12 pages (10 navigable, 2 drill-through) and 155 visuals generated by _staging\\build_report.py on the CorporateRed theme; PBIR validation 0 errors, 0 warnings; every field checked against the model; every page reviewed in Power BI Desktop. Awaiting approval for Phase 6 (documentation). Before Phase 5: Phases 0-3 approved and committed. Phase 4 (integration) complete: 4 Python tables loaded through the PythonOutputFolder parameter, Zip Analytics related 1:1 (bidirectional) to ZipCensus and Segment Scores to Subscribers; 34 Python-fed measures added (184 in total); every integrated total reconciles to the Python outputs and all ${P2.measures_in_model} measures pass the DAX validation (${fmtN(P2.cells_compared)} cells). Awaiting approval for Phase 5 (leadership report).` : P3H.length ? `Phases 0-2 approved and committed. Phase 3 (Python analytics) complete: 10 notebooks executed top to bottom from a clean state; all 11 hypotheses tested against their pre-written rules (${P3H.filter(h => h.verdict === "Supported").length} supported, ${P3H.filter(h => h.verdict === "Partly supported").length} partly supported, ${P3H.filter(h => h.verdict === "Rejected").length} rejected); 4 Power BI exports ready. Awaiting approval for Phase 4 (integration).` : P2 ? `Phases 0-1 approved 14-Nov-2026. Phase 2 (DAX validation) complete: ${P2.measures_passed} of ${P2.measures_in_model} measures re-computed in Python from the offline data; ${fmtN(P2.cells_compared)} cells compared across ${P2.queries} reference queries, ${P2.cells_failed} failures, ${P2.row_set_issues} row-set differences (${P2.result}). Awaiting approval to start Phase 3 (Python analytics).` : "Phase 2 in progress."],
], [2400, 6960]));

// ======================= 1 SOLUTION OVERVIEW ==========================
C.push(H1("1. Solution Overview"));
C.push(H2("1.1 Introduction"));
C.push(P("Large transactional datasets hide patterns that are commercially useful but invisible in standard reporting: which markets resemble the best existing markets, which product family a neighbourhood prefers, which orders will be large, and which new subscribers will leave in their first year. This solution builds a set of transparent data-mining models for these questions, proves that they work on data they were not built on, and puts the results into a Power BI report that senior management can slice and act on."));
C.push(P("The analytic approach follows the data-mining-models reference material supplied with the project (27 SQL code patterns). Each pattern is re-implemented on this project's own data, extended with modern statistical rigour in Python (confidence intervals, calibration, benchmarks against machine-learning models), and translated into decision measures in Power BI."));
C.push(H2("1.2 Business problem"));
B("**Acquisition spend is not targeted.** Retail orders come from 15,579 zip codes, but household penetration varies widely and there is no method to find untapped markets that look like the best ones.");
B("**Merchandising is not localised.** Seven product groups sell very differently by geography (ARTWORK is 67% of revenue but BOOK is 40% of order lines); there is no tested rule for which group to promote where.");
B("**Order value is drifting.** Average order value rose from £34 (2009) to £113 (2016 YTD). Models calibrated on history under-predict; the business needs to know whether models still rank orders correctly.");
B("**First-year churn is expensive.** About 28% of 2004 subscriber starts stopped within 365 days. Retention budgets need a risk score and a defensible cut-off: whom to contact, at what cost, for what saved value.");
B("**Model trust.** Leaders need evidence that simple, explainable models are good enough — or where a more complex model is worth its cost.");
C.push(H2("1.3 Goal and objectives"));
C.push(P("**Goal:** a validated, explainable pattern-finding toolkit in Power BI and Python that ranks markets, products, orders and subscribers and converts the ranking into investment and retention decisions."));
N("Quantify household penetration by zip code and identify look-alike markets for the best zips using standardised nearest-neighbour models (P1).");
N("Build and test out-of-time profiling models that assign a dominant product group to each zip (multi-class and BOOK vs not-BOOK) (P2).");
N("Build numeric lookup models for order value, diagnose non-stationarity, and evaluate ranking with average-value (decile) charts (P3).");
N("Build first-year stop-risk models (lookup, multi-dimension, Naive Bayes), evaluated with gains, lift, ROC and AUC on a 2004-train / 2005-test design (P4–P5).");
N("Diagnose model robustness: lookup-cell sparsity, calibration, and benchmarks against logistic regression and tree-based models (P6).");
N("Convert scores into decisions: contact budget, break-even risk, value at stake and a ranked target list (P7).");
N("Prove every DAX measure equals an independent Python computation and document the solution end to end.");
C.push(H2("1.4 Hypotheses"));
C.push(P("Each hypothesis has a decision rule written before analysis. Outcomes will be recorded as Supported, Partly supported or Rejected. Thresholds were approved as written on 14-Nov-2026 (OQ-07)."));
const HYP = [
  ["H1", "P1", "Zip household penetration rises with affluence and education.", "Spearman ρ between penetration and median household income, and college share, in zips with ≥1,000 households. Supported if both ρ ≥ 0.30 (95% bootstrap CI excludes 0)."],
  ["H2", "P1", "Z-score nearest-neighbour (k=5) estimates penetration better than raw-distance neighbours and the global mean.", "Leave-one-out MAE. Supported if z-score kNN MAE is ≥10% below both baselines; Partly if below one."],
  ["H3", "P2", "The pre-2016 dominant product group of a zip predicts its 2016 dominant group better than always predicting the commonest group.", "Out-of-time accuracy and Cohen's κ. Supported if accuracy exceeds the majority baseline by ≥5 pts and κ ≥ 0.10."],
  ["H4", "P2", "Collapsing to BOOK vs not-BOOK gives a more useful classifier than seven classes.", "Balanced accuracy and κ, binary vs multi-class. Supported if binary balanced accuracy is higher by ≥5 pts."],
  ["H5", "P3", "Average order value is non-stationary (trending upward).", "Mann-Kendall trend test on annual and monthly AOV plus 2016/2015 ratio. Supported if p < 0.05 and ratio ≥ 1.10."],
  ["H6", "P3", "A behavioural lookup (Channel × PaymentType × Gender) ranks 2016 orders better than geographic lookups (State, Zip, Month × Zip).", "Spearman ρ between predicted and actual decile means, and top/bottom-decile ratio. Supported if best on both."],
  ["H7", "P4", "MonthlyFee is the strongest single-variable predictor of first-year stops.", "Out-of-time AUC (2005 starts) with DeLong 95% CI. Supported if highest AUC and CI separated from the next; Partly if highest but CIs overlap."],
  ["H8", "P4", "A three-dimension lookup (Market × Channel × RatePlan) beats the best single dimension.", "AUC gain ≥ 0.02 with a minimum-cell rule (n ≥ 500, else fallback). Rejected if gain < 0.01."],
  ["H9", "P5", "Naive Bayes over four attributes ranks as well as the multi-dimension lookup with far fewer parameters, despite violated independence.", "AUC difference ≤ 0.01 (non-inferior) and independence stress test (predicted vs actual cell rates); calibration ECE reported."],
  ["H10", "P6", "Simple explainable models are within practical distance of machine-learning benchmarks.", "AUC gap between best explainable model and gradient boosting ≤ 0.03 on the same out-of-time set."],
  ["H11", "P7", "Targeting the top-risk 20% of new subscribers captures at least 1.5× their share of first-year stoppers and pays back.", "Lift at 20% ≥ 1.5 and positive net value at the approved offer cost and save rate (What-if)."],
];
C.push(table(["ID", "Pillar", "Hypothesis", "Test and decision rule"], HYP, [600, 700, 3500, 4560]));
C.push(caption("Table 1 — Hypotheses register (decision rules fixed before analysis)"));

// ======================= 2 REVIEW ==========================
C.push(H1("2. Review"));
C.push(H2("2.1 Existing Power BI project audit"));
C.push(P("The open Power BI Desktop project (PBIReport.pbip) was connected live through the modelling service and its TMDL/PBIR files were read on disk. Live row counts were reconciled to the offline extracts."));
C.push(table(["Table", "Rows (live)", "Cols", "Role / observation", "Proposed action"], [
  ["Orders", "192,983", "11", "Order header: date, customer, campaign, zip, payment type, total", "Keep — core fact (P1, P3)"],
  ["OrderLines", "286,017", "8", "Line items with product, ship/bill dates, price", "Keep — fact (P2)"],
  ["Products", "4,040", "6", "Product group (8 groups + '#N/A'), full price", "Keep — dimension"],
  ["Customers", "189,559", "4", "Customer, household, gender (16,204 blank)", "Keep — drop FirstName (PII, unused)"],
  ["Campaigns", "239", "5", "Channel (13 values), discount, free-shipping flag", "Keep — dimension"],
  ["Subscribers", "5,068,035", "10", "Start/stop dates, stop type, tenure, market, channel, rate plan, fee", "Keep — core fact (P4–P7)"],
  ["ZipCensus", "32,989", "666", "Census demographics by zcta5", "Keep ~20 needed columns; remove the rest"],
  ["Calendar", "36,890", "27", "Date table 1950–2050, holidays; not related to anything", "Keep, relate and mark as date table"],
  ["ZipCounty (new)", "42,092", "12", "Zip to county, county population and land area (offline only today)", "Add (decision OQ-06); relate to Orders by zip"],
  ["LocalDateTable × 6 + template", "—", "8 each", "Auto date/time tables (hidden)", "Remove; turn off auto date/time"],
], [1500, 1000, 600, 3560, 2700]));
C.push(caption("Table 2 — Semantic model inventory"));
B("**Measures:** none (0). All KPIs must be built — there is nothing to retire.");
B("**Relationships (9):** 6 auto-date links and 3 auto-detected (Orders→Campaigns, OrderLines→Orders, OrderLines→Products). Missing: Orders→Customers, Orders→ZipCensus (ZipCode↔zcta5), Calendar to any date.");
B("**Sources:** every partition reads SQL Server (localhost, SQLBook). Decision OQ-03: repoint every partition to the offline TSV extracts through one folder parameter, so neither the model nor Python needs the database.");
B("**Report:** one blank page (\"Page 1\", 1920×1080) on the default base theme. It will be replaced by the generated report pages.");
B("**Not in the model:** ZipCounty (42,092 rows; to be added, OQ-06) and telecom_churn_model.csv (7,043 customers; excluded from the solution, OQ-02).");
C.push(H2("2.2 Offline data profile"));
C.push(table(["Check", "Result", "Implication"], [
  ["Row counts raw vs model", "All 9 extracts match the live model exactly (e.g. Subscribers 5,068,035).", "Offline data is a faithful copy; Python can reconcile to DAX."],
  ["_manifest.csv", "Lists only Calendar and Subscribers; extract script comment refers to an earlier solution.", "Regenerate manifest (rows, bytes, SHA-256) for all 9 files in Phase 1."],
  ["Order period", "4-Oct-2009 to 20-Sep-2016; 2016 is a partial year (15,497 orders).", "Year-on-year comparisons must use like-for-like periods or annualise."],
  ["Orders per customer", "Every real customer has exactly one order; 3,424 orders carry CustomerId 0 (anonymous).", "Repeat-purchase/CLV models are not viable; household and zip are the units of analysis."],
  ["Revenue mix", "ARTWORK 67% of revenue (56k lines); BOOK 40% of lines; FREEBIE 28,073 zero-value lines; 9 '#N/A' lines; 9,128 zero-value orders.", "Exclude FREEBIE/#N/A from profiling (as the reference does); flag zero-value orders."],
  ["Zip coverage", "15,579 order zips; 3,772 not found in census; 16,803 census zips have ≥1,000 households.", "Look-alike models run on matched zips with ≥1,000 households."],
  ["Average order value", "£34 (2009) → £52 → £51 → £68 → £75 → £71 → £86 (2015) → £113 (2016 YTD).", "Strong non-stationarity — central to P3 (H5)."],
  ["Subscriber stops", "Stop types: V 1,871,111; I 790,457; M 15,508; active 2,390,959.", "First-year stop = Tenure < 365 and StopType present (reference rule)."],
  ["Stop observation window", "No first-year stops recorded for starts before 2003; 2003 rate 19.1%, 2004 28.0%, 2005 26.6%, 2006 20.2% (censored).", "Stops are only observed from 2004 on (left truncation). Use 2004 train / 2005 test as in the reference; exclude 2006 starts from the target."],
  ["Subscriber anomalies", "Earliest start 1958; maximum tenure 53,002 days; 1 negative tenure; MonthlyFee 0–360 (32 values in 2004).", "Rule-based exclusions documented in notebook 01; fee banding for lookups."],
  ["Supplementary churn file", "7,043 customers, 26.5% churn; contract, tenure, services, payment method.", "Excluded from the solution (decision OQ-02)."],
], [2000, 4000, 3360]));
C.push(caption("Table 3 — Data profile and implications"));
C.push(H2("2.3 Reference material review"));
C.push(P("The reference folder holds one chapter-level resource in four formats (markdown commentary, notebook, workbook and web capture) covering 27 SQL code patterns on data mining models. Each pattern states a research question, the author's intent and the analytical techniques it enables. The patterns form five families, which become the pillars of this solution."));
C.push(table(["Patterns", "Family", "What the reference does", "How it applies here"], [
  ["CP1–CP4", "Look-alike models", "Household penetration by zip; tertiles; raw then z-score Euclidean distance to the best zip; 5-nearest-neighbour penetration estimate.", "Run on Orders + Customers + ZipCensus; parameterise the target zip; add leave-one-out validation and over/under-penetration flags."],
  ["CP5–CP7", "Profiling lookup models", "Most popular product group overall and by zip; pre-2016 lookup scored on 2016; confusion matrix; BOOK vs not-BOOK.", "Same rules (exclude FREEBIE); add precision/recall, κ and stability; feed a zip-level product recommendation."],
  ["CP8–CP12", "Numeric lookup models", "Prior-year average; one- and two-dimension lookups for order size; YoY drift; decile average-value charts.", "2015 → 2016 YTD with like-for-like months; quantify drift; compare lookup keys by ranking power."],
  ["CP13–CP22", "Binary-response lookup models", "First-year stop rate; lookups by Channel, Market, RatePlan, MonthlyFee, start month; gains; ROC; AUC; 3-D lookup; cell-size sparsity.", "Full reproduction on 1.11M 2004 and 1.29M 2005 starts; add DeLong CIs, minimum-cell fallback and calibration."],
  ["CP23–CP27", "Naive Bayes", "Stop odds and likelihoods by market; odds × likelihood reconstruction; two-attribute Naive Bayes; scoring with missing evidence; gains.", "Implement with missing evidence defaulting to 1 (as the text intends, not 0 as in the source script); compare with lookup and ML models."],
], [1000, 1500, 3400, 3460]));
C.push(caption("Table 4 — Reference patterns mapped to this project"));
C.push(H3("Corrections carried from the reference commentary"));
B("Only one ORDER BY per query (CP1); deterministic tie-breakers on NTILE/ROW_NUMBER (CP2, CP5).");
B("Exclude the target zip from its own neighbourhood (CP4); STDEV is the sample standard deviation.");
B("Shorthand names (subs, campaign, customer_id …) map to Subscribers, Campaigns, SubscriberId (CP11, CP15, CP22).");
B("Missing Naive Bayes evidence must default to 1, not 0, so an unseen category does not zero the score (CP26–27).");
B("Use NTILE(100) for percentiles to avoid a zero bucket (CP15).");
C.push(H2("2.4 Practical relevance"));
C.push(P("Lookup and Naive Bayes models remain widely used in marketing and retention because they are fast, auditable and easy to explain to the people who act on them. Their known weaknesses — sparse cells, violated independence, drift over time — are exactly what the robustness pillar measures. The value of this solution is less in any single model than in the discipline around it: out-of-time testing, ranking metrics that match how campaigns are run (top-decile capture), and a cost-based cut-off that turns a score into a budget decision."));

// ======================= 3 METHODOLOGY ==========================
C.push(H1("3. Methodology"));
C.push(H2("3.1 Pillars"));
C.push(table(["Pillar", "Business question", "Unit of analysis", "Data"], [
  ["P1 Market Look-Alike", "Which untapped markets look like our best markets?", "Zip code (≥1,000 households)", "Orders, Customers, ZipCensus"],
  ["P2 Product Profiling", "Which product group should we promote in each market?", "Zip code × product group", "Orders, OrderLines, Products"],
  ["P3 Order-Value Prediction", "Which orders and segments will be high value, and is value drifting?", "Order", "Orders, Campaigns, Customers"],
  ["P4 Churn-Risk Scoring", "Which new subscribers will stop within a year?", "Subscriber start", "Subscribers"],
  ["P5 Bayesian Evidence", "How much does each attribute change stop risk, and can evidence be combined cheaply?", "Subscriber start / segment", "Subscribers"],
  ["P6 Robustness & Benchmarking", "Can we trust the simple models; where would a complex model pay off?", "Model × segment", "All model outputs"],
  ["P7 Targeting Decision", "Whom do we contact, at what cut-off, for what return?", "Risk percentile", "Scores + What-if economics"],
], [2200, 3300, 1900, 1960]));
C.push(caption("Table 5 — Analytical pillars"));
C.push(H2("3.2 Analytics techniques catalogue"));
C.push(P("Tool: **Python** = computed in a notebook; **Power BI** = DAX-native; **Both** = computed in DAX and independently in Python, or computed in Python and surfaced in Power BI. Priority: High = core to a hypothesis or report page; Medium = strengthens evidence; Low = optional."));
const T = [
  ["T01", "P1", "Household penetration by zip", "Rank markets by share of households that ordered (CP1)", "Orders, Customers, ZipCensus", "Both", "High"],
  ["T02", "P1", "Penetration tertiles and bubble chart", "Separate strong, middle and weak markets visually (CP2)", "T01 + income, education", "Power BI", "High"],
  ["T03", "P1", "Raw-distance look-alike", "Show scale dominance of income in raw Euclidean distance (CP3)", "T01", "Python", "Medium"],
  ["T04", "P1", "Z-score look-alike and k-NN estimate", "Find the closest markets to a target zip; estimate penetration from 5 neighbours (CP4)", "T01 standardised", "Both", "High"],
  ["T05", "P1", "Over/under-penetration anomalies", "Observed vs neighbour-implied penetration → prospect list", "T04", "Python → Power BI", "High"],
  ["T06", "P1", "Market clustering (k-means on census profile)", "Segment markets for planning beyond one target zip (extension)", "ZipCensus subset", "Python", "Medium"],
  ["T07", "P2", "Dominant product group by zip", "Profiling lookup; category concentration (CP5)", "Orders, OrderLines, Products", "Both", "High"],
  ["T08", "P2", "Out-of-time profiling classifier", "Pre-2016 lookup scored on 2016; confusion matrix, accuracy, κ (CP6)", "T07 by period", "Both", "High"],
  ["T09", "P2", "Binary BOOK vs not-BOOK classifier", "Simpler, actionable target (CP7)", "T08", "Both", "Medium"],
  ["T10", "P3", "Baseline and one-dimension order-value lookup", "Prior-year average with default fallback (CP8)", "Orders", "Both", "High"],
  ["T11", "P3", "Lookup dimension screening", "State, Zip, Channel, Month, PaymentType compared (CP9)", "Orders, Campaigns", "Python", "High"],
  ["T12", "P3", "Non-stationarity diagnosis", "YoY AOV growth, Mann-Kendall trend, rolling mean (CP10)", "Orders", "Both", "High"],
  ["T13", "P3", "Average-value (decile) chart", "Ranking quality vs calibration of numeric models (CP11)", "Scored 2016 orders", "Both", "High"],
  ["T14", "P3", "Behavioural multi-dimension lookup", "Channel × PaymentType × Gender with fallback (CP12)", "Orders, Campaigns, Customers", "Python", "Medium"],
  ["T15", "P4", "First-year stop rate and period stability", "Point estimate; 2004 vs 2005 comparison (CP13)", "Subscribers", "Both", "High"],
  ["T16", "P4", "One-dimension stop lookups", "Channel, Market, RatePlan, MonthlyFee, start month (CP14)", "Subscribers", "Both", "High"],
  ["T17", "P4", "Cumulative gains and lift", "Stoppers captured by percentile; in-sample vs out-of-time (CP15–17)", "Scored 2005 starts", "Both", "High"],
  ["T18", "P4", "ROC and AUC with confidence intervals", "Model ranking; DeLong / bootstrap CIs (CP18–19)", "Scored 2005 starts", "Python → Power BI", "High"],
  ["T19", "P4", "Three-dimension lookup with minimum-cell fallback", "Interaction-aware lookup (CP20)", "Subscribers", "Python", "High"],
  ["T20", "P6", "Lookup-cell sparsity diagnostics", "Cumulative share of cells and subscribers by cell size (CP21)", "Subscribers 2004", "Both", "Medium"],
  ["T21", "P6", "Pareto of largest cells", "Concentration risk in the lookup (CP22)", "T20", "Power BI", "Low"],
  ["T22", "P5", "Odds and likelihood tables", "Stop probability, odds, likelihood ratio by segment (CP23–24)", "Subscribers 2004", "Both", "High"],
  ["T23", "P5", "Two-attribute Naive Bayes with independence stress test", "Predicted vs actual cell rates; residual heat map (CP25)", "T22", "Python → Power BI", "High"],
  ["T24", "P5", "Multi-attribute Naive Bayes scoring", "Four attributes; unseen categories default to 1; gains (CP26–27)", "Subscribers 2004/2005", "Python → Power BI", "High"],
  ["T25", "P6", "Calibration and recalibration", "Reliability curves, Brier score, ECE; isotonic/Platt recalibration", "All stop scores", "Python", "Medium"],
  ["T26", "P6", "Machine-learning benchmarks", "Logistic regression, decision tree, gradient boosting on the same split", "Subscribers (sampled for fitting)", "Python", "Medium"],
  ["T27", "P7", "Targeting economics", "Contact %, offer cost, save rate, value at stake, break-even risk", "Scores + What-if parameters", "Both", "High"],
  ["T28", "All", "Data quality and reconciliation", "Row counts, totals, exclusions, manifest checksums", "All extracts", "Both", "High"],
];
C.push(table(["ID", "Pillar", "Technique", "Purpose", "Data needed", "Tool", "Priority"], T, [520, 700, 1860, 2600, 1640, 1140, 900], { flag: { col: 6 } }));
C.push(caption("Table 6 — Analytics techniques catalogue (T01–T28)"));
C.push(H2("3.3 How each analysis is run"));
C.push(table(["Standard", "Rule applied"], [
  ["Out-of-time validation", "Models are built on one period and scored on a later one, as in the reference: orders before 2016 → 2016 (profiling); Jan–Sep 2015 → Jan–Sep 2016 like-for-like (order value; full-year 2015 shown for reference); 2004 starts → 2005 starts (stops)."],
  ["Target definition", "First-year stop = Tenure < 365 days and StopType not blank. 2006 starts are excluded from the target (incomplete year)."],
  ["Minimum cell size", "Lookup cells with fewer than 500 training rows fall back to the next coarser level, then the overall rate (approved, OQ-08)."],
  ["Ranking metrics", "Cumulative gains, lift at 10/20/30%, ROC and AUC with DeLong 95% CI; average-value charts for numeric targets."],
  ["Calibration", "Predicted vs actual by decile, Brier score, expected calibration error; overall predicted vs actual rate."],
  ["Effect sizes", "Every test reports an effect size (ρ, κ, AUC difference, lift, Cramér's V). With millions of rows, significance alone never decides an outcome."],
  ["Multiple testing", "Holm correction across follow-up comparisons within a hypothesis."],
  ["Independent cross-checks", "Key statistics computed two ways (e.g. AUC from row-level ranks and from the ROC integral; Naive Bayes from odds × likelihood and from direct conditional rates)."],
  ["Reproducibility", "Fixed random seed; shared library functions; notebooks run top to bottom in a fresh process."],
], [2300, 7060]));
C.push(caption("Table 7 — Analytical standards"));

// ======================= 4 ANALYSIS & INSIGHTS ==========================
C.push(H1("4. Analysis & Insights — Proposed Report"));
C.push(H2("4.1 Page standard"));
B("Canvas 1280 × 720. Red header band with page title and the business question the page answers.");
B("Left page navigator; global slicers (period, market/channel or state) and a computed headline card that states the insight in a sentence.");
B("KPI card row (3–5 cards) then 4–6 core visuals; method footer and data-as-of card.");
B("Colour: red for alerts and the headline band only; teal for favourable; colour-blind-safe series palette; one value axis per chart.");
B("Drill-through pages for Zip profile and Subscriber segment; glossary page last.");
C.push(H2("4.2 Proposed pages and walkthroughs"));
const PAGES = [
  ["1 Executive Summary", "What patterns matter and what should we do?", "Headline sentence; KPIs: revenue, orders, AOV trend, first-year stop rate, best model AUC, value at stake; model leaderboard; top 5 actions", "All"],
  ["2 Data & Quality", "Can we trust the data?", "Row-count reconciliation; exclusions waterfall; coverage of zips/census; stop observation window", "T28"],
  ["3 Market Look-Alike", "Which untapped markets resemble our best?", "Penetration vs income bubble (tertile colour); target-zip selector; 10 nearest neighbours table; over/under-penetration map/list", "T01–T06"],
  ["4 Product Profiling", "What should we promote where?", "Dominant group share; confusion-matrix heat map; precision/recall by group; binary vs multi-class comparison", "T07–T09"],
  ["5 Order-Value Models", "Can we predict high-value orders when value is drifting?", "AOV by year with YoY %; dimension screening bar; decile average-value chart (predicted vs actual)", "T10–T14"],
  ["6 Churn Lookup Models", "Who leaves in year one, and which attribute tells us?", "Stop rate by market/channel/plan/fee band; cumulative gains curves; ROC; AUC leaderboard with CIs", "T15–T19"],
  ["7 Bayesian Evidence", "How does each attribute shift the odds?", "Odds and likelihood ratio bars; Naive Bayes predicted vs actual by cell; residual heat map", "T22–T24"],
  ["8 Model Robustness", "Are the models stable and well calibrated?", "Cell-size cumulative distribution; Pareto of cells; calibration curves; benchmark vs ML", "T20–T21, T25–T26"],
  ["9 Retention Targeting", "How many should we contact, and what is it worth?", "What-if: contact %, offer cost, save rate, subscriber value; lift and net value curve; break-even risk; target list", "T27"],
  ["10 Zip Profile (drill-through)", "Everything about one market", "Census profile; penetration; neighbours; product mix; order value", "P1–P3"],
  ["11 Segment Profile (drill-through)", "Everything about one subscriber segment", "Stop rate, odds, NB score, size, model agreement", "P4–P5"],
  ["12 Glossary & Method", "How to read the report", "Definitions, decision rules, data caveats", "—"],
];
C.push(table(["Page", "Business question", "Layout / core visuals", "Techniques"], PAGES, [2000, 2400, 3660, 1300]));
C.push(caption("Table 8 — Proposed report pages"));
C.push(H3("Example walkthrough — Retention Targeting"));
C.push(P("A retention manager sets the offer cost, the expected save rate and the value of a retained subscriber with What-if sliders. The page shows, for every contact depth from 5% to 50% of new starts, how many first-year stoppers the chosen model would reach, the cost of the programme and the net value. The headline card states the depth that maximises net value and the break-even risk; the table lists the segments to contact first. The decision informed: the size and target of the next retention campaign."));
C.push(H3("Example walkthrough — Market Look-Alike"));
C.push(P("A growth lead picks a high-performing zip. The page returns its nearest census look-alikes, their current penetration and the penetration their neighbours imply. Markets well below their implied level are flagged as prospects. The decision informed: where to place the next acquisition budget."));

// ======================= 5 FINDINGS ==========================
C.push(H1("5. Findings & Conclusion — Expected Outcomes"));
C.push(P("Findings will be rewritten with verified results as each phase completes. The expected outcomes below are what the plan is designed to prove or disprove."));
C.push(table(["Outcome", "Success test", "Decision it informs"], [
  ["Ranked prospect list of under-penetrated look-alike markets", "H1–H2 supported; list reproducible from Power BI slicer", "Geographic acquisition budget"],
  ["Zip-level product-group recommendation with known accuracy", "H3/H4 verdicts with κ and confusion matrix", "Localised merchandising and promotions"],
  ["Evidence on order-value drift and best ranking dimensions", "H5–H6 verdicts; decile chart monotonic for chosen model", "Premium offer and pricing focus; when to recalibrate"],
  ["Out-of-time stop-risk models with AUC leaderboard", "H7–H9 verdicts with CIs", "Which model to deploy for retention scoring"],
  ["Benchmark of simple vs complex models", "H10 verdict", "Whether to invest in more complex modelling"],
  ["Cost-based contact cut-off and value at stake", "H11 verdict; net value curve in Power BI", "Retention campaign size and budget"],
  ["Every DAX measure validated in Python", "100% pass at 1e-9 tolerance", "Board can rely on the numbers"],
], [3300, 3100, 2960]));
C.push(caption("Table 9 — Expected outcomes and success tests"));
C.push(H2("5.1 Early evidence from Phase 1 (provisional)"));
C.push(P("The DAX measures built in Phase 1 already reproduce the reference models on this data. These figures are provisional: they will be independently re-computed in Python (Phase 2) and tested formally with confidence intervals and decision rules (Phase 3) before any hypothesis verdict is recorded."));
C.push(table(["Area", "Phase 1 DAX result", "Early read", "Hypothesis"], [
  ["Look-alike", "Zip 10021 has the highest penetration (8.19%) among 10,170 look-alike zips; its 5 nearest z-score neighbours average 2.79%.", "Same seed zip as the reference; strong market stands well above its look-alikes.", "H1, H2"],
  ["Profiling", "Pre-2016 lookup matches the 2016 dominant group in 37.4% of 4,727 zips vs a 40.3% majority baseline; kappa 0.05. BOOK vs Not-BOOK accuracy 55.4%.", "The multi-class lookup does not beat the baseline: likely a rejection, which is itself a finding.", "H3, H4"],
  ["Order value", "AOV Jan-Sep 2016 £113.19 vs £87.05 Jan-Sep 2015 (+30.0%). All eight lookups under-predict 2016 by 19-23%.", "Strong drift; models must be judged on ranking, not level.", "H5, H6"],
  ["Churn lookups", "Out-of-time AUC (2005 starts): MonthlyFee 0.599, Market 0.563, Channel 0.547, RatePlan 0.533, Start Month 0.511.", "Matches the reference ranking: MonthlyFee strongest, start month near random.", "H7"],
  ["Naive Bayes", "Market x Channel independence holds in most cells; largest residual Gotham-Chain +11.8 points.", "Interactions are concentrated in a few cells.", "H9"],
  ["Robustness", "228 Market x Channel x Fee cells (2004); 110 below 500 starts but holding only 1.5% of starts; largest cell 15.0%.", "Sparse cells are many but small; fallback rule will affect few subscribers.", "H8"],
  ["Targeting", "At 20% contact the MonthlyFee lookup reaches 96,109 stoppers (1.40x random). Break-even stop risk 19.8% at £20 offer, 20% save, 12 x fee.", "Base rate (26.6%) is above break-even, so even broad contact pays at default economics.", "H11"],
], [1300, 3700, 3000, 1360]));
C.push(caption("Table 9a — Provisional Phase 1 results (to be validated)"));
if (P2) {
  C.push(H2("5.2 Phase 2 verification: DAX measures re-computed in Python"));
  C.push(P(`Every measure in the model was re-implemented in Python (_DaxValidation\\daxval\\dax_engine.py) from the offline extracts and reconciled cell by cell against ${P2.queries} reference queries exported from the model (tolerance ${P2.tolerance}). Result: **${P2.result}**: ${P2.measures_passed} of ${P2.measures_in_model} measures pass, ${fmtN(P2.cells_compared)} cells compared, ${P2.cells_failed} discrepancies, ${P2.row_set_issues} row-set differences; largest absolute difference ${Number(P2.max_abs_diff).toExponential(2)}.`));
  C.push(table(["Reference query", "Cells", "Passed", "Failed", "Row issues"],
    P2Q.map(r => [r.query, fmtN(r.cells), fmtN(r.passed), r.failed, r.row_issues]), [4160, 1300, 1300, 1300, 1300]));
  C.push(caption("Table 9b \u2014 Phase 2 reconciliation scorecard by reference query"));
  C.push(table(["Display folder", "Measures", "Passed", "Cells compared"],
    P2F.map(r => [r.display_folder, r.measures, r.passed, fmtN(r.cells)]), [4160, 1700, 1700, 1800]));
  C.push(caption("Table 9c \u2014 Measure coverage by display folder"));
  C.push(P("Cells above the 1e-9 absolute bound are all sums of large money values (from £11.8M to the £3.3bn grand total of the generic Result Value measure) whose relative difference is at most 1.5e-15, i.e. a few units in the last place of a double from summation order. They pass on the relative rule (1e-12), which exists because such magnitudes cannot be held to 1e-9 absolute in floating point."));
  C.push(P("Issues found and resolved while building the validation were all on the Python side (VertiPaq case-insensitive text, bcp NUL markers for SQL empty strings, NaN for unmatched keys, BLANK vs empty text in the export); the three DAX logic issues had already been fixed during Phase 1 testing. Full logs: _DaxValidation\\results\\remediation_log.csv and discrepancy_log.csv."));
}
if (P3H.length) {
  C.push(H2("5.3 Phase 3 verdicts: hypotheses tested in Python"));
  C.push(P("Each hypothesis was judged only against the decision rule written in Table 1 before the analysis. Evidence is out of time where a model is involved (2004 \u2192 2005 starts; Jan-Sep 2015 \u2192 Jan-Sep 2016 orders; pre-2016 \u2192 2016 profiles)."));
  C.push(table(["ID", "Hypothesis", "Evidence", "Verdict"], P3H.map(h => [h.id, h.hypothesis, h.evidence, h.verdict]), [600, 2900, 4560, 1300], { flag: { col: 3 } }));
  C.push(caption("Table 9d \u2014 Hypothesis register (from _PythonNotebook\\outputs\\hypothesis_results.csv)"));
  C.push(H3("What the verdicts mean for decisions"));
  B("**Grow where look-alikes already convert (H1, H2).** Penetration tracks education (\u03c1 0.62) and income (\u03c1 0.43); z-score neighbours estimate a market\u2019s potential 28% more accurately than the average, and 548 look-alike zips (5.4%) are prospects holding 32,356 additional households at look-alike penetration.");
  B("**Do not localise promotions by zip (H3 rejected).** The pre-2016 dominant group is a worse guide to 2016 than always promoting BOOK; the binary version passes its rule but is barely above chance (see OQ-13).");
  B("**Rank orders by behaviour, re-level for drift (H5, H6).** AOV rises about \u00a38 a year (+30% like-for-like); every lookup under-predicts by ~20%, but the campaign channel \u00d7 payment \u00d7 gender key ranks orders 3.8\u00d7 top-to-bottom.");
  B("**Score new subscribers on fee, combine with Naive Bayes (H7-H10).** Monthly fee is the strongest single attribute; Naive Bayes with fee matches machine learning (AUC 0.617 vs 0.612-0.619) with an auditable model; the pre-specified rate-plan lookup did not add value (H8 rejected).");
  B("**Contact about 40% of new starts ranked by expected value (H11 partly supported).** Lift at 20% is 1.48\u00d7 (just under 1.5) but the programme pays at every depth up to 100%; the best plan is worth about \u00a311.8M realised on 2005 starts at the approved economics, and depends heavily on the untested save rate.");
}
C.push(H2("5.4 Strategic summary"));
C.push(P("The solution gives leadership three things: a ranked list of where to grow, a ranked list of whom to keep, and evidence of how much to trust each ranking. It is deliberately explainable: every score can be traced to a lookup cell or an odds ratio a manager can read."));

// ======================= 6 TECHNICAL SPEC ==========================
C.push(H1("6. Technical Specification"));
C.push(H2("6.1 Model changes (Phase 1, subject to approval)"));
C.push(table(["Change", "Detail"], [
  ["Remove", "6 LocalDateTable tables and the template; auto date/time off; ~646 unused ZipCensus columns; Customers[FirstName]; blank report page (all approved, OQ-05)."],
  ["Data source", "Repoint all partitions from SQL Server to _Data\\raw\\*.tsv through a DataFolder parameter (UTF-8, tab-delimited, explicit culture typing). Add ZipCounty from the same folder (approved, OQ-03 and OQ-06)."],
  ["Relationships", "Orders[CustomerId] → Customers[CustomerId] (many-to-one); Orders[ZipCode] → ZipCensus[zcta5] (many-to-one, via cleaned key); Orders[ZipCode] → ZipCounty[ZipCode] (many-to-one); Calendar[Date] → Orders[OrderDate] (active), → Subscribers[StartDate] (active), → Subscribers[StopDate] (inactive, USERELATIONSHIP)."],
  ["Power Query columns", "Subscribers: StartYear, StartMonth, Is1YrStop, ModelSet (Train 2004 / Test 2005 / Other), FeeBand + FeeBandSort, TenureValid flag. Orders: OrderYear, OrderMonth, IsLikeForLike2016. Products: IsProfiled (excludes FREEBIE, #N/A). Sort keys created in Power Query, never DAX."],
  ["Helper tables", "_Measures; Pillars (P1–P7 order); Model Selector (field parameter); Decile (1–10); Percentile (1–100); What-if: Contact %, Offer Cost, Save Rate, Subscriber Value; KPI Order."],
  ["Python tables (Phase 4)", "Zip Analytics (1 row per zip: penetration, tertile, neighbours, implied penetration, flag, dominant group); Subscriber Segment Scores (1 row per Market × Channel × RatePlan × FeeBand × StartMonth: model scores); Model Results (long: result_set, item, series, value, sort orders); Hypothesis Results."],
], [2000, 7360]));
C.push(caption("Table 10 — Proposed model changes"));
C.push(H3("As built in Phase 1 (14-Nov-2026)"));
C.push(table(["Item", "As built"], [
  ["Backup", "_backup\\phase1_before_20261114 (SemanticModel and Report definitions) and a zip of the same."],
  ["Source", "Every table reads _Data\\raw\\*.tsv through the DataFolder parameter and the shared fnLoadTsv function (empty field = null, bcp NUL marker = empty text, en-US typing). Row counts and revenue reconcile exactly to the original SQL-sourced model."],
  ["Staging queries", "stgCensus, stgOrderKeys, stgCustomerKeys, stgZipHouseholds: one file per query so ZipCensus only combines staging results (Power Query formula firewall)."],
  ["Tables", "9 data tables (Calendar, Campaigns, Customers, OrderLines, Orders, Products, Subscribers, ZipCensus, ZipCounty) and 11 helper tables (_Measures, Pillars, Contact %, Offer Cost, Save Rate, Value Months, Target Zip, Predicted Group, Actual Group, Churn Lookup Key, Order Lookup Key)."],
  ["Removed", "6 auto date tables and the template (auto date/time off); 644 of 666 ZipCensus columns (22 kept, including MedianHValue for clustering); Customers[FirstName]; 14 unused Calendar weekday-count and holiday-flag columns."],
  ["Power Query columns", "Orders: OrderYear, OrderMonth, IsJanSep, IsZeroValue. Products: IsProfiled. Subscribers: StartYear, StartMonth, Is1YrStop, ModelSet(+Sort), FeeBand(+Sort), TenureValid. ZipCensus: IsEligible and static look-alike columns LA Households, Is Look-Alike Set, LA Penetration, LA Rank, LA Tertile, LA Income Z, LA College Z. Calendar: Year Month, YearMonthKey."],
  ["Relationships", "9 single-direction: OrderLines to Orders and Products; Orders to Campaigns, Customers, ZipCensus, ZipCounty and Calendar; Subscribers StartDate to Calendar (active) and StopDate to Calendar (inactive). Calendar marked as date table."],
  ["Measures", "150 in _Measures, each with description, format string and numbered folder. Folder 09 Statistics is reserved for Python-fed statistics in Phase 4."],
  ["Deferred to Phase 4", "Decile, Percentile, Model Selector and KPI Order helper tables: they only make sense once Python outputs (scored deciles, model results) are integrated."],
  ["Catalogue", "_staging\\extract_tmdl_catalog.py parses the saved TMDL into _staging\\catalog (measures, columns, tables, relationships). _Data\\build_manifest.py rebuilt the manifest for all 9 extracts."],
], [2000, 7360]));
C.push(caption("Table 10a — Model as built in Phase 1"));
C.push(H3("Added in Phase 4: Python results in the model (14-Nov-2026)"));
C.push(table(["Item", "As built"], [
  ["Backup", "_backup\\phase4_before_20261114 (folder and zip)."],
  ["Source", "PythonOutputFolder parameter + fnLoadCsv (comma, quoted fields, UTF-8, en-US typing) reading _PythonNotebook\\outputs; only the four new tables were refreshed."],
  ["Tables", "Zip Analytics (10,170 look-alike zips: tier, implied penetration, prospect flag, households at stake, census segment, profiling result); Segment Scores (84 retention segments: calibrated risk, expected and realised net value, contact flag, priority); Model Results (1,362 plotted points in 11 result sets, long form); Hypothesis Results (H1-H11). Sort orders come from the CSVs via Power Query, not DAX."],
  ["Relationships", "Zip Analytics[ZipCode] 1:1 ZipCensus[zcta5], both directions (zip slicers filter orders, census slicers filter zip results); Subscribers[SegmentKey] many-to-one Segment Scores[SegmentKey], single direction. SegmentKey is a DAX calculated column (Market|Channel|RatePlan|FeeBand) used only as a relationship key, so the 5M-row Subscribers table did not need reloading. Model Results and Hypothesis Results are disconnected."],
  ["Measures", "34 new: 09 Statistics (hypothesis counts, verdict and colour, model AUC with CI, best model, generic Result Value measures in number / % / \u00a3), 12 Python Integration (prospects, households at stake, observed vs implied penetration, segments to contact, contact share, expected and realised net value, weighted risk), 01 Narrative (prospects, retention plan, hypotheses headlines)."],
  ["Reconciliation", "548 prospect zips and 32,356 households at stake; 84 segments with 1,292,819 2005 starts; contact segments 504,192 starts, realised \u00a312,322,164; 1,362 result rows; 11 hypotheses (8 / 1 / 2): all equal to the Python outputs. Selecting contact segments filters Subscribers to exactly 504,192 2005 starts (37.2% stop rate vs 19.8%)."],
  ["Validation", "DAX validation extended: pipeline loads the CSVs with the fnLoadCsv rules; engine models the 1:1 bidirectional and segment relationships and all 34 measures; 6 new reference queries (q21-q26)."],
], [2000, 7360]));
C.push(caption("Table 10b \u2014 Phase 4 integration as built"));
C.push(H3("Added in Phase 5: leadership report (14-Nov-2026)"));
C.push(table(["Item", "As built"], [
  ["Backup", "_backup\\phase5_before_20261114 (report folder, .pbip and zip)."],
  ["Generator", "_staging\\build_report.py writes every page and visual from code into _staging\\stage, checks every field against the TMDL catalogue, then installs into PBIReport.Report (--install with Desktop closed, or --install --live followed by a Desktop reload). Visual names derive from page + slot, so rebuilding replaces visuals instead of duplicating them."],
  ["Theme", "CorporateRed-<hash>.json registered under RegisteredResources: red #E60000 header band and navigator, dark greys, teal #007C92 for positive values, red last in the data palette (alerts only); light grey canvas, white rounded visuals, no axis titles."],
  ["Page standard", "1280 x 720, fit to page. Red header with title, business question and a data-as-of pill; page navigator (drill-through pages hidden); slicers plus a headline that wraps (text measure bound to a shape, or a sentence generated from the Python outputs where no headline measure exists); KPI card row with short labels; 3-4 core visuals; method footer."],
  ["Pages", "Executive Summary; Data & Quality; Market Look-Alike; Product Profiling; Order-Value Models; Churn Lookup Models; Bayesian Evidence; Model Robustness; Retention Targeting; Zip Profile (drill-through on ZipCensus[zcta5]); Segment Profile (drill-through on Segment Scores[SegmentKey]); Glossary & Method. The blank 'Page 1' was removed."],
  ["Interactions", "Lookup-key slicers do not filter the key-comparison charts (each key keeps its own bar). What-if slicers open on the approved defaults (20% contact, \u00a320 offer, 20% save, 12 months) and the target-zip slicer on 10021, so the visuals match the headline measures."],
  ["Python visuals", "Model Results visuals carry visual-level filters on Result Set (and Series) and use the CSV sort orders; series colours are fixed per series. Gains and net-value curves are shown at 5-point steps; the hypothesis register colours each verdict with the Verdict Colour measure."],
  ["Review fixes", "Four Desktop review rounds: subtitles removed, hidden pages kept out of the navigator, forced-first slicer selections replaced by defaults, scrolling axes replaced (seasonal month chart, column layouts, wider gains curve), totals removed from list tables, headline wrapping, look-alike-only scatter and neighbour list, register column widths."],
], [2000, 7360]));
C.push(caption("Table 10c \u2014 Phase 5 leadership report as built"));
C.push(H3("Added in Phase 6: master documentation (14-Nov-2026)"));
C.push(table(["Item", "As built"], [
  ["Generators", "_doc\\build: build_master_content.py (facts from the TMDL catalogue, the q00 grand totals exported from the model, validation results, Python outputs and manifests), make_diagrams.py (architecture and data-model diagrams), build_master.js (document), finalize_master.ps1 (Word updates every field and list, exports the PDF with heading bookmarks)."],
  ["Contents", "Executive summary; 1 executive overview; 2 literature and methodology review; 3 architecture and data model with lineage and the validation scorecard; 4 report walkthrough (question, screenshot, how to read, insight, board interpretation for all 12 pages, with page cross-references); 5 Python analytics with 18 notebook figures and verdicts; 6 recommendations and action plan; 7 operations, change management, reconciliation controls and limitations; appendices A-F (184-measure dictionary with DAX, column dictionary, hypothesis register, Python data dictionary, manifests with SHA-256, glossary)."],
  ["Screenshots", "Captured from Power BI Desktop at 2x; drill-through pages shown for zip 10021 and segment Gotham|Chain|Top|\u00a3100+ through a documentation-only build option (build_report.py --doc-context), then reverted."],
  ["Report fixes found while documenting", "Retention Targeting gained a scoring-key slicer preset to MonthlyFee (the page had fallen back to the Channel lookup because slicers are page-scoped; lift at 20% is now 1.40x instead of 1.12x); the Market Look-Alike footer now cites notebook 03. No model logic changed."],
  ["Checks", "Every number in the narrative cross-checked against the outputs (one error corrected: households at stake 32,356); captions use SEQ fields; contents, figure and table lists and page references updated; 0 broken references; pages rendered and reviewed."],
], [2000, 7360]));
C.push(caption("Table 10d \u2014 Phase 6 documentation as built"));
C.push(H3("Added in Phase 7: decision-science walkthrough and handover (14-Nov-2026)"));
C.push(table(["Item", "As built"], [
  ["Walkthrough", "_doc\\Decision_Science_Walkthrough.docx and .pdf for senior management: decisions at a glance (decision, owner, page, metric); 1 solution overview; 2 review and practical relevance; 3 methodology, from score to decision, the semantic model and one section per dataset (size, coverage, quality notes, sample rows); 4 every report page with its header, KPI row and each chart enlarged with what it shows, what it tells us and the decision lever; 5 expected business impact, strategic decisions and risks."],
  ["Single-visual images", "_doc\\build\\crop_visuals.py crops 38 visuals plus the header and KPI strip of every page from the 2x page captures, using each visual's position in the PBIR definition (_doc\\images\\visuals, with an index)."],
  ["Handover", "Repository README rewritten: deliverables, folder map, requirements, handover runbook (refresh data, model, Python results, re-validation, model and report changes, document rebuild) and gotchas."],
  ["Final checks", "PBIR validation 0 errors and field check OK; semantic model unchanged since the validated Phase 4 model apart from Desktop's linguistic (Q&A) metadata; SHA-256 of all 9 extracts and 4 Python outputs match their manifests; DAX validation PASS (184/184, 240,771 cells)."],
], [2000, 7360]));
C.push(caption("Table 10e \u2014 Phase 7 walkthrough and handover as built"));
C.push(H3("Design decisions taken during Phase 1"));
B("**Static look-alike columns in Power Query, not DAX.** Ranking 10,170 zips inside a measure, or as calculated columns, timed out. They are computed once per refresh in Power Query; the dynamic DAX penetration equals the static column for every zip (maximum difference 0).");
B("**Profiling excludes #N/A as well as FREEBIE** (9 lines), a small deviation from the reference SQL, which excludes only FREEBIE.");
B("**Lookups are trained on the full population** (REMOVEFILTERS), so report slicers select the evaluation segment without turning a one-key lookup into a multi-key one.");
B("**AUC is the Mann-Whitney statistic with ties counted one half**, computed exactly from lookup cells; Python will reproduce the same definition.");
B("**Prior-year measures stop at the last order date**, so 2016 (to 20-Sep) is compared with 1-Jan to 20-Sep 2015.");
C.push(H2("6.2 Measures by display folder"));
C.push(P("All measures live in _Measures, each with a description and format string, using DIVIDE for ratios and variables over repetition. Time intelligence is guarded with a last-data-date check so future dates return blank."));
C.push(table(["Folder", "Measures (indicative)"], [
  ["00 Base", "Orders; Order Lines; Revenue; Units; Customers; Households; Subscribers; Starts; Stops; Active Subscribers; Last Order Date; Last Start Date"],
  ["01 Narrative", "Headline – Executive; Headline – Look-Alike; Headline – Profiling; Headline – Order Value; Headline – Churn; Headline – Targeting"],
  ["02 Market Look-Alike", "Census Households; Household Penetration; Penetration Rank; Penetration Tertile; Median HH Income; College Share; Income Z; College Z; Look-Alike Distance (selected target); Neighbour Penetration; Penetration Gap"],
  ["03 Product Profiling", "Profiled Lines; Group Line Share; Dominant Group; Dominant Group Share; Lookup Accuracy; Kappa; Precision; Recall; Binary Accuracy"],
  ["04 Order Value", "AOV; AOV PY; AOV YoY %; AOV LfL 2016 vs 2015; Predicted AOV (lookup); Decile Actual; Decile Predicted; Prediction Bias"],
  ["05 Churn Lookup", "First-Year Stops; First-Year Stop Rate; Stop Rate Train; Stop Rate Test; Predicted Stop Rate; Calibration Gap; Cumulative Stops %; Lift; AUC (selected model)"],
  ["06 Bayesian Evidence", "Stop Odds; Overall Odds; Likelihood Ratio; NB Predicted Odds; NB Predicted Probability; NB Residual"],
  ["07 Robustness", "Cells; Cells < Min; Share of Subscribers in Small Cells; Cumulative Cell Share; Calibration Error"],
  ["08 Targeting", "Contacted; Stoppers Reached; Expected Saves; Programme Cost; Value Saved; Net Value; Break-even Risk; Optimal Depth"],
  ["09 Statistics", "Spearman ρ; κ; AUC CI Low/High; Hypothesis Verdict (from Python)"],
  ["10 Data Quality", "Raw vs Model Rows; Excluded Rows by Rule; Unmatched Zips; Anonymous Orders"],
  ["11 Helpers", "Colour rules (alert/positive); selected-value labels; sort helpers"],
], [2000, 7360]));
C.push(caption("Table 11 — Measure catalogue by folder (indicative; as built: 00 Base 13, 01 Narrative 6, 02 Look-Alike 20, 03 Profiling 16, 04 Order Value 24, 05 Churn 24, 06 Bayesian 8, 07 Robustness 6, 08 Targeting 21, 10 Data Quality 7, 11 Helpers 5 = 150)"));
C.push(H2("6.3 Folder structure"));
C.push(table(["Folder", "Contents"], [
  ["_Data\\raw", "Offline TSV extracts (9 files) + regenerated _manifest.csv (rows, bytes, SHA-256). Single source for both Power BI and Python."],
  ["_DaxValidation", "00_dax_validation.ipynb; pipeline.py; dax_engine.py; queries.dax; measures_catalog.json/.csv; reference\\ (DAX outputs + manifest); results\\ (scorecard, discrepancy log, coverage)"],
  ["_PythonNotebook", "01_data_preparation; 02_method_crosschecks; 03_market_lookalike; 04_product_profiling; 05_order_value_models; 06_churn_lookup_models; 07_naive_bayes; 08_robustness_benchmarks; 09_targeting_economics; 10_powerbi_exports; dmlib\\ (config, io, prep, models, metrics, viz, report); _Data\\ (parquet layers); outputs\\; images\\; requirements.txt; README.md; run_notebooks.py"],
  ["_staging", "build_report.py; assemble_report.py; validate_pbir.py; CorporateRed.json; generated pages"],
  ["_backup", "Backups before each phase (semantic model and report definitions)"],
  ["_doc", "This living plan; master documentation and decision-science walkthrough (.docx + .pdf); build\\ generators"],
], [2000, 7360]));
C.push(caption("Table 12 — Project folder structure"));
C.push(H2("6.4 Notebook standard"));
C.push(P("Every technique notebook follows: Introduction & Hypotheses (with decision rules) → Review → Methodology → Analysis → Conclusion (hypothesis register) → Recommendations, plus a Data caveats paragraph. Figures use a colour-blind-safe palette, one value axis, direct labels for up to four series, and are saved as images\\NN_<name>.png after an automated clipping/overlap check and a visual inspection."));

// ======================= 7 ROADMAP ==========================
C.push(H1("7. Roadmap, Standards and Risks"));
C.push(H2("7.1 Phases"));
C.push(P("Modelling, DAX, validation and Python notebooks are completed before the report is built, so every report visual binds to a trusted measure or Python output."));
C.push(table(["Phase", "Scope", "Deliverables", "Done when"], [
  ["0 Review & plan", "Audit, profile, catalogue, roadmap", "This living plan", "Plan approved; open questions answered"],
  ["1 Model foundations", "Backup; removals; relationships; Power Query columns; helper tables; _Measures with folders", "Extended model, backup, measure catalogue", "Every measure returns expected values at all grains; TMDL on disk reflects changes"],
  ["2 DAX validation", "Reference DAX outputs; Python pipeline; dax_engine.py; reconciliation", "_DaxValidation folder, scorecard", "100% of measures pass at 1e-9"],
  ["3 Python analytics", "Notebooks 01–10, library, figures, exports", "_PythonNotebook folder", "All notebooks run clean top to bottom; verdicts match outputs"],
  ["4 Integration", "Ingest Python outputs via a folder parameter; sort keys in Power Query; relationships; reconciliation", "New tables and measures", "DAX totals equal Python summaries; TMDL saved"],
  ["5 Leadership report", "Theme, generated PBIR pages, schema validation, polish", "Report pages, CorporateRed.json, backup", "All pages load with zero visual errors; executive review passed"],
  ["6 Documentation", "TMDL-derived dictionaries; master .docx/.pdf", "_doc master pack", "TOC updates cleanly; every object documented"],
  ["7 Decision-science walkthrough & handover", "Screenshot-led business walkthrough; operations runbook", ".docx/.pdf walkthrough", "Approved by sponsor"],
], [1500, 2900, 2300, 2660]));
C.push(caption("Table 13 — Phase roadmap"));
C.push(H2("7.2 Technical standards"));
B("Back up `SemanticModel\\definition` and `Report\\definition` to `_backup\\<phase>_before_<yyyymmdd>` before any change.");
B("Close Power BI Desktop before offline TMDL/PBIR edits; after live edits save (Ctrl+S) and verify TMDL on disk.");
B("Sort-order columns in Power Query only; refresh only new tables when integrating Python outputs.");
B("All PBIR JSON validated against the official schemas; every field reference checked against saved TMDL.");
B("Python: fixed seed, shared library, UTF-8 CSV with ISO dates, manifests with row counts and SHA-256.");
C.push(H2("7.3 Risk register"));
C.push(table(["Risk", "Likelihood", "Impact", "Mitigation"], [
  ["Subscribers (5.07M rows, 316 MB) is slow in pandas", "High", "Medium", "Typed parquet layer; columnar reads; DuckDB/Polars for aggregation; sample only for ML fitting"],
  ["Stops observed only from 2004 (left truncation)", "High", "High", "Use 2004/2005 starts as in the reference; state caveat on every churn page"],
  ["Order value drift biases numeric models", "High", "Medium", "Judge on ranking (deciles), report bias separately, like-for-like periods"],
  ["Sparse lookup cells give unstable rates", "Medium", "High", "Minimum-cell fallback; sparsity diagnostics page"],
  ["DAX vs Python mismatches from BLANK/rounding rules", "Medium", "Medium", "dax_engine.py replicates BLANK, Fixed Decimal and filter rules; tolerance 1e-9"],
  ["Live model changes lost if Desktop closes unsaved", "Medium", "High", "Save immediately; verify TMDL; backups"],
  ["Python packages missing (pandas not installed)", "High", "Low", "Create a virtual environment from requirements.txt in Phase 2"],
  ["Large model (5.07M Subscribers rows imported from a 316 MB TSV)", "Medium", "Medium", "Import only needed columns; type in Power Query; integer keys; refresh only changed tables"],
  ["Offline extracts drift from the source database", "Low", "Medium", "Re-run run_extract.cmd and compare manifest checksums before each refresh"],
  ["Large refreshes exceed the modelling-tool time limit", "High", "Low", "Run full refreshes in Power BI Desktop; use the tool for metadata and DAX queries only"],
  ["Python replica drifts from DAX after a measure change", "Medium", "Medium", "Re-run export_reference.py and the 00 notebook after every measure change (Phase 7 runbook)"],
  ["Save rate in the targeting economics is an assumption", "High", "High", "Show sensitivity in the report; recommend a randomised hold-out test before scaling"],
  ["Power Query formula firewall when combining files", "Medium", "Medium", "One source per staging query; combine only staging results"],
], [3200, 1100, 1000, 4060]));
C.push(caption("Table 14 — Risk register"));
C.push(H2("7.4 Delivery log"));
C.push(table(["Date", "Phase", "Entry"], [
  ["14-Nov-2026", "0", "Project reviewed; live model audited (15 tables, 0 measures, 9 relationships, 1 blank page); offline extracts reconciled to model row counts; 27 reference patterns reviewed; catalogue T01–T29, hypotheses H1–H11 and roadmap drafted. Awaiting sign-off."],
  ["14-Nov-2026", "0", "v0.2: all 12 open questions answered (Table 15). Scope confirmed as data mining models; telco file and its benchmark technique removed; model to read offline TSVs; ZipCounty added; removals approved; thresholds, 500-row minimum cell, Jan–Sep like-for-like test, £20 / 20% economics and per-phase commits approved. Awaiting formal plan approval."],
  ["14-Nov-2026", "1", "Plan approved. Backup taken; model repointed to offline TSVs; auto date tables and unused columns removed; ZipCounty added; 9 relationships, 11 helper tables and 150 measures created and tested at total, year, zip, market x channel, product group and lookup-key grains. Fixes during testing: month lookups, prior-year windows, households performance, headline format, firewall-safe staging queries. TMDL verified on disk; catalogue and manifest generated. Awaiting approval for Phase 2."],
  ["14-Nov-2026", "2", P2 ? `Phase 1 approved and committed. Reference values for all ${P2.measures_in_model} measures exported through ADOMD.NET (${P2.queries} queries). Offline pipeline rebuilt every table with the Power Query rules; Python replica of every measure written (dax_engine.py); ${fmtN(P2.cells_compared)} cells reconciled with ${P2.cells_failed} failures and ${P2.row_set_issues} row-set differences. Notebook 00_dax_validation.ipynb executed; scorecards, coverage, discrepancy and remediation logs in _DaxValidation\\results. Awaiting approval for Phase 3.` : "Phase 2 in progress."],
  ["14-Nov-2026", "3", P3H.length ? `Phase 2 approved and committed. dmlib library and 10 notebooks built in _PythonNotebook; notebook 01 reconciles 13 figures to DAX, notebook 02 passes 40 cross-checks; H1-H11 recorded (${P3H.filter(h => h.verdict === "Supported").length} supported, ${P3H.filter(h => h.verdict === "Partly supported").length} partly, ${P3H.filter(h => h.verdict === "Rejected").length} rejected); 22 figures checked automatically and by eye; clean run of all notebooks with zero errors and warnings; exports zip_analytics, segment_scores, model_results, hypothesis_results with manifest. Awaiting approval for Phase 4.` : "Phase 3 in progress."],
  ["14-Nov-2026", "4", P2 && P2.measures_in_model > 150 ? `Phase 3 approved and committed; OQ-13 decided (keep H4 verdict with kappa caveat). Backup taken; 4 Python tables loaded and related; 34 measures added; integrated totals reconciled to the Python outputs; DAX validation extended to ${P2.measures_in_model} measures and ${P2.queries} reference queries: ${fmtN(P2.cells_compared)} cells, ${P2.cells_failed} failures (${P2.result}). One engine defect fixed (census zips under the Zip Analytics blank row). TMDL saved and verified. Awaiting approval for Phase 5.` : "Phase 4 in progress."],
  ["14-Nov-2026", "5", "Phase 4 approved and committed. Backup taken; CorporateRed theme registered; 12 pages generated by build_report.py (10 navigable, 2 hidden drill-through) and the blank page removed; PBIR validated with 0 errors and 0 warnings and every field checked against the model; heavy visual queries timed through ADOMD.NET (under 4 s); four screenshot review rounds in Power BI Desktop. No model logic changed. Awaiting approval for Phase 6."],
  ["14-Nov-2026", "6", "Phase 5 approved and committed. Report pages captured from Desktop (drill-through pages with example context); architecture and data-model diagrams drawn; master documentation generated (75 pages, 31 figures, 79 tables) and exported to PDF from Word with all fields updated and 0 broken references; narrative numbers cross-checked to the outputs. Report fixes: scoring-key slicer on Retention Targeting (MonthlyFee default) and look-alike footer. Awaiting approval for Phase 7."],
  ["14-Nov-2026", "7", "Phase 6 approved and committed. 38 single-visual screenshots cropped from the page captures; datasets profiled from the offline extracts; decision-science walkthrough generated (41 pages, 63 figures) and exported to PDF with all fields updated; narrative numbers cross-checked to the outputs; README and handover runbook written; final integrity checks passed. Solution handed over; awaiting sponsor sign-off."],
], [1500, 900, 6960]));

// ======================= 8 OPEN QUESTIONS ==========================
C.push(H1("8. Open Questions and Sign-Off"));
C.push(P("All open questions were answered by the sponsor on 14-Nov-2026. Three answers differ from the recommended default (OQ-02, OQ-03, OQ-06); the plan reflects every decision."));
C.push(table(["ID", "Question", "Recommended default", "Decision (14-Nov-2026)"], [
  ["OQ-01", "The brief's Steps 1–2 refer to Survival Analysis; the project and reference material are about data mining models. Is the scope data mining models (this plan)?", "Yes — data mining models as in this plan; survival methods not in scope", "Agreed — data mining models only"],
  ["OQ-02", "Include the supplementary telecom_churn_model.csv (7,043 customers) as a multi-variable churn benchmark?", "Include as a Low-priority benchmark notebook only (T28); not in the Power BI model", "Changed — exclude the file entirely"],
  ["OQ-03", "Keep the Power BI model sourced from SQL Server, or repoint it to the offline TSV extracts?", "Keep SQL Server for the model (refresh path); Python uses offline extracts only", "Changed — repoint model to offline TSV extracts"],
  ["OQ-04", "Keep all 5.07M Subscriber rows in the model, or import only needed columns / an aggregated segment table?", "Keep row level with only needed columns (enables DAX validation and drill-through)", "Agreed — row level, needed columns only"],
  ["OQ-05", "Remove ~646 unused ZipCensus columns, auto date tables, Customers[FirstName] and the blank page?", "Yes, after backup", "Agreed — all removals approved"],
  ["OQ-06", "Bring ZipCounty into the model?", "No — not needed by any technique", "Changed — add ZipCounty to the model"],
  ["OQ-07", "Approve the hypothesis decision thresholds in Table 1?", "Approve as written", "Agreed — approved as written"],
  ["OQ-08", "Minimum lookup cell size for fallback?", "500 training rows (reference suggestion)", "Agreed — 500 rows"],
  ["OQ-09", "Order-value test period: 2016 YTD (to 20-Sep) vs 2015 same months?", "Like-for-like Jan–Sep 2015 → Jan–Sep 2016, plus full-year 2015 for reference", "Agreed — Jan–Sep like-for-like"],
  ["OQ-10", "Default economics for targeting What-if (offer cost, save rate, subscriber value)?", "Offer £20; save rate 20%; value = 12 × MonthlyFee; all adjustable", "Agreed — £20 offer, 20% save, 12 × MonthlyFee"],
  ["OQ-11", "Currency label: model formats show £; is £ correct for both business lines?", "Use £ throughout", "Agreed — £"],
  ["OQ-12", "Commit project work to git after each approved phase?", "Yes — one commit per approved phase on a feature branch", "Agreed — commit per approved phase on a feature branch"],
  ["OQ-13 (new, Phase 3)", "H4's rule compares balanced accuracies with different chance levels (50% vs 14%), so it passed although the binary model is barely above chance (kappa 0.065). Keep the verdict as recorded, or add a chance-adjusted note in the report?", "Keep the recorded verdict (rules are not changed after the fact) and show the kappa caveat next to it in the report", "Agreed (Phase 3 approval) — keep verdict, show kappa caveat"],
], [800, 3900, 2400, 2260]));
C.push(caption("Table 15 — Open questions"));
C.push(H2("8.1 Sign-off checklist"));
C.push(table(["Item", "Approved (Y/N)", "Comment"], [
  ["Scope and pillars (Section 3.1)", "", ""],
  ["Hypotheses and decision rules (Table 1)", "", ""],
  ["Techniques catalogue (Table 6)", "", ""],
  ["Proposed model changes and removals (Table 10)", "", ""],
  ["Report pages (Table 8)", "", ""],
  ["Roadmap and standards (Section 7)", "", ""],
  ["Open-question defaults (Table 15)", "", ""],
], [4400, 1600, 3360]));

// =====================================================================
const doc = new Document({
  creator: "Analytics Team", title: "Data Mining Models Solution — Living Plan", description: "Review and implementation plan",
  styles: {
    default: { document: { run: { font: FONT, size: 20, color: INK } } },
    paragraphStyles: [
      { id: "Heading1", name: "Heading 1", basedOn: "Normal", next: "Normal", quickFormat: true,
        run: { size: 34, bold: true, color: RED, font: FONT },
        paragraph: { spacing: { before: 120, after: 200 }, outlineLevel: 0, keepNext: true,
                     border: { bottom: { style: BorderStyle.SINGLE, size: 12, color: RED, space: 4 } } } },
      { id: "Heading2", name: "Heading 2", basedOn: "Normal", next: "Normal", quickFormat: true,
        run: { size: 26, bold: true, color: INK, font: FONT },
        paragraph: { spacing: { before: 280, after: 120 }, outlineLevel: 1, keepNext: true } },
      { id: "Heading3", name: "Heading 3", basedOn: "Normal", next: "Normal", quickFormat: true,
        run: { size: 22, bold: true, color: TEAL, font: FONT },
        paragraph: { spacing: { before: 200, after: 80 }, outlineLevel: 2, keepNext: true } },
    ],
  },
  numbering: { config: [
    { reference: "bul", levels: [{ level: 0, format: LevelFormat.BULLET, text: "■", alignment: AlignmentType.LEFT,
      style: { run: { color: RED, size: 14 }, paragraph: { indent: { left: 540, hanging: 300 } } } }] },
    { reference: "num", levels: [{ level: 0, format: LevelFormat.DECIMAL, text: "%1.", alignment: AlignmentType.LEFT,
      style: { paragraph: { indent: { left: 540, hanging: 340 } } } }] },
  ] },
  sections: [{
    properties: { page: { size: { width: 12240, height: 15840 }, margin: { top: 1300, bottom: 1200, left: 1440, right: 1440 } } },
    headers: { default: new Header({ children: [new Paragraph({
      border: { bottom: { style: BorderStyle.SINGLE, size: 24, color: RED, space: 4 } },
      children: [new TextRun({ text: "Data Mining Models Solution  |  Living Plan", font: FONT, size: 16, color: DARK }),
                 new TextRun({ text: `\tv${VERSION} — ${STATUS}`, font: FONT, size: 16, color: RED })],
      tabStops: [{ type: "right", position: 9360 }],
    })] }) },
    footers: { default: new Footer({ children: [new Paragraph({ alignment: AlignmentType.RIGHT,
      children: [new TextRun({ text: "Page ", font: FONT, size: 16, color: DARK }), new TextRun({ children: [PageNumber.CURRENT], font: FONT, size: 16, color: DARK })] })] }) },
    children: C,
  }],
});

const out = path.join(__dirname, "..", "Solution_Plan_Data_Mining_Models.docx");
Packer.toBuffer(doc).then(b => { fs.writeFileSync(out, b); console.log("Wrote", out, b.length, "bytes"); });
