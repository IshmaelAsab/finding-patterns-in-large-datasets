# 11 Data Mining Models in SQL

This document maps each code pattern in `Code Pattern - 11.sql` back to the intent and research questions described in Chapter 11, "Data Mining Models in SQL," from *Data Analysis Using SQL and Excel*.

General notes for running these patterns in the SQLBook SQL Server database:

- The later patterns sometimes switch from SQLBook-style names such as `Subscribers`, `Campaigns`, `SubscriberId`, and `StartDate` to shorthand names such as `subs`, `campaign`, `customer_id`, `start_date`, `rate_plan`, and `monthly_fee`. In SQL Server, align these to the actual SQLBook table and column names before running them.
- Some patterns are direct transcriptions of the chapter text, while others are practical extensions that support the same chart, validation step, or modeling idea.
- Where a query in the source file would need a small SQL Server adjustment, that is noted in the commentary rather than silently corrected.

# Code Pattern 1

## Research question

- Which zip codes have the highest household-level penetration of orders?
- What demographic characteristics describe those high-penetration zip codes?

## What the author wanted or commentary

- Mapped to `11.2.2 What Is the Best Zip Code?`
- The author is identifying the strongest zip codes first, because the top-performing zip becomes the seed for later look-alike analysis.
- `COUNT(DISTINCT HouseholdId) / tothhs` is a household penetration measure, not an order-frequency measure.
- The chapter restricts attention to zip codes with at least 1,000 households so tiny zips do not dominate the ranking.
- In SQL Server, keep only one `ORDER BY`. The source file includes both `ORDER BY penetration DESC` and `ORDER BY 4 DESC`, which will not parse together.
- It is safer to qualify `HouseholdId` as `c.HouseholdId` for readability.

## The Code

### Code block 1

```sql
SELECT TOP 10 o.ZipCode, zc.Stab, zc.ZipName,	
       COUNT(DISTINCT HouseholdId) / MAX(zc.tothhs*1.0) as penetration,	
       MAX(zc.tothhs) as hh, MAX(zc.medianhhinc) as hhmedincome,	
       MAX(zc.pctbachelorsormore) as collegep	
FROM Orders o JOIN Customers c ON o.CustomerId = c.CustomerId JOIN	
     ZipCensus zc ON o.ZipCode = zc.zcta5 	
WHERE zc.tothhs >= 1000	
GROUP BY o.ZipCode, zc.Stab, zc.ZipName	
ORDER BY penetration DESC	
ORDER BY 4 DESC;
```

## **Analytical Technique that can be implemented with results from Code Pattern 1**

- Geographic segmentation of high-penetration markets.
- Scatter-plot or bubble-chart exploration of penetration versus income and education.
- Seed selection for look-alike, nearest-neighbor, or clustering workflows.







# Code Pattern 2

## Research question

- How can zip codes be bucketed into broad penetration tiers for visual comparison?
- Which zip codes belong to the highest, middle, and lowest penetration groups when ranked by household penetration?

## What the author wanted or commentary

- This pattern supports the same story as the look-alike section and is especially useful for reproducing the grouped scatter-plot logic behind Figure 11.3.
- The chapter talks about visually separating stronger and weaker zip codes; this query makes that separation explicit by assigning each zip to a ranked tertile.
- `NTILE(3)` is a practical SQL Server way to create high, medium, and low groups for chart symbols or colors.
- This is more of a chart-preparation extension than a verbatim chapter snippet, but it aligns directly with the author's visual comparison of strong versus weak zip codes.
- If repeatable group boundaries matter, add a stable tie-breaker such as `o.ZipCode` to the `ORDER BY` inside `NTILE()`.

## The Code

### Code block 1

```sql
SELECT o.ZipCode, 	
       COUNT(DISTINCT HouseholdId) / MAX(zc.tothhs*1.0) as penetration,	
       MAX(zc.tothhs) as hh, MAX(zc.medianhhinc) as hhmedincome,	
       MAX(zc.pctbachelorsormore) as collegep,	
       NTILE(3) OVER (ORDER BY COUNT(DISTINCT HouseholdId) / MAX(zc.tothhs*1.0) DESC) as grp	
FROM Orders o JOIN Customers c ON o.CustomerId = c.CustomerId JOIN	
     ZipCensus zc ON o.ZipCode = zc.zcta5 	
WHERE zc.tothhs >= 1000	
GROUP BY o.ZipCode, zc.Stab, zc.ZipName	
ORDER BY penetration DESC;
```

## **Analytical Technique that can be implemented with results from Code Pattern 2**

- Quantile-based geographic segmentation.
- Grouped scatter plots and conditional formatting in Excel or Power BI.
- Label generation for downstream supervised models that treat penetration bands as ordered classes.





# Code Pattern 3

## Research question

- Which zip codes are most similar to the best-performing zip code, `10021`, using raw demographic attributes?
- Can a simple distance measure identify "look-alike" markets from income and education alone?

## What the author wanted or commentary

- Mapped to `11.2.3 A Basic Look-Alike Model`
- This is the chapter's first attempt at a similarity model: use Euclidean distance on median household income and college-education share.
- The purpose is not to predict penetration directly, but to rank zip codes by resemblance to a proven high-penetration area.
- The author intentionally starts with raw values to show a common problem: one variable can dominate because it is measured on a much larger scale.
- In practice, parameterizing the target zip code instead of hardcoding `'10021'` makes the query reusable.

## The Code

### Code block 1

```sql
WITH oz as (	
      SELECT zc.zcta5, 	
             COUNT(DISTINCT c.HouseholdId) / MAX(zc.tothhs*1.0) as penetration,	
             zc.tothhs, medianhhinc, zc.pctbachelorsormore	
      FROM Orders o JOIN Customers c ON o.CustomerId = c.CustomerId JOIN	
           ZipCensus zc ON o.ZipCode = zc.zcta5	
      WHERE zc.tothhs >= 1000	
      GROUP BY zc.zcta5, zc.tothhs, zc.medianhhinc, zc.pctbachelorsormore	
     )	
SELECT TOP 10	
       SQRT(SQUARE(oz.medianhhinc - zc10021.medianhhinc)+	
            SQUARE(oz.pctbachelorsormore - zc10021.pctbachelorsormore)	
           ) as dist, oz.*	
FROM oz CROSS JOIN	
     ZipCensus zc10021	
WHERE zc10021.zcta5 = '10021'	
ORDER BY dist ASC;
```

## **Analytical Technique that can be implemented with results from Code Pattern 3**

- Nearest-neighbor market matching.
- Similarity ranking for prospecting or store expansion.
- Local analog analysis before moving to standardized distance or clustering methods.

# Code Pattern 4

## Research question

- What are the mean and standard deviation of the comparison variables used in the look-alike model?
- How can z-scores remove scale imbalance when comparing zip codes?
- What penetration would be implied by the nearest neighbors of a target zip code?

## What the author wanted or commentary

- Mapped to `11.2.4 Look-Alike Using Z-Scores` and `11.2.5 Example of Nearest-Neighbor Model`
- The first block computes the summary statistics needed to standardize income and education onto a common scale.
- The second block applies z-score standardization before calculating distance, which fixes the problem where income dominates raw Euclidean distance.
- The third block turns the look-alike model into a nearest-neighbor estimate by averaging penetration across the five closest zips.
- In SQL Server, `STDEV()` is the sample standard deviation, which matches the intent of the chapter.
- The neighbor-based estimate should exclude the target zip from its own neighborhood, and the third block does this correctly with `WHERE ozs.zcta5 <> '10021'`.

## The Code

### Code block 1

```sql
WITH oz as (	
      SELECT zc.zcta5, 	
             COUNT(DISTINCT c.HouseholdId) / MAX(zc.tothhs*1.0) as penetration,	
             zc.tothhs, medianhhinc, zc.pctbachelorsormore	
      FROM Orders o JOIN Customers c ON o.CustomerId = c.CustomerId JOIN	
           ZipCensus zc ON o.ZipCode = zc.zcta5	
      WHERE zc.tothhs >= 1000	
      GROUP BY zc.zcta5, zc.tothhs, zc.medianhhinc, zc.pctbachelorsormore	
     )	
SELECT AVG(medianhhinc) as avghhmedinc, STDEV(medianhhinc) as stdhhmedinc,	
       AVG(pctbachelorsormore) as avgpctbachelorsormore,	
       STDEV(pctbachelorsormore) as stdpctbachelorsormore	
FROM oz;
```

### Code block 2

```sql
WITH oz as (	
      SELECT zc.zcta5, 	
             COUNT(DISTINCT c.HouseholdId) / MAX(zc.tothhs*1.0) as penetration,	
             zc.tothhs, medianhhinc, zc.pctbachelorsormore	
      FROM Orders o JOIN Customers c ON o.CustomerId = c.CustomerId JOIN	
           ZipCensus zc ON o.ZipCode = zc.zcta5	
      WHERE zc.tothhs >= 1000	
      GROUP BY zc.zcta5, zc.tothhs, zc.medianhhinc, zc.pctbachelorsormore	
     ),	
     ozm as (	
      SELECT AVG(medianhhinc) as avgmedianhhinc,	
             STDEV(medianhhinc) as stdmedianhhinc,	
             AVG(pctbachelorsormore) as avgpctbachelorsormore, 	
             STDEV(pctbachelorsormore) as stdpctbachelorsormore	
      FROM oz	
     ),	
     ozs as (	
      SELECT oz.*,	
             ((oz.medianhhinc - ozm.avgmedianhhinc) / ozm.stdmedianhhinc	
             ) as z_medianhhinc,	
             ((oz.pctbachelorsormore - ozm.avgpctbachelorsormore) /	
              ozm.stdpctbachelorsormore) as z_pctbachelorsormore	
      FROM oz CROSS JOIN ozm	
     )	
SELECT TOP 10 ozs.*,	
       SQRT(SQUARE(ozs.z_medianhhinc - ozs10021.z_medianhhinc) +	
            SQUARE(ozs.z_pctbachelorsormore-ozs10021.z_pctbachelorsormore)	
           ) as dist	
FROM ozs CROSS JOIN	
     (SELECT ozs.* FROM ozs WHERE zcta5 = '10021') ozs10021	
ORDER BY dist ASC;
```

### Code block 3

```sql
WITH oz as (	
      SELECT zc.zcta5, 	
             COUNT(DISTINCT c.HouseholdId) / MAX(zc.tothhs*1.0) as penetration,	
             zc.tothhs, medianhhinc, zc.pctbachelorsormore	
      FROM Orders o JOIN Customers c ON o.CustomerId = c.CustomerId JOIN	
           ZipCensus zc ON o.ZipCode = zc.zcta5	
      WHERE zc.tothhs >= 1000	
      GROUP BY zc.zcta5, zc.tothhs, zc.medianhhinc, zc.pctbachelorsormore	
     ),	
     ozm as (	
      SELECT AVG(medianhhinc) as avgmedianhhinc,	
             STDEV(medianhhinc) as stdmedianhhinc,	
             AVG(pctbachelorsormore) as avgpctbachelorsormore, 	
             STDEV(pctbachelorsormore) as stdpctbachelorsormore	
      FROM oz	
     ),	
     ozs as (	
      SELECT oz.*,	
             ((oz.medianhhinc - ozm.avgmedianhhinc) / ozm.stdmedianhhinc	
             ) as z_medianhhinc,	
             ((oz.pctbachelorsormore - ozm.avgpctbachelorsormore) /	
              ozm.stdpctbachelorsormore) as z_pctbachelorsormore	
      FROM oz CROSS JOIN ozm	
     )	
SELECT AVG(penetration) as estpenetration	
FROM (SELECT TOP 5 ozs.*,	
             SQRT(SQUARE(ozs.z_medianhhinc - ozs10021.z_medianhhinc) +	
                  SQUARE(ozs.z_pctbachelorsormore - ozs10021.z_pctbachelorsormore)	
                 ) as dist	
      FROM ozs CROSS JOIN	
           (SELECT ozs.* FROM ozs WHERE zcta5 = '10021') ozs10021	
      WHERE ozs.zcta5 <> '10021'	
      ORDER BY dist ASC	
     ) neighbors;
```

## **Analytical Technique that can be implemented with results from Code Pattern 4**

- Z-score normalization prior to distance-based modeling.
- k-nearest-neighbor regression for estimating penetration.
- Anomaly detection by comparing observed penetration with neighbor-implied penetration.
- Python follow-up: simulate different scale choices to show how raw distance and z-score distance reorder nearest neighbors.

# Code Pattern 5

## Research question

- What is the most popular product group overall?
- What is the most popular product group in each zip code?
- How many zip codes are dominated by each product group?

## What the author wanted or commentary

- Mapped to `11.3.2 Calculating Most Popular Product Group`
- The author is building a profiling lookup model whose lookup key is zip code and whose output is the dominant product group.
- `FREEBIE` products are excluded because they are not meaningful for cross-sell or merchandising decisions.
- `ROW_NUMBER()` forces a single winner per zip. The chapter notes that `RANK()` or `DENSE_RANK()` would be better if tied winners should all be retained.
- In the second snippet, `TOP 10` has no final `ORDER BY`, so SQL Server will return an arbitrary sample of winning zip/group pairs rather than a deterministic top ten.

## The Code

### Code block 1

```sql
SELECT TOP 1 p.GroupName	
FROM Orders o JOIN	
     OrderLines ol	
     ON o.OrderId = ol.OrderId JOIN	
     Products p	
     ON ol.ProductId = p.ProductId and	
        p.GroupName <> 'FREEBIE'	
GROUP BY GroupName	
ORDER BY COUNT(*) DESC;
```

### Code block 2

```sql
SELECT TOP 10 ZipCode, GroupName	
FROM (SELECT o.ZipCode, p.GroupName, COUNT(*) as cnt,	
             ROW_NUMBER() OVER (PARTITION BY ZipCode	
                                ORDER BY COUNT(*) DESC) as seqnum	
      FROM Orders o JOIN OrderLines ol ON o.OrderId = ol.OrderId JOIN	
           Products p	
           ON ol.ProductId = p.ProductId and	
              p.GroupName <> 'FREEBIE'	
      GROUP BY o.ZipCode, p.GroupName	
     ) zg	
WHERE seqnum = 1;
```

