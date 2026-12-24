-- =============================================================================
-- CS2030 Database Systems (Fall 2026) — Section B, Group 5
-- Ethiopian Market Price Monitor — BCNF Schema, Constraints, Trigger & Views
-- =============================================================================

-- 1. Markets directory (1 row = 1 WFP market)
CREATE TABLE markets (
    market_id   INTEGER PRIMARY KEY,
    market_name TEXT NOT NULL CHECK (LENGTH(TRIM(market_name)) > 0),
    countryiso3 CHAR(3) NOT NULL CHECK (countryiso3 = 'ETH'),
    admin1      TEXT,
    admin2      TEXT,
    latitude    NUMERIC(9,6) CHECK (latitude IS NULL OR (latitude BETWEEN -90 AND 90)),
    longitude   NUMERIC(9,6) CHECK (longitude IS NULL OR (longitude BETWEEN -180 AND 180))
);

-- 2. Commodities (1 row = 1 WFP commodity and its category)
CREATE TABLE commodities (
    commodity_id   INTEGER PRIMARY KEY,
    commodity_name TEXT NOT NULL CHECK (LENGTH(TRIM(commodity_name)) > 0),
    category       TEXT NOT NULL CHECK (LENGTH(TRIM(category)) > 0)
);

-- 3. Comparable price series (1 row = 1 commodity + unit + pricetype + currency)
CREATE TABLE price_series (
    series_id    SERIAL PRIMARY KEY,
    commodity_id INTEGER NOT NULL REFERENCES commodities(commodity_id),
    unit         TEXT NOT NULL CHECK (LENGTH(TRIM(unit)) > 0),
    pricetype    TEXT NOT NULL CHECK (pricetype IN ('Retail', 'Wholesale')),
    currency     CHAR(3) NOT NULL CHECK (LENGTH(TRIM(currency)) = 3),
    UNIQUE (commodity_id, unit, pricetype, currency)
);

-- 4. Import provenance batches (1 row = 1 CSV import execution)
CREATE TABLE import_batches (
    batch_id       SERIAL PRIMARY KEY,
    imported_at    TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    markets_file   TEXT NOT NULL,
    prices_file    TEXT NOT NULL,
    markets_sha256 CHAR(64) NOT NULL,
    prices_sha256  CHAR(64) NOT NULL,
    loaded_rows    INTEGER NOT NULL DEFAULT 0 CHECK (loaded_rows >= 0),
    skipped_rows   INTEGER NOT NULL DEFAULT 0 CHECK (skipped_rows >= 0),
    rejected_rows  INTEGER NOT NULL DEFAULT 0 CHECK (rejected_rows >= 0),
    notes          TEXT
);

-- 5. Price observations (1 row = 1 observation for market + series + date + priceflag)
--    is_test distinguishes synthetic edge-case test records from official WFP data.
CREATE TABLE price_observations (
    observation_id BIGSERIAL PRIMARY KEY,
    obs_date       DATE NOT NULL,
    obs_month      DATE GENERATED ALWAYS AS (DATE_TRUNC('month', obs_date::timestamp)::DATE) STORED,
    market_id      INTEGER NOT NULL REFERENCES markets(market_id),
    series_id      INTEGER NOT NULL REFERENCES price_series(series_id),
    priceflag      TEXT NOT NULL CHECK (priceflag IN ('actual', 'aggregate', 'actual,aggregate')),
    price          NUMERIC(12,2) NOT NULL CHECK (price > 0),
    usdprice       NUMERIC(12,4) CHECK (usdprice IS NULL OR usdprice > 0),
    is_test        BOOLEAN NOT NULL DEFAULT FALSE,
    batch_id       INTEGER NOT NULL REFERENCES import_batches(batch_id),
    UNIQUE (obs_date, market_id, series_id, priceflag, is_test)
);

