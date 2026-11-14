// Decision-science walkthrough for senior management (.docx; PDF exported from Word with finalize_master.ps1 -Name).
// Run from _doc\build after build_master_content.py, build_walkthrough_content.py, crop_visuals.py and make_diagrams.py:
//   node build_walkthrough.js  ->  ..\Decision_Science_Walkthrough.docx
const fs = require("fs");
const path = require("path");
const {
  Document, Packer, Paragraph, TextRun, Table, TableRow, TableCell, WidthType, ShadingType, AlignmentType, HeadingLevel,
  LevelFormat, BorderStyle, PageBreak, Header, Footer, PageNumber, TableOfContents, VerticalAlign, ImageRun, SimpleField,
} = require("docx");

const ROOT = path.join(__dirname, "..", "..");
const K = JSON.parse(fs.readFileSync(path.join(__dirname, "master_content.json"), "utf8"));
const D = JSON.parse(fs.readFileSync(path.join(__dirname, "walkthrough_content.json"), "utf8"));
const V = JSON.parse(fs.readFileSync(path.join(ROOT, "_doc", "images", "visuals", "visuals_index.json"), "utf8"));
const T = K.totals;
const IMG = path.join(ROOT, "_doc", "images");
const RED = "E60000", DARK = "4A4D4E", INK = "25282B", TEAL = "007C92", LIGHT = "F4F4F4", MID = "BEBEBE", WHITE = "FFFFFF";
const FONT = "Arial", VERSION = "1.0", ISSUED = "14 November 2026", W = 9360;
const num = v => Number(v);
const fN = (v, d = 0) => num(v).toLocaleString("en-GB", { minimumFractionDigits: d, maximumFractionDigits: d });
const fP = (v, d = 1) => (num(v) * 100).toFixed(d) + "%";
const fGBP = v => "£" + fN(v);
const LB = Object.fromEntries(K.leaderboard.map(r => [r.item, r]));
const H = Object.fromEntries(K.hypotheses.map(h => [h.id, h]));

// ---------- blocks ----------
const C = [];
const runs = (t, o = {}) => String(t).split(/(\*\*[^*]+\*\*)/g).filter(Boolean).map(p =>
  p.startsWith("**") ? new TextRun({ text: p.slice(2, -2), bold: true, font: FONT, ...o }) : new TextRun({ text: p, font: FONT, ...o }));
const P = (t, o = {}) => C.push(new Paragraph({ children: runs(t, o.run || {}), spacing: { after: 120, line: 276 }, keepNext: !!o.keepNext }));
const H1 = t => C.push(new Paragraph({ heading: HeadingLevel.HEADING_1, children: [new TextRun({ text: t, font: FONT })], pageBreakBefore: true }));
const H2 = (t, brk) => C.push(new Paragraph({ heading: HeadingLevel.HEADING_2, children: [new TextRun({ text: t, font: FONT })], pageBreakBefore: !!brk }));
const H3 = t => C.push(new Paragraph({ heading: HeadingLevel.HEADING_3, children: [new TextRun({ text: t, font: FONT })] }));
const B = t => C.push(new Paragraph({ numbering: { reference: "bul", level: 0 }, children: runs(t), spacing: { after: 60 } }));
let inst = 0;
const newList = () => { inst += 1; };
const N = t => C.push(new Paragraph({ numbering: { reference: "num", level: 0, instance: inst }, children: runs(t), spacing: { after: 60 } }));
const border = { style: BorderStyle.SINGLE, size: 4, color: MID };
const borders = { top: border, bottom: border, left: border, right: border };
function table(headers, rows, widths, opts = {}) {
  const size = opts.size || 17;
  C.push(new Table({ width: { size: widths.reduce((a, b) => a + b, 0), type: WidthType.DXA }, columnWidths: widths, rows: [
    new TableRow({ tableHeader: true, children: headers.map((h, i) => new TableCell({ borders, width: { size: widths[i], type: WidthType.DXA },
      shading: { fill: opts.headFill || RED, type: ShadingType.CLEAR, color: "auto" }, margins: { top: 50, bottom: 50, left: 80, right: 80 },
      verticalAlign: VerticalAlign.CENTER, children: [new Paragraph({ children: [new TextRun({ text: h, bold: true, color: WHITE, font: FONT, size: size + 1 })] })] })) }),
    ...rows.map((r, ri) => new TableRow({ cantSplit: true, children: r.map((c, i) => {
      const s = c === null || c === undefined ? "" : String(c);
      let color; if (opts.verdictCol === i) color = s === "Supported" ? TEAL : s === "Rejected" ? RED : "B36B00";
      return new TableCell({ borders, width: { size: widths[i], type: WidthType.DXA }, shading: { fill: ri % 2 ? LIGHT : WHITE, type: ShadingType.CLEAR, color: "auto" },
        margins: { top: 40, bottom: 40, left: 80, right: 80 }, children: s.split("\n").map(l => new Paragraph({ children: runs(l, { size, color, bold: color ? true : undefined }) })) });
    }) })),
  ] }));
}
let nFig = 0, nTab = 0;
function cap(kind, text) {
  const n = kind === "Figure" ? ++nFig : ++nTab;
  C.push(new Paragraph({ style: "Caption", keepLines: true, spacing: { before: 60, after: 200 }, children: [
    new TextRun({ text: `${kind} `, italics: true, size: 16, color: DARK, font: FONT }), new SimpleField(`SEQ ${kind} \\* ARABIC`, String(n)),
    new TextRun({ text: ` — ${text}`, italics: true, size: 16, color: DARK, font: FONT })] }));
}
function image(file, widthPx, caption, maxH = 760) {
  const buf = fs.readFileSync(file);
  const w0 = buf.readUInt32BE(16), h0 = buf.readUInt32BE(20);
  let width = widthPx, height = Math.round(widthPx * h0 / w0);
  if (height > maxH) { height = maxH; width = Math.round(maxH * w0 / h0); }
  C.push(new Paragraph({ alignment: AlignmentType.CENTER, keepNext: true, spacing: { before: 80, after: 40 },
    children: [new ImageRun({ type: "png", data: buf, transformation: { width, height }, altText: { title: caption, description: caption, name: path.basename(file) } })] }));
  cap("Figure", caption);
}
function callout(title, lines, fill = "FDE5E5", bar = RED, last = false) {
  C.push(new Table({ width: { size: W, type: WidthType.DXA }, columnWidths: [W], rows: [new TableRow({ cantSplit: true, children: [new TableCell({
    width: { size: W, type: WidthType.DXA }, shading: { fill, type: ShadingType.CLEAR, color: "auto" }, margins: { top: 100, bottom: 100, left: 200, right: 160 },
    borders: { top: { style: BorderStyle.NONE, size: 0, color: "auto" }, bottom: { style: BorderStyle.NONE, size: 0, color: "auto" },
               right: { style: BorderStyle.NONE, size: 0, color: "auto" }, left: { style: BorderStyle.SINGLE, size: 36, color: bar } },
    children: [new Paragraph({ children: [new TextRun({ text: title, bold: true, color: bar, font: FONT, size: 20 })], spacing: { after: 60 } }),
               ...lines.map(l => new Paragraph({ children: runs(l, { size: 19 }), spacing: { after: 50 } }))] })] })] }));
  if (!last) C.push(new Paragraph({ children: [], spacing: { after: 100 } }));
}
// One visual = large image + three-part commentary (what it shows / what it tells us / decision lever)
function visual(page, key, note) {
  const v = V.find(r => r.page === page && r.key === key);
  const wide = !v.w || v.w > 700;
  image(path.join(IMG, "visuals", v.file), wide ? 620 : 560, `${v.page_name}: ${v.title}`, wide ? 380 : 470);
  if (note.shows) P(`**What it shows.** ${note.shows}`);
  if (note.tells) P(`**What it tells us.** ${note.tells}`);
  if (note.decision) callout("Decision lever", [note.decision], "E5F2F4", TEAL);
}

