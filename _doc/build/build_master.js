// Master documentation for the Data Mining Models solution (.docx; the PDF is exported from Word).
// Run from _doc\build:
//   py -3.12 build_master_content.py   (facts from the saved model, validation and Python outputs)
//   py -3.12 make_diagrams.py          (architecture and data-model diagrams)
//   node build_master.js               -> ..\Data_Mining_Models_Solution_Documentation.docx
//   powershell -File finalize_master.ps1  (Word: update every field and table of contents, export PDF)
const fs = require("fs");
const path = require("path");
const {
  Document, Packer, Paragraph, TextRun, Table, TableRow, TableCell, WidthType, ShadingType, AlignmentType, HeadingLevel,
  LevelFormat, BorderStyle, PageBreak, Header, Footer, PageNumber, TableOfContents, VerticalAlign, ImageRun, SimpleField,
  Bookmark, PageReference,
} = require("docx");

const ROOT = path.join(__dirname, "..", "..");
const K = JSON.parse(fs.readFileSync(path.join(__dirname, "master_content.json"), "utf8"));
const T = K.totals;
const IMG = path.join(ROOT, "_doc", "images");
const NBIMG = path.join(ROOT, "_PythonNotebook", "images");

// ---------- palette and formats ----------
const RED = "E60000", DARK = "4A4D4E", INK = "25282B", TEAL = "007C92", LIGHT = "F4F4F4", MID = "BEBEBE", WHITE = "FFFFFF";
const FONT = "Arial", MONO = "Consolas";
const VERSION = "1.0", ISSUED = "14 November 2026";
const W = 9360;
const num = v => Number(v);
const fN = (v, d = 0) => num(v).toLocaleString("en-GB", { minimumFractionDigits: d, maximumFractionDigits: d });
const fP = (v, d = 1) => (num(v) * 100).toFixed(d) + "%";
const fGBP = (v, d = 0) => "£" + fN(v, d);
const fM = v => "£" + (num(v) / 1e6).toFixed(1) + "M";
const H = Object.fromEntries(K.hypotheses.map(h => [h.id, h]));
const LB = Object.fromEntries(K.leaderboard.map(r => [r.item, r]));

// ---------- building blocks ----------
const C = [];
const runs = (t, o = {}) => String(t).split(/(\*\*[^*]+\*\*)/g).filter(Boolean).map(p =>
  p.startsWith("**") ? new TextRun({ text: p.slice(2, -2), bold: true, font: FONT, ...o }) : new TextRun({ text: p, font: FONT, ...o }));
const P = (t, o = {}) => C.push(new Paragraph({ children: runs(t, o.run || {}), spacing: { after: 120, line: 276 }, ...o.para }));
const H1 = t => C.push(new Paragraph({ heading: HeadingLevel.HEADING_1, children: [new TextRun({ text: t, font: FONT })], pageBreakBefore: true }));
const H2 = t => C.push(new Paragraph({ heading: HeadingLevel.HEADING_2, children: [new TextRun({ text: t, font: FONT })] }));
const H3 = t => C.push(new Paragraph({ heading: HeadingLevel.HEADING_3, children: [new TextRun({ text: t, font: FONT })] }));
const B = (t, lvl = 0) => C.push(new Paragraph({ numbering: { reference: "bul", level: lvl }, children: runs(t), spacing: { after: 60 } }));
let numInst = 0;
const newList = () => { numInst += 1; };
const N = (t, ref = "num") => C.push(new Paragraph({ numbering: { reference: ref, level: 0, instance: numInst }, children: runs(t), spacing: { after: 60 } }));
const pageBreak = () => C.push(new Paragraph({ children: [new PageBreak()] }));
const border = { style: BorderStyle.SINGLE, size: 4, color: MID };
const borders = { top: border, bottom: border, left: border, right: border };

function table(headers, rows, widths, opts = {}) {
  const total = widths.reduce((a, b) => a + b, 0);
  const size = opts.size || 17;
  const hdr = new TableRow({ tableHeader: true, children: headers.map((h, i) => new TableCell({
    borders, width: { size: widths[i], type: WidthType.DXA }, verticalAlign: VerticalAlign.CENTER,
    shading: { fill: opts.headFill || RED, type: ShadingType.CLEAR, color: "auto" }, margins: { top: 60, bottom: 60, left: 90, right: 90 },
    children: [new Paragraph({ children: [new TextRun({ text: h, bold: true, color: WHITE, font: FONT, size: size + 1 })] })] })) });
  const body = rows.map((r, ri) => new TableRow({ cantSplit: !opts.allowSplit, children: r.map((c, i) => {
    const s = c === null || c === undefined ? "" : String(c);
    let fill = ri % 2 ? LIGHT : WHITE, color;
    if (opts.verdictCol === i) {
      if (s === "Supported") color = TEAL; else if (s === "Rejected") color = RED; else if (s === "Partly supported") color = "B36B00";
    }
    const mono = opts.mono && opts.mono.includes(i);
    return new TableCell({ borders, width: { size: widths[i], type: WidthType.DXA }, shading: { fill, type: ShadingType.CLEAR, color: "auto" },
      margins: { top: 40, bottom: 40, left: 80, right: 80 },
      children: s.split("\n").map(line => new Paragraph({ children: mono ? [new TextRun({ text: line, font: MONO, size: size - 2, color: DARK })]
        : runs(line, { size, color, bold: color ? true : undefined }) })) });
  }) }));
  C.push(new Table({ width: { size: total, type: WidthType.DXA }, columnWidths: widths, rows: [hdr, ...body] }));
}

// Captions use Word SEQ fields so the lists of figures and tables can be generated; bookmarks allow PAGEREF cross-references.
let nFig = 0, nTab = 0;
function captionPara(kind, text, bm) {
  const n = kind === "Figure" ? ++nFig : ++nTab;
  const label = [new TextRun({ text: `${kind} `, italics: true, size: 16, color: DARK, font: FONT }),
                 new SimpleField(`SEQ ${kind} \\* ARABIC`, String(n))];
  const children = bm ? [new Bookmark({ id: bm, children: label })] : label;
  C.push(new Paragraph({ style: "Caption", keepLines: true,
    children: [...children, new TextRun({ text: ` — ${text}`, italics: true, size: 16, color: DARK, font: FONT })],
    spacing: { before: 60, after: 220 } }));
  return n;
}
const tcap = (t, bm) => captionPara("Table", t, bm);

function image(file, widthPx, caption, bm) {
  const buf = fs.readFileSync(file);
  const w = buf.readUInt32BE(16), h = buf.readUInt32BE(20);
  const width = widthPx, height = Math.round(widthPx * h / w);
  C.push(new Paragraph({ alignment: AlignmentType.CENTER, keepNext: true, spacing: { before: 80, after: 40 },
    children: [new ImageRun({ type: "png", data: buf, transformation: { width, height },
      altText: { title: caption, description: caption, name: path.basename(file) } })] }));
  return captionPara("Figure", caption, bm);
}

