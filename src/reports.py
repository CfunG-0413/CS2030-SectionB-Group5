"""Parameterized analyst report queries (PostgreSQL + psycopg3)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from src.db import get_connection

QUERIES_DIR = Path(__file__).resolve().parent.parent / "sql" / "queries"


def _load_sql(filename: str) -> str:
    return (QUERIES_DIR / filename).read_text(encoding="utf-8")


def resolve_series_id(
    commodity_id: int,
    unit: str,
    pricetype: str = "Retail",
    currency: str = "ETB",
    dbname: str | None = None,
) -> int:
    with get_connection("analyst", dbname=dbname) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT series_id
                FROM price_series
                WHERE commodity_id = %s
                  AND unit = %s
                  AND pricetype = %s
                  AND currency = %s
                """,
                (commodity_id, unit, pricetype, currency),
            )
            row = cur.fetchone()
            if not row:
                raise LookupError(
                    f"No price series found for commodity_id={commodity_id}, "
                    f"unit={unit}, pricetype={pricetype}, currency={currency}"
                )
            return row[0]


def run_price_history(
    market_id: int,
    series_id: int,
    start_month: str,
    end_month: str,
    flags: list[str],
    dbname: str | None = None,
) -> tuple[list[str], list[tuple[Any, ...]]]:
    sql = _load_sql("report1_price_history.sql")
    params = {
        "market_id": market_id,
        "series_id": series_id,
        "start_month": start_month,
        "end_month": end_month,
        "flags": flags,
    }
    with get_connection("analyst", dbname=dbname) as conn:
        with conn.cursor() as cur:
            cur.execute(sql, params)
            cols = [d.name for d in cur.description]
            return cols, cur.fetchall()


def run_market_comparison_and_group5(
    market1_id: int,
    market2_id: int,
    series_id: int,
    start_month: str,
    end_month: str,
    flags: list[str],
    is_test: bool = False,
    dbname: str | None = None,
) -> dict[str, Any]:
    """Run Report 2 (Market Comparison + Group 5 Rule) plus EXCEPT excluded months."""
    sql_main = _load_sql("report2_market_comparison_group5.sql")
    sql_excl = _load_sql("report2_excluded_months.sql")
    params = {
        "market1_id": market1_id,
        "market2_id": market2_id,
        "series_id": series_id,
        "start_month": start_month,
        "end_month": end_month,
        "flags": flags,
        "is_test": is_test,
    }
    with get_connection("analyst", dbname=dbname) as conn:
        with conn.cursor() as cur:
            cur.execute(sql_main, params)
            cols = [d.name for d in cur.description]
            rows = cur.fetchall()

            cur.execute(sql_excl, params)
            excluded = [r[0] for r in cur.fetchall()]

    hit_idx = cols.index("group5_rule_hit")
    rule_hits = [r for r in rows if r[hit_idx]]
    return {
        "flags": flags,
        "columns": cols,
        "rows": rows,
        "matched_count": len(rows),
        "excluded_months": excluded,
        "group5_hits": rule_hits,
    }


def run_changes_to_review(
    market_id: int,
    series_id: int,
    start_month: str,
    end_month: str,
    flags: list[str],
    pct_threshold: float = 10.0,
    dbname: str | None = None,
) -> tuple[list[str], list[tuple[Any, ...]]]:
    sql = _load_sql("report3_changes_to_review.sql")
    params = {
        "market_id": market_id,
        "series_id": series_id,
        "start_month": start_month,
        "end_month": end_month,
        "flags": flags,
        "pct_threshold": pct_threshold,
    }
    with get_connection("analyst", dbname=dbname) as conn:
        with conn.cursor() as cur:
            cur.execute(sql, params)
            cols = [d.name for d in cur.description]
            return cols, cur.fetchall()


def run_coverage(
    admin1: str,
    commodity_id: int,
    unit: str,
    pricetype: str,
    currency: str,
    start_month: str,
    end_month: str,
    flags: list[str],
    dbname: str | None = None,
) -> tuple[list[str], list[tuple[Any, ...]]]:
    sql = _load_sql("report4_coverage.sql")
    params = {
        "admin1": admin1,
        "commodity_id": commodity_id,
        "unit": unit,
        "pricetype": pricetype,
        "currency": currency,
        "start_month": start_month,
        "end_month": end_month,
        "flags": flags,
    }
    with get_connection("analyst", dbname=dbname) as conn:
        with conn.cursor() as cur:
            cur.execute(sql, params)
            cols = [d.name for d in cur.description]
            return cols, cur.fetchall()
