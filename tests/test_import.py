"""Verification tests for repeatable import, NULL handling, invalid/duplicate rejection & idempotency."""

from pathlib import Path
from src.db import get_connection
from src.import_data import import_snapshot


def test_null_optional_fields_preserved():
    """Market 3060 (Bichena) has blank optional fields in CSV -> must be stored as SQL NULL."""
    with get_connection("analyst") as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT market_name, admin1, admin2, latitude, longitude FROM markets WHERE market_id = 3060"
            )
            row = cur.fetchone()
            assert row is not None
            assert row[0] == "Bichena"
            assert row[1] is None and row[2] is None and row[3] is None and row[4] is None


def test_duplicate_and_invalid_rows_rejected(tmp_path: Path):
    """Importer rejects negative price, invalid flag, unknown market_id, and within-file duplicates."""
    m_csv = tmp_path / "m_bad.csv"
    m_csv.write_text(
        "market_id,market,countryiso3,admin1,admin2,latitude,longitude\n"
        "9129,Shahigubi,ETH,Afar,ZONE2,13.69,39.89\n",
        encoding="utf-8",
    )
    p_csv = tmp_path / "p_bad.csv"
    p_csv.write_text(
        "date,admin1,admin2,market,market_id,latitude,longitude,category,commodity,commodity_id,unit,priceflag,pricetype,currency,price,usdprice\n"
        "2025-01-15,Afar,ZONE2,Shahigubi,9129,13.69,39.89,miscellaneous food,Sugar,97,KG,actual,Retail,ETB,-50.00,1.00\n"
        "2025-01-15,Afar,ZONE2,Ghost,999999,10.0,40.0,miscellaneous food,Sugar,97,KG,actual,Retail,ETB,150.00,1.00\n"
        "2025-01-15,Afar,ZONE2,Shahigubi,9129,13.69,39.89,miscellaneous food,Sugar,97,KG,estimated,Retail,ETB,150.00,1.00\n"
        "2025-01-15,Afar,ZONE2,Shahigubi,9129,13.69,39.89,miscellaneous food,Sugar,97,KG,actual,Retail,ETB,130.00,1.03\n"
        "2025-01-15,Afar,ZONE2,Shahigubi,9129,13.69,39.89,miscellaneous food,Sugar,97,KG,actual,Retail,ETB,130.00,1.03\n",
        encoding="utf-8",
    )
    summary = import_snapshot(m_csv, p_csv, is_test=True, notes="Rejection test")
    # 3 invalid rows + 1 within-file duplicate = 4 rejected; 1 valid row inserted (is_test=True)
    assert summary.prices_rejected == 4
    assert summary.prices_loaded == 1

    # Clean up test row
    with get_connection("admin") as conn:
        with conn.transaction():
            conn.execute("DELETE FROM price_observations WHERE batch_id = %s AND is_test = TRUE", (summary.batch_id,))


def test_second_import_preserves_observations_and_reviews():
    """Re-importing the exact course snapshot loads 0 new rows and keeps observation_ids & cases intact."""
    data_dir = Path("data")
    m_csv = data_dir / "wfp_markets_eth.csv"
    p_csv = data_dir / "wfp_food_prices_eth.csv"
    assert m_csv.exists() and p_csv.exists(), "Place both course CSV files in data/."

    # Resolve a real Group 5 result directly in SQL to test trigger coverage
    # outside the CLI. Retain the labelled case as reproducible evidence.
    with get_connection("reviewer") as conn:
        obs_id = conn.execute("""
            SELECT observation_id FROM v_observation_review_status
            WHERE market_id=9129 AND commodity_id=97 AND unit='KG'
              AND pricetype='Retail' AND currency='ETB' AND priceflag='actual'
              AND obs_month=DATE '2025-07-01'
        """).fetchone()[0]
        case_id = conn.execute("""
            INSERT INTO review_cases (observation_id, priority, open_reason)
            VALUES (%s, 'normal', '[TEST] July sugar price rose from 160 to 162 at Shahigubi')
            RETURNING case_id
        """, (obs_id,)).fetchone()[0]
        conn.execute("""
            UPDATE review_cases SET status='resolved', decision='Keep',
                resolution_reason='Both prices checked against the course CSV',
                resolved_by=CURRENT_USER, resolved_at=NOW() WHERE case_id=%s
        """, (case_id,))

    def snapshot():
        with get_connection("analyst") as conn:
            observations = conn.execute(
                "SELECT * FROM price_observations WHERE NOT is_test ORDER BY observation_id"
            ).fetchall()
            cases = conn.execute("SELECT * FROM review_cases ORDER BY case_id").fetchall()
            audits = conn.execute("SELECT * FROM review_audit_log ORDER BY audit_id").fetchall()
            return observations, cases, audits

    before = snapshot()
    assert len(before[0]) == 66125
    assert [row[2:4] for row in before[2] if row[1] == case_id] == [("emp_reviewer", "Keep")]
    summary = import_snapshot(m_csv, p_csv, notes="Idempotency verification re-import")
    assert summary.prices_loaded == summary.prices_rejected == 0
    assert summary.prices_skipped == 66125
    assert summary.markets_skipped == 327
    assert snapshot() == before
