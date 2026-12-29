"""Verification tests for PostgreSQL role permissions (analyst vs. reviewer isolation)."""

import psycopg
import pytest
from src.db import get_connection


def test_analyst_cannot_write_review_cases():
    with get_connection("analyst") as conn:
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            with conn.transaction():
                conn.execute(
                    "INSERT INTO review_cases (observation_id, priority, open_reason) VALUES (1, 'normal', 'Unauthorized')"
                )


def test_reviewer_cannot_modify_source_observations():
    with get_connection("reviewer") as conn:
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            with conn.transaction():
                conn.execute("UPDATE price_observations SET price = 999.99 WHERE observation_id = 1")


def test_reviewer_cannot_modify_or_delete_audit_log():
    with get_connection("reviewer") as conn:
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            with conn.transaction():
                conn.execute("DELETE FROM review_audit_log")


def test_reviewer_cannot_edit_audit_or_insert_resolved_case():
    with get_connection("reviewer") as conn:
        for statement in (
            "UPDATE review_audit_log SET reviewer = 'other'",
            "INSERT INTO review_cases (observation_id, status, priority, open_reason) "
            "VALUES (1, 'resolved', 'normal', 'Bypass')",
        ):
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                with conn.transaction():
                    conn.execute(statement)
