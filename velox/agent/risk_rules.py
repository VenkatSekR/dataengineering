from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo

IST = timezone(timedelta(hours=5, minutes=30))
US_ET = ZoneInfo("America/New_York")

MAX_POSITION_WEIGHT = 0.20      # Max 20% of equity per stock (35% for micro accounts <= ₹25K / $500)
MICRO_POSITION_WEIGHT = 0.35
DEFAULT_STOP_LOSS_PCT = -4.0    # Fixed stop-loss in 3-5% range
DEFAULT_TARGET_PCT = 8.5        # >= 1:2 Risk-to-Reward target (+8.5% vs -4.0% SL)
DAILY_LOSS_LIMIT_PCT = -2.5     # Stop all new buys if day drawdown <= -2.5%
MIN_HOLD_MINUTES = 90           # Minimum hold time for noise zone exits
REENTRY_COOLDOWN_MINUTES = 60   # Cooldown after closing a ticker
MAX_BUY_RSI = 70.0              # Avoid overbought entries (> 70)
MAX_BUY_DAY_CHG_PCT = 6.5       # Avoid chasing parabolic intraday spikes

INTRADAY_STOP_LOSS_PCT = -1.5        # Tight Intraday MIS stop-loss
INTRADAY_TARGET_PCT = 3.2            # Intraday >= 1:2 R:R (+3.2% vs -1.5% SL)
INTRADAY_MIN_HOLD_MINUTES = 15       # Fast Intraday hold window
INTRADAY_REENTRY_COOLDOWN_MINUTES = 15


def is_micro_account(total_equity: float, market: str = "IN") -> bool:
    is_us = str(market).upper() == "US"
    return total_equity <= (500.0 if is_us else 25000.0)


def effective_position_weight(total_equity: float, market: str = "IN") -> float:
    return MICRO_POSITION_WEIGHT if is_micro_account(total_equity, market) else MAX_POSITION_WEIGHT


def calc_order_quantity(
    margin_budget: float,
    price: float,
    *,
    fractional: bool,
    leverage: float = 1.0,
    existing_pos: bool = False,
    deployable_cash: float = 0.0,
    total_equity: float = 0.0,
    is_micro: bool = False,
) -> float | int:
    """Compute share qty (fractional down to 0.001 for US, whole shares for IN NSE)."""
    if price <= 0 or margin_budget <= 0:
        return 0
    notional_budget = margin_budget * leverage
    if fractional:
        if notional_budget < 1.0:
            return 0
        raw_qty = round(notional_budget / price, 4)
        if raw_qty < 0.001:
            return 0
        return int(raw_qty) if abs(raw_qty - round(raw_qty)) < 1e-6 else raw_qty
    qty = int(notional_budget // price)
    if qty == 0 and is_micro and not existing_pos:
        one_share_margin = price / max(1.0, leverage)
        if one_share_margin <= deployable_cash and one_share_margin <= total_equity * 0.45:
            qty = 1
    return qty


def compute_total_equity_from_snapshot(
    snapshot: dict[str, Any],
    quote_map: dict[str, dict[str, Any]],
    default_leverage: float = 5.0,
) -> float:
    """Compute live total equity across cash, delivery holdings, and intraday margin+P&L."""
    cash = float(snapshot.get("cash_balance") or 0.0)
    delivery_mv = sum(
        float(pos["quantity"]) * float(quote_map.get(sym, {}).get("price", pos["avg_buy_price"]))
        for sym, pos in (snapshot.get("positions") or {}).items()
    )
    intraday_eq = 0.0
    for sym, pos in (snapshot.get("intraday_positions") or {}).items():
        qty = float(pos.get("quantity") or 0)
        avg = float(pos.get("avg_entry_price") or 0.0)
        lev = float(pos.get("leverage") or default_leverage)
        margin = float(pos.get("margin_blocked") or ((qty * avg) / lev))
        cur_px = float(quote_map.get(sym, {}).get("price", avg))
        pnl = (cur_px - avg) * qty if pos.get("direction", "LONG") == "LONG" else (avg - cur_px) * qty
        intraday_eq += margin + pnl
    return round(cash + delivery_mv + intraday_eq, 2)


def fmt_signed_curr(curr: str, amount: float) -> str:
    sign = "+" if amount >= 0 else "-"
    return f"{sign}{curr}{abs(amount):,.2f}"


def minutes_since(iso_ts: str | None) -> float | None:
    if not iso_ts:
        return None
    try:
        dt = datetime.fromisoformat(iso_ts)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=IST)
        return max(0.0, (datetime.now(IST) - dt.astimezone(IST)).total_seconds() / 60.0)
    except ValueError:
        return None


