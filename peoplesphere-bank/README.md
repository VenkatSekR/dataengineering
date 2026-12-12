# PeopleSphere Bank

A local-first banking data platform foundation designed to grow into AWS. Use synthetic data only.

See [ARCHITECTURE.md](ARCHITECTURE.md) for the target Airflow → AWS Glue/S3 → Oracle flow, relational topics, and staged build plan. A local CSV-to-Oracle loader is available with `--load-oracle`; Airflow and AWS Glue/S3 orchestration are not implemented yet.

## Architecture

```mermaid
flowchart LR
    AF["Local Airflow"] -->|"starts and monitors"| GLUE["AWS Glue PySpark job"]
    AF -->|"uploads synthetic daily feeds"| S3["Amazon S3: raw data"]
    S3 --> GLUE
    GLUE -->|"curated Parquet"| S3C["Amazon S3: curated data"]
    S3C --> CAT["Glue Data Catalog / optional Athena"]
    AF -->|"loads curated output"| ORA["Local Oracle: PEOPLEBANK_OWNER"]
    ORA --> API["Local FastAPI"] --> UI["Local React"]
    AF --> ETLLOG["Structured ETL logs + batch audit"]
    API --> APILOG["Structured API visit logs"]
```

The four department pipelines are isolated and can run concurrently. Each uses the same stage → clean → load contract. The local runner uses Python threads and writes accepted rows to curated CSVs. Add `--load-oracle` to also load supported records into the normalized Oracle tables and write ETL batch, file, reject, quality, and watermark audit rows. The local file-only mode remains available without Oracle credentials. Airflow, AWS Glue, and S3 are later orchestration and storage integrations.

## Components

- `frontend/`: React, TypeScript, and Vite customer portal at `/`, plus the internal operations dashboard at `/admin`.
- `backend/`: FastAPI health, domain, pipeline, customer, account, rewards, and activity endpoints backed by local Oracle; request logs omit query strings, account references, and payloads.
- `database/sql/`: Oracle schema DDL for shared banking entities, four business domains, privacy operations, and ETL audit.
- `etl/`: parallel daily file pipeline and domain-specific validation.
- `data/`: local inbox, stage, clean, and curated paths (ignored except for placeholders).

## Run locally

Requirements: Python 3.11+ and Node.js 20+. Oracle is optional for running the dashboard and file pipeline.

## Start and stop the local app

From this folder, run `./run.sh` to toggle PeopleSphere Bank on or off. You can also use `./run.sh start`, `./run.sh stop`, or `./run.sh status`. On macOS, double-click `start.command` or `stop.command` in Finder for the same actions. The launcher runs the API on port 8001 and the React app on port 5174, and starts the local `oracle-free` container when needed. It leaves Colima running and only stops Oracle if this launcher started it.

Runtime logs and PID files are stored under `.run/`.

```sh
cd peoplesphere-bank
python3 -m venv .venv
source .venv/bin/activate
pip install -r backend/requirements.txt
uvicorn app.main:app --app-dir backend --reload --port 8001
```

In another terminal:

```sh
cd peoplesphere-bank/frontend
npm install
npm run dev
```

Open <http://127.0.0.1:5174>. API docs: <http://127.0.0.1:8001/docs>.

The customer portal loads demo profiles, account balances, rewards, and ledger activity from FastAPI. Select a synthetic customer from the profile menu; the selected profile is remembered in this browser. The staff operations view is at <http://127.0.0.1:5174/admin>. The profile menu is for local demo data only and is not an authentication mechanism.

## Run the four parallel ETL jobs

Place one or more CSV files in each `data/inbox/<domain>/` folder. A small synthetic set is included under `etl/samples/`.

```sh
python -m etl.run_daily --input-root etl/samples --output-root data --log-file logs/etl.jsonl
```

The included sample feeds use the same synthetic party, account, application, rewards, portfolio, and trade references as the database seed. Each domain has one valid row and one intentionally invalid row to exercise rejection handling. The runner stages each input, validates and normalizes records, and writes accepted records to a batch-partitioned curated output. Invalid rows are written to the clean layer's rejects file; a failed domain is reported without hiding failures from other domains. Re-running unchanged inputs uses the same batch ID and replaces that batch's outputs, avoiding duplicate output files.

## 100-record practice feeds

The separate `etl/samples_100/` tree has 100 valid records for each domain (400 total). Its party, account, and portfolio references match the synthetic database seed. Run only this practice set from the project root:

```sh
python -m etl.run_daily --input-root etl/samples_100 --output-root data --log-file logs/etl-100.jsonl
```

This exercises the local CSV pipeline and writes local stage, clean, and curated files; it does not load the Oracle tables.

## Load a CSV batch into Oracle

Install the dependencies, then add `--load-oracle` to the runner command. The loader reads connection values from the project `.env`, loads accepted records, records row rejects and batch audit data, and commits each domain batch in one database transaction.

```sh
pip install -r backend/requirements.txt
python -m etl.run_daily --input-root etl/samples_100 --output-root data --log-file logs/etl-100.jsonl --load-oracle
```

Retail feeds include `entry_side` and `counterparty_account_ref` so each transaction creates balanced ledger entries. Investment feeds include instrument type, side, and execution price so the loader can create trade orders, executions, positions, and valuations. Credit applications and decisions load from the credit feed; rewards events load to the points ledger and redemptions. The runner does not infer loan terms that are absent from the CSV.

## Oracle schema

The local Oracle Free instance is available at `127.0.0.1:1521/FREEPDB1`. The dedicated `PEOPLEBANK_OWNER` account and the DDL below have been created there. Connection values are in the ignored, owner-readable `peoplesphere-bank/.env` file. Do not commit or share that file.

For a different Oracle development instance, create a separate owner named `PEOPLEBANK_OWNER`, connect as that owner, then run:

```sh
sqlplus PEOPLEBANK_OWNER@your_service @database/sql/001_schema.sql
```

Do not use the existing People Atlas schema or reuse its credentials. Review the DDL for your Oracle version before applying it. It is a development foundation, not a production banking or compliance certification.

FastAPI does not use this database yet; these are direct Oracle connection details for the local development schema.

From the project directory, connect with a SQL*Plus-compatible client and run the seed script:

```sh
sqlplus PEOPLEBANK_OWNER@//127.0.0.1:1521/FREEPDB1
SQL> @database/sql/002_seed_demo_data.sql
```

The seed script uses `DEMO-` and `SYNTH-` references, populates all 37 tables, and can be rerun without duplicating its sample records.

## Logging and privacy

FastAPI emits one structured JSON event per request with request ID, method, route template, status, and duration. It does not record query strings or request bodies. ETL emits structured JSON events with batch ID, domain, phase, row counts, and outcome; sample and reject files should contain synthetic data only. Do not log account numbers, credentials, or customer payloads.

## AWS evolution

Keep the domain contracts and relational model stable. Replace local inbox/output storage with S3 adapters, local execution with Glue PySpark jobs, and the runner with Airflow/MWAA DAGs. Keep API deployment independent. Establish IAM least privilege, Secrets Manager, encryption, retention, and budget alerts before connecting any real data. AWS resources may incur charges.