function callout(title, lines, fill = "FDE5E5", bar = RED) {
  C.push(new Table({ width: { size: W, type: WidthType.DXA }, columnWidths: [W], rows: [new TableRow({ children: [new TableCell({
    width: { size: W, type: WidthType.DXA },
    borders: { top: { style: BorderStyle.NONE, size: 0, color: "auto" }, bottom: { style: BorderStyle.NONE, size: 0, color: "auto" },
               right: { style: BorderStyle.NONE, size: 0, color: "auto" }, left: { style: BorderStyle.SINGLE, size: 36, color: bar } },
    shading: { fill, type: ShadingType.CLEAR, color: "auto" }, margins: { top: 120, bottom: 120, left: 200, right: 160 },
    children: [new Paragraph({ children: [new TextRun({ text: title, bold: true, color: bar, font: FONT })], spacing: { after: 80 } }),
               ...lines.map(l => new Paragraph({ children: runs(l, { size: 19 }), spacing: { after: 60 } }))] })] })] }));
  C.push(new Paragraph({ children: [], spacing: { after: 120 } }));
}
const xref = (bm, label) => [new TextRun({ text: label, font: FONT, size: 17 }), new TextRun({ text: ", page ", font: FONT, size: 17, color: DARK }),
  new PageReference(bm)];

// Techniques catalogue reused from the living plan (single source).
const planSrc = fs.readFileSync(path.join(__dirname, "build_plan.js"), "utf8");
const TECH = eval(planSrc.match(/const T = (\[[\s\S]*?\n\]);/)[1]);

// =====================================================================================================================
// TITLE PAGE AND FRONT MATTER
// =====================================================================================================================
C.push(new Paragraph({ children: [], spacing: { before: 1600 } }));
C.push(new Paragraph({ border: { bottom: { style: BorderStyle.SINGLE, size: 48, color: RED, space: 8 } }, children: [] }));
C.push(new Paragraph({ spacing: { before: 400, after: 200 }, children: [new TextRun({ text: "Finding Patterns in Large Datasets", font: FONT, size: 56, bold: true, color: INK })] }));
C.push(new Paragraph({ spacing: { after: 300 }, children: [new TextRun({ text: "Data Mining Models Solution — Master Documentation", font: FONT, size: 32, color: RED })] }));
P("Look-alike markets  ·  Product profiling  ·  Order-value prediction  ·  First-year churn scoring  ·  Naive Bayes evidence  ·  Model robustness  ·  Retention targeting", { run: { color: DARK, size: 21 } });
C.push(new Paragraph({ children: [], spacing: { before: 1000 } }));
table(["Item", "Detail"], [
  ["Document", "Master documentation: executive overview, methodology, architecture, report walkthrough, Python analytics, recommendations, operations and reference appendices"],
  ["Version / date", `v${VERSION} — ${ISSUED}`],
  ["Solution", "Power BI semantic model and 12-page leadership report (PBIReport.pbip); Python notebooks (_PythonNotebook); DAX validation (_DaxValidation)"],
  ["Data", "Offline extracts in _Data\\raw (no database connection): retail orders Oct-2009 to 20-Sep-2016 and subscriber starts to Dec-2006"],
  ["Companion", "Living plan (_doc\\Solution_Plan_Data_Mining_Models.docx): decisions, open questions and the phase delivery log"],
], [2300, 7060]);
pageBreak();
C.push(new Paragraph({ children: [new TextRun({ text: "Contents", font: FONT, size: 32, bold: true, color: RED })], spacing: { after: 200 } }));
C.push(new TableOfContents("Contents", { hyperlink: true, headingStyleRange: "1-2" }));
pageBreak();
C.push(new Paragraph({ children: [new TextRun({ text: "List of Figures", font: FONT, size: 28, bold: true, color: RED })], spacing: { after: 160 } }));
C.push(new TableOfContents("Figures", { hyperlink: true, captionLabelIncludingNumbers: "Figure" }));
C.push(new Paragraph({ children: [new TextRun({ text: "List of Tables", font: FONT, size: 28, bold: true, color: RED })], spacing: { before: 400, after: 160 } }));
C.push(new TableOfContents("Tables", { hyperlink: true, captionLabelIncludingNumbers: "Table" }));

// =====================================================================================================================
// EXECUTIVE SUMMARY
// =====================================================================================================================
H1("Executive Summary");
callout("The decision this solution supports", [
  "Where should the business invest acquisition and retention effort, and how far can simple, explainable data-mining models be trusted to rank markets, products, orders and new subscribers before budget is committed?",
]);
P(`The solution applies the data-mining-model patterns of the reference material to the project's own data: ${fN(T["Orders"])} retail orders worth ${fM(T["Revenue"])} and ${fN(T["Subscriber Starts"])} subscriber starts. Every model is judged out of time (built on one period, scored on a later one), every hypothesis has a decision rule written before the analysis, and every one of the ${K.validation.measures_in_model} DAX measures has been re-computed independently in Python (${fN(K.validation.cells_compared)} values, ${K.validation.cells_failed} differences).`);
H3("What we found");
B(`**Untapped markets exist and can be listed.** Zip penetration rises with education (ρ 0.62) and income (ρ 0.43). A standardised five-nearest-neighbour model estimates a zip's penetration 28% more accurately than the national mean, and flags **${fN(K.zips.prospects)} prospect zips** sitting well below their look-alikes — **${fN(K.zips.at_stake)} ordering households** if they reached their neighbours' level.`);
B(`**Order history does not tell us what to promote where.** A zip's pre-2016 favourite product group predicts its 2016 favourite in ${fP(T["Profiling Accuracy"])} of zips, below the ${fP(T["Profiling Majority Baseline"])} achieved by always predicting BOOK (kappa ${num(T["Profiling Kappa"]).toFixed(3)}). Localised merchandising should not be based on this data.`);
B(`**Order value is drifting upwards.** Like-for-like (Jan-Sep) average order value rose ${fP(T["AOV LfL Growth %"])} from 2015 to 2016, so every historical lookup under-predicts 2016 by about a fifth. Lookups still rank orders: a behavioural key (channel × payment × gender) separates top and bottom deciles 3.8 times; geographic keys barely rank at all.`);
B(`**First-year churn is common and only moderately predictable.** ${fP(T["Overall Stop Rate Train"])} of 2004 starts stopped within a year (${fP(T["Stop Rate Test"])} of 2005 starts). MonthlyFee is the strongest single attribute (AUC ${num(T["Best Single-Key AUC"]).toFixed(3)}); the best model, logistic regression, reaches AUC ${LB["Logistic regression"].AUC.toFixed(3)}, and the explainable Naive Bayes + MonthlyFee model is within 0.002 of it.`);
B(`**Targeting pays, but less than the rule hoped.** The riskiest 20% of new starts contain ${fP(LB["Naive Bayes + MonthlyFee"]["Capture at 20%"])} of first-year stoppers (lift 1.48x, just short of the 1.5x rule). Ranking segments by expected value instead of risk, and contacting ${K.segments.contact} of ${K.segments.total} segments (${fP(K.segments.contact_starts / K.segments.starts, 0)} of new starts), would have returned **${fGBP(K.segments.realised)}** net on 2005 starts at a £20 offer and an assumed 20% save rate.`);
B(`**Simple models are good enough here.** Gradient boosting does not beat the best explainable model; the ceiling is set by the data (start-time attributes only), not by the algorithm.`);
H3("What we recommend");
newList();
N("Pilot acquisition in the top prospect zips (Market Look-Alike page), starting with the 50 largest by households at stake, with a matched control group.");
N("Run a randomised retention test on the contact segments to measure the real save rate before scaling the £20 offer.");
N("Score new subscribers with Naive Bayes + MonthlyFee (or logistic regression) and contact by expected value, not by risk alone.");
N("Re-base order-value models every quarter and use the behavioural lookup for ranking; do not use geographic lookups for order value.");
N("Keep merchandising national (BOOK dominates lines) until richer behavioural data is available.");
H3("Hypotheses");
const vc = v => K.hypotheses.filter(h => h.verdict === v).length;
P(`Eleven hypotheses were tested against pre-written rules: **${vc("Supported")} supported, ${vc("Partly supported")} partly supported, ${vc("Rejected")} rejected** (Section 5, Appendix C).`);
table(["ID", "Hypothesis", "Verdict"], K.hypotheses.map(h => [h.id, h.hypothesis, h.verdict]), [600, 7360, 1400], { verdictCol: 2 });
tcap("Hypothesis verdicts at a glance");