### Code block 3

```sql
SELECT GroupName, COUNT(*) as cnt	
FROM (SELECT o.ZipCode, p.GroupName, COUNT(*) as cnt,	
             ROW_NUMBER() OVER (PARTITION BY ZipCode	
                                ORDER BY COUNT(*) DESC, p.GroupName) as seqnum	
      FROM Orders o JOIN OrderLines ol ON o.OrderId = ol.OrderId JOIN	
           Products p	
           ON ol.ProductId = p.ProductId and	
              p.GroupName <> 'FREEBIE'	
      GROUP BY o.ZipCode, p.GroupName	
     ) zg	
WHERE seqnum = 1	
GROUP BY GroupName	
ORDER BY cnt DESC;
```

## **Analytical Technique that can be implemented with results from Code Pattern 5**

- Zip-code-based product personalization.
- Cross-sell targeting using dominant local demand.
- Category concentration analysis and merchandising heat maps.

# Code Pattern 6

## Research question

- If the most popular product group before 2016 is used as a predictor, how well does it classify the most popular product group after 2016?
- What does the predicted-versus-actual classification matrix look like by zip code?

## What the author wanted or commentary

- Mapped to `11.3.4 Using a Profiling Lookup Model for Prediction`
- The key idea is to convert a same-period profiling model into an out-of-time predictive model by assuming the dominant group before 2016 remains dominant after 2016.
- The output is a classification matrix, also called a confusion matrix, with predicted groups on one axis and actual groups on the other.
- This is a straightforward SQL Server pattern for temporal validation: build the lookup on one time slice, score another, and aggregate the prediction/actual pairs.
- For easier interpretation, add row percentages, column percentages, and diagonal accuracy after generating the matrix.

## The Code

### Code block 1

```sql
WITH lookup AS (		
      SELECT ZipCode, GroupName		
      FROM (SELECT o.ZipCode, p.GroupName, COUNT(*) as cnt,		
                   ROW_NUMBER() OVER (PARTITION BY ZipCode		
                                      ORDER BY COUNT(*) DESC, p.GroupName) as seqnum		
            FROM Orders o JOIN OrderLines ol ON o.OrderId = ol.OrderId JOIN		
                 Products p		
                 ON ol.ProductId = p.ProductId and		
                    p.GroupName <> 'FREEBIE'		
            WHERE OrderDate < '2016-01-01'		
            GROUP BY o.ZipCode, p.GroupName		
           ) zg 		
      WHERE seqnum = 1		
    ),		
    actuals as (		
      SELECT ZipCode, GroupName		
      FROM (SELECT o.ZipCode, p.GroupName, COUNT(*) as cnt,		
                   ROW_NUMBER() OVER (PARTITION BY ZipCode		
                                      ORDER BY COUNT(*) DESC, p.GroupName) as seqnum		
            FROM Orders o JOIN OrderLines ol ON o.OrderId = ol.OrderId JOIN		
                 Products p		
                 ON ol.ProductId = p.ProductId and		
                    p.GroupName <> 'FREEBIE'		
            WHERE OrderDate >= '2016-01-01'		
            GROUP BY o.ZipCode, p.GroupName		
           ) zg 		
      WHERE seqnum = 1		
    )		
SELECT l.GroupName as pred_GroupName, a.GroupName as act_GroupName, COUNT(*) as numzips		
FROM lookup l JOIN		
     actuals a		
     ON l.ZipCode = a.ZipCode		
GROUP BY l.GroupName, a.GroupName
```

## **Analytical Technique that can be implemented with results from Code Pattern 6**

- Multiclass confusion-matrix evaluation.
- Accuracy, recall, and precision by product group.
- Temporal stability testing of merchandising profiles.

# Code Pattern 7

## Research question

- Does the model perform better if product groups are collapsed to `BOOK` versus `Not-BOOK`?
- How accurately can a binary version of the most-popular-product lookup classify zip codes?

## What the author wanted or commentary

- Mapped to `11.3.5 Using Binary Classification Instead`
- The author simplifies a difficult seven-class problem into a more actionable binary decision: books or not books.
- This usually improves performance because the target is less fragmented and `BOOK` is such a dominant category.
- The logic is otherwise identical to Pattern 6: build on the pre-2016 period, score the later period, then aggregate prediction and actual values.
- The source file uses `Not-BOOK`; the chapter text uses `NOT-BOOK`. The casing does not matter, but keeping labels consistent makes reporting easier.

## The Code

### Code block 1

```sql
WITH lookup AS (		
      SELECT ZipCode, (CASE WHEN GroupName = 'BOOK' THEN 'BOOK' ELSE 'Not-BOOK' END) as GroupName		
      FROM (SELECT o.ZipCode, p.GroupName, COUNT(*) as cnt,		
                   ROW_NUMBER() OVER (PARTITION BY ZipCode		
                                      ORDER BY COUNT(*) DESC, p.GroupName) as seqnum		
            FROM Orders o JOIN OrderLines ol ON o.OrderId = ol.OrderId JOIN		
                 (SELECT p.ProductId, (CASE WHEN GroupName = 'BOOK' THEN 'BOOK' ELSE 'Not-BOOK' END) as GroupName		
                  FROM Products p		
                 ) p		
                 ON ol.ProductId = p.ProductId and		
                    p.GroupName <> 'FREEBIE'		
            WHERE OrderDate < '2016-01-01'		
            GROUP BY o.ZipCode, p.GroupName		
           ) zg 		
      WHERE seqnum = 1		
    ),		
    actuals as (		
      SELECT ZipCode, GroupName		
      FROM (SELECT o.ZipCode, p.GroupName, COUNT(*) as cnt,		
                   ROW_NUMBER() OVER (PARTITION BY ZipCode		
                                      ORDER BY COUNT(*) DESC, p.GroupName) as seqnum		
            FROM Orders o JOIN OrderLines ol ON o.OrderId = ol.OrderId JOIN		
                 (SELECT p.ProductId, (CASE WHEN GroupName = 'BOOK' THEN 'BOOK' ELSE 'Not-BOOK' END) as GroupName		
                  FROM Products p		
                 ) p		
                 ON ol.ProductId = p.ProductId and		
                    p.GroupName <> 'FREEBIE'		
            WHERE OrderDate >= '2016-01-01'		
            GROUP BY o.ZipCode, p.GroupName		
           ) zg 		
      WHERE seqnum = 1		
    )		
SELECT l.GroupName as pred_GroupName, a.GroupName as act_GroupName, COUNT(*) as numzips		
FROM lookup l JOIN		
     actuals a		
     ON l.ZipCode = a.ZipCode		
GROUP BY l.GroupName, a.GroupName
```

## **Analytical Technique that can be implemented with results from Code Pattern 7**

- Binary classification evaluation on merchandising outcomes.
- Targeted promotion design for book-oriented versus non-book-oriented markets.
- Lift-style follow-up analysis if the binary output is later converted to a score.

# Code Pattern 8

## Research question

- Based on 2015 orders, what average order size should we expect in 2016 overall?
- How can a one-dimensional lookup model by state be applied to score individual 2016 orders?

## What the author wanted or commentary

- Mapped to `11.4.1 Most Basic Example: No Dimensions` and `11.4.2 Adding One Dimension`
- The first block is the simplest possible numeric prediction model: use the prior year's overall average as the next year's estimate.
- The second block upgrades that baseline into a state-level lookup model, while keeping an overall default for states that have no 2015 history.
- This is the numeric-target equivalent of the earlier product-group lookup models.
- In SQL Server, `COALESCE(statelu.avgamount, defaultlu.avgamount)` is the right way to protect scoring from missing state matches.
- A compact diagnostic alternative is to compute `AVG(CASE WHEN YEAR(OrderDate)=2015 THEN TotalPrice END)` and `AVG(CASE WHEN YEAR(OrderDate)=2016 THEN TotalPrice END)` side by side by state.

## The Code

### Code block 1

```sql
SELECT YEAR(o.OrderDate) as year, AVG(TotalPrice) as avgsize	
FROM Orders o	
WHERE YEAR(o.OrderDate) in (2015, 2016)	
GROUP BY YEAR(o.OrderDate)	
ORDER BY year
```

### Code block 2

```sql
SELECT toscore.*,	
       COALESCE(statelu.avgamount, defaultlu.avgamount) as predamount	
FROM (SELECT o.*	
      FROM Orders o	
      WHERE YEAR(o.OrderDate) = 2016) toscore LEFT OUTER JOIN	
     (SELECT State, AVG(TotalPrice) as avgamount	
      FROM Orders o	
      WHERE YEAR(o.OrderDate) = 2015	
      GROUP BY state) statelu	
     ON toscore.State = statelu.State CROSS JOIN	
     (SELECT AVG(TotalPrice) as avgamount	
      FROM Orders o	
      WHERE YEAR(o.OrderDate) = 2015) defaultlu
```

## **Analytical Technique that can be implemented with results from Code Pattern 8**

- Baseline numeric forecasting.
- State-level calibration review.
- Benchmarking later, richer order-value models against a naive prior-year average.

# Code Pattern 9

## Research question

- Which single lookup dimension best predicts 2016 order size?
- Does a two-dimensional lookup using month and zip code improve the prediction?

## What the author wanted or commentary

- Mapped to `11.4.2 Adding One Dimension` and `11.4.3 Adding More Dimensions`
- This pattern bundles several scoring-and-evaluation runs so different lookup keys can be compared quickly.
- The one-dimensional trials cover state, zip code, channel, month, and payment type. The final pair of snippets extend the same idea to a two-dimensional month-plus-zip lookup.
- Comparing `AVG(predamount)` with `AVG(totalprice)` is a fast screening step, but it does not tell you whether the model ranks customers well; the next patterns handle that with average-value charts.
- In SQL Server, these repeated CTEs are good candidates for refactoring into temp tables or views if you plan to compare many more candidate dimensions.

## The Code

### Code block 1

```sql
WITH scored AS (			
      SELECT toscore.*,			
              COALESCE(lu.avgamount, defaultlu.avgamount) as predamount			
      FROM (SELECT o.*			
            FROM Orders o			
            WHERE YEAR(o.OrderDate) = 2016) toscore LEFT OUTER JOIN			
           (SELECT State, AVG(TotalPrice) as avgamount			
            FROM Orders o			
            WHERE YEAR(o.OrderDate) = 2015			
            GROUP BY state) lu			
           ON toscore.State = lu.State CROSS JOIN			
           (SELECT AVG(TotalPrice) as avgamount			
            FROM Orders o			
            WHERE YEAR(o.OrderDate) = 2015) defaultlu			
     )			
SELECT 'State', AVG(predamount) as avgpred,  AVG(totalprice) as avgactual			
FROM scored;
```

### Code block 2

```sql
WITH scored AS (			
      SELECT toscore.*,			
              COALESCE(lu.avgamount, defaultlu.avgamount) as predamount			
      FROM (SELECT o.*			
            FROM Orders o			
            WHERE YEAR(o.OrderDate) = 2016) toscore LEFT OUTER JOIN			
           (SELECT ZipCode, AVG(TotalPrice) as avgamount			
            FROM Orders o			
            WHERE YEAR(o.OrderDate) = 2015			
            GROUP BY ZipCode) lu			
           ON toscore.ZipCode = lu.ZipCode CROSS JOIN			
           (SELECT AVG(TotalPrice) as avgamount			
            FROM Orders o			
            WHERE YEAR(o.OrderDate) = 2015) defaultlu			
     )			
SELECT 'ZipCode', AVG(predamount) as avgpred,  AVG(totalprice) as avgactual			
FROM scored;
```

### Code block 3

```sql
WITH scored AS (			
      SELECT toscore.*,			
              COALESCE(lu.avgamount, defaultlu.avgamount) as predamount			
      FROM (SELECT o.*, c.Channel			
            FROM Orders o JOIN Campaigns c on o.CampaignId = c.CampaignId			
            WHERE YEAR(o.OrderDate) = 2016) toscore LEFT OUTER JOIN			
           (SELECT c.Channel, AVG(TotalPrice) as avgamount			
            FROM Orders o JOIN Campaigns c on o.CampaignId = c.CampaignId			
            WHERE YEAR(o.OrderDate) = 2015			
            GROUP BY c.Channel) lu			
           ON toscore.Channel = lu.Channel CROSS JOIN			
           (SELECT AVG(TotalPrice) as avgamount			
            FROM Orders o			
            WHERE YEAR(o.OrderDate) = 2015) defaultlu			
     )			
SELECT 'Channel', AVG(predamount) as avgpred,  AVG(totalprice) as avgactual			
FROM scored;
```

### Code block 4

```sql
WITH scored AS (			
      SELECT toscore.*,			
              COALESCE(lu.avgamount, defaultlu.avgamount) as predamount			
      FROM (SELECT o.*, MONTH(orderdate) as mon			
            FROM Orders o 			
            WHERE YEAR(o.OrderDate) = 2016) toscore LEFT OUTER JOIN			
           (SELECT  MONTH(orderdate) as mon, AVG(TotalPrice) as avgamount			
            FROM Orders o			
            WHERE YEAR(o.OrderDate) = 2015			
            GROUP BY MONTH(orderdate)) lu			
           ON toscore.mon = lu.mon CROSS JOIN			
           (SELECT AVG(TotalPrice) as avgamount			
            FROM Orders o			
            WHERE YEAR(o.OrderDate) = 2015) defaultlu			
     )			
SELECT 'Month', AVG(predamount) as avgpred,  AVG(totalprice) as avgactual			
FROM scored;
```

### Code block 5

```sql
WITH scored AS (			
      SELECT toscore.*,			
              COALESCE(lu.avgamount, defaultlu.avgamount) as predamount			
      FROM (SELECT o.*			
            FROM Orders o 			
            WHERE YEAR(o.OrderDate) = 2016) toscore LEFT OUTER JOIN			
           (SELECT PaymentType, AVG(TotalPrice) as avgamount			
            FROM Orders o			
            WHERE YEAR(o.OrderDate) = 2015			
            GROUP BY PaymentType) lu			
           ON toscore.PaymentType = lu.PaymentType CROSS JOIN			
           (SELECT AVG(TotalPrice) as avgamount			
            FROM Orders o			
            WHERE YEAR(o.OrderDate) = 2015) defaultlu			
     )			
SELECT 'PaymentType', AVG(predamount) as avgpred,  AVG(totalprice) as avgactual			
FROM scored;
```

