from __future__ import annotations

import json
import logging
import os
import time
import uuid
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.database import DatabaseUnavailable, query_rows

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DOMAINS = (
    {"id": "retail_banking", "name": "Retail Banking"},
    {"id": "credit_loans", "name": "Credit & Loans"},
    {"id": "rewards", "name": "Rewards Platform"},
    {"id": "corporate_investments", "name": "Corporate Investments"},
)

ACCOUNT_QUERY = """
WITH account_owners AS (
    SELECT r.account_id,
           LISTAGG(
               COALESCE(
                   CASE WHEN p.party_type = 'PERSON' THEN ip.first_name || ' ' || ip.last_name END,
                   cp.legal_name,
                   p.external_ref
               ), ', '
           ) WITHIN GROUP (ORDER BY p.external_ref) AS owner_name,
           LISTAGG(p.external_ref, ', ') WITHIN GROUP (ORDER BY p.external_ref) AS owner_refs,
           MAX(p.party_type) AS party_type
    FROM account_party_role r
    JOIN party p ON p.party_id = r.party_id
    LEFT JOIN individual_profile ip ON ip.party_id = p.party_id
    LEFT JOIN corporate_profile cp ON cp.party_id = p.party_id
    WHERE r.valid_to IS NULL AND r.role_code IN ('OWNER', 'BORROWER')
    GROUP BY r.account_id
), ledger_totals AS (
    SELECT account_id,
           SUM(CASE WHEN entry_side = 'D' THEN amount ELSE 0 END) AS debits,
           SUM(CASE WHEN entry_side = 'C' THEN amount ELSE 0 END) AS credits,
           COUNT(*) AS entry_count
    FROM ledger_entry
    GROUP BY account_id
), loan_totals AS (
    SELECT l.account_id, l.principal_amount,
           NVL(SUM(CASE WHEN p.status = 'POSTED' THEN p.payment_amount ELSE 0 END), 0) AS paid_amount
    FROM loan_account l
    LEFT JOIN loan_payment p ON p.loan_account_id = l.loan_account_id
    GROUP BY l.account_id, l.principal_amount
)
SELECT a.account_ref,
       NVL(o.owner_name, 'System / clearing') AS owner_name,
       NVL(o.owner_refs, '') AS owner_refs,
       NVL(o.party_type, 'SYSTEM') AS party_type,
       pr.product_name,
       pr.product_domain,
       CASE
           WHEN da.account_id IS NOT NULL THEN 'DEPOSIT'
           WHEN la.account_id IS NOT NULL THEN 'LOAN'
           WHEN o.party_type = 'CORPORATE' THEN 'CORPORATE'
           ELSE 'SYSTEM'
       END AS account_type,
       a.currency_code,
       a.status,
       NVL(l.debits, 0) AS debits,
       NVL(l.credits, 0) AS credits,
       NVL(l.credits, 0) - NVL(l.debits, 0) AS net_movement,
       CASE
           WHEN da.account_id IS NOT NULL THEN NVL(l.credits, 0) - NVL(l.debits, 0)
           WHEN la.account_id IS NOT NULL THEN NVL(loan.principal_amount, 0) - NVL(loan.paid_amount, 0)
           ELSE NULL
       END AS current_balance,
       CASE WHEN da.account_id IS NOT NULL THEN 'CURRENT BALANCE'
            WHEN la.account_id IS NOT NULL THEN 'LOAN OUTSTANDING'
            ELSE 'NET MOVEMENT' END AS balance_label,
       NVL(l.entry_count, 0) AS entry_count
FROM financial_account a
JOIN product pr ON pr.product_id = a.product_id
LEFT JOIN account_owners o ON o.account_id = a.account_id
LEFT JOIN ledger_totals l ON l.account_id = a.account_id
LEFT JOIN deposit_account da ON da.account_id = a.account_id
LEFT JOIN loan_account la ON la.account_id = a.account_id
LEFT JOIN loan_totals loan ON loan.account_id = a.account_id
"""


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        event: dict[str, Any] = {
            "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(record.created)),
            "level": record.levelname.lower(),
            "logger": record.name,
            "message": record.getMessage(),
        }
        if hasattr(record, "event_fields"):
            event.update(record.event_fields)
        if record.exc_info:
            event["exception"] = self.formatException(record.exc_info)
        return json.dumps(event, separators=(",", ":"), default=str)


handler = logging.StreamHandler()
handler.setFormatter(JsonFormatter())
logger = logging.getLogger("peoplesphere.api")
logger.setLevel(os.getenv("LOG_LEVEL", "INFO").upper())
logger.handlers.clear()
logger.addHandler(handler)
logger.propagate = False

app = FastAPI(title="PeopleSphere Bank API", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=os.getenv(
        "CORS_ORIGINS", "http://127.0.0.1:5173,http://localhost:5173,http://127.0.0.1:5174,http://localhost:5174"
    ).split(","),
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["*"],
)


