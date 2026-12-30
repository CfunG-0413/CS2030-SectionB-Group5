-- Report 4: Regional Market Coverage (Subquery + LEFT JOIN + Per-Flag Counts)
-- Includes markets with 0 qualifying months in the selected administrative area.
SELECT
    m.market_id,
    m.market_name,
    m.admin1,
    m.admin2,
    COUNT(DISTINCT o.obs_month) AS qualifying_months,
    COUNT(DISTINCT o.obs_month) FILTER (WHERE o.priceflag = 'actual')           AS actual_months,
    COUNT(DISTINCT o.obs_month) FILTER (WHERE o.priceflag = 'aggregate')        AS aggregate_months,
    COUNT(DISTINCT o.obs_month) FILTER (WHERE o.priceflag = 'actual,aggregate') AS actual_agg_months
FROM markets m
LEFT JOIN price_observations o
  ON o.market_id = m.market_id
 AND o.series_id = (
     SELECT ps.series_id
     FROM price_series ps
     WHERE ps.commodity_id = %(commodity_id)s
       AND ps.unit = %(unit)s
       AND ps.pricetype = %(pricetype)s
       AND ps.currency = %(currency)s
 )
 AND o.priceflag = ANY(%(flags)s::TEXT[])
 AND o.obs_month BETWEEN DATE_TRUNC('month', %(start_month)s::DATE)::DATE
                     AND DATE_TRUNC('month', %(end_month)s::DATE)::DATE
 AND o.is_test = FALSE
WHERE m.admin1 = %(admin1)s
GROUP BY m.market_id, m.market_name, m.admin1, m.admin2
ORDER BY qualifying_months DESC, m.market_name ASC;
