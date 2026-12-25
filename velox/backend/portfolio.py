from __future__ import annotations

import json
import os
import threading
import uuid
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Any, Literal

IST = timezone(timedelta(hours=5, minutes=30))
DEFAULT_STARTING_BALANCE = 100000.0


def _now_ist_iso() -> str:
    return datetime.now(IST).isoformat(timespec="seconds")


def calculate_charge_breakdown(
    side: Literal["BUY", "SELL"],
    order_total: float,
    currency_symbol: str = "₹",
    product: Literal["DELIVERY", "INTRADAY"] = "DELIVERY",
) -> dict[str, float]:
    """Return itemized brokerage, STT/regulatory, exchange/SEBI, GST, stamp, and DP deductions."""
    empty = {
        "brokerage": 0.0,
        "stt": 0.0,
        "exchange_sebi": 0.0,
        "gst": 0.0,
        "stamp_duty": 0.0,
        "dp_charge": 0.0,
        "spread_cost": 0.0,
        "sec_taf": 0.0,
        "total": 0.0,
    }
    if order_total <= 0:
        return empty

    if currency_symbol == "$":
        spread_rate = 0.0002 if product == "INTRADAY" else 0.0003
        spread_cost = round(order_total * spread_rate, 2)
        sec_taf = round(max(0.02, order_total * 0.00003), 2) if (side == "SELL" and order_total >= 50) else 0.0
        total = round(spread_cost + sec_taf, 2)
        return {
            **empty,
            "spread_cost": spread_cost,
            "sec_taf": sec_taf,
            "total": total,
        }

    if product == "INTRADAY":
        brokerage = round(min(20.0, order_total * 0.0003), 2)
        stt = round((order_total * 0.00025) if side == "SELL" else 0.0, 2)
        exch_sebi = round(order_total * (0.0000297 + 0.000001), 2)
        gst = round((brokerage + exch_sebi) * 0.18, 2)
        stamp_duty = round((order_total * 0.00003) if side == "BUY" else 0.0, 2)
        total = round(brokerage + stt + exch_sebi + gst + stamp_duty, 2)
        return {
            **empty,
            "brokerage": brokerage,
            "stt": stt,
            "exchange_sebi": exch_sebi,
            "gst": gst,
            "stamp_duty": stamp_duty,
            "total": total,
        }

    # India NSE equity delivery charges (STT 0.1%, NSE txn, SEBI, Stamp on BUY, DP on SELL, GST)
    stt = round(order_total * 0.001, 2)
    exch_sebi = round(order_total * (0.0000297 + 0.000001), 2)
    gst = round(exch_sebi * 0.18, 2)
    stamp_duty = round((order_total * 0.00015) if side == "BUY" else 0.0, 2)
    dp_charge = 15.93 if (side == "SELL" and order_total >= 500) else 0.0
    total = round(stt + exch_sebi + gst + stamp_duty + dp_charge, 2)
    return {
        **empty,
        "stt": stt,
        "exchange_sebi": exch_sebi,
        "gst": gst,
        "stamp_duty": stamp_duty,
        "dp_charge": dp_charge,
        "total": total,
    }


def calculate_trade_charges(
    side: Literal["BUY", "SELL"],
    order_total: float,
    currency_symbol: str = "₹",
    product: Literal["DELIVERY", "INTRADAY"] = "DELIVERY",
) -> float:
    """Compute simulated brokerage, STT/regulatory fees, stamp duty, and DP charges."""
    return calculate_charge_breakdown(
        side=side,
        order_total=order_total,
        currency_symbol=currency_symbol,
        product=product,
    )["total"]