// =====================================================================================================================
// 1 EXECUTIVE OVERVIEW
// =====================================================================================================================
H1("1. Executive Overview");
H2("1.1 Business problem");
P("Large transactional datasets hide patterns that are commercially useful but invisible in standard reporting. This project holds two businesses' data:");
B(`**A multi-channel retailer:** ${fN(T["Orders"])} orders and ${fN(T["Order Lines"])} order lines from ${fN(T["Customers"])} known customers in ${fN(T["Households"])} households, October 2009 to 20 September 2016, linked to US census data for every zip code.`);
B(`**A subscription business:** ${fN(T["Subscriber Starts"])} subscriber starts in three markets, four channels and three rate plans, with stops recorded from 2004.`);
P("Five problems follow. Acquisition spend is not targeted at markets that resemble the best ones; merchandising has no tested rule for which product family to promote where; order value is drifting, so historical averages mislead; first-year churn is expensive and retention budgets have no defensible cut-off; and leaders need evidence that simple, explainable models are trustworthy before acting on them.");
H2("1.2 Goal and objectives");
newList();
P("**Goal:** a validated, explainable pattern-finding toolkit in Power BI and Python that ranks markets, products, orders and subscribers and converts the ranking into investment and retention decisions.");
[["P1", "Quantify household penetration by zip and find look-alike markets with standardised nearest-neighbour models."],
 ["P2", "Test out-of-time profiling models that assign a dominant product group to each zip."],
 ["P3", "Build numeric lookup models for order value, diagnose drift and evaluate ranking with decile charts."],
 ["P4–P5", "Score first-year stop risk with lookups and Naive Bayes on a 2004-train / 2005-test design (gains, ROC, AUC)."],
 ["P6", "Diagnose robustness: lookup-cell sparsity, calibration and benchmarks against machine-learning models."],
 ["P7", "Turn scores into decisions: contact depth, break-even risk, value at stake and a ranked contact list."],
 ["All", "Prove that every DAX measure equals an independent Python computation, and document the solution."]].forEach(([p, t]) => N(`**${p}:** ${t}`));
H2("1.3 Hypotheses and decision rules");
P("Each hypothesis was written with its decision rule before any analysis (approved 14-Nov-2026). Outcomes are recorded as Supported, Partly supported or Rejected; a rejection is a finding, not a failure.");
table(["ID", "Hypothesis", "Decision rule"], K.hypotheses.map(h => [h.id, h.hypothesis, h.decision_rule]), [600, 4560, 4200]);
tcap("Hypotheses and decision rules");
H2("1.4 Scope and constraints");
B("Both the Power BI model and Python read only the offline extracts in _Data\\raw; no database connection is used.");
B("Every change to the model or report was preceded by a backup (_backup) and approved at a phase gate.");
B("Scope is data-mining models (reference chapter on look-alike, profiling, lookup and Naive Bayes models). Survival-analysis methods and the supplementary telecom file were excluded by decision.");
B("Retail customers place exactly one order each, so repeat-purchase and lifetime-value models are not possible; households and zips are the units of analysis.");

// =====================================================================================================================
// 2 LITERATURE AND METHODOLOGY REVIEW
// =====================================================================================================================
H1("2. Literature and Methodology Review");
H2("2.1 Reference patterns");
P("The reference material describes 27 SQL code patterns in five families. Each was re-implemented on this project's data, corrected where the commentary flagged an issue, and extended with modern statistical checks.");
table(["Patterns", "Family", "Reference approach", "Extension in this solution"], [
  ["CP1–CP4", "Look-alike models", "Household penetration by zip; tertiles; raw then z-score distance to a target zip; 5-nearest-neighbour estimate.", "Target zip as a parameter; target excluded from its own neighbourhood; leave-one-out validation; prospect flags; census segments."],
  ["CP5–CP7", "Profiling lookups", "Most popular product group by zip; pre-2016 lookup scored on 2016; confusion matrix; BOOK vs not-BOOK.", "Kappa, balanced accuracy, bootstrap intervals and accuracy by order volume."],
  ["CP8–CP12", "Numeric lookups", "Prior-year average; one- and two-dimension lookups for order size; drift; decile average-value charts.", "Like-for-like periods; Mann-Kendall trend; drift-adjusted bias; behavioural key."],
  ["CP13–CP22", "Binary-response lookups", "First-year stop rate; lookups by attribute; gains; ROC; AUC; 3-D lookup; cell sparsity.", "DeLong confidence intervals, 500-start minimum cell with fallback, calibration (ECE)."],
  ["CP23–CP27", "Naive Bayes", "Odds and likelihoods; odds × likelihood scoring; missing evidence.", "Missing evidence defaults to 1 (not 0); independence stress test; recalibration; ML benchmarks."],
], [1000, 1500, 3400, 3460]);
tcap("Reference patterns and how they were extended");
H2("2.2 Analytical pillars");
table(["Pillar", "Business question", "Unit of analysis"], [
  ["P1 Market Look-Alike", "Which untapped markets look like our best markets?", "Zip (≥ 1,000 households)"],
  ["P2 Product Profiling", "Which product group should we promote in each market?", "Zip × product group"],
  ["P3 Order-Value Prediction", "Which orders will be high value, and is value drifting?", "Order"],
  ["P4 Churn-Risk Scoring", "Which new subscribers will stop within a year?", "Subscriber start"],
  ["P5 Bayesian Evidence", "How much does each attribute shift stop risk, and can evidence be combined cheaply?", "Start / segment"],
  ["P6 Robustness", "Can we trust the simple models; where would a complex one pay off?", "Model × segment"],
  ["P7 Targeting Decision", "Whom do we contact, at what cut-off, for what return?", "Risk percentile / segment"],
], [2400, 4960, 2000]);
tcap("Analytical pillars");
H2("2.3 Techniques catalogue and appraisal");
P("Tool: Python = notebook only; Power BI = DAX-native; Both = computed in DAX and independently in Python, or computed in Python and surfaced in Power BI.");
table(["ID", "Pillar", "Technique", "Purpose", "Tool"], TECH.map(r => [r[0], r[1], r[2], r[3], r[5]]), [560, 640, 2700, 4060, 1400], { size: 16 });
tcap("Techniques catalogue");
H2("2.4 Statistical standards applied");
table(["Standard", "Rule"], [
  ["Out-of-time validation", "Orders before 2016 → 2016 (profiling); Jan-Sep 2015 → Jan-Sep 2016 (order value); 2004 starts → 2005 starts (stops)."],
  ["Target definition", "First-year stop = tenure under 365 days with a stop type; 2006 starts excluded (incomplete year)."],
  ["Minimum cell", "Lookup cells with fewer than 500 training starts fall back to the next coarser level, then the overall rate."],
  ["Effect size first", "Every test reports an effect size (ρ, kappa, AUC difference, lift); with millions of rows, significance alone never decides."],
  ["Uncertainty", "Bootstrap or DeLong 95% intervals; Holm correction for follow-up comparisons."],
  ["Calibration", "Predicted vs actual by decile, expected calibration error (ECE) in percentage points."],
  ["Independent cross-checks", "Notebook 02 computes 40 key statistics two ways; _DaxValidation re-computes every DAX measure."],
  ["Reproducibility", "Fixed seed; shared library (dmlib); notebooks run top to bottom in a fresh process with zero errors and warnings."],
], [2400, 6960]);
tcap("Statistical standards");