// =====================================================================================================================
// TITLE + CONTENTS
// =====================================================================================================================
C.push(new Paragraph({ children: [], spacing: { before: 1500 } }));
C.push(new Paragraph({ border: { bottom: { style: BorderStyle.SINGLE, size: 48, color: RED, space: 8 } }, children: [] }));
C.push(new Paragraph({ spacing: { before: 400, after: 200 }, children: [new TextRun({ text: "From Patterns to Decisions", font: FONT, size: 56, bold: true, color: INK })] }));
C.push(new Paragraph({ spacing: { after: 300 }, children: [new TextRun({ text: "Decision-Science Walkthrough of the Data Mining Models Solution", font: FONT, size: 30, color: RED })] }));
P("For senior management: what the solution shows, how to read every report page, and the business decisions it informs.", { run: { color: DARK, size: 22 } });
C.push(new Paragraph({ children: [], spacing: { before: 900 } }));
table(["Item", "Detail"], [
  ["Audience", "Executive sponsors and heads of marketing, retention, merchandising and finance"],
  ["Version / date", `v${VERSION} — ${ISSUED}`],
  ["Built on", "The finished Power BI report (12 pages), semantic model and Python analytics. Every chart shown is a screenshot of the live report."],
  ["Companion documents", "Master documentation (technical detail and appendices) and the living plan, both in _doc"],
], [2300, 7060]);
C.push(new Paragraph({ children: [new PageBreak()] }));
C.push(new Paragraph({ children: [new TextRun({ text: "Contents", font: FONT, size: 32, bold: true, color: RED })], spacing: { after: 200 } }));
C.push(new TableOfContents("Contents", { hyperlink: true, headingStyleRange: "1-2" }));
C.push(new Paragraph({ children: [new TextRun({ text: "List of Figures", font: FONT, size: 28, bold: true, color: RED })], spacing: { before: 400, after: 160 }, pageBreakBefore: true }));
C.push(new TableOfContents("Figures", { hyperlink: true, captionLabelIncludingNumbers: "Figure" }));

