-- Report 3: Changes to Review (Window Function LAG, strictly consecutive calendar months)
WITH seq AS (
    SELECT
        o.observation_id,
        o.market_id,
        m.market_name,
        o.obs_month,
        o.price,
        o.priceflag,
        LAG(o.obs_month) OVER (PARTITION BY o.market_id ORDER BY o.obs_month) AS prev_month,
        LAG(o.price)     OVER (PARTITION BY o.market_id ORDER BY o.obs_month) AS prev_price
    FROM price_observations o
    JOIN markets m ON m.market_id = o.market_id
    WHERE o.series_id = %(series_id)s
      AND o.market_id = %(market_id)s
      AND o.priceflag = ANY(%(flags)s::TEXT[])
      AND o.obs_month BETWEEN DATE_TRUNC('month', %(start_month)s::DATE)::DATE
                          AND DATE_TRUNC('month', %(end_month)s::DATE)::DATE
      AND o.is_test = FALSE
)
SELECT
    observation_id,
    market_name,
    prev_month,
    obs_month AS curr_month,
    prev_price,
    price AS curr_price,
    (price - prev_price) AS abs_change,
    ROUND(((price - prev_price) / prev_price) * 100.0, 2) AS pct_change
FROM seq
WHERE prev_month = (obs_month - INTERVAL '1 month')::DATE
  AND ABS((price - prev_price) / prev_price) * 100.0 >= %(pct_threshold)s
ORDER BY obs_month;
