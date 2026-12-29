"""Verification tests for duplicate open-case guard, concurrent resolution lock, audit trigger & rollback."""

import threading
import pytest
from src.db import get_connection
from src.workflow import open_review_case, resolve_review_case


def _pick_shahigubi_oct_2025_obs_id() -> int:
    with get_connection("analyst") as conn:
        row = conn.execute(
            """
            SELECT observation_id
            FROM v_observation_review_status
            WHERE market_id = 9129 AND commodity_id = 97 AND unit = 'KG'
              AND pricetype = 'Retail' AND currency = 'ETB'
              AND priceflag = 'actual' AND obs_month = DATE '2025-10-01'
            """
        ).fetchone()
        assert row is not None
        return row[0]


def test_one_open_case_and_concurrent_resolution():
    """
    1. Second filing on same observation returns existing open case_id (no duplicate).
    2. Forced failure after write rolls back status + audit log cleanly.
    3. Two concurrent threads resolving the same case via SELECT ... FOR UPDATE produce
       exactly 1 committed resolution and 1 trigger-generated audit record.
    """
    obs_id = _pick_shahigubi_oct_2025_obs_id()

    # Never remove or resolve a user's open case.
    with get_connection("analyst") as conn:
        existing = conn.execute(
            "SELECT case_id FROM review_cases WHERE observation_id = %s AND status = 'open'",
            (obs_id,),
        ).fetchone()
    assert existing is None, "Use a dedicated test database without an open October case."

    # 1. Open case & test duplicate-open prevention
    case_id, created = open_review_case(
        obs_id,
        "[TEST] Group 5 rule hit: Shahigubi Sugar crossed >160 ETB (160->170) while Dalifagi stayed 160.",
        priority="high",
        reviewer_name="reviewer_alpha",
    )
    assert created is True

    dup_case_id, dup_created = open_review_case(
        obs_id, "Duplicate filing attempt", priority="normal", reviewer_name="reviewer_beta"
    )
    assert dup_created is False
    assert dup_case_id == case_id

    # 2. Forced failure rollback test
    with pytest.raises(RuntimeError, match="Simulated failure"):
        resolve_review_case(
            case_id, "Follow up", "Should roll back", "reviewer_alpha",
            force_failure_after_write=True,
        )

    with get_connection("analyst") as conn:
        status = conn.execute("SELECT status FROM review_cases WHERE case_id = %s", (case_id,)).fetchone()[0]
        audit_cnt = conn.execute("SELECT COUNT(*) FROM review_audit_log WHERE case_id = %s", (case_id,)).fetchone()[0]
    assert status == "open"
    assert audit_cnt == 0

    # 3. Two-thread concurrent resolution race
    barrier = threading.Barrier(2)
    outcomes: list[str] = []

    def worker(name: str):
        barrier.wait()
        try:
            resolve_review_case(case_id, "Follow up", f"Verified by {name}", name)
            outcomes.append(f"COMMITTED:{name}")
        except RuntimeError:
            outcomes.append(f"BLOCKED:{name}")

    t1 = threading.Thread(target=worker, args=("reviewer_alpha",))
    t2 = threading.Thread(target=worker, args=("reviewer_beta",))
    t1.start()
    t2.start()
    t1.join()
    t2.join()

    assert sum(o.startswith("COMMITTED:") for o in outcomes) == 1
    assert sum(o.startswith("BLOCKED:") for o in outcomes) == 1

    with get_connection("analyst") as conn:
        status = conn.execute("SELECT status FROM review_cases WHERE case_id = %s", (case_id,)).fetchone()[0]
        audit_cnt = conn.execute("SELECT COUNT(*) FROM review_audit_log WHERE case_id = %s", (case_id,)).fetchone()[0]
    assert status == "resolved"
    assert audit_cnt == 1