// =====================================================================================================================
// AT A GLANCE
// =====================================================================================================================
H1("The Decisions at a Glance");
callout("Five decisions this solution informs", [
  `**1. Where to acquire customers:** ${fN(K.zips.prospects)} prospect zips look like our best markets but under-perform them; ${fN(K.zips.at_stake)} more ordering households if they reached their neighbours' level.`,
  `**2. Whom to retain, and how deeply:** contacting new subscribers ranked by expected value, at a £20 offer and an assumed 20% save rate, would have returned ${fGBP(K.segments.realised)} on 2005 starts (${K.segments.contact} of ${K.segments.total} segments).`,
  `**3. Which model to trust:** an explainable Naive Bayes + MonthlyFee score ranks as well as machine learning (AUC ${LB["Naive Bayes + MonthlyFee"].AUC.toFixed(3)} vs ${LB["Gradient boosting"].AUC.toFixed(3)} for gradient boosting).`,
  `**4. How to plan order value:** value is drifting up ${fP(T["AOV LfL Growth %"])} a year like for like; historical averages under-predict by about a fifth and must be re-based.`,
  `**5. What not to do:** do not localise merchandising on order history; the lookup is worse than always promoting BOOK (${fP(T["Profiling Accuracy"])} vs ${fP(T["Profiling Majority Baseline"])}).`,
]);
table(["Decision", "Owner", "Report page", "Key metric", "Value today"], [
  ["Prospect look-alike markets", "Marketing", "Market Look-Alike", "Households at stake in prospect zips", fN(K.zips.at_stake)],
  ["Retention contact depth and offer", "Retention / CRM", "Retention Targeting", "Net value at defaults (MonthlyFee key, 20% contact)", fGBP(4552179)],
  ["Contact plan by segment", "Retention / Finance", "Retention Targeting", "Realised net value of the plan (2005 starts)", fGBP(K.segments.realised)],
  ["Churn score to deploy", "Analytics", "Churn Lookup Models", "Best out-of-time AUC", LB["Logistic regression"].AUC.toFixed(3)],
  ["Order-value planning", "Finance", "Order-Value Models", "Like-for-like AOV growth", fP(T["AOV LfL Growth %"])],
  ["Merchandising localisation", "Merchandising", "Product Profiling", "Profiling accuracy vs baseline", `${fP(T["Profiling Accuracy"])} vs ${fP(T["Profiling Majority Baseline"])}`],
], [2300, 1500, 1700, 2360, 1500]);
cap("Table", "Decisions, owners and the metric behind each");

// =====================================================================================================================
// 1 SOLUTION OVERVIEW
// =====================================================================================================================
H1("1. Solution Overview");
H2("1.1 The business problem");
P(`The organisation runs two businesses on one data platform: a multi-channel retailer (${fN(T["Orders"])} orders, ${fM(T["Revenue"])} revenue, October 2009 to September 2016) and a subscription business (${fN(T["Subscriber Starts"])} subscriber starts across three markets and four channels). Both generate far more data than standard reporting uses. Five questions were open:`);
B("**Acquisition:** which markets resemble our best ones but are under-served?");
B("**Merchandising:** which product family should we promote in each market?");
B("**Order value:** can we predict high-value orders when order value keeps rising?");
B("**Retention:** which new subscribers will leave in their first year, and is it worth contacting them?");
B("**Trust:** are simple, explainable models good enough, or do we need complex ones?");
H2("1.2 Goal and objectives");
P("**Goal:** turn patterns in the data into ranked lists and budget decisions that managers can act on, using models that are explainable and proven on data they were not built on.");
newList();
N("Find look-alike markets and size the opportunity in households.");
N("Test whether order history can tell us what to promote where.");
N("Measure how far order value is drifting and which models still rank orders correctly.");
N("Score first-year churn risk and choose the best explainable model.");
N("Convert risk scores into a contact plan with a cost, a cut-off and a net value.");
H2("1.3 Hypotheses");
P(`Eleven hypotheses were written with their decision rules before any analysis. ${K.hypotheses.filter(h => h.verdict === "Supported").length} were supported, ${K.hypotheses.filter(h => h.verdict === "Partly supported").length} partly supported and ${K.hypotheses.filter(h => h.verdict === "Rejected").length} rejected; the rejections are as valuable as the confirmations because they stop spend on approaches that do not work.`);
table(["ID", "Hypothesis", "Verdict"], K.hypotheses.map(h => [h.id, h.hypothesis, h.verdict]), [600, 7360, 1400], { verdictCol: 2 });
cap("Table", "Hypotheses and verdicts");

// =====================================================================================================================
// 2 REVIEW
// =====================================================================================================================
H1("2. Review: Context and Practical Relevance");
P("The techniques used here — look-alike (nearest-neighbour) models, lookup models, Naive Bayes and cumulative-gains evaluation — come from the data-mining reference material supplied with the project. They remain the workhorses of marketing and retention analytics for three reasons:");
B("**They are explainable.** A lookup is a table of rates; a Naive Bayes score is a product of likelihood ratios. A campaign manager can see why a market or a subscriber was selected.");
B("**They are cheap to run and to refresh.** They need no specialist infrastructure and can be recomputed in the semantic model.");
B("**They are measured the way campaigns are run.** Gains and lift answer the operational question: if we contact the top x%, how many of the people we care about do we reach?");
P("Their known weaknesses are drift over time, sparse cells and the independence assumption in Naive Bayes. This solution tests each of them explicitly: every model is built on one period and judged on a later one; cells with fewer than 500 starts fall back to coarser levels; Naive Bayes is stress-tested against actual rates; and the simple models are benchmarked against logistic regression, decision trees and gradient boosting.");
callout("Why this matters for decisions", [
  "A model that looks good on the data it was built on can still fail on next year's customers. Out-of-time testing, confidence intervals and calibration checks are what make the numbers in this document safe to budget against.",
]);

