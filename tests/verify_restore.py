"""
Backup populated database with pg_dump (-Fc), restore into a second database with pg_restore,
and verify identical row counts across all 7 tables + identical review-history output.
"""

import os
import subprocess
from pathlib import Path
from dotenv import load_dotenv
from src.db import get_connection
from src.workflow import get_review_history

load_dotenv(Path(__file__).resolve().parent.parent / ".env")

TABLES = [
    "markets",
    "commodities",
    "price_series",
    "import_batches",
    "price_observations",
    "review_cases",
    "review_audit_log",
]


def get_row_counts(dbname: str) -> dict[str, int]:
    counts = {}
    with get_connection("admin", dbname=dbname) as conn:
        for tbl in TABLES:
            counts[tbl] = conn.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()[0]
    return counts


def main() -> None:
    host = os.getenv("PGHOST", "localhost")
    port = os.getenv("PGPORT", "5432")
    admin_user = os.getenv("PGADMIN_USER", "postgres")
    admin_pw = os.getenv("PGADMIN_PASSWORD", "")
    src_db = os.getenv("PGDATABASE", "eth_market_monitor")
    dst_db = os.getenv("PGDATABASE_RESTORE", "eth_market_monitor_restore")
    dump_file = Path("eth_market_monitor_backup.dump")

    env = os.environ.copy()
    env["PGPASSWORD"] = admin_pw

    # 1. pg_dump custom format
    subprocess.run(
        ["pg_dump", "-h", host, "-p", port, "-U", admin_user, "-Fc", "-f", str(dump_file), src_db],
        check=True, env=env,
    )

    # 2. Only use a fresh target. createdb fails safely if the name exists.
    if not dst_db or dst_db == src_db:
        raise ValueError("Choose a new, distinct PGDATABASE_RESTORE.")
    subprocess.run(
        ["createdb", "-h", host, "-p", port, "-U", admin_user, dst_db],
        check=True, env=env,
    )
    subprocess.run(
        ["pg_restore", "-h", host, "-p", port, "-U", admin_user, "-d", dst_db, str(dump_file)],
        check=True, env=env,
    )

    # 3. Compare row counts and review history output
    src_counts = get_row_counts(src_db)
    dst_counts = get_row_counts(dst_db)
    _, src_hist = get_review_history(dbname=src_db)
    _, dst_hist = get_review_history(dbname=dst_db)

    print("Source DB counts :", src_counts)
    print("Restore DB counts:", dst_counts)
    assert src_counts == dst_counts, f"Row count mismatch: {src_counts} != {dst_counts}"
    assert src_hist == dst_hist, "Review history query output differs between source and restored DB!"
    print(f"VERIFIED: All 7 table counts and {len(src_hist)} review history rows match identically.")


if __name__ == "__main__":
    main()