// =====================================================================================================================
// 3 ARCHITECTURE AND DATA MODEL
// =====================================================================================================================
H1("3. Architecture and Data Model");
H2("3.1 Solution architecture");
image(path.join(IMG, "architecture.png"), 620, "Solution architecture");
P("One offline data set feeds both the semantic model and the Python notebooks, so the two can be reconciled exactly. The notebooks write four CSV outputs that the model loads through a second folder parameter. A separate validation project exports reference values from the open model and re-computes every measure from the raw extracts.");
H2("3.2 Data model");
image(path.join(IMG, "data_model.png"), 620, "Semantic model relationships");
table(["From (many)", "To (one)", "Active", "Filter direction"], K.relationships.map(r => [r.from.replace(/'/g, ""), r.to.replace(/'/g, ""), r.active ? "Yes" : "No (USERELATIONSHIP)", r.cross_filter === "bothDirections" ? "Both" : "Single"]), [3300, 3100, 1600, 1360]);
tcap("Relationships");
H2("3.3 Tables and lineage");
const lin = Object.fromEntries(K.lineage.map(l => [l.table, l]));
const rawRows = Object.fromEntries(K.raw_manifest.map(m => [m.table, m.rows]));
table(["Table", "Kind", "Source", "Rows (source)", "Cols", "Measures"], K.tables.map(t => [t.table, (lin[t.table] || {}).kind || t.kind,
  (lin[t.table] || {}).source || "-", rawRows[t.table] !== undefined ? fN(rawRows[t.table]) : "", t.columns, t.measures || ""]), [1700, 2500, 2160, 1200, 800, 1000], { size: 16 });
tcap("Model tables and their sources");
P("Power Query objects: **DataFolder** and **PythonOutputFolder** are text parameters holding the two source folders; **fnLoadTsv** and **fnLoadCsv** load a file with UTF-8 encoding, headers and en-US typing (empty fields become null; text empty strings stay distinct from BLANK). Staging queries read one file each so that the privacy firewall never combines sources. All sort-order columns are built in Power Query, not in DAX.");
H2("3.4 Measures");
table(["Display folder", "Measures", "Purpose"], K.measure_folders.map(f => [f.display_folder, f.measures, ({
  "00 Base": "Counts, totals and data dates", "01 Narrative": "Headline sentences shown on the report pages",
  "02 Market Look-Alike": "Penetration, z-scores, distance to the target zip, neighbour estimate",
  "03 Product Profiling": "Dominant groups, confusion matrix, accuracy, kappa", "04 Order Value": "AOV, prior year, growth, test/train, prediction and bias",
  "04 Order Value\\By Key": "Predicted AOV for each lookup key", "05 Churn Lookup": "Stop rates, predicted rates, AUC, best key",
  "05 Churn Lookup\\By Key": "Predicted stop rate and AUC for each key", "06 Bayesian Evidence": "Odds, likelihood ratios, Naive Bayes prediction and residual",
  "07 Robustness": "Lookup-cell sparsity", "08 Targeting": "What-if economics: contacts, cost, reach, lift, saves, net value, break-even",
  "08 Targeting\\By Key": "Stoppers reached for each key", "09 Statistics": "Hypothesis counts and verdicts, Python model AUC, generic Model Results values",
  "10 Data Quality": "Exclusions and unmatched keys", "11 Helpers": "Colour rules used by conditional formatting",
  "12 Python Integration": "Prospects, households at stake, segment risk and contact-plan value" })[f.display_folder] || ""]), [2600, 1100, 5660]);
tcap("Measures by display folder");
P("All measures live in the _Measures table, carry a description and a format string, use DIVIDE for ratios, and are listed in full with their DAX in Appendix A.");
H2("3.5 Validation of every measure");
P(`The _DaxValidation project exports ${K.validation.queries} reference queries from the open model through ADOMD.NET, rebuilds every table from _Data\\raw with the model's Power Query rules, re-implements all ${K.validation.measures_in_model} measures in Python with DAX filter-context, BLANK, Fixed Decimal and time-intelligence semantics, and compares every cell. Result: **${fN(K.validation.cells_compared)} cells, ${K.validation.cells_failed} failures, ${K.validation.row_set_issues} row-set differences (${K.validation.result})**, tolerance ${K.validation.tolerance}.`);
table(["Display folder", "Measures", "Passed", "Cells compared"], K.validation_folders.map(f => [f.display_folder, f.measures, f.passed, fN(f.cells)]), [3900, 1600, 1600, 2260]);
tcap("DAX validation scorecard by display folder");
table(["Phase", "Object", "Classification", "Resolution"], K.remediation.map(r => [r.phase, r.object, r.classification, r.resolution]), [700, 2300, 2000, 4360], { size: 16 });
tcap("Remediation log: issues found and fixed while building the validation");

