from __future__ import annotations

import hashlib
import os
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

from dotenv import dotenv_values

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def oracle_settings() -> dict[str, str]:
    values = dotenv_values(PROJECT_ROOT / ".env")
    settings = {
        key: os.getenv(key) or str(values.get(key) or "")
        for key in (
            "ORACLE_HOST",
            "ORACLE_PORT",
            "ORACLE_SERVICE",
            "ORACLE_USER",
            "ORACLE_PASSWORD",
        )
    }
    missing = [key for key, value in settings.items() if not value]
    if missing:
        raise RuntimeError(f"Oracle load requires these settings in .env: {', '.join(missing)}")
    return settings


def _connect(settings: dict[str, str]):
    try:
        import oracledb
    except ImportError as error:
        raise RuntimeError("Oracle loading requires python-oracledb; install backend/requirements.txt") from error
    dsn = oracledb.makedsn(
        settings["ORACLE_HOST"], int(settings["ORACLE_PORT"]), service_name=settings["ORACLE_SERVICE"]
    )
    return oracledb.connect(user=settings["ORACLE_USER"], password=settings["ORACLE_PASSWORD"], dsn=dsn)


def _datetime(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is not None:
        parsed = parsed.astimezone(timezone.utc).replace(tzinfo=None)
    return parsed


def _one(cursor, query: str, binds: dict[str, Any], description: str) -> Any:
    cursor.execute(query, binds)
    row = cursor.fetchone()
    if row is None:
        raise ValueError(f"No matching {description} found for the CSV reference")
    return row[0]


def _merge_ledger_entry(
    cursor, transaction_id: int, account_id: int, side: str, amount: str, currency: str
) -> None:
    cursor.execute(
        """
        MERGE INTO ledger_entry t
        USING (SELECT :transaction_id transaction_id, :account_id account_id,
                      :side entry_side, :amount amount, :currency currency_code FROM dual) s
        ON (t.transaction_id = s.transaction_id AND t.account_id = s.account_id
            AND t.entry_side = s.entry_side)
        WHEN MATCHED THEN UPDATE SET t.amount = s.amount, t.currency_code = s.currency_code
        WHEN NOT MATCHED THEN INSERT (transaction_id, account_id, entry_side, amount, currency_code)
        VALUES (s.transaction_id, s.account_id, s.entry_side, s.amount, s.currency_code)
        """,
        {
            "transaction_id": transaction_id,
            "account_id": account_id,
            "side": side,
            "amount": Decimal(amount),
            "currency": currency,
        },
    )


def _load_retail(cursor, rows: list[dict[str, str]]) -> None:
    for row in rows:
        party_id = _one(
            cursor,
            "SELECT party_id FROM party WHERE external_ref = :ref",
            {"ref": row["source_party_ref"]},
            "party",
        )
        account_id = _one(
            cursor,
            """
            SELECT a.account_id
            FROM financial_account a
            JOIN account_party_role r ON r.account_id = a.account_id
            JOIN party p ON p.party_id = r.party_id
            WHERE a.account_ref = :account_ref AND p.party_id = :party_id
              AND r.role_code IN ('OWNER', 'BORROWER') AND r.valid_to IS NULL
            """,
            {"account_ref": row["account_ref"], "party_id": party_id},
            "account owned by source party",
        )
        counterparty_id = _one(
            cursor,
            "SELECT account_id FROM financial_account WHERE account_ref = :ref",
            {"ref": row["counterparty_account_ref"]},
            "counterparty account",
        )
        if account_id == counterparty_id:
            raise ValueError("account_ref and counterparty_account_ref must be different")
        currencies = _one(
            cursor,
            """
            SELECT COUNT(*) FROM financial_account
            WHERE account_id IN (:account_id, :counterparty_id) AND currency_code = :currency
            """,
            {"account_id": account_id, "counterparty_id": counterparty_id, "currency": row["currency"]},
            "account currency match",
        )
        if currencies != 2:
            raise ValueError("Both ledger accounts must use the CSV currency")

        occurred_at = _datetime(row["occurred_at"])
        cursor.execute(
            """
            MERGE INTO ledger_transaction t
            USING (SELECT :transaction_ref transaction_ref FROM dual) s
            ON (t.transaction_ref = s.transaction_ref)
            WHEN MATCHED THEN UPDATE SET t.transaction_type = 'INTERNAL_TRANSFER',
                                         t.status = 'POSTED', t.occurred_at = :occurred_at
            WHEN NOT MATCHED THEN INSERT (transaction_ref, transaction_type, status, occurred_at)
            VALUES (s.transaction_ref, 'INTERNAL_TRANSFER', 'POSTED', :occurred_at)
            """,
            {"transaction_ref": row["transaction_ref"], "occurred_at": occurred_at},
        )
        transaction_id = _one(
            cursor,
            "SELECT transaction_id FROM ledger_transaction WHERE transaction_ref = :ref",
            {"ref": row["transaction_ref"]},
            "ledger transaction",
        )
        side = row["entry_side"]
        opposite = "C" if side == "D" else "D"
        _merge_ledger_entry(cursor, transaction_id, account_id, side, row["amount"], row["currency"])
        _merge_ledger_entry(cursor, transaction_id, counterparty_id, opposite, row["amount"], row["currency"])


def _load_credit(cursor, rows: list[dict[str, str]]) -> None:
    decision_codes = {
        "approved": "APPROVED",
        "rejected": "DECLINED",
        "under_review": "PENDING_REVIEW",
        "received": "RECEIVED",
    }
    for row in rows:
        status = row["application_status"].lower()
        if status not in decision_codes:
            raise ValueError(f"Unsupported application_status: {status}")
        party_id = _one(
            cursor,
            "SELECT party_id FROM party WHERE external_ref = :ref",
            {"ref": row["source_party_ref"]},
            "applicant party",
        )
        submitted_at = _datetime(row["submitted_at"])
        cursor.execute(
            """
            MERGE INTO credit_application t
            USING (SELECT :application_ref application_ref FROM dual) s
            ON (t.application_ref = s.application_ref)
            WHEN MATCHED THEN UPDATE SET t.applicant_party_id = :party_id,
                t.requested_amount = :requested_amount, t.currency_code = :currency,
                t.application_status = :status, t.submitted_at = :submitted_at
            WHEN NOT MATCHED THEN INSERT
                (application_ref, applicant_party_id, requested_amount, currency_code, application_status, submitted_at)
            VALUES (s.application_ref, :party_id, :requested_amount, :currency, :status, :submitted_at)
            """,
            {
                "application_ref": row["application_ref"],
                "party_id": party_id,
                "requested_amount": Decimal(row["requested_amount"]),
                "currency": "USD",
                "status": status.upper(),
                "submitted_at": submitted_at,
            },
        )
        application_id = _one(
            cursor,
            "SELECT application_id FROM credit_application WHERE application_ref = :ref",
            {"ref": row["application_ref"]},
            "credit application",
        )
        decision_code = decision_codes[status]
        cursor.execute(
            """
            MERGE INTO credit_decision t
            USING (SELECT :application_id application_id, :decision_code decision_code FROM dual) s
            ON (t.application_id = s.application_id AND t.decision_code = s.decision_code)
            WHEN MATCHED THEN UPDATE SET t.decisioned_at = :decisioned_at,
                                         t.reason_code = 'SYNTHETIC_FEED'
            WHEN NOT MATCHED THEN INSERT (application_id, decision_code, decisioned_at, reason_code)
            VALUES (s.application_id, s.decision_code, :decisioned_at, 'SYNTHETIC_FEED')
            """,
            {"application_id": application_id, "decision_code": decision_code, "decisioned_at": submitted_at},
        )


def _load_rewards(cursor, rows: list[dict[str, str]]) -> None:
    program_id = _one(
        cursor,
        "SELECT program_id FROM rewards_program WHERE program_code = 'DEMO-REWARDS-01'",
        {},
        "DEMO-REWARDS-01 rewards program",
    )
    partner_id = _one(
        cursor,
        "SELECT partner_id FROM rewards_partner WHERE partner_code = 'DEMO-PARTNER-01'",
        {},
        "DEMO-PARTNER-01 rewards partner",
    )
    for row in rows:
        event_type = row["event_type"].lower()
        if event_type not in {"earn", "redeem"}:
            raise ValueError(f"Unsupported reward event_type: {event_type}")
        party_id = _one(
            cursor,
            "SELECT party_id FROM party WHERE external_ref = :ref",
            {"ref": row["source_party_ref"]},
            "rewards party",
        )
        cursor.execute(
            """
            MERGE INTO rewards_account t
            USING (SELECT :party_id party_id, :program_id program_id FROM dual) s
            ON (t.party_id = s.party_id AND t.program_id = s.program_id)
            WHEN NOT MATCHED THEN INSERT (party_id, program_id, enrolled_at, status)
            VALUES (s.party_id, s.program_id, SYSTIMESTAMP, 'ACTIVE')
            """,
            {"party_id": party_id, "program_id": program_id},
        )
        account_id = _one(
            cursor,
            "SELECT rewards_account_id FROM rewards_account WHERE party_id = :party_id AND program_id = :program_id",
            {"party_id": party_id, "program_id": program_id},
            "rewards account",
        )
        points = int(row["points"])
        delta = points if event_type == "earn" else -points
        occurred_at = _datetime(row["occurred_at"])
        cursor.execute(
            """
            MERGE INTO points_ledger t
            USING (SELECT :event_ref event_ref FROM dual) s
            ON (t.event_ref = s.event_ref)
            WHEN MATCHED THEN UPDATE SET t.rewards_account_id = :account_id,
                t.event_type = :event_type, t.points_delta = :points_delta, t.occurred_at = :occurred_at
            WHEN NOT MATCHED THEN INSERT
                (rewards_account_id, event_ref, event_type, points_delta, occurred_at)
            VALUES (:account_id, s.event_ref, :event_type, :points_delta, :occurred_at)
            """,
            {
                "event_ref": row["reward_event_ref"],
                "account_id": account_id,
                "event_type": event_type.upper(),
                "points_delta": delta,
                "occurred_at": occurred_at,
            },
        )
        if event_type == "redeem":
            cursor.execute(
                """
                MERGE INTO rewards_redemption t
                USING (SELECT :redemption_ref redemption_ref FROM dual) s
                ON (t.redemption_ref = s.redemption_ref)
                WHEN MATCHED THEN UPDATE SET t.rewards_account_id = :account_id,
                    t.partner_id = :partner_id, t.points_spent = :points_spent,
                    t.status = 'COMPLETED', t.redeemed_at = :redeemed_at
                WHEN NOT MATCHED THEN INSERT
                    (redemption_ref, rewards_account_id, partner_id, points_spent, status, redeemed_at)
                VALUES (s.redemption_ref, :account_id, :partner_id, :points_spent, 'COMPLETED', :redeemed_at)
                """,
                {
                    "redemption_ref": row["reward_event_ref"],
                    "account_id": account_id,
                    "partner_id": partner_id,
                    "points_spent": points,
                    "redeemed_at": occurred_at,
                },
            )


def _load_investments(cursor, rows: list[dict[str, str]]) -> set[tuple[int, date]]:
    snapshot_groups: set[tuple[int, date]] = set()
    for row in rows:
        portfolio_id = _one(
            cursor,
            """
            SELECT cp.portfolio_id FROM corporate_portfolio cp
            JOIN party p ON p.party_id = cp.owner_party_id
            WHERE cp.portfolio_ref = :portfolio_ref AND p.external_ref = :party_ref
            """,
            {"portfolio_ref": row["portfolio_ref"], "party_ref": row["source_party_ref"]},
            "portfolio owned by source party",
        )
        cursor.execute(
            """
            MERGE INTO investment_instrument t
            USING (SELECT :symbol instrument_symbol, :instrument_type instrument_type FROM dual) s
            ON (t.instrument_symbol = s.instrument_symbol AND t.instrument_type = s.instrument_type)
            WHEN NOT MATCHED THEN INSERT
                (instrument_symbol, instrument_type, issuer_name, currency_code)
            VALUES (s.instrument_symbol, s.instrument_type, 'Synthetic feed instrument', 'USD')
            """,
            {"symbol": row["instrument_symbol"], "instrument_type": row["instrument_type"]},
        )
        instrument_id = _one(
            cursor,
            """SELECT instrument_id FROM investment_instrument
               WHERE instrument_symbol = :symbol AND instrument_type = :instrument_type""",
            {"symbol": row["instrument_symbol"], "instrument_type": row["instrument_type"]},
            "investment instrument",
        )
        ordered_at = _datetime(row["occurred_at"])
        cursor.execute(
            """
            MERGE INTO trade_order t
            USING (SELECT :trade_ref trade_ref FROM dual) s
            ON (t.trade_ref = s.trade_ref)
            WHEN MATCHED THEN UPDATE SET t.portfolio_id = :portfolio_id,
                t.instrument_id = :instrument_id, t.side_code = :side_code,
                t.quantity = :quantity, t.order_status = 'FILLED', t.ordered_at = :ordered_at
            WHEN NOT MATCHED THEN INSERT
                (trade_ref, portfolio_id, instrument_id, side_code, quantity, order_status, ordered_at)
            VALUES (s.trade_ref, :portfolio_id, :instrument_id, :side_code, :quantity, 'FILLED', :ordered_at)
            """,
            {
                "trade_ref": row["trade_ref"],
                "portfolio_id": portfolio_id,
                "instrument_id": instrument_id,
                "side_code": row["side_code"],
                "quantity": Decimal(row["quantity"]),
                "ordered_at": ordered_at,
            },
        )
        order_id = _one(
            cursor,
            "SELECT order_id FROM trade_order WHERE trade_ref = :ref",
            {"ref": row["trade_ref"]},
            "trade order",
        )
        execution_ref = f"EXEC-{row['trade_ref']}"
        if len(execution_ref) > 100:
            execution_ref = f"EXEC-{hashlib.sha256(row['trade_ref'].encode()).hexdigest()[:32]}"
        cursor.execute(
            """
            MERGE INTO trade_execution t
            USING (SELECT :execution_ref execution_ref FROM dual) s
            ON (t.execution_ref = s.execution_ref)
            WHEN MATCHED THEN UPDATE SET t.order_id = :order_id,
                t.executed_quantity = :quantity, t.execution_price = :price, t.executed_at = :executed_at
            WHEN NOT MATCHED THEN INSERT
                (order_id, execution_ref, executed_quantity, execution_price, executed_at)
            VALUES (:order_id, s.execution_ref, :quantity, :price, :executed_at)
            """,
            {
                "execution_ref": execution_ref,
                "order_id": order_id,
                "quantity": Decimal(row["quantity"]),
                "price": Decimal(row["execution_price"]),
                "executed_at": ordered_at,
            },
        )
        snapshot_groups.add((portfolio_id, ordered_at.date()))
    return snapshot_groups


def _rebuild_investment_snapshots(cursor, groups: set[tuple[int, date]]) -> None:
    for portfolio_id, as_of_date in groups:
        cutoff = datetime.combine(as_of_date + timedelta(days=1), datetime.min.time())
        cursor.execute(
            """
            SELECT DISTINCT i.instrument_id, i.currency_code
            FROM trade_order o
            JOIN trade_execution e ON e.order_id = o.order_id
            JOIN investment_instrument i ON i.instrument_id = o.instrument_id
            WHERE o.portfolio_id = :portfolio_id AND e.executed_at < :cutoff
            """,
            {"portfolio_id": portfolio_id, "cutoff": cutoff},
        )
        instruments = cursor.fetchall()
        market_values: defaultdict[str, Decimal] = defaultdict(Decimal)
        for instrument_id, currency in instruments:
            cursor.execute(
                """
                SELECT NVL(SUM(CASE WHEN o.side_code = 'B' THEN e.executed_quantity
                                    ELSE -e.executed_quantity END), 0)
                FROM trade_order o JOIN trade_execution e ON e.order_id = o.order_id
                WHERE o.portfolio_id = :portfolio_id AND o.instrument_id = :instrument_id
                  AND e.executed_at < :cutoff
                """,
                {"portfolio_id": portfolio_id, "instrument_id": instrument_id, "cutoff": cutoff},
            )
            quantity = cursor.fetchone()[0]
            if quantity < 0:
                raise ValueError("Trades produce a negative portfolio position")
            if quantity == 0:
                continue
            cursor.execute(
                """
                MERGE INTO portfolio_position t
                USING (SELECT :portfolio_id portfolio_id, :instrument_id instrument_id,
                              :as_of_date as_of_date FROM dual) s
                ON (t.portfolio_id = s.portfolio_id AND t.instrument_id = s.instrument_id
                    AND t.as_of_date = s.as_of_date)
                WHEN MATCHED THEN UPDATE SET t.quantity = :quantity
                WHEN NOT MATCHED THEN INSERT (portfolio_id, instrument_id, as_of_date, quantity)
                VALUES (s.portfolio_id, s.instrument_id, s.as_of_date, :quantity)
                """,
                {
                    "portfolio_id": portfolio_id,
                    "instrument_id": instrument_id,
                    "as_of_date": as_of_date,
                    "quantity": quantity,
                },
            )
            cursor.execute(
                """
                SELECT e.execution_price FROM trade_order o
                JOIN trade_execution e ON e.order_id = o.order_id
                WHERE o.portfolio_id = :portfolio_id AND o.instrument_id = :instrument_id
                  AND e.executed_at < :cutoff
                ORDER BY e.executed_at DESC FETCH FIRST 1 ROWS ONLY
                """,
                {"portfolio_id": portfolio_id, "instrument_id": instrument_id, "cutoff": cutoff},
            )
            latest_price = cursor.fetchone()[0]
            market_values[currency] += Decimal(str(quantity)) * Decimal(str(latest_price))

        for currency, market_value in market_values.items():
            cursor.execute(
                """
                MERGE INTO valuation_snapshot t
                USING (SELECT :portfolio_id portfolio_id, :as_of_date as_of_date,
                              :currency currency_code FROM dual) s
                ON (t.portfolio_id = s.portfolio_id AND t.as_of_date = s.as_of_date
                    AND t.currency_code = s.currency_code)
                WHEN MATCHED THEN UPDATE SET t.market_value = :market_value
                WHEN NOT MATCHED THEN INSERT (portfolio_id, as_of_date, market_value, currency_code)
                VALUES (s.portfolio_id, s.as_of_date, :market_value, s.currency_code)
                """,
                {
                    "portfolio_id": portfolio_id,
                    "as_of_date": as_of_date,
                    "currency": currency,
                    "market_value": market_value.quantize(Decimal("0.01")),
                },
            )


def _reason_code(reason: str) -> str:
    normalized = reason.lower()
    if "amount" in normalized:
        return "INVALID_AMOUNT" if "valid decimal" in normalized else "NEGATIVE_AMOUNT"
    if "points" in normalized or "integer" in normalized:
        return "INVALID_POINTS" if "invalid literal" in normalized else "NEGATIVE_POINTS"
    if "quantity" in normalized:
        return "INVALID_QUANTITY" if "valid decimal" in normalized else "NEGATIVE_QUANTITY"
    if "price" in normalized:
        return "INVALID_PRICE" if "valid decimal" in normalized else "NONPOSITIVE_PRICE"
    return "VALIDATION_ERROR"


def _write_audit(cursor, domain: str, batch_id: str, input_rows: int,
                 accepted: list[dict[str, str]], rejected: list[dict[str, str]],
                 source_files: list[Path]) -> None:
    finished_at = datetime.now(timezone.utc).replace(tzinfo=None)
    status = "SUCCESS_WITH_REJECTS" if rejected else "SUCCESS"
    cursor.execute(
        """
        MERGE INTO etl_batch_run t USING (SELECT :batch_id batch_id FROM dual) s
        ON (t.batch_id = s.batch_id)
        WHEN MATCHED THEN UPDATE SET t.domain_code = :domain_code, t.run_status = :status,
            t.started_at = :finished_at, t.finished_at = :finished_at,
            t.input_rows = :input_rows, t.accepted_rows = :accepted_rows,
            t.rejected_rows = :rejected_rows, t.error_summary = NULL
        WHEN NOT MATCHED THEN INSERT
            (batch_id, domain_code, run_status, started_at, finished_at, input_rows, accepted_rows, rejected_rows)
        VALUES (s.batch_id, :domain_code, :status, :finished_at, :finished_at,
                :input_rows, :accepted_rows, :rejected_rows)
        """,
        {
            "batch_id": batch_id,
            "domain_code": domain,
            "status": status,
            "finished_at": finished_at,
            "input_rows": input_rows,
            "accepted_rows": len(accepted),
            "rejected_rows": len(rejected),
        },
    )
    for source in source_files:
        digest = hashlib.sha256(source.read_bytes()).hexdigest()
        with source.open(encoding="utf-8-sig") as handle:
            row_count = max(sum(1 for _ in handle) - 1, 0)
        cursor.execute(
            """
            MERGE INTO etl_batch_file t
            USING (SELECT :batch_id batch_id, :source_name source_name FROM dual) s
            ON (t.batch_id = s.batch_id AND t.source_name = s.source_name)
            WHEN MATCHED THEN UPDATE SET t.content_sha256 = :digest,
                t.row_count = :row_count, t.load_status = :load_status
            WHEN NOT MATCHED THEN INSERT
                (batch_id, source_name, content_sha256, row_count, load_status)
            VALUES (s.batch_id, s.source_name, :digest, :row_count, :load_status)
            """,
            {
                "batch_id": batch_id,
                "source_name": source.name,
                "digest": digest,
                "row_count": row_count,
                "load_status": "LOADED_WITH_REJECTS" if rejected else "LOADED",
            },
        )
    for row in rejected:
        cursor.execute(
            """
            MERGE INTO etl_reject t
            USING (SELECT :batch_id batch_id, :source_name source_name,
                          :row_number source_row_number FROM dual) s
            ON (t.batch_id = s.batch_id AND t.source_name = s.source_name
                AND t.source_row_number = s.source_row_number)
            WHEN MATCHED THEN UPDATE SET t.reason_code = :reason_code, t.created_at = :created_at
            WHEN NOT MATCHED THEN INSERT
                (batch_id, source_name, source_row_number, reason_code, created_at)
            VALUES (s.batch_id, s.source_name, s.source_row_number, :reason_code, :created_at)
            """,
            {
                "batch_id": batch_id,
                "source_name": row["_source_file"],
                "row_number": int(row["_source_line"]),
                "reason_code": _reason_code(row["reason"]),
                "created_at": finished_at,
            },
        )
    cursor.execute(
        """
        MERGE INTO etl_data_quality_result t
        USING (SELECT :batch_id batch_id, 'ROW_VALIDATION' rule_code FROM dual) s
        ON (t.batch_id = s.batch_id AND t.rule_code = s.rule_code)
        WHEN MATCHED THEN UPDATE SET t.result_status = :status, t.failed_rows = :failed_rows,
                                     t.checked_at = :checked_at
        WHEN NOT MATCHED THEN INSERT (batch_id, rule_code, result_status, failed_rows, checked_at)
        VALUES (s.batch_id, s.rule_code, :status, :failed_rows, :checked_at)
        """,
        {
            "batch_id": batch_id,
            "status": "PASSED_WITH_REJECTS" if rejected else "PASSED",
            "failed_rows": len(rejected),
            "checked_at": finished_at,
        },
    )
    event_column = {
        "retail_banking": "occurred_at",
        "credit_loans": "submitted_at",
        "rewards": "occurred_at",
        "corporate_investments": "occurred_at",
    }[domain]
    if accepted:
        watermark = max(_datetime(row[event_column]) for row in accepted).isoformat(timespec="seconds") + "Z"
        cursor.execute(
            """
            MERGE INTO etl_watermark t
            USING (SELECT :domain_code domain_code FROM dual) s
            ON (t.domain_code = s.domain_code)
            WHEN MATCHED THEN UPDATE SET t.watermark_value = :watermark, t.updated_at = :updated_at
            WHEN NOT MATCHED THEN INSERT (domain_code, watermark_value, updated_at)
            VALUES (s.domain_code, :watermark, :updated_at)
            """,
            {"domain_code": domain, "watermark": watermark, "updated_at": finished_at},
        )


def load_domain_to_oracle(
    domain: str,
    batch_id: str,
    input_rows: int,
    accepted: list[dict[str, str]],
    rejected: list[dict[str, str]],
    source_files: list[Path],
    settings: dict[str, str],
) -> None:
    connection = _connect(settings)
    cursor = connection.cursor()
    try:
        if domain == "retail_banking":
            _load_retail(cursor, accepted)
        elif domain == "credit_loans":
            _load_credit(cursor, accepted)
        elif domain == "rewards":
            _load_rewards(cursor, accepted)
        elif domain == "corporate_investments":
            groups = _load_investments(cursor, accepted)
            _rebuild_investment_snapshots(cursor, groups)
        _write_audit(cursor, domain, batch_id, input_rows, accepted, rejected, source_files)
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        cursor.close()
        connection.close()
