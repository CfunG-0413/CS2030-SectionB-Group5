# Ethiopian Market Price Monitor — CS2030 Database Systems (Fall 2026)

**Section B, Group 5** | Shaggar Institute of Technology

* **Assigned Commodity:** Sugar (`commodity_id = 97`, `unit = 'KG'`, `pricetype = 'Retail'`, `currency = 'ETB'`)
* **Assigned Markets:** Shahigubi (`market_id = 9129`, Afar Zone 2) and Dalifagi (`market_id = 3669`, Afar Zone 5)
* **Assigned Filter:** January–December 2025, `priceflag = 'actual'`
* **Group 5 Rule:** Identify each month in which one market moves from `<= 160 ETB/kg` to `> 160 ETB/kg` while the other market stays `<= 160 ETB/kg` in both consecutive calendar months (requiring prices at both markets).

---

## 1. Quick Start (From an Empty PostgreSQL Database)

### Prerequisites
* PostgreSQL 15+ (`psql`, `createdb`, `dropdb`, `pg_dump`, `pg_restore`)
* Python 3.10+
* Course snapshot files placed in `data/`:
  * `data/wfp_markets_eth.csv` (SHA-256: `29fa06eb154939881f9e84990fbad54b15bebd75b55b36c62bcb68393e39880e`)
  * `data/wfp_food_prices_eth.csv` (SHA-256: `22df31f0f8feeb960baff7aa8addb97c349fe20568f997e12ae660780ae4fc5f`)

The ZIP includes the unmodified course CSVs. For a GitHub checkout, copy both course files into data/ first. Git ignores them. See data/README_DATA.txt for attribution and checksums.

### Setup from an empty database

Use a dedicated course PostgreSQL installation with its bin directory on PATH. Run these commands from the project root. The examples use the default local server and the postgres administrator.

~~~powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
createdb -U postgres eth_market_monitor
psql -X -1 -v ON_ERROR_STOP=1 -U postgres -d eth_market_monitor -f sql/01_schema.sql -f sql/02_roles.sql
psql -X -U postgres -d eth_market_monitor
~~~

On Linux or macOS, activate with **source .venv/bin/activate** and use **cp .env.example .env**. Run the schema once. Use the import command alone for subsequent loads.

Inside psql, set private passwords for **new** roles. These roles are shared across the PostgreSQL installation. For existing roles, use their existing credentials and skip the corresponding command.

~~~text
\password emp_importer
\password emp_analyst
\password emp_reviewer
\q
~~~

Enter matching passwords and the administrator password in the ignored .env file. Keep it private. Set PGHOST and PGPORT to your server and choose an unused name for PGDATABASE_RESTORE. For a nondefault server, pass matching host and port options to createdb and psql above.

~~~sh
python -m src.cli import
~~~

Expect 327 markets and 66,125 prices on the first import, with zero rejections. Repeat imports skip existing records and refresh the monthly summary.

---

## 2. Running Analyst Reports & Reviewer Workflow (CLI)

Replace OBS_ID with the October Shahigubi m1_obs_id from the comparison. Replace CASE_ID with the number printed by open-case. Run market-compare again after resolution to see the decision.

```bash
# Report 1: Calendar-month price history (recursive CTE, shows April 2025 as MISSING)
python -m src.cli price-history --market-id 9129 --start 2025-01-01 --end 2025-12-01

# Report 2: Market comparison + Group 5 Rule (finds July 2025 & October 2025 matches; April excluded via EXCEPT)
python -m src.cli market-compare --market1-id 9129 --market2-id 3669 --start 2025-01-01 --end 2025-12-01

# Report 3: Large consecutive-month changes (LAG, does not bridge missing April)
python -m src.cli changes --market-id 9129 --threshold 10

# Report 4: Regional coverage in Afar (shows 8 active markets + 13 markets with 0 qualifying months)
python -m src.cli coverage --admin1 Afar

# Reviewer Workflow: Open case on Oct 2025 Shahigubi observation -> view queue -> resolve atomically
python -m src.cli open-case --observation-id OBS_ID --priority high --reason "Group 5 hit: Shahigubi Sugar rose 160->170 ETB/kg while Dalifagi stayed 160."
python -m src.cli queue
python -m src.cli resolve-case --case-id CASE_ID --decision "Follow up" --reason "Check the reported price with the market enumerator in Oct 2025." --reviewer reviewer_1
python -m src.cli review-history
```

---

## 3. Running Verification Tests

Run on a dedicated database after loading the snapshot and resolving any open July or October Shahigubi sugar cases. Tests leave labelled [TEST] decisions for July and October. The plan comparison recreates the optional index. The restore check creates a new database and stops if it already exists. Use a new PGDATABASE_RESTORE value for each run. Keep the local dump private.

The files in docs/evidence/ capture a PostgreSQL 19 run with Python 3.12. Times and plans may vary. For a live demo, show the two matches, open the October case, show the queue, resolve it and display the history. Then show the automated checks, plans and restore comparison.

```bash
# Run pytest suite (import validation/idempotency, Group 5 real+edge cases, concurrency/rollback, role RBAC)
python -m pytest -v

# Run EXPLAIN ANALYZE before/after index plan comparison
python -m tests.run_explain_compare

# Run pg_dump / pg_restore backup verification into second database
python -m tests.verify_restore
```

---

## 4. Team Member Contributions & Test Mapping

**GitHub repository**  https://github.com/CfunG-0413/CS2030-SectionB-Group5

| Member Name | Database Contribution | Verification Test Evidence |
| :--- | :--- | :--- |
| Member 1 (Name) | BCNF schema design, ERD, constraints, partial unique index & audit trigger (`sql/01_schema.sql`) | `tests/test_workflow_concurrency.py` |
| Member 2 (Name) | Repeatable CSV importer, SHA-256 provenance, NULL handling & MV refresh (`src/import_data.py`) | `tests/test_import.py` |
| Member 3 (Name) | Four SQL reports, relational algebra & Section B Group 5 rule (`sql/queries/`, `src/reports.py`) | `tests/test_group5_rule.py` |
| Member 4 (Name) | RBAC roles, `EXPLAIN ANALYZE` indexing & `pg_dump`/`pg_restore` scripts (`sql/02_roles.sql`, `sql/03_indexes.sql`) | `tests/test_roles.py`, `tests/run_explain_compare.py`, `tests/verify_restore.py` |

---

## 5. External Libraries, Datasets & Sources

* **Dataset:** World Food Programme (WFP) Price Database — *Ethiopia Food Prices*, distributed via Humanitarian Data Exchange (HDX).
  * Catalog: https://data.humdata.org/dataset/wfp-food-prices-for-ethiopia
  * License: Creative Commons Attribution 3.0 IGO (CC BY 3.0 IGO) — https://creativecommons.org/licenses/by/3.0/igo/legalcode
  * Course snapshot retrieved November 28, 2026 (unmodified copies verified via SHA-256 in `data/README_DATA.txt`).
* **Software & Python Libraries:**
  * PostgreSQL (relational DBMS, `pg_dump`, `pg_restore`) — https://www.postgresql.org/
  * `psycopg` (v3 PostgreSQL adapter for Python) — https://www.psycopg.org/psycopg3/
  * `python-dotenv` (environment variable loading) — https://pypi.org/project/python-dotenv/
  * `tabulate` (CLI table formatting) — https://pypi.org/project/tabulate/
  * `pytest` (automated verification test runner) — https://docs.pytest.org/

* OpenAI ChatGPT and Codex assisted with code, testing and report editing.