// =====================================================================================================================
// 3 METHODOLOGY
// =====================================================================================================================
H1("3. Methodology");
H2("3.1 Techniques applied");
table(["Business question", "Technique", "How it is judged"], [
  ["Which markets resemble our best?", "Household penetration by zip; z-scored nearest neighbours (k = 5) on income and education", "Leave-one-out error vs simpler estimators"],
  ["What to promote where?", "Profiling lookup: a zip's most popular product group before 2016 predicts 2016", "Accuracy, kappa and the majority-class baseline"],
  ["Which orders will be large?", "Numeric lookups by state, zip, channel, month, payment and behaviour", "Bias and decile (average-value) charts on Jan-Sep 2016"],
  ["Who leaves in year one?", "Lookup models by attribute; three-attribute lookups with fallback", "Cumulative gains, ROC and AUC with 95% intervals on 2005 starts"],
  ["How do attributes combine?", "Naive Bayes: odds × likelihood ratios", "AUC, independence stress test, calibration"],
  ["Are simple models enough?", "Logistic regression, decision tree and gradient boosting benchmarks", "AUC gap to the best explainable model"],
  ["Whom to contact?", "Targeting economics: contact depth, offer cost, save rate, value saved", "Net value on 2005 starts; sensitivity to assumptions"],
], [2400, 4000, 2960]);
cap("Table", "Techniques and how each is judged");
H2("3.2 From score to decision");
P("Every model in the solution follows the same decision chain, which the report makes visible:");
newList();
N("**Score** each market, order or subscriber (penetration estimate, predicted value, stop risk).");
N("**Rank** by the score and check the ranking out of time (gains, decile charts).");
N("**Set a cut-off** from the economics (break-even risk, contact depth, offer cost, save rate).");
N("**Size the impact** in households, pounds or saved subscribers, with the assumptions shown as slicers.");
H2("3.3 Quality assurance");
B(`Both Power BI and Python read the same offline extracts; ${K.validation.measures_in_model} DAX measures were re-computed independently in Python and agree on ${fN(K.validation.cells_compared)} values.`);
B("Notebooks run top to bottom with zero errors and warnings; 40 statistics are computed two independent ways.");
B("Hypothesis rules were fixed before the analysis; effect sizes, not p-values, decide (with millions of rows everything is statistically significant).");

H2("3.4 The semantic model", true);
P("The semantic model is the single source of every number on the report pages. It holds the retail star schema (orders, order lines, products, customers, campaigns, zips and the census), the subscription fact table, four tables of Python results, and a set of helper and What-if tables that drive the decision slicers.");
const modelShot = path.join(IMG, "model_view.png");
if (fs.existsSync(modelShot)) image(modelShot, 620, "Semantic model in Power BI Desktop (Model view)");
image(path.join(IMG, "data_model.png"), 620, "Semantic model: tables and relationships");
table(["Layer", "Tables", "Role in decisions"], [
  ["Retail facts", "Orders, OrderLines", "Revenue, order value, product mix and household penetration"],
  ["Retail dimensions", "Customers, Products, Campaigns, Calendar", "Households, product groups, channels and time"],
  ["Geography", "ZipCensus, ZipCounty", "Market size, income and education for the look-alike model"],
  ["Subscription fact", "Subscribers (5.07M rows)", "First-year stops, lookups, Naive Bayes and targeting"],
  ["Python results", "Zip Analytics, Segment Scores, Model Results, Hypothesis Results", "Prospect flags, segment risk and value, model comparisons and verdicts"],
  ["Decision helpers", "What-if (Contact %, Offer Cost, Save Rate, Value Months); key selectors", "Let managers change assumptions and see the impact"],
], [1900, 3500, 3960]);
cap("Table", "Model layers and their role");
P(`The model has ${K.tables.length} tables, ${K.relationships.length} relationships and ${K.measures.length} measures in ${K.measure_folders.length} numbered folders. Zip Analytics is related one-to-one in both directions with ZipCensus, so selecting prospect zips also filters orders and revenue; Segment Scores filters the subscriber table through a segment key.`);

H2("3.5 About the data", true);
const ABOUT = {
  Orders: ["Retail order headers: one row per order, with date, customer, campaign, ship-to zip, payment type and value.",
    "Every known customer has exactly one order; 3,424 orders are anonymous (customer 0). 2016 runs to 20 September, so year-on-year comparisons use January to September.",
    "Penetration (look-alike), order value, revenue trend."],
  OrderLines: ["Order line items: product, ship and bill dates, units and price.",
    "FREEBIE lines (zero value) and unclassified products are excluded from profiling (28,082 lines).",
    "Product mix and profiling."],
  Products: ["Product catalogue with product group (seven groups used in profiling) and full price.",
    "BOOK accounts for 44% of profiled lines; ARTWORK for most revenue.", "Profiling and merchandising decisions."],
  Customers: ["Customers and the household they belong to, with gender where known.",
    "16,204 customers have no gender recorded; households, not customers, are the unit for penetration.", "Household counts for penetration; behavioural order-value lookup."],
  Campaigns: ["Marketing campaigns with channel, discount and free-shipping flag.", "Thirteen channels; used to build the behavioural order-value key.", "Order-value lookup by channel."],
  Subscribers: ["One row per subscriber start: market, channel, rate plan, monthly fee, start and stop dates, stop type and tenure.",
    "Stops are recorded only from 2004, so models train on 2004 starts and test on 2005 starts; 2006 starts are excluded from the target (incomplete year).",
    "Churn scoring, Naive Bayes, targeting and the contact plan."],
  ZipCensus: ["US census attributes by zip (households, income, education, age and more).", "Zips with at least 1,000 households and at least one ordering household form the look-alike set (10,170).",
    "Look-alike model and market sizing."],
  ZipCounty: ["Zip to county mapping with county population and area.", "Used for geographic context of orders.", "Geography."],
  Calendar: ["Date table 1950–2050 with holidays, marked as the model's date table.", "Drives every time comparison (year, month, prior year).", "All time-based measures."],
};
Object.entries(ABOUT).forEach(([t, [what, notes, use]]) => {
  const d = D[t];
  H3(`${t}`);
  P(`**What it is.** ${what} **Size:** ${fN(d.rows)} rows, ${d.columns} columns${d.from ? `; ${d.from} to ${d.to}` : ""}.`);
  P(`**Quality notes.** ${notes} **Feeds:** ${use}`);
  table(d.sample_cols, d.sample.map(r => r.map(x => String(x).length > 22 ? String(x).slice(0, 21) + "…" : x)),
    d.sample_cols.map(() => Math.floor(W / d.sample_cols.length)), { size: 14, headFill: DARK });
  cap("Table", `${t}: three sample rows`);
});

