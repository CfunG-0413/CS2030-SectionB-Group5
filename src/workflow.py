"""Reviewer workflow: open cases, priority queue, locked atomic resolution & audit history."""

from __future__ import annotations

from pathlib import Path
from typing import Any
import psycopg

from src.db import get_connection

QUERIES_DIR = Path(__file__).resolve().parent.parent / "sql" / "queries"
VALID_PRIORITIES = {"normal", "high"}
VALID_DECISIONS = {"Keep", "Follow up", "Insufficient evidence"}


def open_review_case(
    observation_id: int,
    reason: str,
    priority: str = "normal",
    reviewer_name: str | None = None,
    dbname: str | None = None,
) -> tuple[int, bool]:
    """
    Open a review case on an observation.
    Returns (case_id, created_new).
    If an open case already exists for observation_id, returns (existing_case_id, False)
    instead of creating a duplicate.
    """
    if priority not in VALID_PRIORITIES:
        raise ValueError(f"Priority must be one of {VALID_PRIORITIES}")
    if not reason or not reason.strip():
        raise ValueError("Reason cannot be empty.")

    with get_connection("reviewer", dbname=dbname) as conn:
        try:
            with conn.transaction():
                with conn.cursor() as cur:
                    if reviewer_name:
                        cur.execute(
                            """
                            INSERT INTO review_cases (observation_id, priority, open_reason, opened_by)
                            VALUES (%s, %s, %s, %s)
                            RETURNING case_id
                            """,
                            (observation_id, priority, reason.strip(), reviewer_name),
                        )
                    else:
                        cur.execute(
                            """
                            INSERT INTO review_cases (observation_id, priority, open_reason)
                            VALUES (%s, %s, %s)
                            RETURNING case_id
                            """,
                            (observation_id, priority, reason.strip()),
                        )
                    return cur.fetchone()[0], True
        except psycopg.errors.UniqueViolation:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT case_id
                    FROM review_cases
                    WHERE observation_id = %s AND status = 'open'
                    """,
                    (observation_id,),
                )
                existing = cur.fetchone()
                if not existing:
                    raise
                return existing[0], False


def list_review_queue(dbname: str | None = None) -> tuple[list[str], list[tuple[Any, ...]]]:
    """List open review cases: high priority first, then oldest opened_at first."""
    sql = (QUERIES_DIR / "review_queue.sql").read_text(encoding="utf-8")
    with get_connection("reviewer", dbname=dbname) as conn:
        with conn.cursor() as cur:
            cur.execute(sql)
            cols = [d.name for d in cur.description]
            return cols, cur.fetchall()


def resolve_review_case(
    case_id: int,
    decision: str,
    reason: str,
    reviewer_name: str,
    *,
    force_failure_after_write: bool = False,
    dbname: str | None = None,
) -> dict[str, Any]:
    """
    Atomically resolve an open review case using row-level locking (SELECT ... FOR UPDATE).
    - Blocks concurrent resolutions on the same case_id until the first transaction commits.
    - Trigger trg_audit_case_resolution automatically writes 1 audit record inside the same txn.
    - Optional force_failure_after_write=True verifies atomic rollback behavior.
    """
    if decision not in VALID_DECISIONS:
        raise ValueError(f"Decision must be one of {VALID_DECISIONS}")
    if not reason or not reason.strip():
        raise ValueError("Resolution reason cannot be empty.")

    with get_connection("reviewer", dbname=dbname) as conn:
        with conn.transaction():
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT case_id, status
                    FROM review_cases
                    WHERE case_id = %s
                    FOR UPDATE
                    """,
                    (case_id,),
                )
                row = cur.fetchone()
                if row is None:
                    raise LookupError(f"Review case {case_id} not found.")
                if row[1] != "open":
                    raise RuntimeError(f"Review case {case_id} is already resolved.")

                cur.execute(
                    """
                    UPDATE review_cases
                    SET status = 'resolved',
                        decision = %s,
                        resolution_reason = %s,
                        resolved_by = %s,
                        resolved_at = NOW()
                    WHERE case_id = %s
                    RETURNING case_id, status, decision, resolved_by, resolved_at
                    """,
                    (decision, reason.strip(), reviewer_name, case_id),
                )
                updated = cur.fetchone()

                if force_failure_after_write:
                    raise RuntimeError("Simulated failure after write to verify rollback.")

                return {
                    "case_id": updated[0],
                    "status": updated[1],
                    "decision": updated[2],
                    "resolved_by": updated[3],
                    "resolved_at": updated[4],
                }


def get_review_history(dbname: str | None = None) -> tuple[list[str], list[tuple[Any, ...]]]:
    """Return full review case & audit log history (for analysts & restore verification)."""
    sql = """
        SELECT
            rc.case_id,
            rc.observation_id,
            o.obs_date,
            m.market_name,
            c.commodity_name,
            o.price,
            rc.status,
            rc.priority,
            rc.decision,
            rc.resolved_by,
            rc.resolved_at,
            al.audit_id,
            al.audited_at
        FROM review_cases rc
        JOIN price_observations o ON o.observation_id = rc.observation_id
        JOIN markets m ON m.market_id = o.market_id
        JOIN price_series s ON s.series_id = o.series_id
        JOIN commodities c ON c.commodity_id = s.commodity_id
        LEFT JOIN review_audit_log al ON al.case_id = rc.case_id
        ORDER BY rc.case_id ASC, al.audit_id ASC
    """
    with get_connection("analyst", dbname=dbname) as conn:
        with conn.cursor() as cur:
            cur.execute(sql)
            cols = [d.name for d in cur.description]
            return cols, cur.fetchall()
