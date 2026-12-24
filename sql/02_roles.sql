-- =============================================================================
-- CS2030 Database Systems — Role-Based Access Control (Least Privilege)
-- Run as superuser/database owner after 01_schema.sql.
-- Use psql \password for new roles. Never store passwords here.
-- =============================================================================

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'emp_importer') THEN
        CREATE ROLE emp_importer LOGIN;
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'emp_analyst') THEN
        CREATE ROLE emp_analyst LOGIN;
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'emp_reviewer') THEN
        CREATE ROLE emp_reviewer LOGIN;
    END IF;
END
$$;

-- Lock down default PUBLIC privileges
REVOKE ALL ON SCHEMA public FROM PUBLIC;
REVOKE ALL ON ALL TABLES IN SCHEMA public FROM PUBLIC;
REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM PUBLIC;

GRANT USAGE ON SCHEMA public TO emp_importer, emp_analyst, emp_reviewer;

-- 1. Analyst role: read-only access to reports, source observations, and case status
GRANT SELECT ON
    markets,
    commodities,
    price_series,
    import_batches,
    price_observations,
    review_cases,
    review_audit_log,
    v_observation_review_status,
    mv_monthly_series_summary
TO emp_analyst;

-- 2. Reviewer role: read access + queue + file/resolve cases ONLY.
--    Cannot INSERT/UPDATE/DELETE price_observations or review_audit_log.
GRANT SELECT ON
    markets,
    commodities,
    price_series,
    import_batches,
    price_observations,
    review_audit_log,
    v_observation_review_status,
    mv_monthly_series_summary
TO emp_reviewer;

GRANT SELECT, INSERT (observation_id, priority, open_reason, opened_by),
    UPDATE (status, decision, resolution_reason, resolved_by, resolved_at) ON review_cases TO emp_reviewer;
GRANT USAGE, SELECT ON SEQUENCE review_cases_case_id_seq TO emp_reviewer;

-- 3. Importer role: load markets/commodities/series/observations & refresh materialized view
GRANT SELECT, INSERT, UPDATE ON
    markets,
    commodities,
    price_series,
    import_batches,
    price_observations
TO emp_importer;

GRANT SELECT ON review_cases, review_audit_log, v_observation_review_status TO emp_importer;
GRANT USAGE, SELECT ON SEQUENCE
    price_series_series_id_seq,
    import_batches_batch_id_seq,
    price_observations_observation_id_seq
TO emp_importer;

-- Allow emp_importer to refresh the materialized view by owning it
ALTER MATERIALIZED VIEW mv_monthly_series_summary OWNER TO emp_importer;
GRANT SELECT ON mv_monthly_series_summary TO emp_analyst, emp_reviewer;