def compute_daily_pnl_pct(
    snapshot: dict[str, Any],
    quote_map: dict[str, dict[str, Any]],
    total_equity: float,
    market: str = "IN",
) -> float:
    """Compute today's realized + today-opened unrealized P&L % vs equity."""
    is_us = str(market).upper() == "US"
    tz = US_ET if is_us else IST
    today_str = datetime.now(tz).strftime("%Y-%m-%d")
    realized_today = 0.0
    for ord_item in snapshot.get("orders", []):
        ts = str(ord_item.get("timestamp") or "")
        if not ts or ord_item.get("realized_pnl") is None:
            continue
        try:
            dt = datetime.fromisoformat(ts)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=IST)
            if dt.astimezone(tz).strftime("%Y-%m-%d") == today_str:
                realized_today += float(ord_item["realized_pnl"])
        except ValueError:
            if ts.startswith(today_str):
                realized_today += float(ord_item["realized_pnl"])

    def _opened_today(iso_str: str | None) -> bool:
        if not iso_str:
            return False
        try:
            dt = datetime.fromisoformat(str(iso_str))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=IST)
            return dt.astimezone(tz).strftime("%Y-%m-%d") == today_str
        except ValueError:
            return str(iso_str).startswith(today_str)

    unrealized_today = 0.0
    for sym, pos in (snapshot.get("positions") or {}).items():
        if not _opened_today(pos.get("date") or pos.get("updated_at")):
            continue
        qty = float(pos.get("quantity") or 0)
        avg_buy = float(pos.get("avg_buy_price") or 0.0)
        cur_px = float(quote_map.get(sym, {}).get("price", avg_buy))
        unrealized_today += (cur_px - avg_buy) * qty
    for sym, pos in (snapshot.get("intraday_positions") or {}).items():
        qty = float(pos.get("quantity") or 0)
        avg_entry = float(pos.get("avg_entry_price") or 0.0)
        cur_px = float(quote_map.get(sym, {}).get("price", avg_entry))
        if pos.get("direction", "LONG") == "LONG":
            unrealized_today += (cur_px - avg_entry) * qty
        else:
            unrealized_today += (avg_entry - cur_px) * qty

    day_pnl = realized_today + unrealized_today
    base = max(max(1.0, total_equity * 0.25), total_equity - day_pnl)
    return round((day_pnl / base) * 100, 2)


def recent_sell_cooldown_map(orders_history: list[dict[str, Any]]) -> dict[str, float]:
    """Track minutes since each ticker was actually CLOSED (realized exit, Long or Short)."""
    recent: dict[str, float] = {}
    for ord_item in orders_history[:80]:
        if ord_item.get("realized_pnl") is not None:
            tkr = str(ord_item.get("ticker") or "").upper()
            if tkr and tkr not in recent:
                mins = minutes_since(ord_item.get("timestamp"))
                if mins is not None:
                    recent[tkr] = mins
    return recent


def cash_reserve_pct(market_regime: dict[str, Any] | None, is_micro: bool = False) -> float:
    """Hold larger cash buffer when setups/market regime are unclear or bearish."""
    regime = str((market_regime or {}).get("regime") or "NEUTRAL").upper()
    if regime == "BEARISH":
        return 0.18 if is_micro else 0.25
    if regime == "BULLISH":
        return 0.06 if is_micro else 0.10
    return 0.10 if is_micro else 0.15


def build_trade_lesson(
    symbol: str,
    curr: str,
    realized_pnl: float,
    pnl_pct: float,
    held_mins: float | None,
    item: dict[str, Any],
) -> str:
    """Generate a concise 1-line self-review lesson from a closed trade."""
    short = symbol.replace(".NS", "")
    rsi = item.get("rsi_14")
    above_vwap = item.get("above_vwap")
    hold_txt = f"{held_mins:.0f}m" if held_mins is not None else "session"
    if realized_pnl >= 0:
        vwap_note = "above VWAP" if above_vwap else "reclaimed key level"
        return (
            f"WIN {short} ({fmt_signed_curr(curr, realized_pnl)}, {pnl_pct:+.1f}% in {hold_txt}): "
            f"Trend setup worked ({vwap_note}, RSI {rsi}); let winners run toward 1:2+ R:R."
        )
    cause = []
    if rsi is not None and float(rsi) > 65:
        cause.append(f"high entry/exit RSI ({rsi})")
    if above_vwap is False:
        cause.append("below VWAP weakness")
    if item.get("news_risk") in ("CAUTION", "HIGH_RISK"):
        cause.append("negative headline overhang")
    reason = ", ".join(cause) if cause else "stopped out at risk limit"
    return (
        f"LOSS {short} ({fmt_signed_curr(curr, realized_pnl)}, {pnl_pct:+.1f}% in {hold_txt}): "
        f"Avoid forcing entries with {reason}; honor fixed SL and wait for volume + VWAP reclaim."
    )