// =====================================================================================================================
// 4 REPORT WALKTHROUGH
// =====================================================================================================================
H1("4. Report Walkthrough");
H2("4.1 Page standard and navigation");
P("Every page uses one standard on a 1280 × 720 canvas: a red header with the page title, the business question it answers and the data dates; a page navigator; slicers and a headline sentence computed from the data; a row of KPI cards; three or four core visuals; and a method note at the bottom. Two drill-through pages (Zip Profile and Segment Profile) are hidden from the navigator and opened by right-clicking a zip or a segment.");
const PG = [
  ["Executive Summary", "01_executive_summary.png", "What patterns matter, and what should we do?",
   "Read the headline, then the KPI row (revenue, orders, AOV, first-year stop rate, best model AUC, prospect zips, value of the contact plan). Revenue and AOV by year show growth and drift; the ranked bar compares all twelve churn models out of time; the right-hand panels state the three decisions.",
   `Revenue peaked in 2014 (£3.1M) while AOV kept rising to £113 in 2016. All churn models sit in a narrow AUC band (0.51–0.62); the top four are within 0.007 of each other.`,
   "The organisation can act on three things now: prospect the look-alike zips, test the retention offer, and use the simplest model that performs as well as the complex ones."],
  ["Data & Quality", "02_data_quality.png", "Can we trust the data behind every model?",
   "The headline states the reconciliation and validation result. KPIs give exact counts; the orders and starts/stops charts show coverage over time; the table lists order exclusions by year; the cards count profiling and tenure exclusions.",
   "Stops are recorded only from 2004, which is why the churn models train on 2004 starts and test on 2005. Anonymous, zero-value and unmatched-zip orders are small and stable by year.",
   "Every number in the report can be traced to the offline extracts and has been re-computed independently; the known data limits are visible, not hidden."],
  ["Market Look-Alike", "03_market_look_alike.png", "Which untapped markets resemble our best ones?",
   "Pick a target zip: the KPIs compare its penetration with its five nearest look-alikes. The scatter places every look-alike zip by income and penetration (prospects in teal); the tables list the nearest neighbours to the target and the prospect zips ranked by households at stake. Right-click a zip to open Zip Profile.",
   `${fN(K.zips.prospects)} of ${fN(K.zips.lookalike)} look-alike zips are prospects; together they would add ${fN(K.zips.at_stake)} ordering households at their neighbours' penetration. The largest are in New York, San Francisco and Arlington.`,
   "Use the prospect list to target acquisition by market, starting with the largest households-at-stake zips, with control zips to measure lift."],
  ["Product Profiling", "04_product_profiling.png", "What should we promote where?",
   "The confusion matrix shows, for each predicted group (rows), how zips actually split in 2016 (darker = larger share). The bar shows national line share; the column chart shows accuracy rising with the number of past order lines in a zip.",
   `Accuracy is ${fP(T["Profiling Accuracy"])}, below the ${fP(T["Profiling Majority Baseline"])} majority baseline; BOOK dominates every row. Accuracy rises only to 41% in zips with 31+ lines.`,
   "Do not localise merchandising on order history; keep a national range led by BOOK and revisit when richer data (browsing, repeat orders) exists."],
  ["Order-Value Models", "05_order_value_models.png", "Can we predict high-value orders while value is drifting?",
   "Choose a lookup key to see its 2016 prediction and bias. The month-by-year chart shows the upward drift; the decile chart shows whether a key ranks orders (a falling line from D1 to D10 would be inverted; a rising one is useful); the bias chart shows every key under-predicting.",
   `AOV rose ${fP(T["AOV LfL Growth %"])} like for like, so all keys under-predict by 19–23%. The behavioural key ranks best (top/bottom decile ratio 3.8x); geographic keys barely rank.`,
   "Re-base order-value lookups at least quarterly and use the behavioural key for ranking; treat absolute predictions as biased until re-based."],
  ["Churn Lookup Models", "06_churn_lookup_models.png", "Who leaves in the first year, and which attribute tells us?",
   "Choose a lookup key to see its predicted 2005 stop rate and AUC. The heat map shows stop rates by market and channel; the bar ranks single keys by AUC; the table lists every model with its 95% interval; the gains curve shows how many stoppers each key captures as more starts are contacted.",
   `Gotham Chain (31.8%), Metropolis Mail (30.0%) and Gotham Mail (27.7%) have the highest stop rates; Smallville Chain and Dealer are under 8%. MonthlyFee is the best single key (AUC ${num(T["Best Single-Key AUC"]).toFixed(3)}).`,
   "Use MonthlyFee-based scores as the minimum standard; contacting the riskiest 20% of starts reaches 20–29% of stoppers depending on the key, against 20% at random."],
  ["Bayesian Evidence", "07_bayesian_evidence.png", "How does each attribute shift the odds of a first-year stop?",
   "Each bar is a likelihood ratio: above 1 raises the odds of a stop, below 1 lowers them. The paired columns compare actual 2004 rates with Naive Bayes for each market × channel cell; the heat map shows the residual (red = more stops than Naive Bayes predicts).",
   "Chain (1.79), February starts (1.55), Mail (1.50) and the Top rate plan (1.49) raise the odds most; Smallville (0.29) and Store (0.50) lower them. The independence assumption misses Gotham Chain by 11.8 points.",
   "Naive Bayes is a cheap, explainable way to combine evidence, but interaction cells such as Gotham Chain need a correction or a lookup override."],
  ["Model Robustness", "08_model_robustness.png", "Are the models stable, well calibrated and supported by enough data?",
   "KPIs describe lookup-cell sparsity (cells under 500 training starts fall back). The left chart ranks models by calibration error (lower is better); the right ranks the share of stoppers captured in the riskiest 20%.",
   "48% of Market × Channel × MonthlyFee cells are small but hold only 1.5% of starts. The best rankers (logistic regression, Naive Bayes + MonthlyFee) have the largest calibration errors (7–8 points).",
   "Use the models to rank, not as probabilities, unless they are recalibrated; sparsity is not a practical risk with the fallback rule."],
  ["Retention Targeting", "09_retention_targeting.png", "How many new subscribers should we contact, and what is it worth?",
   "Set the scoring key, contact depth, offer cost, save rate and months of fee saved; the KPIs and headline recompute. The net-value curve shows realised value on 2005 starts by contact depth for four targeting rules; the columns show the best achievable value by offer cost and save rate; the table is the ranked contact plan (right-click a segment for Segment Profile).",
   `At the defaults (MonthlyFee key, 20% contact, £20 offer, 20% save, 12 months) the plan reaches 96,109 would-be stoppers at 1.40x random for ${fGBP(4552179)} net. Ranking by expected value peaks at about 40% contact (${fGBP(11780196)}).`,
   "Contact by expected value, not risk alone, and measure the save rate in a controlled test before scaling: at a 10% save rate the best value at a £20 offer falls from £11.8M to £1.9M."],
  ["Zip Profile", "10_zip_profile.png", "Everything we know about one market (drill-through).",
   "Opened from any zip. The strip shows the zip's look-alike, prospect and profiling results; the KPIs give census and order facts; the charts show revenue, AOV and product mix over time. Shown here for zip 10021.",
   "10021 has 8.2% penetration against 2.8% implied by its neighbours: it is a benchmark market, not a prospect.",
   "Use the page to brief local teams and to sense-check a prospect before investing."],
  ["Segment Profile", "11_segment_profile.png", "Everything we know about one subscriber segment (drill-through).",
   "Opened from the contact plan. The strip shows the segment's attributes, decision and priority; the KPIs compare predicted and actual 2005 risk and the segment's value; the charts show starts by year, training vs test stop rate and stop rate by fee band. Shown here for Gotham | Chain | Top | £100+.",
   "Priority 1: predicted risk 64.3% vs actual 65.9% on 2005 starts, so the model is well calibrated for this segment.",
   "Use the page to agree the offer and channel for each segment with the retention team."],
  ["Glossary & Method", "12_glossary_method.png", "How to read this report, and how sure can we be?",
   "The register lists every hypothesis with its evidence and verdict (teal supported, amber partly, red rejected); the glossary defines the terms used on the pages.",
   `${vc("Supported")} supported, ${vc("Partly supported")} partly supported and ${vc("Rejected")} rejected under rules fixed before the analysis.`,
   "Read every headline together with its verdict and caveat; rejected hypotheses are findings that prevent wasted spend."],
];
P("Page index (page numbers refer to this document):");
C.push(new Table({ width: { size: W, type: WidthType.DXA }, columnWidths: [700, 4000, 4660], rows: [
  new TableRow({ tableHeader: true, children: ["#", "Report page", "Walkthrough"].map((h, i) => new TableCell({ borders, width: { size: [700, 4000, 4660][i], type: WidthType.DXA },
    shading: { fill: RED, type: ShadingType.CLEAR, color: "auto" }, margins: { top: 50, bottom: 50, left: 80, right: 80 },
    children: [new Paragraph({ children: [new TextRun({ text: h, bold: true, color: WHITE, font: FONT, size: 18 })] })] })) }),
  ...PG.map((p, i) => new TableRow({ children: [
    new TableCell({ borders, width: { size: 700, type: WidthType.DXA }, margins: { top: 40, bottom: 40, left: 80, right: 80 }, children: [new Paragraph({ children: [new TextRun({ text: String(i + 1), font: FONT, size: 17 })] })] }),
    new TableCell({ borders, width: { size: 4000, type: WidthType.DXA }, margins: { top: 40, bottom: 40, left: 80, right: 80 }, children: [new Paragraph({ children: [new TextRun({ text: p[0], font: FONT, size: 17 })] })] }),
    new TableCell({ borders, width: { size: 4660, type: WidthType.DXA }, margins: { top: 40, bottom: 40, left: 80, right: 80 }, children: [new Paragraph({ children: xref(`pg${i + 1}`, `Section 4.${i + 2}`) })] }),
  ] })),
] }));
tcap("Report pages and where each is described");
PG.forEach((p, i) => {
  pageBreak();
  H2(`4.${i + 2} ${p[0]}`);
  P(`**Business question:** ${p[2]}`);
  image(path.join(IMG, "pages", p[1]), 620, `Report page ${i + 1}: ${p[0]}`, `pg${i + 1}`);
  P(`**How to read it.** ${p[3]}`);
  P(`**Insight.** ${p[4]}`);
  P(`**Board interpretation.** ${p[5]}`);
});

