-- =============================================================================
-- Performance Index for EXPLAIN ANALYZE Comparison
-- Apply AFTER capturing the baseline (pre-index) query plan.
-- =============================================================================

CREATE INDEX IF NOT EXISTS idx_obs_series_flag_month_mkt
    ON price_observations (series_id, priceflag, obs_month, market_id)
    INCLUDE (price, observation_id)
    WHERE is_test = FALSE;

ANALYZE price_observations;
