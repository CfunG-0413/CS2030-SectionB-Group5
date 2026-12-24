-- Report 2 (Part B): Excluded Months via EXCEPT set operation
WITH RECURSIVE cal_months(obs_month) AS (
    SELECT DATE_TRUNC('month', %(start_month)s::DATE)::DATE
    UNION ALL
    SELECT (obs_month + INTERVAL '1 month')::DATE
    FROM cal_months
    WHERE obs_month < DATE_TRUNC('month', %(end_month)s::DATE)::DATE
)
SELECT obs_month AS excluded_month FROM cal_months
EXCEPT
SELECT o1.obs_month
FROM price_observations o1
JOIN price_observations o2
  ON o1.obs_month = o2.obs_month
 AND o1.series_id = o2.series_id
 AND o1.priceflag = o2.priceflag
 AND o1.is_test   = o2.is_test
WHERE o1.series_id = %(series_id)s
  AND o1.market_id = %(market1_id)s
  AND o2.market_id = %(market2_id)s
  AND o1.priceflag = ANY(%(flags)s::TEXT[])
  AND o1.obs_month BETWEEN DATE_TRUNC('month', %(start_month)s::DATE)::DATE
                       AND DATE_TRUNC('month', %(end_month)s::DATE)::DATE
  AND o1.is_test = %(is_test)s
ORDER BY excluded_month;