### Code block 6

```sql
SELECT TOP 10 toscore.*,			
       COALESCE(dimllu.avgamount, defaultlu.avgamount) as predamount			
FROM (SELECT o.*, MONTH(o.OrderDate) as mon			
      FROM Orders o 			
      WHERE YEAR(o.OrderDate) = 2016			
     ) toscore LEFT OUTER JOIN			
     (SELECT MONTH(o.OrderDate) as mon, ZipCode,			
             AVG(TotalPrice) as avgamount			
      FROM Orders o 			
      WHERE YEAR(o.OrderDate) = 2015			
      GROUP BY MONTH(o.OrderDate), ZipCode			
     ) dimllu			
     ON toscore.mon = dimllu.mon AND			
        toscore.ZipCode = dimllu.ZipCode CROSS JOIN			
     (SELECT AVG(TotalPrice) as avgamount			
      FROM Orders o			
      WHERE YEAR(o.OrderDate) = 2015			
     ) defaultlu;
```

### Code block 7

```sql
WITH scored AS (			
      SELECT toscore.*,			
              COALESCE(lu.avgamount, defaultlu.avgamount) as predamount			
      FROM (SELECT o.*, MONTH(OrderDate) as mon			
            FROM Orders o 			
            WHERE YEAR(o.OrderDate) = 2016) toscore LEFT OUTER JOIN			
           (SELECT MONTH(o.OrderDate) as mon, o.ZipCode, AVG(TotalPrice) as avgamount			
            FROM Orders o			
            WHERE YEAR(o.OrderDate) = 2015			
            GROUP BY MONTH(o.OrderDate), o.ZipCode) lu			
           ON toscore.mon = lu.mon AND toscore.ZipCode = lu.ZipCode CROSS JOIN			
           (SELECT AVG(TotalPrice) as avgamount			
            FROM Orders o			
            WHERE YEAR(o.OrderDate) = 2015) defaultlu			
     )			
SELECT 'Month,ZipCode', AVG(predamount) as avgpred,  AVG(totalprice) as avgactual			
FROM scored;
```

## **Analytical Technique that can be implemented with results from Code Pattern 9**

- Feature screening for numeric lookup models.
- Model-selection comparisons across multiple lookup keys.
- Two-way lookup modeling before moving to regression or tree-based methods.

# Code Pattern 10

## Research question

- Is average order size drifting over time?
- What is the year-over-year growth rate in average order value?

## What the author wanted or commentary

- Mapped to `11.4.4 Examining Nonstationarity`
- The author uses this query to show that 2016 order size is not just a noisy version of 2015; the average has been trending upward over multiple years.
- This explains why even reasonable lookup models still underpredict 2016 values.
- In SQL Server, applying `LAG()` over the grouped yearly averages is a concise way to show nonstationarity directly in the query output.
- Cast the result to a decimal type if you want a cleaner percentage display for dashboards or exports.

## The Code

### Code block 1

```sql
SELECT YEAR(OrderDate) as year, AVG(TotalPrice) as avgordersize,		
       (AVG(TotalPrice) - LAG(AVG(TotalPrice)) OVER (ORDER BY Year(OrderDate))) / LAG(AVG(TotalPrice)) OVER (ORDER BY Year(OrderDate))		
FROM Orders		
GROUP BY YEAR(OrderDate)		
ORDER BY year;
```

## **Analytical Technique that can be implemented with results from Code Pattern 10**

- Nonstationarity diagnosis before model deployment.
- Trend and growth-rate monitoring.
- Time-series follow-up such as rolling averages, exponential smoothing, or structural-break testing.

# Code Pattern 11

## Research question

- Does the month-and-zip lookup model rank 2016 orders well enough to support an average value chart?
- How do predicted and actual order amounts behave across deciles of predicted value?

## What the author wanted or commentary

- Mapped to `11.4.5 Evaluating the Model Using an Average Value Chart`
- The first block summarizes the month-plus-zip model overall, the second reminds us that order size is rising over time, and the third produces decile-level averages for the actual chart.
- This pattern shows that a model can look acceptable on overall averages and still do a poor job of ordering the score set.
- The source file refers to `campaign` rather than the SQLBook table `Campaigns`; adjust that object name in SQL Server if needed.
- `NTILE(10)` is a clean SQL Server choice here because it produces deciles directly without manual percentile arithmetic.

## The Code

### Code block 1

```sql
SELECT AVG(predamount) as avgpred,  AVG(totalprice) as avgactual			
FROM (SELECT o.*,			
             COALESCE(dim1lu.avgamount, defaultlu.avgamount) as predamount			
      FROM (SELECT o.*, c.channel, MONTH(orderdate) as mon			
            FROM orders o JOIN campaign c on o.campaignid = c.campaignid			
            WHERE YEAR(o.orderdate) = 2016) o LEFT OUTER JOIN			
           (SELECT MONTH(orderdate) as mon, zipcode, AVG(totalprice) as avgamount			
            FROM orders o JOIN campaign c on o.campaignid = c.campaignid			
            WHERE YEAR(o.orderdate) = 2015			
            GROUP BY MONTH(orderdate), zipcode) dim1lu			
           ON o.mon = dim1lu.mon AND			
              o.zipcode = dim1lu.zipcode CROSS JOIN			
           (SELECT AVG(totalprice) as avgamount			
            FROM orders o			
            WHERE YEAR(o.orderdate) = 2015) defaultlu) a;
```

### Code block 2

```sql
SELECT YEAR(orderdate) as "year", AVG(totalprice) as avgsize			
FROM orders			
GROUP BY YEAR(orderdate)			
ORDER BY 1;
```

### Code block 3

```sql
WITH scored AS (			
      SELECT toscore.*,			
              COALESCE(lu.avgamount, defaultlu.avgamount) as predamount			
      FROM (SELECT o.*, MONTH(OrderDate) as mon			
            FROM Orders o 			
            WHERE YEAR(o.OrderDate) = 2016) toscore LEFT OUTER JOIN			
           (SELECT MONTH(o.OrderDate) as mon, o.ZipCode, AVG(TotalPrice) as avgamount			
            FROM Orders o			
            WHERE YEAR(o.OrderDate) = 2015			
            GROUP BY MONTH(o.OrderDate), o.ZipCode) lu			
           ON toscore.mon = lu.mon AND toscore.ZipCode = lu.ZipCode CROSS JOIN			
           (SELECT AVG(TotalPrice) as avgamount			
            FROM Orders o			
            WHERE YEAR(o.OrderDate) = 2015) defaultlu			
     )			
SELECT decile, AVG(predamount) as avgpred, AVG(totalprice) as avgactual			
FROM (SELECT lss.*, NTILE(10) OVER (ORDER BY predamount DESC) as decile			
      FROM scored lss			
     ) s			
GROUP BY decile			
ORDER BY decile;
```

## **Analytical Technique that can be implemented with results from Code Pattern 11**

- Average value chart construction.
- Ranking-validation by decile for numeric predictions.
- Calibration review to separate "right average" from "useful ordering."

# Code Pattern 12

## Research question

- Can a different combination of dimensions produce a better-ranked order-size model?
- How do predicted and actual order values compare by decile when the lookup uses `Channel`, `PaymentType`, and `Gender`?

## What the author wanted or commentary

- Mapped to the improved-model discussion in `11.4.5` and Figure 11.7.
- The author switches to a more behaviorally meaningful set of dimensions and keeps the same average-value-chart logic.
- The resulting model still underpredicts absolute value because of year-over-year growth, but it does a better job ranking high-value and low-value orders.
- This is a good example of a model that is more useful for prioritization than for point forecasting.

## The Code

### Code block 1

```sql
WITH scored AS (	
      SELECT toscore.*,	
              COALESCE(lu.avgamount, defaultlu.avgamount) as predamount	
      FROM (SELECT o.*, ca.Channel, cu.Gender	
            FROM Orders o JOIN Campaigns ca ON o.CampaignId = ca.CampaignId JOIN	
                 Customers cu ON o.CustomerId = cu.CustomerId	
            WHERE YEAR(o.OrderDate) = 2016) toscore LEFT OUTER JOIN	
           (SELECT ca.Channel, o.PaymentType, cu.Gender, AVG(TotalPrice) as avgamount	
            FROM Orders o JOIN Campaigns ca ON o.CampaignId = ca.CampaignId JOIN	
                 Customers cu ON o.CustomerId = cu.CustomerId	
            WHERE YEAR(o.OrderDate) = 2015	
            GROUP BY ca.Channel, o.PaymentType, cu.Gender) lu	
           ON toscore.Channel = lu.Channel AND	
              toscore.PaymentType = lu.PaymentType AND	
              toscore.Gender = lu.Gender CROSS JOIN	
           (SELECT AVG(TotalPrice) as avgamount	
            FROM Orders o	
            WHERE YEAR(o.OrderDate) = 2015) defaultlu	
     )	
SELECT decile, AVG(predamount) as avgpred, AVG(totalprice) as avgactual	
FROM (SELECT lss.*, NTILE(10) OVER (ORDER BY predamount DESC) as decile	
      FROM scored lss	
     ) s	
GROUP BY decile	
ORDER BY decile
```

## **Analytical Technique that can be implemented with results from Code Pattern 12**

- Decile-based value targeting.
- Lookup models with interaction effects among customer and campaign attributes.
- Prioritization for premium-offer, upsell, or credit-risk style use cases.

# Code Pattern 13

## Research question

- What is the overall first-year stop rate for subscribers?
- Is 2005 similar enough to 2004 to use 2004 as a training period?
- How well does channel-based lookup scoring predict 2005 stops overall and by channel?

## What the author wanted or commentary

- Mapped to `11.5.1 The Overall Probability as a Model` and `11.5.2 Exploring Different Dimensions`
- The first three blocks establish the point estimate and the basic channel-level lookup table.
- The fourth block scores 2005 starts from 2004 stop rates and compares overall predicted versus actual stop rates.
- The fifth block checks whether the model behaves sensibly within each channel, which is important because an overall match can hide subgroup problems.
- The chapter deliberately uses `1.0` in the `AVG()` expression so the result stays fractional across SQL engines.

## The Code

### Code block 1

```sql
SELECT AVG(CASE WHEN Tenure < 365 AND StopType IS NOT NULL			
                THEN 1.0 ELSE 0 END) as stoprate			
FROM Subscribers			
WHERE YEAR(StartDate) = 2004;
```

### Code block 2

```sql
SELECT AVG(CASE WHEN Tenure < 365 AND StopType IS NOT NULL			
                THEN 1.0 ELSE 0 END) as stoprate			
FROM Subscribers			
WHERE YEAR(StartDate) = 2005;
```

### Code block 3

```sql
SELECT Channel,			
       AVG(CASE WHEN Tenure < 365 AND StopType IS NOT NULL			
                THEN 1.0 ELSE 0 END) as stoprate			
FROM Subscribers			
WHERE YEAR(StartDate) = 2004			
GROUP BY Channel;
```

### Code block 4

```sql
WITH toscore as (			
      SELECT s.*,			
             (CASE WHEN Tenure < 365 AND StopType IS NOT NULL			
                   THEN 1 ELSE 0 END) as is1yrstop			
      FROM Subscribers s			
      WHERE YEAR(StartDate) = 2005			
     ),			
     lookup as (			
       SELECT Channel,			
              AVG(CASE WHEN Tenure < 365 AND StopType IS NOT NULL			
                      THEN 1.0 ELSE 0 END) as stoprate			
       FROM Subscribers			
       WHERE YEAR(StartDate) = 2004			
       GROUP BY Channel			
      ),			
      defaultlu as (			
       SELECT AVG(CASE WHEN Tenure < 365 AND StopType IS NOT NULL			
                      THEN 1.0 ELSE 0 END) as stoprate			
       FROM Subscribers			
       WHERE YEAR(StartDate) = 2004			
      ),			
      scored as (			
       SELECT toscore.*, COALESCE(lookup.stoprate, defaultlu.stoprate) as predrate			
       FROM toscore LEFT OUTER JOIN			
            lookup			
            ON toscore.channel = lookup.channel CROSS JOIN			
            defaultlu			
      )			
SELECT AVG(predrate) as predrate, AVG(1.0*is1yrstop) as actrate			
FROM scored	;
```

### Code block 5

```sql
WITH toscore as (			
      SELECT s.*,			
             (CASE WHEN Tenure < 365 AND StopType IS NOT NULL			
                   THEN 1 ELSE 0 END) as is1yrstop			
      FROM Subscribers s			
      WHERE YEAR(StartDate) = 2005			
     ),			
     lookup as (			
       SELECT Channel,			
              AVG(CASE WHEN Tenure < 365 AND StopType IS NOT NULL			
                      THEN 1.0 ELSE 0 END) as stoprate			
       FROM Subscribers			
       WHERE YEAR(StartDate) = 2004			
       GROUP BY Channel			
      ),			
      defaultlu as (			
       SELECT AVG(CASE WHEN Tenure < 365 AND StopType IS NOT NULL			
                      THEN 1.0 ELSE 0 END) as stoprate			
       FROM Subscribers			
       WHERE YEAR(StartDate) = 2004			
      ),			
      scored as (			
       SELECT toscore.*, COALESCE(lookup.stoprate, defaultlu.stoprate) as predrate			
       FROM toscore LEFT OUTER JOIN			
            lookup			
            ON toscore.channel = lookup.channel CROSS JOIN			
            defaultlu			
      )			
SELECT Channel, AVG(predrate) as predrate, AVG(1.0*is1yrstop) as actrate			
FROM scored			
GROUP BY Channel;
```

## **Analytical Technique that can be implemented with results from Code Pattern 13**

- First-year churn calibration.
- Subgroup validation and fairness-style checks by acquisition channel.
- Retention benchmarking and early warning-score creation.

# Code Pattern 14

## Research question

- Which one-dimensional lookup variable best predicts first-year stop risk?
- How do predicted and actual stop rates compare across `Channel`, `Market`, `RatePlan`, `MonthlyFee`, and start month?

