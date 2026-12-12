from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Callable


@dataclass(frozen=True)
class Domain:
    name: str
    required_columns: tuple[str, ...]
    normalize: Callable[[dict[str, str]], dict[str, str]]


def _strip_values(row: dict[str, str]) -> dict[str, str]:
    return {key.strip().lower(): (value or "").strip() for key, value in row.items()}


def _format_number(row: dict[str, str], column: str, places: int) -> str:
    try:
        value = Decimal(row[column])
    except (InvalidOperation, KeyError) as error:
        raise ValueError(f"{column} must be a valid decimal number") from error
    if not value.is_finite():
        raise ValueError(f"{column} must be a finite decimal number")
    return f"{value:.{places}f}"


def _retail(row: dict[str, str]) -> dict[str, str]:
    clean = _strip_values(row)
    clean["amount"] = _format_number(clean, "amount", 2)
    clean["currency"] = clean["currency"].upper()
    clean["entry_side"] = clean["entry_side"].upper()
    if clean["entry_side"] not in {"D", "C"}:
        raise ValueError("entry_side must be D or C")
    return clean


def _credit(row: dict[str, str]) -> dict[str, str]:
    clean = _strip_values(row)
    clean["requested_amount"] = _format_number(clean, "requested_amount", 2)
    clean["application_status"] = clean["application_status"].lower()
    return clean


def _rewards(row: dict[str, str]) -> dict[str, str]:
    clean = _strip_values(row)
    clean["points"] = str(int(clean["points"]))
    clean["event_type"] = clean["event_type"].lower()
    return clean


def _investments(row: dict[str, str]) -> dict[str, str]:
    clean = _strip_values(row)
    clean["quantity"] = _format_number(clean, "quantity", 6)
    clean["instrument_symbol"] = clean["instrument_symbol"].upper()
    clean["instrument_type"] = clean["instrument_type"].upper()
    clean["side_code"] = clean["side_code"].upper()
    if clean["side_code"] not in {"B", "S"}:
        raise ValueError("side_code must be B or S")
    clean["execution_price"] = _format_number(clean, "execution_price", 8)
    return clean


DOMAINS = {
    "retail_banking": Domain(
        "retail_banking",
        ("source_party_ref", "account_ref", "counterparty_account_ref", "transaction_ref", "entry_side", "amount", "currency", "occurred_at"),
        _retail,
    ),
    "credit_loans": Domain(
        "credit_loans",
        ("source_party_ref", "application_ref", "application_status", "requested_amount", "submitted_at"),
        _credit,
    ),
    "rewards": Domain(
        "rewards",
        ("source_party_ref", "reward_event_ref", "event_type", "points", "occurred_at"),
        _rewards,
    ),
    "corporate_investments": Domain(
        "corporate_investments",
        ("source_party_ref", "portfolio_ref", "instrument_symbol", "instrument_type", "side_code", "quantity", "execution_price", "trade_ref", "occurred_at"),
        _investments,
    ),
}