// =====================================================================================================================
// 4 ANALYSIS & INSIGHTS
// =====================================================================================================================
H1("4. Analysis and Insights: the Report as a Decision Tool");
P("Each report page answers one business question. For every page this section shows the header and headline, the KPI row, and each chart enlarged, with what it shows, what it tells us and the decision lever it gives management. All pages share the same layout: a red header with the question, a page navigator, slicers that change assumptions or focus, a computed headline, KPI cards, three or four core visuals and a method note.");

const PAGES = [
  [1, "Executive Summary", "Where do we stand, and which three actions matter most?",
   "Revenue, orders and average order value for the whole retail history; the first-year stop rate across all subscriber starts (including incomplete years); the best out-of-time churn model; prospect zips; and the realised value of the contact plan.",
   { v01: { shows: "Revenue by calendar year. 2009 covers October to December only and 2016 runs to 20 September.", tells: "Revenue grew to a peak of £3.1M in 2014 and fell back to £2.7M in 2015; 2016 (to 20 September) is running slightly below 2015's monthly rate.", decision: "Growth has stalled since 2014: new markets (look-alike prospects) are the main lever for acquisition-led growth." },
     v02: { shows: "Twelve churn models ranked by out-of-time AUC on 2005 starts (0.5 = no skill).", tells: "The top four models are within 0.007 AUC of each other; the explainable Naive Bayes + MonthlyFee model is second, just behind logistic regression.", decision: "Deploy the explainable model; the extra complexity of machine learning buys no extra ranking power with this data." },
     v03: { shows: "Average order value by year.", tells: "Order value has more than tripled, from £34 in 2009 to £113 in 2016.", decision: "Budgets and forecasts built on historical averages will be too low; re-base them regularly." } }],
  [2, "Data & Quality", "Can we trust the numbers behind every decision?",
   "Exact counts of orders, order lines, customers, households, subscriber starts, eligible census zips and look-alike zips, reconciled to the offline extracts.",
   { v01: { shows: "Orders per year.", tells: "Volumes peak in 2014 (44K orders); 2009 and 2016 are partial years.", decision: "Compare years like for like (January to September) when judging growth." },
     v02: { shows: "Subscriber starts and stops by year; stops are only recorded from 2004.", tells: "Earlier stops are missing, not absent, so churn rates before 2004 would be wrong.", decision: "Churn decisions rest on 2004 and 2005 starts only — a deliberate design, not a data gap to fill." },
     v03: { shows: "Order exclusions by year: anonymous, zero-value, no census zip and unmatched zips.", tells: "Exclusions are small and stable; the 2014 spike in zero-value orders (4,346) is worth checking with the business (possibly a promotion).", decision: "No year needs to be dropped; zero-value orders are flagged rather than deleted." },
     v04: { shows: "Coverage counts: profiled lines, lines excluded from profiling, invalid tenure rows, active subscribers and stops.", tells: "Only 182 subscriber rows have invalid tenure; 28,082 freebie or unclassified lines are excluded from profiling.", decision: "Data quality is sufficient for every model in the report." } }],
  [3, "Market Look-Alike", "Which untapped markets resemble our best ones?",
   "For the selected target zip (10021, New York): its penetration (8.19%) against the 2.79% implied by its five nearest look-alikes, plus totals for all look-alike and prospect zips.",
   { v01: { shows: "Every look-alike zip by median household income (x) and household penetration (y); prospect zips in teal.", tells: "Penetration rises with income, but at every income level some zips sit far below their peers — those are the prospects.", decision: "Right-click any point to open its Zip Profile and brief the local team." },
     v02: { shows: "The zips closest to the target on z-scored income and education, with their penetration.", tells: "Close neighbours can differ several-fold in penetration (4.8% vs 0.9% at similar distance), which is the untapped headroom.", decision: "Choose any best-performing zip as the target to find its look-alikes." },
     v03: { shows: "Prospect zips ranked by households at stake: observed penetration, implied penetration and the gap in households.", tells: `The ${fN(K.zips.prospects)} prospects add up to ${fN(K.zips.at_stake)} households; the top zips alone (e.g. 10065 New York, 540 households) are worth a pilot.`, decision: "Start acquisition pilots in the top 50 prospect zips with matched control zips to measure the lift." } }],
  [4, "Product Profiling", "What should we promote where?",
   `Profiled order lines, zips scored, accuracy (${fP(T["Profiling Accuracy"])}) against the majority baseline (${fP(T["Profiling Majority Baseline"])}), kappa, balanced accuracy and the BOOK-vs-other accuracy.`,
   { v01: { shows: "For each predicted group (rows), how zips actually split in 2016 (darker = larger share).", tells: "Whatever the prediction, BOOK is the most common actual outcome; the diagonal is not stronger than the BOOK column.", decision: "A zip's past favourite does not tell us its next favourite; do not localise ranges on this basis." },
     v02: { shows: "National share of profiled order lines by product group.", tells: "BOOK is 44% of lines, ARTWORK 22% and OCCASION 16%.", decision: "Keep a national range led by BOOK, ARTWORK and OCCASION." },
     v03: { shows: "Lookup accuracy by the number of pre-2016 order lines in the zip.", tells: "Accuracy improves with volume (32% for one line to 41% for 31 or more) but never clearly beats the baseline.", decision: "Revisit localisation only when richer behavioural data (browsing, repeat purchases) is available." } }],
  [5, "Order-Value Models", "Can we predict high-value orders while value is drifting?",
   `AOV, prior year and growth; like-for-like growth of ${fP(T["AOV LfL Growth %"])}; the 2016 test AOV (£113.19) against the prediction from the selected lookup key and its bias.`,
   { v01: { shows: "Average order value by month, one line per year.", tells: "Later years sit higher in almost every month: the drift is structural, not seasonal.", decision: "Re-base any value forecast at least quarterly." },
     v02: { shows: "Actual vs predicted 2016 AOV for each lookup key.", tells: "Every key predicts about £87–£91 against an actual £113: all are biased low by the same drift.", decision: "Correct absolute predictions for drift before using them in budgets." },
     v03: { shows: "Actual AOV in each decile of predicted value (D1 = lowest predicted) for four keys.", tells: "The behavioural key (channel × payment × gender) separates top and bottom deciles 3.8 times; geographic keys barely rank.", decision: "Use the behavioural key to rank orders for value-based offers." },
     v04: { shows: "Prediction bias for each lookup key.", tells: "All keys under-predict by 19–23%.", decision: "Bias is a level problem, not a ranking problem: fix it with a drift adjustment, not a new model." } }],
  [6, "Churn Lookup Models", "Who leaves in the first year, and which attribute tells us?",
   `Starts and stop rates (${fP(T["Overall Stop Rate Train"])} for 2004 starts, ${fP(T["Stop Rate Test"])} for 2005), the selected key's predicted 2005 rate and AUC, and the best single key (MonthlyFee, AUC ${num(T["Best Single-Key AUC"]).toFixed(3)}).`,
   { v01: { shows: "First-year stop rate by market and channel (all starts), shaded from low (white) to high (red).", tells: "Gotham Chain (31.8%) and Metropolis Mail (30.0%) are the riskiest cells; Smallville Chain and Dealer are under 8%.", decision: "Retention effort belongs in Gotham and Metropolis chain and mail starts first." },
     v02: { shows: "Out-of-time AUC for each single lookup key.", tells: "MonthlyFee (0.599) is clearly the strongest single attribute; start month carries almost no signal (0.511).", decision: "Use the monthly fee at sign-up as the first risk flag." },
     v03: { shows: "All twelve churn models with AUC and 95% confidence intervals.", tells: "Intervals are narrow (about ±0.001) because the test set has 1.29M starts, so the ranking is reliable.", decision: "Choose the model on practical difference, not statistical significance." },
     v04: { shows: "Cumulative gains: share of 2005 stoppers reached as more starts are contacted, by model.", tells: "Contacting the riskiest 20% reaches 20–29% of stoppers depending on the key, against 20% at random.", decision: "Lift is real but modest; targeting must be judged on value, not reach alone (see Retention Targeting)." } }],
  [7, "Bayesian Evidence", "How does each attribute shift the odds of a first-year stop?",
   "Stops and non-stops among 2004 starts, the stop odds for the current selection and overall, and the likelihood ratio.",
   { v01: { shows: "Likelihood ratio for each attribute value (above 1 raises the odds of a stop, below 1 lowers them).", tells: "Chain (1.79), February starts (1.55), Mail (1.50) and the Top rate plan (1.49) raise risk most; Smallville (0.29) and Store (0.50) lower it.", decision: "These ratios are the explainable 'why' behind every risk score — usable in agent scripts and offer rules." },
     v02: { shows: "Actual 2004 stop rate and the Naive Bayes prediction for each market × channel cell.", tells: "Naive Bayes tracks most cells closely but misses the largest interactions.", decision: "Accept Naive Bayes for ranking; add a cell override where the gap is large." },
     v03: { shows: "Residual (actual minus Naive Bayes) by market and channel; red = more stops than predicted.", tells: "Gotham Chain is under-predicted by 11.8 points; Smallville Chain is over-predicted by 7.6.", decision: "Treat Gotham Chain as a special case in retention planning." } }],
  [8, "Model Robustness", "Are the models stable, well calibrated and supported by enough data?",
   "Lookup-cell sparsity: 228 Market × Channel × MonthlyFee cells, 48% of them small (fewer than 500 starts) but holding only 1.5% of starts.",
   { v01: { shows: "Expected calibration error by model: the average gap between predicted and actual stop rates, in points.", tells: "Most single-key lookups are best calibrated (2–5 points; MonthlyFee 6.5); the strongest rankers have the largest errors (7–8 points).", decision: "Use the best rankers to choose whom to contact, but recalibrate before quoting their scores as probabilities." },
     v02: { shows: "Share of 2005 stoppers captured in the riskiest 20% by model.", tells: "The best models capture about 30%; single-attribute models 20–28%.", decision: "The step from a single attribute to the best model adds about 2 points of capture — material at scale, small per contact." } }],
  [9, "Retention Targeting", "How many new subscribers should we contact, and what is it worth?",
   "At the defaults (MonthlyFee scoring key, 20% contact, £20 offer, 20% save rate, 12 months' fee): 259K contacts, a £5.2M programme, 96K would-be stoppers reached (1.40x random), 19K saves and £4.55M net value; break-even risk 19.8%.",
   { v01: { shows: "Realised net value on 2005 starts as contact depth increases, for four targeting rules (£20 offer, 20% save).", tells: "Value rises steeply to about 40% contact and then falls; ranking by expected value peaks highest (£11.8M), random contact is far lower at every depth short of contacting everyone.", decision: "Contact around 40% of new starts, ranked by expected value — not everyone, and not by risk alone." },
     v02: { shows: "Best achievable net value for each offer cost and save rate.", tells: "Value is very sensitive to the save rate: at a £20 offer it falls from £11.8M (20% save) to £1.9M (10% save).", decision: "Measure the real save rate in a controlled test before scaling the programme." },
     v03: { shows: "The contact plan: segments ranked by priority with 2005 starts, predicted risk, actual rate and expected net value.", tells: `${K.segments.contact} of ${K.segments.total} segments (${fP(K.segments.contact_starts / K.segments.starts, 0)} of starts) are worth contacting; predicted and actual rates agree closely.`, decision: "Hand the plan to retention operations; right-click a segment to brief its owner on the Segment Profile." } }],
  [10, "Zip Profile", "Everything we know about one market (drill-through)",
   "Shown for zip 10021 (New York): 23K census households, 2K ordering households (8.19% penetration), median income £106K, college share 79.6%, £219K revenue at £92 average order value.",
   { v01: { shows: "The zip's look-alike and profiling results.", tells: "10021 is in the high tertile and at or above its look-alikes; BOOK was predicted but ARTWORK won in 2016.", decision: "Use 10021 as a benchmark market rather than a prospect." },
     v02: { shows: "Revenue by year in the zip.", tells: "Revenue grew steadily to about £47K a year in 2014–2015." },
     v03: { shows: "Product mix in the zip.", tells: "ARTWORK takes a larger share here (27.5%) than nationally (22%).", decision: "Local teams can use the mix to tailor creative, even though the national rule is not to localise ranges." },
     v04: { shows: "Average order value by year in the zip.", tells: "AOV rose from £47 to £170, faster than the national trend." } }],
  [11, "Segment Profile", "Everything we know about one subscriber segment (drill-through)",
   "Shown for Gotham | Chain | Top | £100+ (priority 1): predicted 2005 risk 64.3% against an actual 65.9%; expected net value £23K and realised £24K.",
   { v01: { shows: "The segment's attributes, decision, priority, 2005 starts and average fee.", tells: "A small (138 starts in 2005), very high-risk, high-fee segment.", decision: "Highest-priority contact: highest value per contact." },
     v02: { shows: "Starts by start year.", tells: "The segment was much larger in 2002–2004 than in 2005–2006." },
     v03: { shows: "First-year stop rate for training (2004) and test (2005) starts.", tells: "64.0% and 65.9%: the risk is stable from one year to the next, so the score can be trusted for this segment." },
     v04: { shows: "First-year stop rate by monthly fee band within the segment.", tells: "All starts in this segment are in the £100+ band." } }],
  [12, "Glossary & Method", "How to read the report, and how sure can we be?",
   "Hypotheses tested, supported, partly supported and rejected.",
   { v01: { shows: "Every hypothesis with its evidence and verdict (teal supported, amber partly supported, red rejected).", tells: "The register makes the strength of every claim explicit, including what did not work.", decision: "Read every headline in the report alongside its verdict and caveat." } }],
];
PAGES.forEach(([n, name, q, kpiText, notes]) => {
  H2(`4.${n} ${name}`, true);
  callout("Business question", [q]);
  const hd = V.find(r => r.page === n && r.key === "headline");
  image(path.join(IMG, "visuals", hd.file), 620, `${name}: header, slicers and headline`, 140);
  const kp = V.find(r => r.page === n && r.key === "kpis");
  image(path.join(IMG, "visuals", kp.file), 620, `${name}: KPI row`, 100);
  P(`**KPI readout.** ${kpiText}`);
  Object.entries(notes).forEach(([k, note]) => visual(n, k, note));
});