## What the author wanted or commentary

- Mapped to `11.5.3 How Accurate Are the Models?` and Table 11.9.
- Each block repeats the same scoring pattern for a different dimension and then reports distinct-value count, predicted rate, and actual rate.
- The author uses this to show that a larger number of categories does not automatically create a better model.
- This is a good SQL Server screening step before investing in gains, ROC, or AUC evaluation.
- The monthly-fee run is especially useful because it foreshadows the later result that MonthlyFee ranks well even when its calibration is imperfect.

## The Code

### Code block 1

```sql
WITH toscore as (					
      SELECT s.*,					
             (CASE WHEN Tenure < 365 AND StopType IS NOT NULL					
                   THEN 1 ELSE 0 END) as is1yrstop					
      FROM Subscribers s					
      WHERE YEAR(StartDate) = 2005					
     ),					
     lookup as (					
       SELECT Channel,					
              AVG(CASE WHEN Tenure < 365 AND StopType IS NOT NULL					
                      THEN 1.0 ELSE 0 END) as stoprate					
       FROM Subscribers					
       WHERE YEAR(StartDate) = 2004					
       GROUP BY Channel					
      ),					
      defaultlu as (					
       SELECT AVG(CASE WHEN Tenure < 365 AND StopType IS NOT NULL					
                      THEN 1.0 ELSE 0 END) as stoprate					
       FROM Subscribers					
       WHERE YEAR(StartDate) = 2004					
      ),					
      scored as (					
       SELECT toscore.*, COALESCE(lookup.stoprate, defaultlu.stoprate) as predrate					
       FROM toscore LEFT OUTER JOIN					
            lookup					
            ON toscore.channel = lookup.channel CROSS JOIN					
            defaultlu					
      )					
SELECT 'Channel', COUNT(DISTINCT Channel) as NumValues, AVG(predrate) as predrate, AVG(1.0*is1yrstop) as actrate					
FROM scored;
```

### Code block 2

```sql
WITH toscore as (					
      SELECT s.*,					
             (CASE WHEN Tenure < 365 AND StopType IS NOT NULL					
                   THEN 1 ELSE 0 END) as is1yrstop					
      FROM Subscribers s					
      WHERE YEAR(StartDate) = 2005					
     ),					
     lookup as (					
       SELECT Market,					
              AVG(CASE WHEN Tenure < 365 AND StopType IS NOT NULL					
                      THEN 1.0 ELSE 0 END) as stoprate					
       FROM Subscribers					
       WHERE YEAR(StartDate) = 2004					
       GROUP BY Market					
      ),					
      defaultlu as (					
       SELECT AVG(CASE WHEN Tenure < 365 AND StopType IS NOT NULL					
                      THEN 1.0 ELSE 0 END) as stoprate					
       FROM Subscribers					
       WHERE YEAR(StartDate) = 2004					
      ),					
      scored as (					
       SELECT toscore.*, COALESCE(lookup.stoprate, defaultlu.stoprate) as predrate					
       FROM toscore LEFT OUTER JOIN					
            lookup					
            ON toscore.Market = lookup.Market CROSS JOIN					
            defaultlu					
      )					
SELECT 'Market', COUNT(DISTINCT Market) as NumValues, AVG(predrate) as predrate, AVG(1.0*is1yrstop) as actrate					
FROM scored;
```

### Code block 3

```sql
WITH toscore as (					
      SELECT s.*,					
             (CASE WHEN Tenure < 365 AND StopType IS NOT NULL					
                   THEN 1 ELSE 0 END) as is1yrstop					
      FROM Subscribers s					
      WHERE YEAR(StartDate) = 2005					
     ),					
     lookup as (					
       SELECT RatePlan,					
              AVG(CASE WHEN Tenure < 365 AND StopType IS NOT NULL					
                      THEN 1.0 ELSE 0 END) as stoprate					
       FROM Subscribers					
       WHERE YEAR(StartDate) = 2004					
       GROUP BY RatePlan					
      ),					
      defaultlu as (					
       SELECT AVG(CASE WHEN Tenure < 365 AND StopType IS NOT NULL					
                      THEN 1.0 ELSE 0 END) as stoprate					
       FROM Subscribers					
       WHERE YEAR(StartDate) = 2004					
      ),					
      scored as (					
       SELECT toscore.*, COALESCE(lookup.stoprate, defaultlu.stoprate) as predrate					
       FROM toscore LEFT OUTER JOIN					
            lookup					
            ON toscore.RatePlan = lookup.RatePlan CROSS JOIN					
            defaultlu					
      )					
SELECT 'RatePlan', COUNT(DISTINCT RatePlan) as NumValues, AVG(predrate) as predrate, AVG(1.0*is1yrstop) as actrate					
FROM scored;
```

### Code block 4

```sql
WITH toscore as (					
      SELECT s.*,					
             (CASE WHEN Tenure < 365 AND StopType IS NOT NULL					
                   THEN 1 ELSE 0 END) as is1yrstop					
      FROM Subscribers s					
      WHERE YEAR(StartDate) = 2005					
     ),					
     lookup as (					
       SELECT MonthlyFee,					
              AVG(CASE WHEN Tenure < 365 AND StopType IS NOT NULL					
                      THEN 1.0 ELSE 0 END) as stoprate					
       FROM Subscribers					
       WHERE YEAR(StartDate) = 2004					
       GROUP BY MonthlyFee					
      ),					
      defaultlu as (					
       SELECT AVG(CASE WHEN Tenure < 365 AND StopType IS NOT NULL					
                      THEN 1.0 ELSE 0 END) as stoprate					
       FROM Subscribers					
       WHERE YEAR(StartDate) = 2004					
      ),					
      scored as (					
       SELECT toscore.*, COALESCE(lookup.stoprate, defaultlu.stoprate) as predrate					
       FROM toscore LEFT OUTER JOIN					
            lookup					
            ON toscore.MonthlyFee = lookup.MonthlyFee CROSS JOIN					
            defaultlu					
      )					
SELECT 'MonthlyFee', COUNT(DISTINCT MonthlyFee) as NumValues, AVG(predrate) as predrate, AVG(1.0*is1yrstop) as actrate					
FROM scored;
```

### Code block 5

```sql
WITH toscore as (					
      SELECT s.*,					
             (CASE WHEN Tenure < 365 AND StopType IS NOT NULL					
                   THEN 1 ELSE 0 END) as is1yrstop					
      FROM Subscribers s					
      WHERE YEAR(StartDate) = 2005					
     ),					
     lookup as (					
       SELECT MONTH(StartDate) as mon,					
              AVG(CASE WHEN Tenure < 365 AND StopType IS NOT NULL					
                      THEN 1.0 ELSE 0 END) as stoprate					
       FROM Subscribers					
       WHERE YEAR(StartDate) = 2004					
       GROUP BY MONTH(StartDate)					
      ),					
      defaultlu as (					
       SELECT AVG(CASE WHEN Tenure < 365 AND StopType IS NOT NULL					
                      THEN 1.0 ELSE 0 END) as stoprate					
       FROM Subscribers					
       WHERE YEAR(StartDate) = 2004					
      ),					
      scored as (					
       SELECT toscore.*, MONTH(StartDate) as mon, COALESCE(lookup.stoprate, defaultlu.stoprate) as predrate					
       FROM toscore LEFT OUTER JOIN					
            lookup					
            ON MONTH(toscore.StartDate) = lookup.mon CROSS JOIN					
            defaultlu					
      )					
SELECT 'Mon', COUNT(DISTINCT Mon) as NumValues, AVG(predrate) as predrate, AVG(1.0*is1yrstop) as actrate					
FROM scored;
```

## **Analytical Technique that can be implemented with results from Code Pattern 14**

- Univariate feature screening for churn models.
- Calibration comparison across candidate predictors.
- Business-prioritization of the most informative start-time attributes.

# Code Pattern 15

## Research question

- For the channel model, how many actual stoppers are captured as we move through percentiles of predicted risk?
- How does cumulative-gains behavior differ between the score set and the model set?

## What the author wanted or commentary

- Mapped to the cumulative-gains setup in `11.5.3` and the discussion around Figure 11.8.
- The first block summarizes gains by percentile for the 2005 score set.
- The second block is a useful companion because it scores the model period itself, letting you compare in-sample and out-of-time performance.
- The source file switches here to shorthand names such as `subs`, `customer_id`, `start_date`, and `stop_type`; in SQLBook SQL Server these generally need to be translated to `Subscribers`, `SubscriberId`, `StartDate`, and `StopType`.
- If you want percentile labels `1` through `100` instead of a possible `0` bucket from the manual `CEILING()` formula, use `NTILE(100)`.

## The Code

### Code block 1

```sql
WITH toscore as (	
      SELECT s.*,	
             (CASE WHEN Tenure < 365 AND StopType IS NOT NULL	
                   THEN 1 ELSE 0 END) as is1yrstop	
      FROM Subscribers s	
      WHERE YEAR(StartDate) = 2005	
     ),	
     lookup as (	
       SELECT Channel,	
              AVG(CASE WHEN Tenure < 365 AND StopType IS NOT NULL	
                      THEN 1.0 ELSE 0 END) as stoprate	
       FROM Subscribers	
       WHERE YEAR(StartDate) = 2004	
       GROUP BY Channel	
      ),	
      defaultlu as (	
       SELECT AVG(CASE WHEN Tenure < 365 AND StopType IS NOT NULL	
                      THEN 1.0 ELSE 0 END) as stoprate	
       FROM Subscribers	
       WHERE YEAR(StartDate) = 2004	
      ),	
      scored as (	
       SELECT toscore.*, COALESCE(lookup.stoprate, defaultlu.stoprate) as predrate	
       FROM toscore LEFT OUTER JOIN	
            lookup	
            ON toscore.channel = lookup.channel CROSS JOIN	
            defaultlu	
      )	
SELECT percentile, COUNT(*) as numcustomers, SUM(is1yrstop) as numactualstops,	
       SUM(predrate) as predactualstops, 	
       AVG(is1yrstop*1.0) as actualstop, AVG(predrate) as predrate	
FROM (SELECT SubscriberId, predrate, is1yrstop,	
             CEILING(100 * (ROW_NUMBER() OVER (ORDER BY predrate DESC) - 1) /	
                   COUNT(*) OVER ()) as percentile	
      FROM scored	
     ) s	
GROUP BY percentile	
ORDER BY percentile
```

### Code block 2

```sql
SELECT percentile, COUNT(*) as numcustomers,	
       SUM(is1yrstop) as numactualstops,	
       SUM(predstoprate) as predactualstops,	
       AVG(is1yrstop*1.0) as actualstop,	
       AVG(predstoprate) as predstoprate	
FROM (SELECT customer_id, score.channel, score.market, (CASE WHEN tenure < 365 AND stop_type IS NOT NULL THEN 1 ELSE 0 END) as is1yrstop,	
             COALESCE(lookup.stoprate, def.stoprate) as predstoprate,	
             NTILE(100) OVER (PARTITION BY NULL ORDER BY COALESCE(lookup.stoprate, def.stoprate) DESC, customer_id) as percentile	
      FROM (SELECT subs.*, MONTH(start_date) as mon	
            FROM subs	
            WHERE YEAR(start_date) = 2004) score LEFT OUTER JOIN	
           (SELECT channel, AVG(CASE WHEN tenure < 365 AND stop_type IS NOT NULL THEN 1.0 ELSE 0 END) as stoprate	
            FROM subs	
            WHERE YEAR(start_date) = 2004	
            GROUP BY channel ) lookup	
          ON score.channel = lookup.channel CROSS JOIN	
          (SELECT AVG(CASE WHEN tenure < 365 AND stop_type IS NOT NULL THEN 1.0 ELSE 0 END) as stoprate	
           FROM subs	
            WHERE YEAR(start_date) = 2004) def) scoreset	
GROUP BY percentile	
ORDER BY 1
```

## **Analytical Technique that can be implemented with results from Code Pattern 15**

- Cumulative gains chart construction.
- Lift-based retention targeting.
- Train-versus-test comparison of ranking quality.

# Code Pattern 16

## Research question

- How do `Market`, `RatePlan`, and `MonthlyFee` compare when evaluated with percentile-level cumulative gains?
- Which single-variable model captures more true stoppers in the highest-risk groups?

## What the author wanted or commentary

- Mapped to the model-comparison logic shown in Figure 11.9.
- The pattern reuses the same gains-table logic across multiple one-dimensional models so their curves can be plotted together.
- This is more informative than comparing only overall predicted rates, because it focuses on ranking power where campaigns actually act.
- MonthlyFee is especially worth tracking because later AUC analysis suggests it is the strongest of the one-variable models.

## The Code

### Code block 1

```sql
WITH toscore as (		
      SELECT s.*,		
             (CASE WHEN Tenure < 365 AND StopType IS NOT NULL		
                   THEN 1 ELSE 0 END) as is1yrstop		
      FROM Subscribers s		
      WHERE YEAR(StartDate) = 2005		
     ),		
     lookup as (		
       SELECT Market,		
              AVG(CASE WHEN Tenure < 365 AND StopType IS NOT NULL		
                      THEN 1.0 ELSE 0 END) as stoprate		
       FROM Subscribers		
       WHERE YEAR(StartDate) = 2004		
       GROUP BY Market		
      ),		
      defaultlu as (		
       SELECT AVG(CASE WHEN Tenure < 365 AND StopType IS NOT NULL		
                      THEN 1.0 ELSE 0 END) as stoprate		
       FROM Subscribers		
       WHERE YEAR(StartDate) = 2004		
      ),		
      scored as (		
       SELECT toscore.*, COALESCE(lookup.stoprate, defaultlu.stoprate) as predrate		
       FROM toscore LEFT OUTER JOIN		
            lookup		
            ON toscore.Market = lookup.Market CROSS JOIN		
            defaultlu		
      )		
SELECT percentile, COUNT(*) as numcustomers, SUM(is1yrstop) as numactualstops,		
       SUM(predrate) as predactualstops, 		
       AVG(is1yrstop*1.0) as actualstop, AVG(predrate) as predrate		
FROM (SELECT SubscriberId, predrate, is1yrstop,		
             CEILING(100 * (ROW_NUMBER() OVER (ORDER BY predrate DESC) - 1) /		
                   COUNT(*) OVER ()) as percentile		
      FROM scored		
     ) s		
GROUP BY percentile		
ORDER BY percentile;
```

