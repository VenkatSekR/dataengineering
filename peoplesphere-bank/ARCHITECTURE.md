# PeopleSphere Bank architecture

This is the target design for the local development platform. It uses synthetic data only. The local Python runner stages, validates, and curates CSVs, with an optional `--load-oracle` mode for loading supported records into the relational schema and writing ETL audit rows. Local Airflow, AWS Glue, S3, and the Glue Data Catalog are not wired up yet.

## Target flow

```mermaid
flowchart LR
    AF["Local Airflow"] -->|"starts and monitors"| GLUE["AWS Glue PySpark job"]
    AF -->|"uploads synthetic daily feeds"| S3["Amazon S3: raw data"]
    S3 --> GLUE
    GLUE -->|"curated Parquet"| S3C["Amazon S3: curated data"]
    S3C --> CAT["Glue Data Catalog / optional Athena"]
    AF -->|"loads curated output"| ORA["Local Oracle"]
    ORA --> API["Local FastAPI"] --> UI["Local React"]
```

Local Airflow will use AWS credentials to start and monitor Glue jobs. AWS Glue cannot reach a database running only on the developer's machine by default, so Airflow should download the curated Parquet from S3 and perform the Oracle load from the local host. This keeps Oracle private and local. Reaching Oracle directly from Glue would require separately designed network connectivity.

## Daily pipeline contract

Each of the four domains gets an independent Airflow task group, with a shared job implementation configured by domain. The stages are:

1. **Stage / raw:** Airflow uploads each synthetic daily feed to an immutable S3 key containing domain and ingestion date. Record the original object key and content checksum in the batch audit.
2. **Clean:** Glue reads the raw object, checks the expected schema and required values, normalizes types and codes, and separates invalid rows with safe reason codes. It writes typed Parquet to a batch-specific clean prefix.
3. **Process / curate:** Glue applies domain transformations and writes batch-partitioned curated Parquet. The Catalog describes these curated datasets; Athena is optional for exploration.
4. **Load relational tables:** the local runner's `--load-oracle` mode currently calls an idempotent Oracle loader after writing curated CSVs. It maps supported rows into retail ledger entries, credit applications/decisions, rewards events, and investment orders/executions/positions/valuations. Source references and batch IDs provide repeatable keys. In the AWS target, Airflow will download curated output from S3 and call the same loader contract from the local host.
5. **Audit:** Airflow and Glue record batch ID, domain, phase, timestamps, status, row counts, and failure summaries. Logs must omit customer payloads, account numbers, credentials, and raw SQL parameters.

The local ETL runner and Oracle loader are a behavior prototype for the same contracts. They are not yet the Airflow or AWS implementation.

## Relational model by topic

Use a dedicated Oracle development owner named `PEOPLEBANK_OWNER` (subject to Oracle username/version constraints), separate from any existing schema. Keep shared party/account entities normalized and connect domain tables by primary and foreign keys. Keep source-system references unique where they provide idempotency.

| Area | Main entities |
| --- | --- |
| Shared banking | `party`, `individual_profile`, `corporate_profile`, `party_address`, `branch`, `product`, `financial_account`, `account_party_role`, `account_status_history` |
| Retail banking | `ledger_transaction`, `ledger_entry`, `deposit_account` |
| Credit and loans | `credit_application`, `credit_decision`, `loan_account`, `repayment_schedule`, `loan_payment`, `payment_allocation` |
| Rewards platform | `rewards_program`, `rewards_account`, `points_ledger`, `rewards_partner`, `rewards_redemption` |
| Corporate investments | `corporate_portfolio`, `investment_instrument`, `trade_order`, `trade_execution`, `portfolio_position`, `valuation_snapshot` |
| Privacy and operations | `privacy_preference`, `data_subject_request`, `etl_batch_run`, `etl_batch_file`, `etl_reject`, `etl_watermark`, `etl_data_quality_result`, `api_audit_event` |

These entities are already represented in `database/sql/001_schema.sql` as a development draft. The draft still needs a review for Oracle compatibility, naming, constraints, indexes, and the business rules of the synthetic feeds before it is applied. Create the separate owner first; do not run the DDL against another project schema.

## Application and observability

- **React + TypeScript:** a customer portal at `/` and staff operations dashboard at `/admin`, served by Vite during development.
- **FastAPI:** local Oracle-backed read APIs for customer accounts, balances, rewards, ledger activity, domains, and pipeline audit. Customer selection is a synthetic local demo feature, not authentication; use real authentication and authorization before exposing customer data beyond localhost.
- **ETL logs:** structured JSON events keyed by batch ID, domain, phase, and outcome. Local Airflow task logs and AWS Glue/CloudWatch logs complement the batch audit tables.
- **API visit logs:** structured request ID, route template, method, status, and duration. Do not log query strings, bodies, or secrets.

## Build sequence

1. Use the local sample feeds to learn the stage/clean/curate/Oracle load flow and refine the CSV contracts.
2. Add local Airflow DAGs and repeatable domain task groups, initially using local synthetic feeds.
3. Add AWS as an opt-in integration: S3 raw/curated prefixes, least-privilege role, Glue job, catalog, and monitored Airflow calls. AWS resources can incur charges.
4. Connect dashboard run history to the end-to-end batch audit, then review the relational model and loader against additional business rules.