@app.middleware("http")
async def log_api_visit(request: Request, call_next):
    request_id = request.headers.get("x-request-id") or str(uuid.uuid4())
    started = time.perf_counter()
    status_code = 500
    try:
        response = await call_next(request)
        status_code = response.status_code
        response.headers["X-Request-ID"] = request_id
        return response
    finally:
        logger.info(
            "api_request",
            extra={
                "event_fields": {
                    "request_id": request_id,
                    "method": request.method,
                    "route": request.scope.get("route").path
                    if request.scope.get("route")
                    else "unmatched",
                    "status_code": status_code,
                    "duration_ms": round((time.perf_counter() - started) * 1000, 2),
                }
            },
        )


@app.get("/api/v1/health")
def health() -> dict[str, str]:
    try:
        query_rows("SELECT 1 AS connected FROM dual")
        database_status = "connected"
    except DatabaseUnavailable:
        database_status = "unavailable"
    return {"status": "ok", "database": database_status}


@app.get("/api/v1/domains")
def domains() -> list[dict[str, str]]:
    return [dict(domain, status="foundation") for domain in DOMAINS]


@app.get("/api/v1/overview")
def overview() -> dict[str, Any]:
    try:
        metrics = query_rows(
            """
            SELECT
                (SELECT COUNT(*) FROM financial_account) AS account_count,
                (SELECT COUNT(*) FROM party WHERE party_type = 'PERSON') AS individuals,
                (SELECT COUNT(*) FROM ledger_entry) AS ledger_entries,
                (SELECT COUNT(*) FROM ledger_transaction) AS transactions
            FROM dual
            """
        )[0]
    except DatabaseUnavailable as error:
        raise HTTPException(status_code=503, detail=str(error)) from None
    return {
        "project": "PeopleSphere Bank",
        "environment": "development",
        "customer_data_loaded": metrics["individuals"] > 0,
        "domains": len(DOMAINS),
        "pipeline_mode": "local_parallel",
        "database": "connected",
        **metrics,
    }


def _account_rows(party_ref: str | None = None) -> list[dict[str, Any]]:
    statement = ACCOUNT_QUERY
    binds: dict[str, Any] = {}
    if party_ref is not None:
        statement += """
        WHERE EXISTS (
            SELECT 1 FROM account_party_role owner_role
            JOIN party owner_party ON owner_party.party_id = owner_role.party_id
            WHERE owner_role.account_id = a.account_id
              AND owner_party.external_ref = :party_ref
              AND owner_role.valid_to IS NULL
              AND owner_role.role_code IN ('OWNER', 'BORROWER')
        )
        """
        binds["party_ref"] = party_ref
    statement += " ORDER BY owner_name, a.account_ref"
    return query_rows(statement, binds)


def _account_activity_rows(account_ref: str, limit: int, party_ref: str | None = None) -> list[dict[str, Any]]:
    if party_ref is None:
        exists_statement = "SELECT account_ref FROM financial_account WHERE account_ref = :account_ref"
        exists_binds = {"account_ref": account_ref}
    else:
        exists_statement = """
        SELECT a.account_ref FROM financial_account a
        JOIN account_party_role r ON r.account_id = a.account_id
        JOIN party p ON p.party_id = r.party_id
        WHERE a.account_ref = :account_ref AND p.external_ref = :party_ref
          AND r.valid_to IS NULL AND r.role_code IN ('OWNER', 'BORROWER')
        """
        exists_binds = {"account_ref": account_ref, "party_ref": party_ref}
    if not query_rows(exists_statement, exists_binds):
        raise HTTPException(status_code=404, detail="Account not found")
    return query_rows(
        f"""
        SELECT tx.transaction_ref, tx.transaction_type, tx.status,
               tx.occurred_at, e.entry_side, e.amount, e.currency_code,
               (SELECT LISTAGG(other.account_ref, ', ')
                       WITHIN GROUP (ORDER BY other.account_ref)
                FROM ledger_entry other_entry
                JOIN financial_account other ON other.account_id = other_entry.account_id
                WHERE other_entry.transaction_id = e.transaction_id
                  AND other_entry.account_id <> e.account_id) AS counterparty_accounts
        FROM financial_account a
        JOIN ledger_entry e ON e.account_id = a.account_id
        JOIN ledger_transaction tx ON tx.transaction_id = e.transaction_id
        WHERE a.account_ref = :account_ref
        ORDER BY tx.occurred_at DESC, tx.transaction_ref
        FETCH FIRST {limit} ROWS ONLY
        """,
        {"account_ref": account_ref},
    )


@app.get("/api/v1/customers")
def customers() -> list[dict[str, Any]]:
    try:
        return query_rows(
            """
            SELECT p.external_ref AS party_ref, ip.first_name, ip.last_name
            FROM party p JOIN individual_profile ip ON ip.party_id = p.party_id
            WHERE p.party_type = 'PERSON'
            ORDER BY ip.first_name, ip.last_name
            """
        )
    except DatabaseUnavailable as error:
        raise HTTPException(status_code=503, detail=str(error)) from None