### Code block 2

```sql
WITH toscore as (		
      SELECT s.*,		
             (CASE WHEN Tenure < 365 AND StopType IS NOT NULL		
                   THEN 1 ELSE 0 END) as is1yrstop		
      FROM Subscribers s		
      WHERE YEAR(StartDate) = 2005		
     ),		
     lookup as (		
       SELECT RatePlan,		
              AVG(CASE WHEN Tenure < 365 AND StopType IS NOT NULL		
                      THEN 1.0 ELSE 0 END) as stoprate		
       FROM Subscribers		
       WHERE YEAR(StartDate) = 2004		
       GROUP BY RatePlan		
      ),		
      defaultlu as (		
       SELECT AVG(CASE WHEN Tenure < 365 AND StopType IS NOT NULL		
                      THEN 1.0 ELSE 0 END) as stoprate		
       FROM Subscribers		
       WHERE YEAR(StartDate) = 2004		
      ),		
      scored as (		
       SELECT toscore.*, COALESCE(lookup.stoprate, defaultlu.stoprate) as predrate		
       FROM toscore LEFT OUTER JOIN		
            lookup		
            ON toscore.RatePlan = lookup.RatePlan CROSS JOIN		
            defaultlu		
      )		
SELECT percentile, COUNT(*) as numcustomers, SUM(is1yrstop) as numactualstops,		
       SUM(predrate) as predactualstops, 		
       AVG(is1yrstop*1.0) as actualstop, AVG(predrate) as predrate		
FROM (SELECT SubscriberId, predrate, is1yrstop,		
             CEILING(100 * (ROW_NUMBER() OVER (ORDER BY predrate DESC) - 1) /		
                   COUNT(*) OVER ()) as percentile		
      FROM scored		
     ) s		
GROUP BY percentile		
ORDER BY percentile;
```

### Code block 3

```sql
WITH toscore as (	
      SELECT s.*,	
             (CASE WHEN Tenure < 365 AND StopType IS NOT NULL	
                   THEN 1 ELSE 0 END) as is1yrstop	
      FROM Subscribers s	
      WHERE YEAR(StartDate) = 2005	
     ),	
     lookup as (	
       SELECT MonthlyFee,	
              AVG(CASE WHEN Tenure < 365 AND StopType IS NOT NULL	
                      THEN 1.0 ELSE 0 END) as stoprate	
       FROM Subscribers	
       WHERE YEAR(StartDate) = 2004	
       GROUP BY MonthlyFee	
      ),	
      defaultlu as (	
       SELECT AVG(CASE WHEN Tenure < 365 AND StopType IS NOT NULL	
                      THEN 1.0 ELSE 0 END) as stoprate	
       FROM Subscribers	
       WHERE YEAR(StartDate) = 2004	
      ),	
      scored as (	
       SELECT toscore.*, COALESCE(lookup.stoprate, defaultlu.stoprate) as predrate	
       FROM toscore LEFT OUTER JOIN	
            lookup	
            ON toscore.MonthlyFee = lookup.MonthlyFee CROSS JOIN	
            defaultlu	
      )	
SELECT percentile, COUNT(*) as numcustomers, SUM(is1yrstop) as numactualstops,	
       SUM(predrate) as predactualstops, 	
       AVG(is1yrstop*1.0) as actualstop, AVG(predrate) as predrate	
FROM (SELECT SubscriberId, predrate, is1yrstop,	
             CEILING(100 * (ROW_NUMBER() OVER (ORDER BY predrate DESC) - 1) /	
                   COUNT(*) OVER ()) as percentile	
      FROM scored	
     ) s	
GROUP BY percentile	
ORDER BY percentile;
```

## **Analytical Technique that can be implemented with results from Code Pattern 16**

- Side-by-side gains-chart comparison across features.
- Lift benchmarking for campaign cut-off selection.
- Early model-selection before more computationally expensive methods.

# Code Pattern 17

## Research question

- How well does the subscriber start month alone rank first-year stop risk?
- What does the gains-table output look like for a purely seasonal churn model?

## What the author wanted or commentary

- This completes the five one-variable gains-table outputs discussed in `11.5.3`.
- The chapter treats start month as a valid dimension because seasonal acquisition effects can influence stopping behavior.
- Because month has only twelve values, expect many tied model scores and a stepped cumulative-gains curve rather than a perfectly smooth one.

## The Code

### Code block 1

```sql
WITH toscore as (	
      SELECT s.*,	
             (CASE WHEN Tenure < 365 AND StopType IS NOT NULL	
                   THEN 1 ELSE 0 END) as is1yrstop	
      FROM Subscribers s	
      WHERE YEAR(StartDate) = 2005	
     ),	
     lookup as (	
       SELECT MONTH(StartDate) as mon,	
              AVG(CASE WHEN Tenure < 365 AND StopType IS NOT NULL	
                      THEN 1.0 ELSE 0 END) as stoprate	
       FROM Subscribers	
       WHERE YEAR(StartDate) = 2004	
       GROUP BY MONTH(StartDate)	
      ),	
      defaultlu as (	
       SELECT AVG(CASE WHEN Tenure < 365 AND StopType IS NOT NULL	
                      THEN 1.0 ELSE 0 END) as stoprate	
       FROM Subscribers	
       WHERE YEAR(StartDate) = 2004	
      ),	
      scored as (	
       SELECT toscore.*, MONTH(StartDate) as mon, COALESCE(lookup.stoprate, defaultlu.stoprate) as predrate	
       FROM toscore LEFT OUTER JOIN	
            lookup	
            ON MONTH(toscore.StartDate) = lookup.mon CROSS JOIN	
            defaultlu	
      )	
SELECT percentile, COUNT(*) as numcustomers, SUM(is1yrstop) as numactualstops,	
       SUM(predrate) as predactualstops, 	
       AVG(is1yrstop*1.0) as actualstop, AVG(predrate) as predrate	
FROM (SELECT SubscriberId, predrate, is1yrstop,	
             CEILING(100 * (ROW_NUMBER() OVER (ORDER BY predrate DESC) - 1) /	
                   COUNT(*) OVER ()) as percentile	
      FROM scored	
     ) s	
GROUP BY percentile	
ORDER BY percentile;
```

## **Analytical Technique that can be implemented with results from Code Pattern 17**

- Seasonal churn segmentation.
- Acquisition-month performance analysis.
- Calendar-based campaign timing and retention offer planning.

# Code Pattern 18

## Research question

- What are the ROC-style cumulative capture points for each one-variable stop model?
- How does model comparison change when the horizontal axis is based on non-stoppers instead of the full score set?

## What the author wanted or commentary

- Mapped to `11.5.4 Creating an ROC Chart`
- The key change from the gains query is in the percentile calculation: ROC bins are built over the negative class by using `SUM(1 - is1yrstop)`.
- `CumStops` becomes the y-axis for the ROC plot, while the percentile based on negatives becomes the x-axis.
- The repeated queries let you compare ROC behavior for `Market`, `RatePlan`, `MonthlyFee`, `Month`, and `Channel`.

## The Code

### Code block 1

```sql
WITH toscore as (	
      SELECT s.*,	
             (CASE WHEN Tenure < 365 AND StopType IS NOT NULL	
                   THEN 1 ELSE 0 END) as is1yrstop	
      FROM Subscribers s	
      WHERE YEAR(StartDate) = 2005	
     ),	
     lookup as (	
       SELECT Market,	
              AVG(CASE WHEN Tenure < 365 AND StopType IS NOT NULL	
                      THEN 1.0 ELSE 0 END) as stoprate	
       FROM Subscribers	
       WHERE YEAR(StartDate) = 2004	
       GROUP BY Market	
      ),	
      defaultlu as (	
       SELECT AVG(CASE WHEN Tenure < 365 AND StopType IS NOT NULL	
                      THEN 1.0 ELSE 0 END) as stoprate	
       FROM Subscribers	
       WHERE YEAR(StartDate) = 2004	
      ),	
      scored as (	
       SELECT toscore.*, COALESCE(lookup.stoprate, defaultlu.stoprate) as predrate	
       FROM toscore LEFT OUTER JOIN	
            lookup	
            ON toscore.Market = lookup.Market CROSS JOIN	
            defaultlu	
      )	
SELECT percentile, COUNT(*) as numcustomers, SUM(is1yrstop) as numactualstops,	
       SUM(predrate) as predactualstops, 	
       AVG(is1yrstop*1.0) as actualstop, AVG(predrate) as predrate,	
       SUM(SUM(is1yrStop)*1.0) OVER (ORDER BY percentile) /	
           SUM(SUM(is1yrStop)) OVER () as CumStops	
FROM (SELECT SubscriberId, predrate, is1yrstop,	
             CEILING(100 * (SUM(1 - is1yrstop) OVER (ORDER BY predrate DESC, SubscriberId DESC) - 1) /	
                  SUM(1 - is1yrstop) OVER ()) as percentile	
      FROM scored	
     ) s	
GROUP BY percentile 	
ORDER BY percentile
```

### Code block 2

```sql
WITH toscore as (	
      SELECT s.*,	
             (CASE WHEN Tenure < 365 AND StopType IS NOT NULL	
                   THEN 1 ELSE 0 END) as is1yrstop	
      FROM Subscribers s	
      WHERE YEAR(StartDate) = 2005	
     ),	
     lookup as (	
       SELECT RatePlan,	
              AVG(CASE WHEN Tenure < 365 AND StopType IS NOT NULL	
                      THEN 1.0 ELSE 0 END) as stoprate	
       FROM Subscribers	
       WHERE YEAR(StartDate) = 2004	
       GROUP BY RatePlan	
      ),	
      defaultlu as (	
       SELECT AVG(CASE WHEN Tenure < 365 AND StopType IS NOT NULL	
                      THEN 1.0 ELSE 0 END) as stoprate	
       FROM Subscribers	
       WHERE YEAR(StartDate) = 2004	
      ),	
      scored as (	
       SELECT toscore.*, COALESCE(lookup.stoprate, defaultlu.stoprate) as predrate	
       FROM toscore LEFT OUTER JOIN	
            lookup	
            ON toscore.RatePlan = lookup.RatePlan CROSS JOIN	
            defaultlu	
      )	
SELECT percentile, COUNT(*) as numcustomers, SUM(is1yrstop) as numactualstops,	
       SUM(predrate) as predactualstops, 	
       AVG(is1yrstop*1.0) as actualstop, AVG(predrate) as predrate,	
       SUM(SUM(is1yrStop)*1.0) OVER (ORDER BY percentile) /	
           SUM(SUM(is1yrStop)) OVER () as CumStops	
FROM (SELECT SubscriberId, predrate, is1yrstop,	
             CEILING(100 * (SUM(1 - is1yrstop) OVER (ORDER BY predrate DESC, SubscriberId DESC) - 1) /	
                  SUM(1 - is1yrstop) OVER ()) as percentile	
      FROM scored	
     ) s	
GROUP BY percentile 	
ORDER BY percentile
```

### Code block 3

```sql
WITH toscore as (	
      SELECT s.*,	
             (CASE WHEN Tenure < 365 AND StopType IS NOT NULL	
                   THEN 1 ELSE 0 END) as is1yrstop	
      FROM Subscribers s	
      WHERE YEAR(StartDate) = 2005	
     ),	
     lookup as (	
       SELECT MonthlyFee,	
              AVG(CASE WHEN Tenure < 365 AND StopType IS NOT NULL	
                      THEN 1.0 ELSE 0 END) as stoprate	
       FROM Subscribers	
       WHERE YEAR(StartDate) = 2004	
       GROUP BY MonthlyFee	
      ),	
      defaultlu as (	
       SELECT AVG(CASE WHEN Tenure < 365 AND StopType IS NOT NULL	
                      THEN 1.0 ELSE 0 END) as stoprate	
       FROM Subscribers	
       WHERE YEAR(StartDate) = 2004	
      ),	
      scored as (	
       SELECT toscore.*, COALESCE(lookup.stoprate, defaultlu.stoprate) as predrate	
       FROM toscore LEFT OUTER JOIN	
            lookup	
            ON toscore.MonthlyFee = lookup.MonthlyFee CROSS JOIN	
            defaultlu	
      )	
SELECT percentile, COUNT(*) as numcustomers, SUM(is1yrstop) as numactualstops,	
       SUM(predrate) as predactualstops, 	
       AVG(is1yrstop*1.0) as actualstop, AVG(predrate) as predrate,	
       SUM(SUM(is1yrStop)*1.0) OVER (ORDER BY percentile) /	
           SUM(SUM(is1yrStop)) OVER () as CumStops	
FROM (SELECT SubscriberId, predrate, is1yrstop,	
             CEILING(100 * (SUM(1 - is1yrstop) OVER (ORDER BY predrate DESC, SubscriberId DESC) - 1) /	
                  SUM(1 - is1yrstop) OVER ()) as percentile	
      FROM scored	
     ) s	
GROUP BY percentile 	
ORDER BY percentile
```

### Code block 4