class PortfolioStore:
    """In-memory portfolio state synced atomically to local portfolio.json on writes."""

    def __init__(
        self,
        file_path: str | Path | None = None,
        currency_symbol: str = "₹",
    ) -> None:
        self._lock = threading.RLock()
        self._currency_symbol = currency_symbol
        self._path = Path(file_path) if file_path else Path(__file__).resolve().parent / "portfolio.json"
        self._data: dict[str, Any] = self._load_or_init()

    def _default_state(self, starting_balance: float = DEFAULT_STARTING_BALANCE) -> dict[str, Any]:
        balance = round(float(starting_balance), 2)
        return {
            "starting_balance": balance,
            "cash_balance": balance,
            "positions": {},
            "intraday_positions": {},
            "orders": [],
            "updated_at": _now_ist_iso(),
        }

    def _load_or_init(self) -> dict[str, Any]:
        if self._path.exists():
            try:
                raw = json.loads(self._path.read_text(encoding="utf-8"))
                if isinstance(raw, dict) and "cash_balance" in raw and "positions" in raw and "orders" in raw:
                    raw.setdefault("intraday_positions", {})
                    return raw
            except (json.JSONDecodeError, OSError):
                pass
        state = self._default_state()
        self._write_disk(state)
        return state

    def _write_disk(self, state: dict[str, Any]) -> None:
        tmp_path = self._path.with_suffix(".json.tmp")
        tmp_path.write_text(json.dumps(state, indent=2), encoding="utf-8")
        os.replace(tmp_path, self._path)

    def get_snapshot(self) -> dict[str, Any]:
        with self._lock:
            return json.loads(json.dumps(self._data))

    def intraday_leverage(self) -> float:
        return 4.0 if self._currency_symbol == "$" else 5.0

    def execute_trade(
        self,
        ticker: str,
        side: Literal["BUY", "SELL"],
        quantity: int,
        price: float,
        price_source: str = "LIVE_MARKET",
        market_status: str = "OPEN",
        apply_charges: bool = False,
        product: Literal["DELIVERY", "INTRADAY"] = "DELIVERY",
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        if quantity <= 0:
            raise ValueError("Quantity must be at least 1 share.")
        if price <= 0:
            raise ValueError("Invalid market price for order execution.")

        prod: Literal["DELIVERY", "INTRADAY"] = "INTRADAY" if str(product).upper() == "INTRADAY" else "DELIVERY"
        unit_price = round(float(price), 2)
        order_total = round(unit_price * quantity, 2)
        charges = (
            calculate_trade_charges(side, order_total, self._currency_symbol, product=prod)
            if apply_charges
            else 0.0
        )
        now = _now_ist_iso()

        with self._lock:
            cash = round(float(self._data["cash_balance"]), 2)
            positions: dict[str, Any] = self._data["positions"]
            intraday_positions: dict[str, Any] = self._data.setdefault("intraday_positions", {})
            orders: list[dict[str, Any]] = self._data["orders"]

            realized_pnl: float | None = None
            margin_used = order_total
            direction = "LONG"

            if prod == "INTRADAY":
                leverage = self.intraday_leverage()
                existing = intraday_positions.get(ticker)
                existing_dir = existing.get("direction") if existing else None

                is_opening = (
                    existing is None
                    or (existing_dir == "LONG" and side == "BUY")
                    or (existing_dir == "SHORT" and side == "SELL")
                )

                if is_opening:
                    direction = "LONG" if side == "BUY" else "SHORT"
                    margin_req = round(order_total / leverage, 2)
                    margin_used = margin_req
                    total_debit = round(margin_req + charges, 2)
                    if total_debit > cash + 1e-6:
                        raise ValueError(
                            f"Insufficient intraday margin: requires {self._currency_symbol}{margin_req:,.2f} "
                            f"(+{self._currency_symbol}{charges:,.2f} fee), available {self._currency_symbol}{cash:,.2f}."
                        )
                    self._data["cash_balance"] = round(max(0.0, cash - total_debit), 2)
                    if existing:
                        old_qty = int(existing["quantity"])
                        old_avg = float(existing["avg_entry_price"])
                        old_margin = float(existing["margin_blocked"])
                        new_qty = old_qty + quantity
                        existing["quantity"] = new_qty
                        existing["avg_entry_price"] = round(((old_qty * old_avg) + order_total) / new_qty, 2)
                        existing["margin_blocked"] = round(old_margin + margin_req, 2)
                        existing["updated_at"] = now
                    else:
                        intraday_positions[ticker] = {
                            "ticker": ticker,
                            "direction": direction,
                            "quantity": quantity,
                            "avg_entry_price": unit_price,
                            "margin_blocked": margin_req,
                            "leverage": leverage,
                            "date": now,
                            "updated_at": now,
                        }
                else:
                    held_qty = int(existing["quantity"])
                    if quantity > held_qty:
                        raise ValueError(
                            f"Cannot {side} {quantity} intraday shares while holding {held_qty} {existing_dir} "
                            f"shares of {ticker}. Close existing position first."
                        )
                    direction = str(existing_dir)
                    avg_entry = float(existing["avg_entry_price"])
                    total_margin = float(existing["margin_blocked"])
                    released_margin = (
                        round(total_margin * (quantity / held_qty), 2)
                        if quantity < held_qty
                        else total_margin
                    )
                    margin_used = round(released_margin, 2)
                    gross_pnl = (
                        (unit_price - avg_entry) * quantity
                        if direction == "LONG"
                        else (avg_entry - unit_price) * quantity
                    )
                    realized_pnl = round(gross_pnl - charges, 2)
                    self._data["cash_balance"] = round(max(0.0, cash + released_margin + realized_pnl), 2)
                    remaining_qty = held_qty - quantity
                    if remaining_qty == 0:
                        del intraday_positions[ticker]
                    else:
                        existing["quantity"] = remaining_qty
                        existing["margin_blocked"] = round(max(0.0, total_margin - released_margin), 2)
                        existing["updated_at"] = now

            elif side == "BUY":
                total_debit = round(order_total + charges, 2)
                if total_debit > cash + 1e-6:
                    raise ValueError(
                        f"Insufficient cash: order requires {self._currency_symbol}{total_debit:,.2f}, "
                        f"available {self._currency_symbol}{cash:,.2f}."
                    )
                new_cash = round(max(0.0, cash - total_debit), 2)
                existing = positions.get(ticker)
                if existing:
                    old_qty = int(existing["quantity"])
                    old_avg = float(existing["avg_buy_price"])
                    new_qty = old_qty + quantity
                    new_avg = round(((old_qty * old_avg) + order_total) / new_qty, 2)
                    existing["quantity"] = new_qty
                    existing["avg_buy_price"] = new_avg
                    existing["updated_at"] = now
                else:
                    positions[ticker] = {
                        "ticker": ticker,
                        "quantity": quantity,
                        "avg_buy_price": unit_price,
                        "date": now,
                        "updated_at": now,
                    }
                self._data["cash_balance"] = new_cash

            elif side == "SELL":
                existing = positions.get(ticker)
                held_qty = int(existing["quantity"]) if existing else 0
                if not existing or held_qty < quantity:
                    raise ValueError(
                        f"Insufficient holdings: cannot sell {quantity} shares of {ticker} (holding {held_qty})."
                    )
                avg_buy = float(existing["avg_buy_price"])
                realized_pnl = round(((unit_price - avg_buy) * quantity) - charges, 2)
                new_cash = round(max(0.0, cash + order_total - charges), 2)
                remaining_qty = held_qty - quantity

                if remaining_qty == 0:
                    del positions[ticker]
                else:
                    existing["quantity"] = remaining_qty
                    existing["updated_at"] = now

                self._data["cash_balance"] = new_cash
            else:
                raise ValueError(f"Unsupported trade side: {side}")

            order = {
                "id": f"ord_{uuid.uuid4().hex[:10]}",
                "ticker": ticker,
                "side": side,
                "product": prod,
                "direction": direction,
                "quantity": quantity,
                "price": unit_price,
                "total": order_total,
                "margin_used": round(margin_used, 2),
                "charges": charges,
                "realized_pnl": realized_pnl,
                "price_source": price_source,
                "market_status": market_status,
                "timestamp": now,
            }
            orders.insert(0, order)
            del orders[500:]
            self._data["updated_at"] = now
            self._write_disk(self._data)
            return order, json.loads(json.dumps(self._data))

    def square_off_intraday(
        self,
        price_map: dict[str, float],
        price_source: str = "EOD_SQUARE_OFF",
        market_status: str = "CLOSING",
        apply_charges: bool = True,
    ) -> list[dict[str, Any]]:
        """Atomically close all open Intraday (MIS) positions under lock."""
        closed_orders: list[dict[str, Any]] = []
        with self._lock:
            open_items = list(self._data.get("intraday_positions", {}).items())
            for ticker, pos in open_items:
                qty = int(pos.get("quantity") or 0)
                if qty <= 0:
                    continue
                direction = str(pos.get("direction", "LONG"))
                close_side: Literal["BUY", "SELL"] = "SELL" if direction == "LONG" else "BUY"
                px = float(price_map.get(ticker) or pos.get("avg_entry_price") or 0.0)
                if px <= 0:
                    continue
                try:
                    order, _ = self.execute_trade(
                        ticker=ticker,
                        side=close_side,
                        quantity=qty,
                        price=px,
                        price_source=price_source,
                        market_status=market_status,
                        apply_charges=apply_charges,
                        product="INTRADAY",
                    )
                    closed_orders.append(order)
                except ValueError:
                    continue
        return closed_orders

    def reset(self, starting_balance: float = DEFAULT_STARTING_BALANCE) -> dict[str, Any]:
        if starting_balance <= 0 or starting_balance > 1_000_000_000:
            raise ValueError(f"Starting balance must be between {self._currency_symbol}1 and {self._currency_symbol}1,000,000,000.")
        with self._lock:
            self._data = self._default_state(starting_balance)
            self._write_disk(self._data)
            return json.loads(json.dumps(self._data))