@app.get("/api/v1/customers/{party_ref}")
def customer_summary(party_ref: str) -> dict[str, Any]:
    try:
        profile = query_rows(
            """
            SELECT p.external_ref AS party_ref, ip.first_name, ip.last_name
            FROM party p JOIN individual_profile ip ON ip.party_id = p.party_id
            WHERE p.party_type = 'PERSON' AND p.external_ref = :party_ref
            """,
            {"party_ref": party_ref},
        )
        if not profile:
            raise HTTPException(status_code=404, detail="Customer not found")
        account_rows = _account_rows(party_ref)
        reward_rows = query_rows(
            """
            SELECT NVL(SUM(pl.points_delta), 0) AS points_balance
            FROM rewards_account ra
            JOIN party p ON p.party_id = ra.party_id
            JOIN points_ledger pl ON pl.rewards_account_id = ra.rewards_account_id
            WHERE p.external_ref = :party_ref
            """,
            {"party_ref": party_ref},
        )
        return {
            **profile[0],
            "accounts": len(account_rows),
            "deposit_balance": round(sum(
                account["current_balance"] or 0
                for account in account_rows
                if account["account_type"] == "DEPOSIT"
            ), 2),
            "loan_outstanding": round(sum(
                account["current_balance"] or 0
                for account in account_rows
                if account["account_type"] == "LOAN"
            ), 2),
            "rewards_points": reward_rows[0]["points_balance"] if reward_rows else 0,
        }
    except DatabaseUnavailable as error:
        raise HTTPException(status_code=503, detail=str(error)) from None


@app.get("/api/v1/customers/{party_ref}/accounts")
def customer_accounts(party_ref: str) -> list[dict[str, Any]]:
    try:
        customer = query_rows(
            "SELECT party_id FROM party WHERE external_ref = :party_ref AND party_type = 'PERSON'",
            {"party_ref": party_ref},
        )
        if not customer:
            raise HTTPException(status_code=404, detail="Customer not found")
        return _account_rows(party_ref)
    except DatabaseUnavailable as error:
        raise HTTPException(status_code=503, detail=str(error)) from None


@app.get("/api/v1/customers/{party_ref}/rewards")
def customer_rewards(party_ref: str, limit: int = Query(default=50, ge=1, le=200)) -> list[dict[str, Any]]:
    try:
        return query_rows(
            f"""
            SELECT pl.event_ref, pl.event_type, pl.points_delta, pl.occurred_at,
                   rp.program_name
            FROM party p
            JOIN rewards_account ra ON ra.party_id = p.party_id
            JOIN rewards_program rp ON rp.program_id = ra.program_id
            JOIN points_ledger pl ON pl.rewards_account_id = ra.rewards_account_id
            WHERE p.external_ref = :party_ref
            ORDER BY pl.occurred_at DESC, pl.event_ref
            FETCH FIRST {limit} ROWS ONLY
            """,
            {"party_ref": party_ref},
        )
    except DatabaseUnavailable as error:
        raise HTTPException(status_code=503, detail=str(error)) from None


@app.get("/api/v1/accounts")
def accounts() -> list[dict[str, Any]]:
    try:
        return _account_rows()
    except DatabaseUnavailable as error:
        raise HTTPException(status_code=503, detail=str(error)) from None


@app.get("/api/v1/accounts/{account_ref}/transactions")
def account_transactions(
    account_ref: str,
    limit: int = Query(default=50, ge=1, le=200),
) -> list[dict[str, Any]]:
    try:
        return _account_activity_rows(account_ref, limit)
    except DatabaseUnavailable as error:
        raise HTTPException(status_code=503, detail=str(error)) from None


@app.get("/api/v1/customers/{party_ref}/accounts/{account_ref}/transactions")
def customer_account_transactions(
    party_ref: str,
    account_ref: str,
    limit: int = Query(default=50, ge=1, le=200),
) -> list[dict[str, Any]]:
    try:
        return _account_activity_rows(account_ref, limit, party_ref)
    except DatabaseUnavailable as error:
        raise HTTPException(status_code=503, detail=str(error)) from None


@app.get("/api/v1/pipeline-runs")
def pipeline_runs() -> list[dict[str, Any]]:
    audit_path = PROJECT_ROOT / "logs" / "etl.jsonl"
    if not audit_path.exists():
        return []
    latest: dict[tuple[str, str], dict[str, Any]] = {}
    with audit_path.open(encoding="utf-8") as audit_file:
        for line in audit_file:
            try:
                event = json.loads(line)
            except json.JSONDecodeError:
                logger.warning("invalid_etl_log_line")
                continue
            if event.get("event") == "pipeline_finished":
                key = (str(event.get("batch_id")), str(event.get("domain")))
                latest[key] = event
    return list(latest.values())[-20:]


@app.exception_handler(Exception)
async def unexpected_error_handler(request: Request, exc: Exception) -> JSONResponse:
    logger.exception(
        "unhandled_api_error",
        extra={
            "event_fields": {
                "method": request.method,
                "route": request.scope.get("route").path if request.scope.get("route") else "unmatched",
            }
        },
    )
    return JSONResponse(status_code=500, content={"detail": "Internal server error"})