```sql
WITH toscore as (	
      SELECT s.*,	
             (CASE WHEN Tenure < 365 AND StopType IS NOT NULL	
                   THEN 1 ELSE 0 END) as is1yrstop	
      FROM Subscribers s	
      WHERE YEAR(StartDate) = 2005	
     ),	
     lookup as (	
       SELECT MONTH(StartDate) as mon,	
              AVG(CASE WHEN Tenure < 365 AND StopType IS NOT NULL	
                      THEN 1.0 ELSE 0 END) as stoprate	
       FROM Subscribers	
       WHERE YEAR(StartDate) = 2004	
       GROUP BY MONTH(StartDate)	
      ),	
      defaultlu as (	
       SELECT AVG(CASE WHEN Tenure < 365 AND StopType IS NOT NULL	
                      THEN 1.0 ELSE 0 END) as stoprate	
       FROM Subscribers	
       WHERE YEAR(StartDate) = 2004	
      ),	
      scored as (	
       SELECT toscore.*, MONTH(StartDate) as mon, COALESCE(lookup.stoprate, defaultlu.stoprate) as predrate	
       FROM toscore LEFT OUTER JOIN	
            lookup	
            ON MONTH(toscore.StartDate) = lookup.mon CROSS JOIN	
            defaultlu	
      )	
SELECT percentile, COUNT(*) as numcustomers, SUM(is1yrstop) as numactualstops,	
       SUM(predrate) as predactualstops, 	
       AVG(is1yrstop*1.0) as actualstop, AVG(predrate) as predrate,	
       SUM(SUM(is1yrStop)*1.0) OVER (ORDER BY percentile) /	
           SUM(SUM(is1yrStop)) OVER () as CumStops	
FROM (SELECT SubscriberId, predrate, is1yrstop,	
             CEILING(100 * (SUM(1 - is1yrstop) OVER (ORDER BY predrate DESC, SubscriberId DESC) - 1) /	
                  SUM(1 - is1yrstop) OVER ()) as percentile	
      FROM scored	
     ) s	
GROUP BY percentile 	
ORDER BY percentile
```

### Code block 5

```sql
WITH toscore as (	
      SELECT s.*,	
             (CASE WHEN Tenure < 365 AND StopType IS NOT NULL	
                   THEN 1 ELSE 0 END) as is1yrstop	
      FROM Subscribers s	
      WHERE YEAR(StartDate) = 2005	
     ),	
     lookup as (	
       SELECT Channel,	
              AVG(CASE WHEN Tenure < 365 AND StopType IS NOT NULL	
                      THEN 1.0 ELSE 0 END) as stoprate	
       FROM Subscribers	
       WHERE YEAR(StartDate) = 2004	
       GROUP BY Channel	
      ),	
      defaultlu as (	
       SELECT AVG(CASE WHEN Tenure < 365 AND StopType IS NOT NULL	
                      THEN 1.0 ELSE 0 END) as stoprate	
       FROM Subscribers	
       WHERE YEAR(StartDate) = 2004	
      ),	
      scored as (	
       SELECT toscore.*, COALESCE(lookup.stoprate, defaultlu.stoprate) as predrate	
       FROM toscore LEFT OUTER JOIN	
            lookup	
            ON toscore.channel = lookup.channel CROSS JOIN	
            defaultlu	
      )	
SELECT percentile, COUNT(*) as numcustomers, SUM(is1yrstop) as numactualstops,	
       SUM(predrate) as predactualstops, 	
       AVG(is1yrstop*1.0) as actualstop, AVG(predrate) as predrate,	
       SUM(SUM(is1yrStop)*1.0) OVER (ORDER BY percentile) /	
           SUM(SUM(is1yrStop)) OVER () as CumStops	
FROM (SELECT SubscriberId, predrate, is1yrstop,	
             CEILING(100 * (SUM(1 - is1yrstop) OVER (ORDER BY predrate DESC, SubscriberId DESC) - 1) /	
                  SUM(1 - is1yrstop) OVER ()) as percentile	
      FROM scored	
     ) s	
GROUP BY percentile 	
ORDER BY percentile
```

## **Analytical Technique that can be implemented with results from Code Pattern 18**

- ROC chart construction.
- Sensitivity-versus-false-positive tradeoff analysis.
- Threshold selection for intervention programs with limited budget.

# Code Pattern 19

## Research question

- Which one-variable stop model has the best AUC?
- How can AUC be calculated directly from scored rows rather than from coarse quantile summaries?

## What the author wanted or commentary

- Mapped to `11.5.4 Calculating Area under the Curve (AUC)`
- This is the chapter's finer-grained AUC calculation, done at the row level rather than by decile.
- The outer `WHERE is1yrstop = 0` is intentionally delayed until the cumulative math is finished; filtering earlier would corrupt the calculation.
- These outputs support the ranking shown in Table 11.11, where MonthlyFee comes out strongest among the one-variable lookup models.
- Once you have AUC values, you can compare models compactly without plotting five separate ROC curves every time.

## The Code

### Code block 1

```sql
WITH toscore as (		
      SELECT s.*,		
             (CASE WHEN Tenure < 365 AND StopType IS NOT NULL		
                   THEN 1 ELSE 0 END) as is1yrstop		
      FROM Subscribers s		
      WHERE YEAR(StartDate) = 2005		
     ),		
     lookup as (		
       SELECT Channel,		
              AVG(CASE WHEN Tenure < 365 AND StopType IS NOT NULL		
                      THEN 1.0 ELSE 0 END) as stoprate		
       FROM Subscribers		
       WHERE YEAR(StartDate) = 2004		
       GROUP BY Channel		
      ),		
      defaultlu as (		
       SELECT AVG(CASE WHEN Tenure < 365 AND StopType IS NOT NULL		
                      THEN 1.0 ELSE 0 END) as stoprate		
       FROM Subscribers		
       WHERE YEAR(StartDate) = 2004		
      ),		
      scored as (		
       SELECT toscore.*, COALESCE(lookup.stoprate, defaultlu.stoprate) as predrate		
       FROM toscore LEFT OUTER JOIN		
            lookup		
            ON toscore.channel = lookup.channel CROSS JOIN		
            defaultlu		
      )		
SELECT 'Channel', SUM(CumStopRate) / COUNT(*)		
FROM (SELECT s.*,		
             SUM(is1yrStop*1.0) OVER (ORDER BY actstopprop) /		
              SUM(is1yrStop) over () as CumStopRate		
      FROM (SELECT SubscriberId, predrate, is1yrstop,		
                   (SUM(1.0 - is1yrstop) OVER		
                        (ORDER BY predrate DESC, SubscriberId DESC) - 1) /		
                    SUM(1 - is1yrstop) OVER () as actstopprop		
            FROM scored s		
           ) s		
     ) s		
WHERE is1yrstop = 0;
```

### Code block 2

```sql
WITH toscore as (		
      SELECT s.*,		
             (CASE WHEN Tenure < 365 AND StopType IS NOT NULL		
                   THEN 1 ELSE 0 END) as is1yrstop		
      FROM Subscribers s		
      WHERE YEAR(StartDate) = 2005		
     ),		
     lookup as (		
       SELECT Market,		
              AVG(CASE WHEN Tenure < 365 AND StopType IS NOT NULL		
                      THEN 1.0 ELSE 0 END) as stoprate		
       FROM Subscribers		
       WHERE YEAR(StartDate) = 2004		
       GROUP BY Market		
      ),		
      defaultlu as (		
       SELECT AVG(CASE WHEN Tenure < 365 AND StopType IS NOT NULL		
                      THEN 1.0 ELSE 0 END) as stoprate		
       FROM Subscribers		
       WHERE YEAR(StartDate) = 2004		
      ),		
      scored as (		
       SELECT toscore.*, COALESCE(lookup.stoprate, defaultlu.stoprate) as predrate		
       FROM toscore LEFT OUTER JOIN		
            lookup		
            ON toscore.Market = lookup.Market CROSS JOIN		
            defaultlu		
      )		
SELECT 'Market', SUM(CumStopRate) / COUNT(*)		
FROM (SELECT s.*,		
             SUM(is1yrStop*1.0) OVER (ORDER BY actstopprop) /		
              SUM(is1yrStop) over () as CumStopRate		
      FROM (SELECT SubscriberId, predrate, is1yrstop,		
                   (SUM(1.0 - is1yrstop) OVER		
                        (ORDER BY predrate DESC, SubscriberId DESC) - 1) /		
                    SUM(1 - is1yrstop) OVER () as actstopprop		
            FROM scored s		
           ) s		
     ) s		
WHERE is1yrstop = 0;
```

### Code block 3

```sql
WITH toscore as (		
      SELECT s.*,		
             (CASE WHEN Tenure < 365 AND StopType IS NOT NULL		
                   THEN 1 ELSE 0 END) as is1yrstop		
      FROM Subscribers s		
      WHERE YEAR(StartDate) = 2005		
     ),		
     lookup as (		
       SELECT RatePlan,		
              AVG(CASE WHEN Tenure < 365 AND StopType IS NOT NULL		
                      THEN 1.0 ELSE 0 END) as stoprate		
       FROM Subscribers		
       WHERE YEAR(StartDate) = 2004		
       GROUP BY RatePlan		
      ),		
      defaultlu as (		
       SELECT AVG(CASE WHEN Tenure < 365 AND StopType IS NOT NULL		
                      THEN 1.0 ELSE 0 END) as stoprate		
       FROM Subscribers		
       WHERE YEAR(StartDate) = 2004		
      ),		
      scored as (		
       SELECT toscore.*, COALESCE(lookup.stoprate, defaultlu.stoprate) as predrate		
       FROM toscore LEFT OUTER JOIN		
            lookup		
            ON toscore.RatePlan = lookup.RatePlan CROSS JOIN		
            defaultlu		
      )		
SELECT 'RatePlan', SUM(CumStopRate) / COUNT(*)		
FROM (SELECT s.*,		
             SUM(is1yrStop*1.0) OVER (ORDER BY actstopprop) /		
              SUM(is1yrStop) over () as CumStopRate		
      FROM (SELECT SubscriberId, predrate, is1yrstop,		
                   (SUM(1.0 - is1yrstop) OVER		
                        (ORDER BY predrate DESC, SubscriberId DESC) - 1) /		
                    SUM(1 - is1yrstop) OVER () as actstopprop		
            FROM scored s		
           ) s		
     ) s		
WHERE is1yrstop = 0;
```

### Code block 4

```sql
WITH toscore as (		
      SELECT s.*,		
             (CASE WHEN Tenure < 365 AND StopType IS NOT NULL		
                   THEN 1 ELSE 0 END) as is1yrstop		
      FROM Subscribers s		
      WHERE YEAR(StartDate) = 2005		
     ),		
     lookup as (		
       SELECT MonthlyFee,		
              AVG(CASE WHEN Tenure < 365 AND StopType IS NOT NULL		
                      THEN 1.0 ELSE 0 END) as stoprate		
       FROM Subscribers		
       WHERE YEAR(StartDate) = 2004		
       GROUP BY MonthlyFee		
      ),		
      defaultlu as (		
       SELECT AVG(CASE WHEN Tenure < 365 AND StopType IS NOT NULL		
                      THEN 1.0 ELSE 0 END) as stoprate		
       FROM Subscribers		
       WHERE YEAR(StartDate) = 2004		
      ),		
      scored as (		
       SELECT toscore.*, COALESCE(lookup.stoprate, defaultlu.stoprate) as predrate		
       FROM toscore LEFT OUTER JOIN		
            lookup		
            ON toscore.MonthlyFee = lookup.MonthlyFee CROSS JOIN		
            defaultlu		
      )		
SELECT 'MonthlyFee', SUM(CumStopRate) / COUNT(*)		
FROM (SELECT s.*,		
             SUM(is1yrStop*1.0) OVER (ORDER BY actstopprop) /		
              SUM(is1yrStop) over () as CumStopRate		
      FROM (SELECT SubscriberId, predrate, is1yrstop,		
                   (SUM(1.0 - is1yrstop) OVER		
                        (ORDER BY predrate DESC, SubscriberId DESC) - 1) /		
                    SUM(1 - is1yrstop) OVER () as actstopprop		
            FROM scored s		
           ) s		
     ) s		
WHERE is1yrstop = 0;
```

### Code block 5

```sql
WITH toscore as (		
      SELECT s.*,		
             (CASE WHEN Tenure < 365 AND StopType IS NOT NULL		
                   THEN 1 ELSE 0 END) as is1yrstop		
      FROM Subscribers s		
      WHERE YEAR(StartDate) = 2005		
     ),		
     lookup as (		
       SELECT MONTH(StartDate) as mon,		
              AVG(CASE WHEN Tenure < 365 AND StopType IS NOT NULL		
                      THEN 1.0 ELSE 0 END) as stoprate		
       FROM Subscribers		
       WHERE YEAR(StartDate) = 2004		
       GROUP BY MONTH(StartDate)		
      ),		
      defaultlu as (		
       SELECT AVG(CASE WHEN Tenure < 365 AND StopType IS NOT NULL		
                      THEN 1.0 ELSE 0 END) as stoprate		
       FROM Subscribers		
       WHERE YEAR(StartDate) = 2004		
      ),		
      scored as (		
       SELECT toscore.*, MONTH(StartDate) as mon, COALESCE(lookup.stoprate, defaultlu.stoprate) as predrate		
       FROM toscore LEFT OUTER JOIN		
            lookup		
            ON MONTH(toscore.StartDate) = lookup.mon CROSS JOIN		
            defaultlu		
      )		
SELECT 'Mon', SUM(CumStopRate) / COUNT(*)		
FROM (SELECT s.*,		
             SUM(is1yrStop*1.0) OVER (ORDER BY actstopprop) /		
              SUM(is1yrStop) over () as CumStopRate		
      FROM (SELECT SubscriberId, predrate, is1yrstop,		
                   (SUM(1.0 - is1yrstop) OVER		
                        (ORDER BY predrate DESC, SubscriberId DESC) - 1) /		
                    SUM(1 - is1yrstop) OVER () as actstopprop		
            FROM scored s		
           ) s		
     ) s		
WHERE is1yrstop = 0;
```

## **Analytical Technique that can be implemented with results from Code Pattern 19**

- AUC-based model selection.
- Statistical comparison of classifiers after scoring.
- Python follow-up: apply DeLong or bootstrap confidence intervals to compare AUC values rigorously.

# Code Pattern 20

## Research question

- Does a three-dimensional lookup model using `Market`, `Channel`, and `RatePlan` improve first-year stop-risk ranking?
- What does the cumulative-gains summary look like for that richer lookup model?

## What the author wanted or commentary

- Mapped to `11.5.5 Adding More Dimensions`
- The author is showing that a lookup model can incorporate interactions among features simply by expanding the lookup key.
- The output is still a scored data set plus percentile summary, so it plugs directly into the same gains-chart workflow used earlier.
- This richer model often improves ranking, but it also creates many more cells and raises sparsity concerns.
- In production, this is where you start considering minimum-cell-size rules such as `HAVING COUNT(*) >= 500`.

## The Code

### Code block 1

