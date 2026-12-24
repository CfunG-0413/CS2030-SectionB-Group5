"""Verification tests for Section B, Group 5 Rule on real 2025 data & synthetic edge cases."""

from datetime import date
from src.db import get_connection
from src.reports import resolve_series_id, run_market_comparison_and_group5


def test_group5_rule_real_2025_data():
    """
    Verified course snapshot expectations for Sugar (1 KG, Retail, ETB, actual) in 2025
    at Shahigubi (9129) and Dalifagi (3669):
      - 11 matched months; April 2025 excluded
      - Exactly 2 Group 5 rule hits: 2025-07 (Shahigubi 160->162) & 2025-10 (Shahigubi 160->170)
    """
    sid = resolve_series_id(97, "KG", "Retail", "ETB")
    res = run_market_comparison_and_group5(
        9129, 3669, sid, "2025-01-01", "2025-12-01", ["actual"], is_test=False
    )
    assert res["matched_count"] == 11
    assert res["excluded_months"] == [date(2025, 4, 1)]

    hit_months = [r[0] for r in res["group5_hits"]]
    assert hit_months == [date(2025, 7, 1), date(2025, 10, 1)]


def test_group5_rule_synthetic_edge_cases():
    """
    Test 4 edge cases using isolated is_test=TRUE records:
      1. Missing month gap (Mar->May): Shahigubi 155->175, Dalifagi 150->150 -> MUST NOT match
      2. Exact boundary tie (May->Jun): Shahigubi 175->160, Dalifagi 150->150 -> MUST NOT match
      3. Simultaneous crossing (Jul->Aug): Both 160->170 -> MUST NOT match
      4. Valid reverse crossing (Sep->Oct): Dalifagi 158->165 while Shahigubi 155->160 -> MUST match
    """
    sid = resolve_series_id(97, "KG", "Retail", "ETB")
    synthetic = [
        # Missing April between Mar & May
        ("2025-03-15", 9129, 155.00), ("2025-03-15", 3669, 150.00),
        ("2025-05-15", 9129, 175.00), ("2025-05-15", 3669, 150.00),
        # Tie at exact 160.00
        ("2025-06-15", 9129, 160.00), ("2025-06-15", 3669, 150.00),
        # Simultaneous crossing above 160
        ("2025-07-15", 9129, 160.00), ("2025-07-15", 3669, 160.00),
        ("2025-08-15", 9129, 170.00), ("2025-08-15", 3669, 170.00),
        # Valid crossing by Dalifagi (Market 2) while Shahigubi stays <= 160
        ("2025-09-15", 9129, 155.00), ("2025-09-15", 3669, 158.00),
        ("2025-10-15", 9129, 160.00), ("2025-10-15", 3669, 165.00),
    ]

    with get_connection("admin") as conn:
        with conn.transaction():
            batch_id = conn.execute(
                """
                INSERT INTO import_batches (markets_file, prices_file, markets_sha256, prices_sha256, notes)
                VALUES ('synthetic', 'synthetic', repeat('0', 64), repeat('0', 64), 'Edge case test')
                RETURNING batch_id
                """
            ).fetchone()[0]
            for obs_date, mkt_id, price in synthetic:
                conn.execute(
                    """
                    INSERT INTO price_observations (
                        obs_date, market_id, series_id, priceflag, price, is_test, batch_id
                    )
                    VALUES (%s, %s, %s, 'actual', %s, TRUE, %s)
                    """,
                    (obs_date, mkt_id, sid, price, batch_id),
                )

    try:
        res = run_market_comparison_and_group5(
            9129, 3669, sid, "2025-01-01", "2025-12-01", ["actual"], is_test=True
        )
        hit_months = [r[0] for r in res["group5_hits"]]
        assert hit_months == [date(2025, 10, 1)]
        assert "Dalifagi crossed > 160" in res["group5_hits"][0][-5]
    finally:
        with get_connection("admin") as conn:
            with conn.transaction():
                conn.execute("DELETE FROM price_observations WHERE batch_id = %s AND is_test = TRUE", (batch_id,))
                conn.execute("DELETE FROM import_batches WHERE batch_id = %s", (batch_id,))