// =====================================================================================================================
// 5 FINDINGS & CONCLUSION
// =====================================================================================================================
H1("5. Findings and Conclusion");
H2("5.1 Expected business impact");
table(["Area", "Impact", "Basis", "Confidence"], [
  ["Acquisition", `Up to ${fN(K.zips.at_stake)} additional ordering households if prospect zips reach their look-alikes' penetration`, "Look-alike model, 28% more accurate than the national mean (H2)", "Medium: requires a pilot to convert headroom into orders"],
  ["Retention", `${fGBP(K.segments.realised)} realised net value on 2005 starts from the segment contact plan; ${fGBP(11780196)} from the best depth curve`, "Back-test on 2005 starts at £20 offer, 20% save, 12 months' fee (H11)", "Low–medium: the save rate is assumed"],
  ["Retention sensitivity", "£1.9M at a 10% save rate; £26.3M at 30% (best depth, £20 offer)", "Sensitivity grid", "Shows the value of measuring the save rate"],
  ["Model choice", "Explainable model performs as well as machine learning (AUC 0.617 vs 0.612–0.619)", "Out-of-time benchmark (H10)", "High"],
  ["Order-value planning", "Forecast error of about -20% avoided by re-basing", "Drift tests and bias (H5, H6)", "High"],
  ["Merchandising", "Avoids investment in zip-level ranges that would not beat a national range", "Profiling lookup below baseline (H3 rejected)", "High"],
], [1500, 3260, 2700, 1900]);
cap("Table", "Expected business impact");
H2("5.2 Strategic decisions this solution informs");
newList();
N("**Invest in look-alike acquisition, test-first.** Pilot the top 50 prospect zips with matched controls; scale if penetration lift pays back the media cost.");
N("**Fund a retention programme sized by economics, not by risk.** Contact about 40% of new starts ranked by expected value; stop contacting below the break-even risk.");
N("**Measure the save rate before scaling.** Run a randomised hold-out; the programme's value ranges from £1.9M to £26.3M depending on it.");
N("**Standardise on explainable models.** Naive Bayes + MonthlyFee for churn, the behavioural key for order value; review annually against machine-learning benchmarks.");
N("**Keep merchandising national** until behavioural data supports localisation.");
N("**Invest in better churn data.** Usage and billing attributes are the route to higher accuracy; the algorithms are not the constraint.");
H2("5.3 Risks and how they are managed");
table(["Risk", "Mitigation"], [
  ["The save rate and offer cost are assumptions", "What-if slicers show the impact; a randomised test replaces the assumption"],
  ["Order value keeps drifting", "Quarterly re-basing; bias shown on the report"],
  ["Scores are not calibrated probabilities", "Use for ranking; recalibrate before quoting as probabilities"],
  ["Models trained on 2004–2005 behaviour", "Retrain and re-validate on each data refresh (operations runbook in the master documentation)"],
], [4000, 5360]);
cap("Table", "Risks and mitigations");
callout("Conclusion", [
  "The solution turns two large transactional datasets into ranked, validated and costed decisions. Its most valuable outputs are a list of look-alike markets to prospect, a retention contact plan sized by its economics, and the evidence that simple, explainable models are good enough to run the business on — together with clear guidance on what not to do.",
], "E5F2F4", TEAL, true);

