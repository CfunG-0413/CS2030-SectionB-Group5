-- Open review queue: high priority first, then oldest opened_at first
SELECT
    rc.case_id,
    rc.observation_id,
    rc.priority,
    rc.opened_at,
    rc.opened_by,
    rc.open_reason,
    o.obs_date,
    m.market_name,
    c.commodity_name,
    s.unit,
    o.price,
    o.priceflag
FROM review_cases rc
JOIN price_observations o ON o.observation_id = rc.observation_id
JOIN markets m ON m.market_id = o.market_id
JOIN price_series s ON s.series_id = o.series_id
JOIN commodities c ON c.commodity_id = s.commodity_id
WHERE rc.status = 'open'
ORDER BY CASE rc.priority WHEN 'high' THEN 0 ELSE 1 END, rc.opened_at ASC, rc.case_id ASC;
