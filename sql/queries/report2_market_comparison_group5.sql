-- Report 2: Market Comparison + Section B, Group 5 Rule
-- Group 5 Rule: One market moves from <= 160 ETB/kg to > 160 ETB/kg while the other
-- stays <= 160 ETB/kg in both strictly consecutive calendar months (both prices present).
WITH paired AS (
    SELECT
        o1.obs_month,
        o1.observation_id AS m1_obs_id,
        o2.observation_id AS m2_obs_id,
        m1.market_name    AS market1_name,
        m2.market_name    AS market2_name,
        o1.price          AS m1_price,
        o2.price          AS m2_price,
        (o1.price - o2.price)     AS price_diff_m1_minus_m2,
        ABS(o1.price - o2.price)  AS price_gap,
        rc1.status        AS m1_case_status,
        rc1.decision      AS m1_case_decision,
        rc2.status        AS m2_case_status,
        rc2.decision      AS m2_case_decision
    FROM price_observations o1
    JOIN price_observations o2
      ON o1.obs_month = o2.obs_month
     AND o1.series_id = o2.series_id
     AND o1.priceflag = o2.priceflag
     AND o1.is_test   = o2.is_test
    JOIN markets m1 ON m1.market_id = o1.market_id
    JOIN markets m2 ON m2.market_id = o2.market_id
    LEFT JOIN LATERAL (
        SELECT status, decision FROM review_cases r
        WHERE r.observation_id = o1.observation_id
        ORDER BY r.opened_at DESC, r.case_id DESC LIMIT 1
    ) rc1 ON TRUE
    LEFT JOIN LATERAL (
        SELECT status, decision FROM review_cases r
        WHERE r.observation_id = o2.observation_id
        ORDER BY r.opened_at DESC, r.case_id DESC LIMIT 1
    ) rc2 ON TRUE
    WHERE o1.series_id = %(series_id)s
      AND o1.market_id = %(market1_id)s
      AND o2.market_id = %(market2_id)s
      AND o1.priceflag = ANY(%(flags)s::TEXT[])
      AND o1.obs_month BETWEEN DATE_TRUNC('month', %(start_month)s::DATE)::DATE
                           AND DATE_TRUNC('month', %(end_month)s::DATE)::DATE
      AND o1.is_test = %(is_test)s
),
with_prev AS (
    SELECT
        *,
        LAG(obs_month) OVER (ORDER BY obs_month) AS prev_month,
        LAG(m1_price)  OVER (ORDER BY obs_month) AS prev_m1_price,
        LAG(m2_price)  OVER (ORDER BY obs_month) AS prev_m2_price
    FROM paired
)
SELECT
    obs_month,
    prev_month,
    m1_obs_id,
    market1_name,
    prev_m1_price,
    m1_price,
    m2_obs_id,
    market2_name,
    prev_m2_price,
    m2_price,
    price_diff_m1_minus_m2,
    price_gap,
    COUNT(*) OVER () AS matched_months,
    CASE
        WHEN prev_month = (obs_month - INTERVAL '1 month')::DATE
         AND prev_m1_price <= 160 AND m1_price > 160
         AND prev_m2_price <= 160 AND m2_price <= 160
            THEN 'MATCH: ' || market1_name || ' crossed > 160'
        WHEN prev_month = (obs_month - INTERVAL '1 month')::DATE
         AND prev_m2_price <= 160 AND m2_price > 160
         AND prev_m1_price <= 160 AND m1_price <= 160
            THEN 'MATCH: ' || market2_name || ' crossed > 160'
        ELSE ''
    END AS group5_rule_hit,
    m1_case_status,
    m1_case_decision,
    m2_case_status,
    m2_case_decision
FROM with_prev
ORDER BY obs_month;
