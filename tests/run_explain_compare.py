"""
Run EXPLAIN (ANALYZE, BUFFERS) before and after creating idx_obs_series_flag_month_mkt,
keeping data and parameters fixed and asserting identical query results.
"""

from pathlib import Path
from src.db import get_connection
from src.reports import resolve_series_id

SQL_PATH = Path(__file__).resolve().parent.parent / "sql" / "queries" / "report2_market_comparison_group5.sql"


def main() -> None:
    sid = resolve_series_id(97, "KG", "Retail", "ETB")
    query = SQL_PATH.read_text(encoding="utf-8")
    params = {
        "series_id": sid,
        "market1_id": 9129,
        "market2_id": 3669,
        "flags": ["actual"],
        "start_month": "2025-01-01",
        "end_month": "2025-12-01",
        "is_test": False,
    }

    with get_connection("admin") as conn:
        conn.autocommit = True
        conn.execute("DROP INDEX IF EXISTS idx_obs_series_flag_month_mkt")
        conn.execute("ANALYZE price_observations")

        rows_before = conn.execute(query, params).fetchall()
        plan_before = [r[0] for r in conn.execute("EXPLAIN (ANALYZE, BUFFERS) " + query, params).fetchall()]

        conn.execute(
            """
            CREATE INDEX idx_obs_series_flag_month_mkt
                ON price_observations (series_id, priceflag, obs_month, market_id)
                INCLUDE (price, observation_id)
                WHERE is_test = FALSE
            """
        )
        conn.execute("ANALYZE price_observations")

        rows_after = conn.execute(query, params).fetchall()
        plan_after = [r[0] for r in conn.execute("EXPLAIN (ANALYZE, BUFFERS) " + query, params).fetchall()]

    assert rows_before == rows_after, "Result sets must be identical before and after indexing!"
    print("=== PLAN BEFORE INDEX ===")
    print("\n".join(plan_before))
    print("\n=== PLAN AFTER INDEX ===")
    print("\n".join(plan_after))
    print(f"\nVERIFIED: Both runs returned identical {len(rows_before)} rows.")


if __name__ == "__main__":
    main()
