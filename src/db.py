"""Database connection helper reading role credentials from environment (.env)."""

import os
from pathlib import Path
import psycopg
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent.parent / ".env")

ROLE_ENV_MAP = {
    "admin": ("PGADMIN_USER", "PGADMIN_PASSWORD"),
    "importer": ("PGIMPORTER_USER", "PGIMPORTER_PASSWORD"),
    "analyst": ("PGANALYST_USER", "PGANALYST_PASSWORD"),
    "reviewer": ("PGREVIEWER_USER", "PGREVIEWER_PASSWORD"),
}


def get_connection(role: str = "analyst", dbname: str | None = None) -> psycopg.Connection:
    """Open a psycopg3 connection for the requested least-privilege role."""
    if role not in ROLE_ENV_MAP:
        raise ValueError(f"Unknown role '{role}'. Choose from: {list(ROLE_ENV_MAP)}")

    user_env, pass_env = ROLE_ENV_MAP[role]
    user = os.getenv(user_env)
    password = os.getenv(pass_env)
    host = os.getenv("PGHOST", "localhost")
    port = os.getenv("PGPORT", "5432")
    db = dbname or os.getenv("PGDATABASE", "eth_market_monitor")

    if not user or not password:
        raise RuntimeError(
            f"Missing credentials in .env for role '{role}' ({user_env} / {pass_env})."
        )

    return psycopg.connect(
        host=host,
        port=port,
        dbname=db,
        user=user,
        password=password,
    )
