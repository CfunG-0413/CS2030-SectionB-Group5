"""Repeatable, idempotent CSV importer for WFP Ethiopia market & price snapshots."""

from __future__ import annotations

import csv
import hashlib
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path

from src.db import get_connection

VALID_PRICETYPES = {"Retail", "Wholesale"}
VALID_PRICEFLAGS = {"actual", "aggregate", "actual,aggregate"}


@dataclass
class ImportSummary:
    batch_id: int
    markets_loaded: int = 0
    markets_skipped: int = 0
    markets_rejected: int = 0
    prices_loaded: int = 0
    prices_skipped: int = 0
    prices_rejected: int = 0
    rejections: list[tuple[str, int, str]] = field(default_factory=list)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def clean_optional(val: str | None) -> str | None:
    if val is None:
        return None
    stripped = val.strip()
    return stripped if stripped != "" else None


def parse_optional_decimal(val: str | None, field_name: str) -> Decimal | None:
    cleaned = clean_optional(val)
    if cleaned is None:
        return None
    try:
        return Decimal(cleaned)
    except InvalidOperation as exc:
        raise ValueError(f"Invalid decimal for {field_name}: '{val}'") from exc


def import_snapshot(
    markets_csv: Path,
    prices_csv: Path,
    *,
    is_test: bool = False,
    notes: str | None = None,
    dbname: str | None = None,
) -> ImportSummary:
    """
    Import markets and price observations idempotently.
    - Stores missing optional fields (admin1, admin2, lat, lon, usdprice) as SQL NULL.
    - Rejects invalid rows with explicit reasons without aborting valid rows.
    - Skips duplicate rows via ON CONFLICT DO NOTHING, preserving existing observation_ids
      and review history on repeat imports.
    - Refreshes mv_monthly_series_summary after commit.
    """
    markets_hash = sha256_file(markets_csv)
    prices_hash = sha256_file(prices_csv)

    with get_connection("importer", dbname=dbname) as conn:
        with conn.transaction():
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO import_batches (
                        markets_file, prices_file, markets_sha256, prices_sha256, notes
                    )
                    VALUES (%s, %s, %s, %s, %s)
                    RETURNING batch_id
                    """,
                    (markets_csv.name, prices_csv.name, markets_hash, prices_hash, notes),
                )
                batch_id = cur.fetchone()[0]
                summary = ImportSummary(batch_id=batch_id)

                # --- 1. Load markets ---
                valid_market_ids: set[int] = set()
                cur.execute("SELECT market_id FROM markets")
                valid_market_ids.update(r[0] for r in cur.fetchall())

                with markets_csv.open("r", encoding="utf-8", newline="") as f:
                    reader = csv.DictReader(f)
                    for row_num, row in enumerate(reader, start=2):
                        try:
                            market_id = int((row.get("market_id") or "").strip())
                            market_name = clean_optional(row.get("market"))
                            iso3 = clean_optional(row.get("countryiso3"))
                            if not market_name:
                                raise ValueError("Missing required market name")
                            if iso3 != "ETH":
                                raise ValueError(f"Unexpected countryiso3 '{iso3}' (expected ETH)")

                            admin1 = clean_optional(row.get("admin1"))
                            admin2 = clean_optional(row.get("admin2"))
                            lat = parse_optional_decimal(row.get("latitude"), "latitude")
                            lon = parse_optional_decimal(row.get("longitude"), "longitude")
                            if lat is not None and not (-90 <= lat <= 90):
                                raise ValueError(f"Latitude out of range: {lat}")
                            if lon is not None and not (-180 <= lon <= 180):
                                raise ValueError(f"Longitude out of range: {lon}")

                            cur.execute(
                                """
                                INSERT INTO markets (
                                    market_id, market_name, countryiso3, admin1, admin2, latitude, longitude
                                )
                                VALUES (%s, %s, %s, %s, %s, %s, %s)
                                ON CONFLICT (market_id) DO NOTHING
                                """,
                                (market_id, market_name, iso3, admin1, admin2, lat, lon),
                            )
                            valid_market_ids.add(market_id)
                            if cur.rowcount == 1:
                                summary.markets_loaded += 1
                            else:
                                summary.markets_skipped += 1
                        except Exception as exc:
                            summary.markets_rejected += 1
                            summary.rejections.append((markets_csv.name, row_num, str(exc)))

                # Cache existing commodities and series
                cur.execute("SELECT commodity_id FROM commodities")
                known_commodities = {r[0] for r in cur.fetchall()}

                cur.execute(
                    "SELECT commodity_id, unit, pricetype, currency, series_id FROM price_series"
                )
                series_cache = {(r[0], r[1], r[2], r[3].strip()): r[4] for r in cur.fetchall()}

                # --- 2. Load price observations ---
                seen_in_file: set[tuple] = set()
                with prices_csv.open("r", encoding="utf-8", newline="") as f:
                    reader = csv.DictReader(f)
                    for row_num, row in enumerate(reader, start=2):
                        try:
                            raw_date = clean_optional(row.get("date"))
                            if not raw_date:
                                raise ValueError("Missing required date")
                            obs_date = date.fromisoformat(raw_date)

                            market_id = int((row.get("market_id") or "").strip())
                            if market_id not in valid_market_ids:
                                raise ValueError(f"Unknown market_id {market_id} (FK violation)")

                            commodity_id = int((row.get("commodity_id") or "").strip())
                            commodity_name = clean_optional(row.get("commodity"))
                            category = clean_optional(row.get("category"))
                            if not commodity_name or not category:
                                raise ValueError("Missing commodity name or category")

                            unit = clean_optional(row.get("unit"))
                            pricetype = clean_optional(row.get("pricetype"))
                            currency = clean_optional(row.get("currency"))
                            priceflag = clean_optional(row.get("priceflag"))

                            if not unit:
                                raise ValueError("Missing required unit")
                            if pricetype not in VALID_PRICETYPES:
                                raise ValueError(f"Invalid pricetype '{pricetype}'")
                            if not currency or len(currency) != 3:
                                raise ValueError(f"Invalid currency '{currency}'")
                            if priceflag not in VALID_PRICEFLAGS:
                                raise ValueError(f"Invalid priceflag '{priceflag}'")

                            price = parse_optional_decimal(row.get("price"), "price")
                            if price is None or price <= 0:
                                raise ValueError(f"Non-positive or missing price: {price}")

                            usdprice = parse_optional_decimal(row.get("usdprice"), "usdprice")
                            if usdprice is not None and usdprice <= 0:
                                raise ValueError(f"Non-positive usdprice: {usdprice}")

                            # Ensure commodity exists
                            if commodity_id not in known_commodities:
                                cur.execute(
                                    """
                                    INSERT INTO commodities (commodity_id, commodity_name, category)
                                    VALUES (%s, %s, %s)
                                    ON CONFLICT (commodity_id) DO NOTHING
                                    """,
                                    (commodity_id, commodity_name, category),
                                )
                                known_commodities.add(commodity_id)

                            # Ensure price_series exists
                            s_key = (commodity_id, unit, pricetype, currency)
                            series_id = series_cache.get(s_key)
                            if series_id is None:
                                cur.execute(
                                    """
                                    INSERT INTO price_series (commodity_id, unit, pricetype, currency)
                                    VALUES (%s, %s, %s, %s)
                                    ON CONFLICT (commodity_id, unit, pricetype, currency)
                                    DO UPDATE SET unit = EXCLUDED.unit
                                    RETURNING series_id
                                    """,
                                    s_key,
                                )
                                series_id = cur.fetchone()[0]
                                series_cache[s_key] = series_id

                            # Detect within-file duplicate rows explicitly
                            natural_key = (obs_date, market_id, series_id, priceflag, is_test)
                            if natural_key in seen_in_file:
                                raise ValueError("Duplicate observation within input CSV")
                            seen_in_file.add(natural_key)

                            cur.execute(
                                """
                                INSERT INTO price_observations (
                                    obs_date, market_id, series_id, priceflag,
                                    price, usdprice, is_test, batch_id
                                )
                                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                                ON CONFLICT (obs_date, market_id, series_id, priceflag, is_test)
                                DO NOTHING
                                """,
                                (
                                    obs_date, market_id, series_id, priceflag,
                                    price, usdprice, is_test, batch_id,
                                ),
                            )
                            if cur.rowcount == 1:
                                summary.prices_loaded += 1
                            else:
                                summary.prices_skipped += 1

                        except Exception as exc:
                            summary.prices_rejected += 1
                            summary.rejections.append((prices_csv.name, row_num, str(exc)))

                # Update provenance batch counters
                cur.execute(
                    """
                    UPDATE import_batches
                    SET loaded_rows = %s, skipped_rows = %s, rejected_rows = %s
                    WHERE batch_id = %s
                    """,
                    (
                        summary.prices_loaded,
                        summary.prices_skipped,
                        summary.prices_rejected,
                        batch_id,
                    ),
                )

        # Refresh materialized view after commit (uses CONCURRENTLY because unique index exists)
        if not is_test:
            conn.autocommit = True
            with conn.cursor() as cur:
                cur.execute("REFRESH MATERIALIZED VIEW CONCURRENTLY mv_monthly_series_summary")

    return summary