// =====================================================================================================================
function fM(v) { return "£" + (num(v) / 1e6).toFixed(1) + "M"; }
const doc = new Document({
  creator: "Analytics Team", title: "Decision-Science Walkthrough — Data Mining Models Solution", description: "Walkthrough for senior management",
  features: { updateFields: true },
  styles: {
    default: { document: { run: { font: FONT, size: 20, color: INK } } },
    paragraphStyles: [
      { id: "Heading1", name: "Heading 1", basedOn: "Normal", next: "Normal", quickFormat: true, run: { size: 34, bold: true, color: RED, font: FONT },
        paragraph: { spacing: { before: 120, after: 200 }, outlineLevel: 0, keepNext: true, border: { bottom: { style: BorderStyle.SINGLE, size: 12, color: RED, space: 4 } } } },
      { id: "Heading2", name: "Heading 2", basedOn: "Normal", next: "Normal", quickFormat: true, run: { size: 26, bold: true, color: INK, font: FONT },
        paragraph: { spacing: { before: 240, after: 120 }, outlineLevel: 1, keepNext: true } },
      { id: "Heading3", name: "Heading 3", basedOn: "Normal", next: "Normal", quickFormat: true, run: { size: 22, bold: true, color: TEAL, font: FONT },
        paragraph: { spacing: { before: 200, after: 80 }, outlineLevel: 2, keepNext: true } },
      { id: "Caption", name: "Caption", basedOn: "Normal", next: "Normal", quickFormat: true, run: { size: 16, italics: true, color: DARK, font: FONT },
        paragraph: { spacing: { before: 60, after: 200 } } },
    ],
  },
  numbering: { config: [
    { reference: "bul", levels: [{ level: 0, format: LevelFormat.BULLET, text: "■", alignment: AlignmentType.LEFT, style: { run: { color: RED, size: 14 }, paragraph: { indent: { left: 540, hanging: 300 } } } }] },
    { reference: "num", levels: [{ level: 0, format: LevelFormat.DECIMAL, text: "%1.", alignment: AlignmentType.LEFT, style: { paragraph: { indent: { left: 540, hanging: 340 } } } }] },
  ] },
  sections: [{
    properties: { page: { size: { width: 12240, height: 15840 }, margin: { top: 1300, bottom: 1200, left: 1440, right: 1440 } } },
    headers: { default: new Header({ children: [new Paragraph({ border: { bottom: { style: BorderStyle.SINGLE, size: 24, color: RED, space: 4 } },
      children: [new TextRun({ text: "Data Mining Models Solution  |  Decision-Science Walkthrough", font: FONT, size: 16, color: DARK }),
                 new TextRun({ text: `\tv${VERSION} — ${ISSUED}`, font: FONT, size: 16, color: RED })], tabStops: [{ type: "right", position: W }] })] }) },
    footers: { default: new Footer({ children: [new Paragraph({ alignment: AlignmentType.RIGHT, children: [
      new TextRun({ text: "Page ", font: FONT, size: 16, color: DARK }), new TextRun({ children: [PageNumber.CURRENT], font: FONT, size: 16, color: DARK })] })] }) },
    children: C,
  }],
});
const out = path.join(__dirname, "..", "Decision_Science_Walkthrough.docx");
Packer.toBuffer(doc).then(b => { fs.writeFileSync(out, b); console.log("Wrote", out, b.length, "bytes;", nFig, "figures,", nTab, "tables"); });