```sql
WITH toscore as (	
      SELECT s.*,	
             (CASE WHEN Tenure < 365 AND StopType IS NOT NULL	
                   THEN 1 ELSE 0 END) as is1yrstop	
      FROM Subscribers s	
      WHERE YEAR(StartDate) = 2005	
     ),	
     lookup as (	
       SELECT Market, Channel, RatePlan,	
              AVG(CASE WHEN Tenure < 365 AND StopType IS NOT NULL	
                      THEN 1.0 ELSE 0 END) as stoprate	
       FROM Subscribers	
       WHERE YEAR(StartDate) = 2004	
       GROUP BY Market, Channel, RatePlan	
      ),	
      defaultlu as (	
       SELECT AVG(CASE WHEN Tenure < 365 AND StopType IS NOT NULL	
                      THEN 1.0 ELSE 0 END) as stoprate	
       FROM Subscribers	
       WHERE YEAR(StartDate) = 2004	
      ),	
      scored as (	
       SELECT toscore.*,	
              COALESCE(lookup.stoprate, defaultlu.stoprate) as predrate	
       FROM toscore LEFT OUTER JOIN	
            lookup	
            ON toscore.Market = lookup.Market AND	
               toscore.Channel = lookup.Channel AND	
               toscore.RatePlan = lookup.RatePlan CROSS JOIN	
            defaultlu	
      )	
SELECT percentile, COUNT(*) as numcustomers, SUM(is1yrstop) as numactualstops,	
       SUM(predrate) as predactualstops, 	
       AVG(is1yrstop*1.0) as actualstop, AVG(predrate) as predrate	
FROM (SELECT SubscriberId, predrate, is1yrstop,	
             CEILING(100 * (ROW_NUMBER() OVER (ORDER BY predrate DESC) - 1) /	
                   COUNT(*) OVER ()) as percentile	
      FROM scored	
     ) s	
GROUP BY percentile	
ORDER BY percentile
```

## **Analytical Technique that can be implemented with results from Code Pattern 20**

- Multivariate lookup modeling.
- Gains-based comparison of simple versus interaction-aware models.
- Churn targeting with richer segment definitions.

# Code Pattern 21

## Research question

- How sparse are the cells in a lookup model built on `Market`, `Channel`, and `MonthlyFee`?
- What share of cells and what share of subscribers sit in very small or very large lookup cells?

## What the author wanted or commentary

- Mapped to the cell-size histogram discussion around Figure 11.12.
- The inner query computes the size of each lookup cell; the outer query converts that into cumulative shares of cells and cumulative shares of subscribers.
- This is a practical diagnostic for deciding whether a multi-dimensional lookup model is still trustworthy or has become too fragmented.
- The chapter notes that a log-scaled horizontal axis is helpful here because the range of cell sizes is very wide.

## The Code

### Code block 1

```sql
SELECT cnt, count(*),	
       SUM(1.0*COUNT(*)) OVER (ORDER BY cnt ) / SUM(COUNT(*)) OVER () as cumecnt,	
       SUM(1.0*cnt*COUNT(*)) OVER (ORDER BY cnt) / SUM(cnt * COUNT(*)) OVER () as cumesubs	
FROM (SELECT Market, Channel, MonthlyFee, COUNT(*) as cnt	
      FROM Subscribers	
      WHERE YEAR(StartDate) = 2004	
      GROUP BY Market, Channel, MonthlyFee ) lookup	
GROUP BY cnt	
ORDER BY cnt
```

## **Analytical Technique that can be implemented with results from Code Pattern 21**

- Histogram and cumulative-distribution analysis of lookup-cell sizes.
- Sparse-cell diagnostics before model deployment.
- Coverage and stability analysis for high-dimensional segmentation schemes.

# Code Pattern 22

## Research question

- Which `Market`/`Channel`/`MonthlyFee` combinations are the largest cells in the lookup table?
- Are a few combinations dominating the training data volume?

## What the author wanted or commentary

- This is an extension of the Figure 11.12 discussion rather than a verbatim chapter snippet.
- The query is useful for identifying the specific combinations behind the right tail of the cell-size distribution.
- In SQLBook SQL Server, the shorthand names `subs`, `start_date`, and `monthly_fee` usually need to be replaced with `Subscribers`, `StartDate`, and `MonthlyFee`.
- Add a `HAVING COUNT(*) >= 500` clause if you want this query to double as a production-ready cell-filter check.

## The Code

### Code block 1

```sql
SELECT market, channel, monthly_fee, COUNT(*) as cnt	
FROM subs	
WHERE YEAR(start_date) = 2004	
GROUP BY market, channel, monthly_fee	
ORDER BY 4 DESC
```

## **Analytical Technique that can be implemented with results from Code Pattern 22**

- Pareto analysis of dominant lookup cells.
- Concentration-risk assessment in segmented models.
- Manual review of the largest cells before setting minimum-count thresholds.

# Code Pattern 23

## Research question

- What are the stop probability, stop odds, and stop/not-stop counts by market?
- How does a one-variable Bayesian model look when calculated directly from the market-level stop rate?

## What the author wanted or commentary

- Mapped to `11.6.2.3 Bayesian Model of One Variable in SQL`
- This is the direct conditional-probability version of the one-variable Bayesian model.
- Because there is only one dimension, the result is exact rather than approximate.
- The counts of stops and non-stops are included to make the probability and odds interpretable and auditable.
- In SQL Server, once `stoprate` is available in a subquery, `stopodds` can also be written as `stoprate / (1 - stoprate)` for readability.

## The Code

### Code block 1

```sql
SELECT Market,	
       AVG(CASE WHEN Tenure < 365 AND StopType IS NOT NULL	
                THEN 1.0 ELSE 0 END) as stoprate,	
       (-1+1/(1-AVG(CASE WHEN tenure < 365 AND StopType IS NOT NULL	
                         THEN 1.0 ELSE 0 END))) as stopodds,	
       SUM(CASE WHEN Tenure < 365 AND StopType IS NOT NULL	
                THEN 1 ELSE 0 END) as numstops,	
       SUM(CASE WHEN Tenure < 365 AND StopType IS NOT NULL	
                THEN 0 ELSE 1 END) as numnotstops	
FROM Subscribers	
WHERE YEAR(StartDate) = 2004	
GROUP BY Market
```

## **Analytical Technique that can be implemented with results from Code Pattern 23**

- Odds-based risk modeling.
- Calibration tables by segment.
- Logistic-style interpretation of probability differences across markets.

# Code Pattern 24

## Research question

- Can the market-level stop probability be reconstructed from overall odds and a market-specific likelihood ratio?
- Do the odds-times-likelihood results match the direct one-variable Bayesian calculation?

## What the author wanted or commentary

- Mapped to the alternative formulation in `11.6.2.3`
- This query is didactic: it shows how overall odds and market evidence combine into the same answer produced directly in Pattern 23.
- The match should be exact in one dimension. If the results differ, the likelihood or odds expressions are wrong.
- This is the chapter's bridge from intuitive probability language to an evidence-combination formula that scales to more dimensions.
- A numerically tidy SQL Server rewrite is to compute the likelihood as a ratio of odds instead of a ratio of conditional probabilities.

## The Code

### Code block 1

```sql
WITH dim1 as (		
      SELECT market,		
             SUM(CASE WHEN Tenure < 365 AND StopType IS NOT NULL		
                      THEN 1.0 ELSE 0 END) as numstop,		
             SUM(CASE WHEN Tenure < 365 AND StopType IS NOT NULL		
                      THEN 0.0 ELSE 1 END) as numnotstop		
      FROM Subscribers		
      WHERE YEAR(StartDate) = 2004		
      GROUP BY Market		
     ),		
     overall as (		
      SELECT SUM(CASE WHEN Tenure < 365 AND StopType IS NOT NULL		
                      THEN 1.0 ELSE 0 END) as numstop,		
             SUM(CASE WHEN Tenure < 365 AND StopType IS NOT NULL		
                      THEN 0.0 ELSE 1 END) as numnotstop		
      FROM Subscribers		
      WHERE YEAR(StartDate) = 2004		
     )		
SELECT Market, (1-(1/(1+overall_odds*likelihood))) as p,		
       overall_odds*likelihood as odds, overall_odds, likelihood,		
       numstop, numnotstop, overall_numstop, overall_numnotstop		
FROM (SELECT dim1.market,		
             overall.numstop / overall.numnotstop as overall_odds,		
             ((dim1.numstop / overall.numstop)/		
              (dim1.numnotstop / overall.numnotstop)) as likelihood,		
             dim1.numstop, dim1.numnotstop,		
             overall.numstop as overall_numstop,		
             overall.numnotstop as overall_numnotstop		
      FROM dim1 CROSS JOIN overall		
     ) d		
ORDER BY Market
```

## **Analytical Technique that can be implemented with results from Code Pattern 24**

- Likelihood-ratio interpretation of segment evidence.
- Bayes-factor style explanation of how each dimension changes risk.
- Python follow-up: simulate independent and dependent markets to show when the one-variable equality holds exactly.

# Code Pattern 25

## Research question

- If `Market` and `Channel` are treated as conditionally independent, how well do they combine to estimate first-year stop probability?
- How close are naive-Bayes predicted probabilities to actual probabilities for each market-channel cell?

## What the author wanted or commentary

- Mapped to `11.6.2.4 The "Naive" Generalization`
- The author is showing how separate odds tables can be combined under the independence assumption instead of building a brute-force lookup table for every combination.
- The query compares predicted and actual probabilities so you can see where the approximation is good and where dependence between variables leaks through.
- The chapter later simplifies the prediction formula to `POWER(overall.odds, -1) * dim1.odds * dim2.odds`, which is easier to extend.
- The model is approximate here because the variables are not truly independent, but preserving the ordering well is often enough for scoring work.

## The Code

### Code block 1

```sql
WITH dim1 as (		
      SELECT Market,		
             -1+1/(1-AVG(CASE WHEN Tenure < 365 AND StopType IS NOT NULL		
                              THEN 1.0 ELSE 0 END)) as odds		
      FROM Subscribers		
      WHERE YEAR(StartDate) = 2004		
      GROUP BY Market		
     ),		
     dim2 as (		
      SELECT Channel,		
             -1+1/(1-AVG(CASE WHEN Tenure < 365 AND StopType IS NOT NULL		
                              THEN 1.0 ELSE 0 END)) as odds		
      FROM Subscribers		
      WHERE YEAR(StartDate) = 2004		
      GROUP BY Channel		
     ),		
     overall as (		
      SELECT -1+1/(1-AVG(CASE WHEN Tenure < 365 AND StopType IS NOT NULL		
                              THEN 1.0 ELSE 0 END)) as odds		
      FROM Subscribers		
      WHERE YEAR(StartDate) = 2004		
     ),		
     actual as (		
      SELECT Market, Channel,		
             -1+1/(1-AVG(CASE WHEN Tenure < 365 AND StopType IS NOT NULL		
                              THEN 1.0 ELSE 0 END)) as odds		
      FROM Subscribers		
      WHERE YEAR(StartDate) = 2004		
      GROUP BY Market, Channel		
     )		
SELECT Market, Channel,		
       1-1/(1+pred_odds) as predp, 1-1/(1+actual_odds) as actp,		
       1-1/(1+market_odds) as marketp, 1-1/(1+channel_odds) as channelp,		
       pred_odds, actual_odds, market_odds, channel_odds		
FROM (SELECT dim1.Market, dim2.Channel, actual.odds as actual_odds,		
             (overall.odds*(dim1.odds/overall.odds)*		
              (dim2.odds/overall.odds)) as pred_odds,		
             dim1.odds as market_odds, dim2.odds as channel_odds		
      FROM dim1 CROSS JOIN dim2 CROSS JOIN overall JOIN		
           actual		
           ON dim1.Market = actual.Market AND		
              dim2.Channel = actual.Channel		
     ) dims		
ORDER BY Market, Channel
```

## **Analytical Technique that can be implemented with results from Code Pattern 25**

- Naive Bayes with two explanatory variables.
- Independence-assumption stress testing by comparing predicted and actual cell rates.
- Residual analysis to find combinations where interaction effects are strongest.

# Code Pattern 26

## Research question

- How do we score 2005 subscribers with a naive-Bayes model built from 2004 `Market` and `Channel` odds?
- What query pattern handles missing or unseen dimension values during scoring?

## What the author wanted or commentary

- Mapped to `11.6.3.1 Scoring with More Attributes`
- This is the operational scoring version of the earlier probability formulas: create dimension odds tables, outer join them to the score set, count matched dimensions, and compute `predodds`.
- The dummy column `n = 1` is there solely so the exponent on `POWER()` can be reduced when a dimensional match is missing.
- Important SQL Server note: the source file uses `COALESCE(dim1.odds, 0)` and `COALESCE(dim2.odds, 0)`, but the chapter says missing odds should default to `1` so missing evidence does not zero out the whole score. Use `1.0` if you want behavior consistent with the text.
- This pattern generalizes naturally to three, four, or more dimensions by extending both the join list and the matched-dimension count.

## The Code

### Code block 1

```sql
WITH dim1 as (		
      SELECT Market, 1 as n,		
             -1+1/(1-(AVG(CASE WHEN Tenure < 365 AND StopType IS NOT NULL		
                               THEN 1.0 ELSE 0 END))) as odds		
      FROM Subscribers		
      WHERE YEAR(StartDate) = 2004		
      GROUP BY Market		
     ),		
     dim2 as (		
      SELECT Channel, 1 as n,		
             -1+1/(1-(AVG(CASE WHEN Tenure < 365 AND StopType IS NOT NULL		
                               THEN 1.0 ELSE 0 END))) as odds		
      FROM Subscribers		
      WHERE YEAR(StartDate) = 2004		
      GROUP BY Channel		
     ),		
     overall as (		
      SELECT -1+1/(1-(AVG(CASE WHEN Tenure < 365 AND StopType IS NOT NULL		
                               THEN 1.0 ELSE 0 END))) as odds		
      FROM Subscribers		
      WHERE YEAR(StartDate) = 2004		
     ),		
     score as (		
      SELECT s.*,		
             (CASE WHEN Tenure < 365 AND StopType IS NOT NULL THEN 1.0		
                   ELSE 0 END) as is1yrstop		
      FROM Subscribers s		
      WHERE YEAR(StartDate) = 2005		
     )		
SELECT score.SubscriberId, score.channel, score.market, is1yrstop,		
       (POWER(overall.odds,		
              1-(COALESCE(dim1.n, 0) + COALESCE(dim2.n,0))) *		
        COALESCE(dim1.odds,0) * COALESCE(dim2.odds, 0)) as predodds		
FROM score CROSS JOIN overall LEFT OUTER JOIN		
     dim1		
     ON score.Market = dim1.Market LEFT OUTER JOIN		
     dim2		
     ON score.Channel = dim2.Channel
```

