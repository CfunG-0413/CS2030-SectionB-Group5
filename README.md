# Ethiopian Market Price Monitor

A PostgreSQL and Python CLI project for analyzing Ethiopian food prices and reviewing reported observations. Built by Section B, Group 5 for CS2030 Database Systems.

## What it does

- Imports the course WFP Ethiopia price data and refreshes a monthly summary.
- Reports monthly price history, compares markets, finds large price changes, and summarizes regional coverage.
- Supports opening, reviewing, and resolving price observation cases.
- Includes database role permissions, concurrency checks, and backup verification.

The group analysis tracks retail sugar prices in Shahigubi and Dalifagi during 2025. It flags a month when one market rises from at most 160 ETB/kg to above 160 ETB/kg while the other stays at or below 160 ETB/kg across both consecutive months. Both markets must have prices for those months.

## Requirements and setup

You need Python 3.10+, PostgreSQL 15+, and the two course CSV files:

- `data/wfp_markets_eth.csv`
- `data/wfp_food_prices_eth.csv`

The CSVs are excluded from Git. Get the unmodified course files and place them in `data/`; see [`data/README_DATA.txt`](data/README_DATA.txt) for attribution and SHA-256 checksums.

From the repository root, create a virtual environment and install dependencies:

```bash
python -m venv .venv
# Windows PowerShell: .\.venv\Scripts\Activate.ps1
# macOS/Linux: source .venv/bin/activate
python -m pip install -r requirements.txt
```

Copy `.env.example` to `.env` and set your local PostgreSQL connection details and passwords there. Keep `.env` private. Create the database and initialize its schema and roles:

```bash
createdb -U postgres eth_market_monitor
psql -X -1 -v ON_ERROR_STOP=1 -U postgres -d eth_market_monitor -f sql/01_schema.sql -f sql/02_roles.sql
python -m src.cli import
```

## Common commands

```bash
# Compare the assigned markets and apply the Group 5 rule
python -m src.cli market-compare --market1-id 9129 --market2-id 3669 --start 2025-01-01 --end 2025-12-01

# Show price history, changes, or Afar coverage
python -m src.cli price-history --market-id 9129 --start 2025-01-01 --end 2025-12-01
python -m src.cli changes --market-id 9129 --threshold 10
python -m src.cli coverage --admin1 Afar

# Run automated checks
python -m pytest -v
```

For the reviewer workflow, use `python -m src.cli --help` to see available commands. The workflow includes `open-case`, `queue`, `resolve-case`, and `review-history`.

## Data and dependencies

The dataset is the World Food Programme's Ethiopia Food Prices dataset, distributed through [Humanitarian Data Exchange](https://data.humdata.org/dataset/wfp-food-prices-for-ethiopia), under [CC BY 3.0 IGO](https://creativecommons.org/licenses/by/3.0/igo/legalcode).

The project uses PostgreSQL, `psycopg`, `python-dotenv`, `tabulate`, and `pytest`. See [`requirements.txt`](requirements.txt) for Python dependencies.