// =====================================================================================================================
// 5 PYTHON ANALYTICS AND HYPOTHESES
// =====================================================================================================================
H1("5. Python Analytics and Hypotheses");
P("Ten notebooks in _PythonNotebook share one library (dmlib: config, io, prep, stats, models, viz, report). Each follows the same structure: introduction and hypotheses with written decision rules, review, methodology, analysis, conclusion (hypothesis register) and recommendations, with a data-caveats paragraph. Notebooks run top to bottom in a fresh process (run_notebooks.py) with zero errors and zero warnings; every figure is checked automatically for clipping, overlaps and missing titles and inspected by eye.");
table(["Notebook", "Purpose", "Hypotheses"], [
  ["01 Data preparation", "Rebuild the order, zip, product and subscriber layers from _Data\\raw; reconcile 13 figures to DAX; data dictionary", "-"],
  ["02 Method cross-checks", "40 statistics computed two independent ways (e.g. AUC from ranks and from the ROC integral)", "-"],
  ["03 Market look-alike", "Penetration, z-scores, k-NN validation, prospects, census segments", "H1, H2"],
  ["04 Product profiling", "Out-of-time profiling lookup, confusion matrix, kappa, binary vs multi-class", "H3, H4"],
  ["05 Order-value models", "Drift tests, lookup keys, bias, decile average-value charts", "H5, H6"],
  ["06 Churn lookup models", "Single and multi-attribute lookups, gains, ROC, DeLong intervals", "H7, H8"],
  ["07 Naive Bayes", "Likelihood ratios, independence test, scoring with missing evidence, calibration", "H9"],
  ["08 Robustness and benchmarks", "Cell sparsity, AUC by market, logistic regression, tree and boosting benchmarks", "H10"],
  ["09 Targeting economics", "Net value by contact depth and rule, sensitivity, segment contact plan", "H11"],
  ["10 Power BI exports", "zip_analytics, segment_scores, model_results, hypothesis_results + manifest", "-"],
], [2600, 5560, 1200]);
tcap("Notebooks");
const NB = [
  ["5.1 Market look-alike (notebook 03)", ["H1", "H2"], [["03_penetration_vs_income_education.png", "Penetration against income and college share"], ["03_knn_validation.png", "Leave-one-out error of the look-alike estimators"], ["03_prospects.png", "Observed vs implied penetration and prospect zips"]]],
  ["5.2 Product profiling (notebook 04)", ["H3", "H4"], [["04_confusion_matrix.png", "Profiling confusion matrix (2016, out of time)"], ["04_accuracy_by_volume.png", "Profiling accuracy by order volume"]]],
  ["5.3 Order-value models (notebook 05)", ["H5", "H6"], [["05_aov_trend.png", "Average order value trend"], ["05_average_value_chart.png", "Average-value (decile) chart by lookup key"]]],
  ["5.4 Churn lookup models (notebook 06)", ["H7", "H8"], [["06_gains_roc.png", "Cumulative gains and ROC on 2005 starts"], ["06_auc_leaderboard.png", "Out-of-time AUC with 95% intervals"]]],
  ["5.5 Naive Bayes (notebook 07)", ["H9"], [["07_likelihood_ratios.png", "Likelihood ratios by attribute value"], ["07_independence_test.png", "Naive Bayes independence stress test"], ["07_calibration.png", "Calibration before and after recalibration"]]],
  ["5.6 Robustness and benchmarks (notebook 08)", ["H10"], [["08_cell_sparsity.png", "Lookup-cell sparsity"], ["08_model_leaderboard.png", "Explainable models against machine-learning benchmarks"]]],
  ["5.7 Targeting economics (notebook 09)", ["H11"], [["09_net_value_curve.png", "Net value by contact depth and targeting rule"], ["09_sensitivity.png", "Sensitivity to offer cost and save rate"], ["09_segment_targets.png", "Segment contact plan"]]],
];
NB.forEach(([title, hs, figs]) => {
  H2(title);
  figs.forEach(([f, cap]) => { if (fs.existsSync(path.join(NBIMG, f))) image(path.join(NBIMG, f), 560, cap); });
  table(["ID", "Evidence", "Verdict"], hs.map(h => [h, H[h].evidence, H[h].verdict]), [600, 7160, 1600], { verdictCol: 2 });
  tcap(`Verdicts: ${hs.join(", ")}`);
  hs.forEach(h => P(`**Caveat (${h}).** ${H[h].caveat}`, { run: { size: 18 } }));
});
H2("5.8 Model leaderboard");
table(["Model", "AUC", "95% CI", "Capture at 20%", "ECE (points)"], K.leaderboard.map(r => [r.item, r.AUC.toFixed(4),
  `${r["AUC 95% CI low"].toFixed(4)}–${r["AUC 95% CI high"].toFixed(4)}`, fP(r["Capture at 20%"]), r["ECE (points)"].toFixed(2)]), [3360, 1100, 1900, 1600, 1400]);
tcap("Churn models on 2005 starts (out of time)");