-- 6. Review cases (1 row = 1 review ticket opened on a source observation)
CREATE TABLE review_cases (
    case_id           BIGSERIAL PRIMARY KEY,
    observation_id    BIGINT NOT NULL REFERENCES price_observations(observation_id),
    status            TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'resolved')),
    priority          TEXT NOT NULL CHECK (priority IN ('normal', 'high')),
    open_reason       TEXT NOT NULL CHECK (LENGTH(TRIM(open_reason)) > 0),
    opened_by         TEXT NOT NULL DEFAULT CURRENT_USER,
    opened_at         TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    decision          TEXT CHECK (decision IN ('Keep', 'Follow up', 'Insufficient evidence')),
    resolution_reason TEXT,
    resolved_by       TEXT,
    resolved_at       TIMESTAMPTZ,
    CONSTRAINT chk_case_state_consistency CHECK (
        (status = 'open'
         AND decision IS NULL
         AND resolution_reason IS NULL
         AND resolved_by IS NULL
         AND resolved_at IS NULL)
        OR
        (status = 'resolved'
         AND decision IS NOT NULL
         AND resolution_reason IS NOT NULL
         AND LENGTH(TRIM(resolution_reason)) > 0
         AND resolved_by IS NOT NULL
         AND resolved_at IS NOT NULL)
    )
);

-- Enforce at most ONE open review case per observation
CREATE UNIQUE INDEX uq_one_open_case_per_obs
    ON review_cases (observation_id)
    WHERE status = 'open';

-- 7. Immutable review audit log (1 row = 1 audited resolution event)
CREATE TABLE review_audit_log (
    audit_id          BIGSERIAL PRIMARY KEY,
    case_id           BIGINT UNIQUE NOT NULL REFERENCES review_cases(case_id),
    reviewer          TEXT NOT NULL,
    decision          TEXT NOT NULL CHECK (decision IN ('Keep', 'Follow up', 'Insufficient evidence')),
    resolution_reason TEXT NOT NULL,
    audited_at        TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Trigger function: ensures every resolution (via CLI or direct SQL) writes an audit record
-- and prevents modifying an already-resolved case.
CREATE OR REPLACE FUNCTION fn_audit_case_resolution()
RETURNS TRIGGER
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public
AS $$
BEGIN
    IF OLD.status = 'resolved' THEN
        RAISE EXCEPTION 'Review case % is already resolved and immutable.', OLD.case_id
            USING ERRCODE = 'check_violation';
    END IF;

    IF OLD.status = 'open' AND NEW.status = 'resolved' THEN
        INSERT INTO review_audit_log (case_id, reviewer, decision, resolution_reason, audited_at)
        VALUES (
            NEW.case_id,
            COALESCE(NEW.resolved_by, CURRENT_USER),
            NEW.decision,
            NEW.resolution_reason,
            COALESCE(NEW.resolved_at, NOW())
        );
    END IF;

    RETURN NEW;
END;
$$;

CREATE TRIGGER trg_audit_case_resolution
AFTER UPDATE ON review_cases
FOR EACH ROW
EXECUTE FUNCTION fn_audit_case_resolution();

-- 8. View: joins official observations with latest review case status & decision
CREATE VIEW v_observation_review_status AS
SELECT
    o.observation_id,
    o.obs_date,
    o.obs_month,
    m.market_id,
    m.market_name,
    m.admin1,
    m.admin2,
    c.commodity_id,
    c.commodity_name,
    c.category,
    s.series_id,
    s.unit,
    s.pricetype,
    s.currency,
    o.priceflag,
    o.price,
    o.usdprice,
    rc.case_id,
    rc.status AS case_status,
    rc.priority AS case_priority,
    rc.decision AS case_decision,
    rc.resolved_at AS case_resolved_at
FROM price_observations o
JOIN markets m ON m.market_id = o.market_id
JOIN price_series s ON s.series_id = o.series_id
JOIN commodities c ON c.commodity_id = s.commodity_id
LEFT JOIN LATERAL (
    SELECT r.case_id, r.status, r.priority, r.decision, r.resolved_at
    FROM review_cases r
    WHERE r.observation_id = o.observation_id
    ORDER BY r.opened_at DESC, r.case_id DESC
    LIMIT 1
) rc ON TRUE
WHERE o.is_test = FALSE;

-- 9. Materialized View: monthly summaries per series & priceflag (refreshed after each import)
CREATE MATERIALIZED VIEW mv_monthly_series_summary AS
SELECT
    o.series_id,
    o.obs_month,
    o.priceflag,
    COUNT(*) AS market_count,
    ROUND(AVG(o.price), 2) AS avg_price,
    MIN(o.price) AS min_price,
    MAX(o.price) AS max_price
FROM price_observations o
WHERE o.is_test = FALSE
GROUP BY o.series_id, o.obs_month, o.priceflag
WITH DATA;

CREATE UNIQUE INDEX uq_mv_monthly_series_summary
    ON mv_monthly_series_summary (series_id, obs_month, priceflag);