## **Analytical Technique that can be implemented with results from Code Pattern 26**

- Production-style naive-Bayes scoring pipelines.
- Missing-value handling for out-of-time score sets.
- Validation of how unseen categories affect predicted risk.

# Code Pattern 27

## Research question

- After scoring with naive Bayes, how concentrated are actual stoppers in the highest predicted-risk percentiles?
- How does a multi-attribute naive-Bayes gains table compare with a simpler two-attribute version?

## What the author wanted or commentary

- Mapped to `11.6.3.2 Creating a Cumulative Gains Chart`
- The first and last blocks create gains-chart-ready summaries from naive-Bayes scores, while the middle block exposes a simpler two-dimension scoring subquery.
- The first block is the closest match to the chapter's "more attributes" discussion because it combines `channel`, `market`, `rate_plan`, and start month.
- Ranking by `predodds` or by converted probability is interchangeable for gains and ROC work because both preserve the same ordering.
- As in Pattern 26, the source defaults missing evidence terms to `0`; the chapter's intended logic is closer to defaulting them to `1` so absence of evidence does not become evidence of zero risk.

## The Code

### Code block 1

```sql
SELECT percentile, COUNT(*) as numcustomers,	
       SUM(is1yrstop) as numactualstops,	
       AVG(is1yrstop*1.0) as actualstop,	
       AVG(1-(1/(1+predodds))) as avgpredp	
FROM (SELECT customer_id, score.channel, score.market, is1yrstop,	
             POWER(const.ratio, 1-(COALESCE(market.n, 0)+COALESCE(channel.n,0)+COALESCE(rate_plan.n,0)+COALESCE(mon.n,0)))*COALESCE(channel.ratio,0)*COALESCE(market.ratio, 0)*COALESCE(rate_plan.ratio, 0)*COALESCE(mon.ratio, 0) as predodds,	
             NTILE(100) OVER (PARTITION BY NULL ORDER BY POWER(const.ratio, 1-(COALESCE(market.n, 0)+COALESCE(channel.n,0)+COALESCE(rate_plan.n,0)+COALESCE(mon.n,0)))*COALESCE(channel.ratio, 0)*COALESCE(market.ratio, 0)*COALESCE(rate_plan.ratio, 0)*COALESCE(mon.ratio, 0) DESC) as percentile	
      FROM (SELECT s.*, (CASE WHEN tenure < 365 AND stop_type IS NOT NULL THEN 1.0 ELSE 0 END) as is1yrstop, MONTH(start_date) as mon	
            FROM subs s	
            WHERE YEAR(start_date) = 2005) score CROSS JOIN	
           (SELECT SUM(CASE WHEN tenure < 365 AND stop_type IS NOT NULL THEN 1.0 ELSE 0 END)/SUM(CASE WHEN tenure < 365 AND stop_type IS NOT NULL THEN 0.0 ELSE 1 END) as ratio	
            FROM subs	
            WHERE YEAR(start_date) = 2004) const LEFT OUTER JOIN	
           (SELECT channel, 1 as n,	
                   SUM(CASE WHEN tenure < 365 AND stop_type IS NOT NULL THEN 1.0 ELSE 0 END)/SUM(CASE WHEN tenure < 365 AND stop_type IS NOT NULL THEN 0.0 ELSE 1 END) as ratio	
            FROM subs	
            WHERE YEAR(start_date) = 2004	
            GROUP BY channel) channel	
           ON score.channel = channel.channel LEFT OUTER JOIN	
           (SELECT market, 1 as n,	
                   SUM(CASE WHEN tenure < 365 AND stop_type IS NOT NULL THEN 1.0 ELSE 0 END)/SUM(CASE WHEN tenure < 365 AND stop_type IS NOT NULL THEN 0.0 ELSE 1 END) as ratio	
            FROM subs	
            WHERE YEAR(start_date) = 2004	
            GROUP BY market) market	
           ON score.market = market.market LEFT OUTER JOIN	
           (SELECT rate_plan, 1 as n,	
                   SUM(CASE WHEN tenure < 365 AND stop_type IS NOT NULL THEN 1.0 ELSE 0 END)/SUM(CASE WHEN tenure < 365 AND stop_type IS NOT NULL THEN 0.0 ELSE 1 END) as ratio	
            FROM subs	
            WHERE YEAR(start_date) = 2004	
            GROUP BY rate_plan) rate_plan	
           ON score.rate_plan = rate_plan.rate_plan LEFT OUTER JOIN	
           (SELECT MONTH(start_date) as mon, 1 as n,	
                   SUM(CASE WHEN tenure < 365 AND stop_type IS NOT NULL THEN 1.0 ELSE 0 END)/SUM(CASE WHEN tenure < 365 AND stop_type IS NOT NULL THEN 0.0 ELSE 1 END) as ratio	
            FROM subs	
            WHERE YEAR(start_date) = 2004	
            GROUP BY MONTH(start_date)) mon	
           ON score.mon = mon.mon	
           ) a	
GROUP BY percentile	
ORDER BY 1;
```

### Code block 2

```sql
SELECT customer_id, score.channel, score.market, is1yrstop,	
       (POWER(overall.odds,	
              1-(COALESCE(market.n, 0) + COALESCE(channel.n,0))) *	
        COALESCE(channel.odds,0)*COALESCE(market.odds, 0)) as predodds	
FROM (SELECT s.*,	
             (CASE WHEN tenure < 365 AND stop_type IS NOT NULL THEN 1.0	
                   ELSE 0 END) as is1yrstop, MONTH(start_date) as mon	
      FROM subs s	
      WHERE YEAR(start_date) = 2005) score CROSS JOIN	
     (SELECT (SUM(CASE WHEN tenure < 365 AND stop_type IS NOT NULL	
                       THEN 1.0 ELSE 0 END)/	
              SUM(CASE WHEN tenure < 365 AND stop_type IS NOT NULL	
                       THEN 0.0 ELSE 1 END)) as odds	
      FROM subs	
      WHERE YEAR(start_date) = 2004) overall LEFT OUTER JOIN	
     (SELECT channel, 1 as n,	
             (SUM(CASE WHEN tenure < 365 AND stop_type IS NOT NULL	
                       THEN 1.0 ELSE 0 END)/	
              SUM(CASE WHEN tenure < 365 AND stop_type IS NOT NULL	
                       THEN 0.0 ELSE 1 END)) as odds	
      FROM subs	
      WHERE YEAR(start_date) = 2004	
      GROUP BY channel) channel	
    ON score.channel = channel.channel LEFT OUTER JOIN	
     (SELECT market, 1 as n,	
             (SUM(CASE WHEN tenure < 365 AND stop_type IS NOT NULL	
                       THEN 1.0 ELSE 0 END)/	
              SUM(CASE WHEN tenure < 365 AND stop_type IS NOT NULL	
                       THEN 0.0 ELSE 1 END)) as odds	
      FROM subs	
      WHERE YEAR(start_date) = 2004	
      GROUP BY market) market	
    ON score.market = market.market;
```

### Code block 3

```sql
SELECT percentile, COUNT(*) as numcustomers,	
       SUM(is1yrstop) as numactualstops,	
       AVG(is1yrstop*1.0) as actualstop,	
       AVG(1-(1/(1+predodds))) as avgpredp	
FROM (SELECT score_subquery.*,	
             1-(1/(1+predodds)) as predp,	
             NTILE(100) OVER (ORDER BY 1-(1/(1+predodds))) as percentile	
FROM (	
SELECT customer_id, score.channel, score.market, is1yrstop,	
       (POWER(overall.odds,	
              1-(COALESCE(market.n, 0) + COALESCE(channel.n,0))) *	
        COALESCE(channel.odds,0)*COALESCE(market.odds, 0)) as predodds	
FROM (SELECT s.*,	
             (CASE WHEN tenure < 365 AND stop_type IS NOT NULL THEN 1.0	
                   ELSE 0 END) as is1yrstop, MONTH(start_date) as mon	
      FROM subs s	
      WHERE YEAR(start_date) = 2005) score CROSS JOIN	
     (SELECT (SUM(CASE WHEN tenure < 365 AND stop_type IS NOT NULL	
                       THEN 1.0 ELSE 0 END)/	
              SUM(CASE WHEN tenure < 365 AND stop_type IS NOT NULL	
                       THEN 0.0 ELSE 1 END)) as odds	
      FROM subs	
      WHERE YEAR(start_date) = 2004) overall LEFT OUTER JOIN	
     (SELECT channel, 1 as n,	
             (SUM(CASE WHEN tenure < 365 AND stop_type IS NOT NULL	
                       THEN 1.0 ELSE 0 END)/	
              SUM(CASE WHEN tenure < 365 AND stop_type IS NOT NULL	
                       THEN 0.0 ELSE 1 END)) as odds	
      FROM subs	
      WHERE YEAR(start_date) = 2004	
      GROUP BY channel) channel	
    ON score.channel = channel.channel LEFT OUTER JOIN	
     (SELECT market, 1 as n,	
             (SUM(CASE WHEN tenure < 365 AND stop_type IS NOT NULL	
                       THEN 1.0 ELSE 0 END)/	
              SUM(CASE WHEN tenure < 365 AND stop_type IS NOT NULL	
                       THEN 0.0 ELSE 1 END)) as odds	
      FROM subs	
      WHERE YEAR(start_date) = 2004	
      GROUP BY market) market	
    ON score.market = market.market	
) score_subquery	
	
      ) a	
GROUP BY percentile	
ORDER BY 1;
```

### Code block 4

```sql
SELECT percentile, COUNT(*) as numcustomers,	
       SUM(is1yrstop) as numactualstops,	
       AVG(is1yrstop*1.0) as actualstop,	
       AVG(1-(1/(1+predodds))) as avgpredp	
FROM (SELECT customer_id, score.channel, score.market, is1yrstop,	
             POWER(const.ratio, 1-(COALESCE(market.n, 0)+COALESCE(channel.n,0)+COALESCE(rate_plan.n,0)+COALESCE(mon.n,0)))*COALESCE(channel.ratio,0)*COALESCE(market.ratio, 0)*COALESCE(rate_plan.ratio, 0)*COALESCE(mon.ratio, 0) as predodds,	
             NTILE(100) OVER (PARTITION BY NULL ORDER BY POWER(const.ratio, 1-(COALESCE(market.n, 0)+COALESCE(channel.n,0)+COALESCE(rate_plan.n,0)+COALESCE(mon.n,0)))*COALESCE(channel.ratio, 0)*COALESCE(market.ratio, 0)*COALESCE(rate_plan.ratio, 0)*COALESCE(mon.ratio, 0) DESC) as percentile	
      FROM (SELECT s.*, (CASE WHEN tenure < 365 AND stop_type IS NOT NULL THEN 1.0 ELSE 0 END) as is1yrstop, MONTH(start_date) as mon	
            FROM subs s	
            WHERE YEAR(start_date) = 2004) score CROSS JOIN	
           (SELECT SUM(CASE WHEN tenure < 365 AND stop_type IS NOT NULL THEN 1.0 ELSE 0 END)/SUM(CASE WHEN tenure < 365 AND stop_type IS NOT NULL THEN 0.0 ELSE 1 END) as ratio	
            FROM subs	
            WHERE YEAR(start_date) = 2004) const LEFT OUTER JOIN	
           (SELECT channel, 1 as n,	
                   SUM(CASE WHEN tenure < 365 AND stop_type IS NOT NULL THEN 1.0 ELSE 0 END)/SUM(CASE WHEN tenure < 365 AND stop_type IS NOT NULL THEN 0.0 ELSE 1 END) as ratio	
            FROM subs	
            WHERE YEAR(start_date) = 2004	
            GROUP BY channel) channel	
           ON score.channel = channel.channel LEFT OUTER JOIN	
           (SELECT market, 1 as n,	
                   SUM(CASE WHEN tenure < 365 AND stop_type IS NOT NULL THEN 1.0 ELSE 0 END)/SUM(CASE WHEN tenure < 365 AND stop_type IS NOT NULL THEN 0.0 ELSE 1 END) as ratio	
            FROM subs	
            WHERE YEAR(start_date) = 2004	
            GROUP BY market) market	
           ON score.market = market.market LEFT OUTER JOIN	
           (SELECT rate_plan, 1 as n,	
                   SUM(CASE WHEN tenure < 365 AND stop_type IS NOT NULL THEN 1.0 ELSE 0 END)/SUM(CASE WHEN tenure < 365 AND stop_type IS NOT NULL THEN 0.0 ELSE 1 END) as ratio	
            FROM subs	
            WHERE YEAR(start_date) = 2004	
            GROUP BY rate_plan) rate_plan	
           ON score.rate_plan = rate_plan.rate_plan LEFT OUTER JOIN	
           (SELECT MONTH(start_date) as mon, 1 as n,	
                   SUM(CASE WHEN tenure < 365 AND stop_type IS NOT NULL THEN 1.0 ELSE 0 END)/SUM(CASE WHEN tenure < 365 AND stop_type IS NOT NULL THEN 0.0 ELSE 1 END) as ratio	
            FROM subs	
            WHERE YEAR(start_date) = 2004	
            GROUP BY MONTH(start_date)) mon	
           ON score.mon = mon.mon	
           ) a	
GROUP BY percentile	
ORDER BY 1;
```

## **Analytical Technique that can be implemented with results from Code Pattern 27**

- Cumulative gains and lift for naive-Bayes scores.
- Side-by-side comparison of lookup and naive-Bayes ranking quality.
- Python follow-up: plot gains, ROC, and calibration curves from the scored output to compare multi-attribute and two-attribute naive-Bayes variants.