// =====================================================================================================================
// 6 RECOMMENDATIONS AND PLAYBOOK
// =====================================================================================================================
H1("6. Recommendations and Playbook");
H2("6.1 Recommendations");
table(["#", "Recommendation", "Evidence", "Owner", "Report page"], [
  ["1", "Pilot acquisition in the top prospect zips with matched control zips.", `H1, H2 supported; ${fN(K.zips.prospects)} prospects, ${fN(K.zips.at_stake)} households at stake`, "Marketing", "Market Look-Alike"],
  ["2", "Run a randomised retention test (treatment vs hold-out) on the contact segments to measure the save rate.", "H11 partly supported; value depends on the assumed 20% save rate", "Retention / CRM", "Retention Targeting"],
  ["3", "Score new starts with Naive Bayes + MonthlyFee (or logistic regression); fall back to the MonthlyFee lookup.", "H7, H9, H10 supported; AUC 0.617–0.619", "Analytics", "Churn Lookup Models"],
  ["4", "Contact by expected value per contact, not by risk alone.", `Value ranking peaks at ${fGBP(11780196)} vs ${fGBP(11018747)} for risk ranking`, "Retention / Finance", "Retention Targeting"],
  ["5", "Use scores to rank; recalibrate before quoting them as probabilities.", "ECE 2–8 points; best rankers least calibrated", "Analytics", "Model Robustness"],
  ["6", "Re-base order-value lookups quarterly; rank with the behavioural key.", "H5, H6 supported; bias -19% to -23%", "Finance / Analytics", "Order-Value Models"],
  ["7", "Keep merchandising national until richer behavioural data exists.", "H3 rejected; kappa 0.05", "Merchandising", "Product Profiling"],
  ["8", "Add usage and billing attributes to the churn data to raise the ceiling.", "H10: algorithms are not the constraint", "Data", "Model Robustness"],
], [400, 3200, 2860, 1400, 1500]);
tcap("Recommendations with evidence and owners");
H2("6.2 Action plan by horizon");
table(["Horizon", "Actions", "Success measure"], [
  ["0–3 months", "Select 50 prospect zips and 50 matched controls; design the retention test (offer, hold-out size, measurement); switch contact ranking to expected value.", "Test and control groups agreed; baseline penetration and stop rates recorded."],
  ["3–6 months", "Run both tests; refresh the extracts monthly and rerun notebooks 01–10; re-base order-value lookups.", "Measured lift in prospect zips; measured save rate with confidence interval."],
  ["6–12 months", "Scale what pays back; recalibrate risk scores; add usage/billing attributes; review profiling with richer data.", "Net value per contact above break-even; AUC above 0.62 with new attributes."],
], [1500, 4900, 2960]);
tcap("Action plan");

// =====================================================================================================================
// 7 OPERATIONS AND MAINTENANCE
// =====================================================================================================================
H1("7. Operations and Maintenance");
H2("7.1 Refresh procedure");
newList();
N("When new source data is available, re-extract the source tables to _Data\\raw (run_extract.cmd) and regenerate the manifest (_Data\\build_manifest.py); compare rows and SHA-256 with the previous manifest.");
N("Run the notebooks in order: py -3.12 _PythonNotebook\\run_notebooks.py (fresh process per notebook, outputs embedded). Check that every hypothesis register and figure check passes.");
N("Open PBIReport.pbip in Power BI Desktop, refresh, and save (Ctrl+S). Large tables refresh in Desktop, not through the modelling tool.");
N("Re-validate: py -3.12 _DaxValidation\\export_reference.py, then py -3.12 _DaxValidation\\build_notebook.py; summary.json must show result PASS.");
N("If the report layout changes, edit _staging\\build_report.py, run it, validate with powerbi-report-author, and install with Desktop closed (--install) or reload a live window (--install --live).");
H2("7.2 Change management");
table(["Asset", "Format", "How to change", "Control"], [
  ["Semantic model", "TMDL (PBIReport.SemanticModel)", "Desktop or the modelling tool; save and verify TMDL on disk", "Backup to _backup; approval for logic changes; DAX validation rerun"],
  ["Report", "PBIR (PBIReport.Report)", "_staging\\build_report.py (pages generated from code)", "PBIR schema validation; field check against the TMDL catalogue; screenshot review"],
  ["Python", "dmlib + src\\*.py → .ipynb", "Edit src and the library; rerun run_notebooks.py", "Zero errors/warnings; figure checks; manifest checksums"],
  ["Validation", "_DaxValidation\\daxval", "Add any new measure to dax_engine.py and a grain to queries.dax", "Every measure covered; 0 failures"],
  ["Documentation", "_doc\\build generators", "Rerun the content, diagram and document generators", "Fields updated in Word; PDF exported"],
], [1700, 2300, 2900, 2460]);
tcap("Change management by asset");
H2("7.3 Reconciliation controls");
table(["Control", "Check", "Where"], [
  ["Extract completeness", "Rows and SHA-256 per extract against the previous manifest", "_Data\\raw\\_manifest.csv"],
  ["Model load", "Model row counts equal manifest rows", "notebook 00 (Step 2)"],
  ["Python vs DAX", "13 headline figures equal (notebook 01); every measure equal (notebook 00)", "_PythonNotebook, _DaxValidation"],
  ["Python outputs", "Rows, columns and SHA-256 per CSV; integrated totals reconcile", "_PythonNotebook\\outputs\\_manifest.csv"],
  ["Report", "0 PBIR errors; every field exists in the model", "build_report.py, powerbi-report-author validate"],
], [2400, 4560, 2400]);
tcap("Reconciliation controls");
H2("7.4 Known limitations");
B("Stops are recorded only from 2004; earlier starts are left-truncated, so churn models use 2004 and 2005 starts only.");
B("2016 orders run to 20 September; year-on-year comparisons use January–September.");
B("Every retail customer has one order; repeat-purchase behaviour cannot be modelled.");
B("Churn models use start-time attributes only (market, channel, rate plan, fee, start month); their ceiling is about AUC 0.62.");
B("Save rate (20%), offer cost (£20) and value (12 months of fee) are assumptions to be replaced by test results.");
B("Profiling relies on very few lines per zip; accuracy cannot beat the majority baseline with this data.");

