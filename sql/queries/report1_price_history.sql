-- Report 1: Price History (Recursive CTE + View)
-- Generates every calendar month in [start_month, end_month] so missing prices appear as NULL.
WITH RECURSIVE cal_months(obs_month) AS (
    SELECT DATE_TRUNC('month', %(start_month)s::DATE)::DATE
    UNION ALL
    SELECT (obs_month + INTERVAL '1 month')::DATE
    FROM cal_months
    WHERE obs_month < DATE_TRUNC('month', %(end_month)s::DATE)::DATE
)
SELECT
    cm.obs_month,
    v.observation_id,
    v.market_id,
    v.market_name,
    v.commodity_name,
    v.unit,
    v.pricetype,
    v.currency,
    v.priceflag,
    v.price,
    v.case_id,
    v.case_status,
    v.case_decision
FROM cal_months cm
LEFT JOIN v_observation_review_status v
    ON v.obs_month = cm.obs_month
   AND v.market_id = %(market_id)s
   AND v.series_id = %(series_id)s
   AND v.priceflag = ANY(%(flags)s::TEXT[])
ORDER BY cm.obs_month;