// =====================================================================================================================
// APPENDICES
// =====================================================================================================================
H1("Appendix A. Measure Dictionary");
P(`All ${K.measures.length} measures, grouped by display folder, with format string, description and DAX expression.`);
const folders = [...new Set(K.measures.map(m => m.display_folder))].sort();
folders.forEach(f => {
  H2(`A. ${f}`);
  table(["Measure", "Format", "Description", "DAX"], K.measures.filter(m => m.display_folder === f).map(m => [m.measure, m.format_string || "", m.description,
    String(m.expression || "").replace(/\t/g, "  ")]), [1800, 1000, 2700, 3860], { size: 15, mono: [3], allowSplit: true });
  tcap(`Measures in ${f}`);
});
H1("Appendix B. Column Dictionary");
P("Columns of every model table (calculated columns marked), with data type, format, sort-by column and description where one is set.");
const tabs = [...new Set(K.columns.map(c => c.table))].filter(t => t !== "_Measures");
tabs.forEach(t => {
  H3(t);
  table(["Column", "Type", "Kind", "Format / sort by", "Description"], K.columns.filter(c => c.table === t).map(c => [c.column + (c.is_hidden ? " (hidden)" : ""),
    c.data_type || "", c.kind || "", [c.format_string, c.sort_by ? "sort: " + String(c.sort_by).replace(/'/g, "") : ""].filter(Boolean).join("; "), c.description || ""]),
    [2000, 900, 1100, 1800, 3560], { size: 15, allowSplit: true });
  tcap(`Columns of ${t}`);
});
H1("Appendix C. Hypothesis Register");
K.hypotheses.forEach(h => {
  H3(`${h.id} — ${h.verdict}`);
  table(["Field", "Detail"], [["Pillar", h.pillar], ["Hypothesis", h.hypothesis], ["Decision rule", h.decision_rule], ["Evidence", h.evidence],
    ["Effect", h.effect === null ? "" : Number(h.effect).toFixed(4) + (h.ci_low !== null ? `  (95% CI ${Number(h.ci_low).toFixed(4)} to ${Number(h.ci_high).toFixed(4)})` : "")],
    ["Verdict", h.verdict], ["Caveat", h.caveat], ["Notebook", String(h.notebook).padStart(2, "0")]], [1700, 7660], { size: 16 });
  tcap(`Hypothesis ${h.id}`);
});
H1("Appendix D. Python Data Dictionary");
table(["File", "Column", "Type", "Non-null", "Example"], K.data_dictionary.map(r => [r.file, r.column, r.dtype, fN(r.non_null), String(r.example ?? "")]),
  [2200, 2300, 1100, 1300, 2460], { size: 15, allowSplit: true });
tcap("Python output columns");
H1("Appendix E. Manifests");
H2("E.1 Offline extracts (_Data\\raw)");
table(["Table", "File", "Rows", "Cols", "Bytes", "SHA-256"], K.raw_manifest.map(m => [m.table, m.file, fN(m.rows), m.columns, fN(m.bytes), m.sha256]),
  [1300, 1500, 1100, 600, 1200, 3660], { size: 14, mono: [5] });
tcap("Offline extract manifest");
H2("E.2 Python outputs (_PythonNotebook\\outputs)");
table(["File", "Rows", "Cols", "Bytes", "SHA-256"], K.py_manifest.map(m => [m.file, fN(m.rows), m.columns, fN(m.bytes), m.sha256]),
  [2200, 1000, 700, 1100, 4360], { size: 14, mono: [4] });
tcap("Python output manifest");
H1("Appendix F. Glossary");
table(["Term", "Meaning"], [
  ["AUC", "Area under the ROC curve: the chance a random stopper is ranked above a random stayer; 0.5 = no skill, 1 = perfect."],
  ["Average-value (decile) chart", "Actual mean value in each decile of predicted value; a rising line means the model ranks correctly."],
  ["Balanced accuracy", "Mean recall across classes; corrects accuracy for unequal class sizes."],
  ["Break-even stop risk", "Risk at which the expected saved value equals the offer cost."],
  ["Cumulative gains", "Share of all stoppers captured when contacting the riskiest x% of starts."],
  ["DeLong interval", "Confidence interval for an AUC (or a difference of two AUCs on the same cases)."],
  ["Drill-through", "Report navigation that opens a detail page filtered to the selected zip or segment."],
  ["ECE", "Expected calibration error: average gap between predicted and actual rates across score bins, in percentage points."],
  ["First-year stop", "A subscriber who stops within 365 days of starting."],
  ["Household penetration", "Ordering households divided by census households in a zip."],
  ["Implied penetration", "Mean penetration of a zip's five nearest look-alikes."],
  ["Kappa (κ)", "Agreement beyond chance; 0 = no better than chance."],
  ["Lift", "Capture rate divided by the share contacted (random = 1.0x)."],
  ["Likelihood ratio", "How much an attribute value multiplies the odds of a stop."],
  ["Look-alike", "A zip close to another on z-scored median income and college share."],
  ["Lookup model", "A model that predicts the training-period average for each cell of one or more attributes, with fallback for small cells."],
  ["Naive Bayes", "Combines likelihood ratios multiplicatively, assuming attributes are independent given the outcome."],
  ["Out of time", "Built on one period and evaluated on a later one."],
  ["Prospect zip", "A look-alike zip whose penetration is well below its implied penetration."],
  ["What-if parameter", "A report slicer that sets an assumption (contact %, offer cost, save rate, months saved)."],
], [2600, 6760]);
tcap("Glossary");

// =====================================================================================================================
const doc = new Document({
  creator: "Analytics Team", title: "Data Mining Models Solution — Master Documentation", description: "Master documentation",
  features: { updateFields: true },
  styles: {
    default: { document: { run: { font: FONT, size: 20, color: INK } } },
    paragraphStyles: [
      { id: "Heading1", name: "Heading 1", basedOn: "Normal", next: "Normal", quickFormat: true, run: { size: 34, bold: true, color: RED, font: FONT },
        paragraph: { spacing: { before: 120, after: 200 }, outlineLevel: 0, keepNext: true, border: { bottom: { style: BorderStyle.SINGLE, size: 12, color: RED, space: 4 } } } },
      { id: "Heading2", name: "Heading 2", basedOn: "Normal", next: "Normal", quickFormat: true, run: { size: 26, bold: true, color: INK, font: FONT },
        paragraph: { spacing: { before: 280, after: 120 }, outlineLevel: 1, keepNext: true } },
      { id: "Heading3", name: "Heading 3", basedOn: "Normal", next: "Normal", quickFormat: true, run: { size: 22, bold: true, color: TEAL, font: FONT },
        paragraph: { spacing: { before: 200, after: 80 }, outlineLevel: 2, keepNext: true } },
      { id: "Caption", name: "Caption", basedOn: "Normal", next: "Normal", quickFormat: true, run: { size: 16, italics: true, color: DARK, font: FONT },
        paragraph: { spacing: { before: 60, after: 220 } } },
    ],
  },
  numbering: { config: [
    { reference: "bul", levels: [{ level: 0, format: LevelFormat.BULLET, text: "■", alignment: AlignmentType.LEFT, style: { run: { color: RED, size: 14 }, paragraph: { indent: { left: 540, hanging: 300 } } } }] },
    { reference: "num", levels: [{ level: 0, format: LevelFormat.DECIMAL, text: "%1.", alignment: AlignmentType.LEFT, style: { paragraph: { indent: { left: 540, hanging: 340 } } } }] },
  ] },
  sections: [{
    properties: { page: { size: { width: 12240, height: 15840 }, margin: { top: 1300, bottom: 1200, left: 1440, right: 1440 } } },
    headers: { default: new Header({ children: [new Paragraph({ border: { bottom: { style: BorderStyle.SINGLE, size: 24, color: RED, space: 4 } },
      children: [new TextRun({ text: "Data Mining Models Solution  |  Master Documentation", font: FONT, size: 16, color: DARK }),
                 new TextRun({ text: `\tv${VERSION} — ${ISSUED}`, font: FONT, size: 16, color: RED })], tabStops: [{ type: "right", position: W }] })] }) },
    footers: { default: new Footer({ children: [new Paragraph({ alignment: AlignmentType.RIGHT, children: [
      new TextRun({ text: "Page ", font: FONT, size: 16, color: DARK }), new TextRun({ children: [PageNumber.CURRENT], font: FONT, size: 16, color: DARK })] })] }) },
    children: C,
  }],
});
const out = path.join(__dirname, "..", "Data_Mining_Models_Solution_Documentation.docx");
Packer.toBuffer(doc).then(b => { fs.writeFileSync(out, b); console.log("Wrote", out, b.length, "bytes;", nFig, "figures,", nTab, "tables"); });
