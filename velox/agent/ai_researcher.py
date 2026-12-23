from __future__ import annotations

import json
import logging
import os
from datetime import datetime, timedelta, timezone
from typing import Any

import requests

from backend.portfolio import PortfolioStore

logger = logging.getLogger("velox.agent.ai")
IST = timezone(timedelta(hours=5, minutes=30))

GEMINI_MODELS = (
    "gemini-3-flash-preview",
    "gemini-3.1-flash-lite",
    "gemini-flash-latest",
    "gemini-flash-lite-latest",
)
MAX_AI_POSITION_WEIGHT = 0.22  # Max 22% of equity per stock
MIN_CASH_RESERVE_PCT = 0.10    # Keep at least 10% cash reserve
MIN_HOLD_MINUTES = 90          # Minimum hold time before non-stop-loss exit
REENTRY_COOLDOWN_MINUTES = 60  # Prevent buying back right after a sell
AI_STOP_LOSS_PCT = -2.5        # Always allow cutting real losers <= -2.5%
MIN_PROFIT_EXIT_PCT = 1.2      # Avoid tiny micro-profit churn (< +1.2%)
MAX_BUY_RSI = 73.0             # Avoid buying overbought spikes
MAX_BUY_DAY_CHG_PCT = 6.5      # Avoid chasing parabolic intraday spikes


def _fmt_signed_curr(curr: str, amount: float) -> str:
    sign = "+" if amount >= 0 else "-"
    return f"{sign}{curr}{abs(amount):,.2f}"


def _minutes_since(iso_ts: str | None) -> float | None:
    if not iso_ts:
        return None
    try:
        dt = datetime.fromisoformat(iso_ts)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=IST)
        return max(0.0, (datetime.now(IST) - dt.astimezone(IST)).total_seconds() / 60.0)
    except ValueError:
        return None


def _build_gemini_prompt(
    research_items: list[dict[str, Any]],
    cash_balance: float,
    total_equity: float,
    positions: dict[str, Any],
    market: str = "IN",
) -> str:
    is_us = str(market).upper() == "US"
    curr = "$" if is_us else "₹"
    mkt_label = "US Equities (NYSE/NASDAQ)" if is_us else "Indian NSE Equities"
    sample_ticker = "AAPL" if is_us else "RELIANCE.NS"
    price_map = {item["symbol"]: float(item["price"]) for item in research_items}
    price_source = str(research_items[0].get("price_source") or "LIVE_MARKET") if research_items else "LIVE_MARKET"
    market_status = str(research_items[0].get("market_status") or "OPEN") if research_items else "OPEN"

    compact_market = [
        {
            "symbol": item["symbol"],
            "name": item["name"],
            "sector": item.get("sector"),
            ("price_usd" if is_us else "price_inr"): item["price"],
            "day_change_pct": item.get("day_change_percent"),
            "sma_20": item.get("sma_20"),
            "sma_50": item.get("sma_50"),
            "rsi_14": item.get("rsi_14"),
            "mom_5d_pct": item.get("momentum_5d_pct"),
            "mom_20d_pct": item.get("momentum_20d_pct"),
            "volume_ratio": item.get("volume_ratio"),
            "pe_ratio": item.get("pe_ratio"),
            "high_52w": item.get("high_52w"),
            "low_52w": item.get("low_52w"),
            "headlines": item.get("headlines", [])[:3],
        }
        for item in research_items
    ]
    held_summary = {}
    for sym, pos in positions.items():
        qty = int(pos["quantity"])
        avg_buy = float(pos["avg_buy_price"])
        cur_px = price_map.get(sym, avg_buy)
        unr_pnl = round((cur_px - avg_buy) * qty, 2)
        unr_pct = round(((cur_px - avg_buy) / avg_buy) * 100, 2) if avg_buy > 0 else 0.0
        held_mins = _minutes_since(pos.get("updated_at") or pos.get("date"))
        held_summary[sym] = {
            "qty": qty,
            "avg_buy": avg_buy,
            "current_price": cur_px,
            "unrealized_pnl": unr_pnl,
            "unrealized_pnl_pct": unr_pct,
            "position_status": "IN_PROFIT" if unr_pnl >= 0 else "IN_LOSS",
            "held_minutes": round(held_mins, 1) if held_mins is not None else None,
        }

    session_note = (
        f"Session: {market_status} ({price_source}). During EXTENDED_HOURS / PRE_MARKET, "
        "liquidity is thinner — be extra selective and keep entries small (<=10% allocation, max 1 buy)."
        if price_source == "EXTENDED_HOURS"
        else f"Session: {market_status} ({price_source})."
    )

    return (
        f"You are Velox AI, a {mkt_label} research portfolio manager running a disciplined "
        "paper-trading simulation.\n"
        f"Available Cash: {curr}{cash_balance:,.2f} | Total Equity: {curr}{total_equity:,.2f} | {session_note}\n"
        f"Current Open Positions (with live P&L): {json.dumps(held_summary)}\n"
        f"Live {mkt_label} Market Research Data:\n{json.dumps(compact_market, indent=2)}\n\n"
        "STRICT DISCIPLINE RULES:\n"
        "1. Always check `position_status` and `unrealized_pnl_pct` before proposing any SELL. "
        "NEVER claim you are locking in gains or taking profit if `position_status` is `IN_LOSS` — "
        "explicitly state whether you are realizing a profit or cutting a loss.\n"
        "2. Avoid whipsaw churning: do NOT sell positions held under 90 minutes (`held_minutes < 90`) "
        "unless cutting a serious breakdown (`unrealized_pnl_pct <= -2.5`). Do not micro-scalp tiny <1% gains.\n"
        "3. Do NOT chase overbought spikes (`rsi_14 > 72` or `day_change_pct > +6%`), and keep >=10% cash reserve.\n"
        "4. Propose at most 2 BUY decisions (1 during EXTENDED_HOURS) and only high-conviction SELL exits.\n"
        "Return ONLY valid JSON matching this exact schema:\n"
        f'{{"decisions": [{{"ticker": "{sample_ticker}", "action": "BUY"|"SELL"|"HOLD", '
        '"allocation_pct": 12, "confidence": 78, "thesis": "2-sentence research rationale", '
        '"risk_note": "1-sentence key risk"}]}'
    )


def _call_gemini(prompt: str, api_key: str) -> tuple[list[dict[str, Any]], str]:
    last_error: Exception | None = None
    for model in GEMINI_MODELS:
        endpoint = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
        try:
            resp = requests.post(
                endpoint,
                headers={"x-goog-api-key": api_key},
                json={
                    "contents": [{"parts": [{"text": prompt}]}],
                    "generationConfig": {
                        "temperature": 0.25,
                        "responseMimeType": "application/json",
                    },
                },
                timeout=18,
            )
            if resp.status_code in (404, 429, 503):
                last_error = ValueError(f"{model} returned HTTP {resp.status_code}")
                continue
            resp.raise_for_status()
            data = resp.json()
            text = (
                data.get("candidates", [{}])[0]
                .get("content", {})
                .get("parts", [{}])[0]
                .get("text", "{}")
            )
            parsed = json.loads(text)
            decisions = parsed.get("decisions", [])
            if not isinstance(decisions, list):
                raise ValueError("Gemini returned invalid decisions format.")
            return decisions, model
        except Exception as exc:
            last_error = exc
            continue
    raise ValueError(f"All Gemini models unavailable ({last_error})")


def _fallback_research_decisions(
    research_items: list[dict[str, Any]],
    positions: dict[str, Any],
    market: str = "IN",
) -> list[dict[str, Any]]:
    """Fundamental + sentiment-keyword + momentum fallback when GEMINI_API_KEY is unset."""
    curr = "$" if str(market).upper() == "US" else "₹"
    positive_words = ("surge", "growth", "profit", "beat", "win", "expansion", "upgrade", "record", "rally")
    negative_words = ("drop", "loss", "miss", "downgrade", "probe", "lawsuit", "slump", "fall", "cut")

    scored: list[tuple[float, dict[str, Any], str]] = []
    for item in research_items:
        sym = item["symbol"]
        price = float(item["price"])
        sma_20 = float(item.get("sma_20") or price)
        rsi = float(item.get("rsi_14") or 50.0)
        pe = item.get("pe_ratio")
        mom_20d = float(item.get("momentum_20d_pct") or 0.0)
        headlines_text = " ".join(item.get("headlines", [])).lower()

        news_bias = sum(1 for w in positive_words if w in headlines_text) - sum(
            1 for w in negative_words if w in headlines_text
        )
        score = 0.0
        notes: list[str] = []

        if pe is not None and 0 < float(pe) < 28:
            score += 1.5
            notes.append(f"reasonable P/E ({pe})")
        elif pe is not None and float(pe) > 65:
            score -= 0.5
            notes.append(f"rich P/E ({pe})")

        if price > sma_20 and 38 <= rsi <= 65:
            score += 1.5
            notes.append(f"constructive trend above SMA20 with RSI {rsi}")
        elif rsi < 34:
            score += 1.5
            notes.append(f"deeply oversold RSI ({rsi})")
        elif rsi > 73:
            score -= 2.0
            notes.append(f"stretched RSI ({rsi})")

        if mom_20d > 2.0:
            score += 1.0
            notes.append(f"20D return {mom_20d:+.1f}%")
        elif mom_20d < -8.0:
            score -= 1.0

        if news_bias > 0:
            score += 1.0
            notes.append("positive headline tone")
        elif news_bias < 0:
            score -= 1.0
            notes.append("cautious headline tone")

        summary = "; ".join(notes) if notes else f"neutral setup near {curr}{price}"
        scored.append((score, item, summary))

    scored.sort(key=lambda t: t[0], reverse=True)
    decisions: list[dict[str, Any]] = []
    buys_planned = 0

    for sc, item, summary in scored:
        sym = item["symbol"]
        held = sym in positions
        if held and sc <= -1.0:
            decisions.append(
                {
                    "ticker": sym,
                    "action": "SELL",
                    "allocation_pct": 100,
                    "confidence": 72,
                    "thesis": f"Trimming {item['name']} on weakening research setup ({summary}).",
                    "risk_note": "Could miss a rebound if broader market sentiment turns.",
                }
            )
        elif not held and sc >= 2.5 and buys_planned < 2:
            buys_planned += 1
            decisions.append(
                {
                    "ticker": sym,
                    "action": "BUY",
                    "allocation_pct": 15,
                    "confidence": min(88, int(60 + sc * 7)),
                    "thesis": f"Accumulating {item['name']} ({item.get('sector')}) backed by {summary}.",
                    "risk_note": f"Monitor support near {curr}{item.get('support_20d')}.",
                }
            )
        else:
            decisions.append(
                {
                    "ticker": sym,
                    "action": "HOLD",
                    "allocation_pct": 0,
                    "confidence": 60,
                    "thesis": f"Holding stance on {item['name']} ({summary}).",
                    "risk_note": "Awaiting stronger fundamental/trend confirmation.",
                }
            )
    return decisions


def run_ai_research_cycle(
    store: PortfolioStore,
    research_items: list[dict[str, Any]],
    api_key: str | None = None,
    market: str = "IN",
) -> dict[str, Any]:
    """Run Gemini AI (or fallback) market research cycle with anti-whipsaw & P&L guardrails."""
    is_us = str(market).upper() == "US"
    curr = "$" if is_us else "₹"
    snapshot = store.get_snapshot()
    cash = float(snapshot["cash_balance"])
    positions = snapshot.get("positions", {})
    orders_history = snapshot.get("orders", [])
    quote_map = {item["symbol"]: item for item in research_items}

    market_val = sum(
        int(pos["quantity"]) * float(quote_map.get(sym, {}).get("price", pos["avg_buy_price"]))
        for sym, pos in positions.items()
    )
    total_equity = cash + market_val
    max_per_stock = total_equity * MAX_AI_POSITION_WEIGHT
    min_cash_reserve = total_equity * MIN_CASH_RESERVE_PCT

    # Track recent SELL timestamps per ticker for re-entry cooldown
    recent_sell_mins: dict[str, float] = {}
    for ord_item in orders_history[:40]:
        if ord_item.get("side") == "SELL":
            tkr = str(ord_item.get("ticker") or "").upper()
            if tkr and tkr not in recent_sell_mins:
                mins = _minutes_since(ord_item.get("timestamp"))
                if mins is not None:
                    recent_sell_mins[tkr] = mins

    effective_key = (api_key or os.environ.get("GEMINI_API_KEY") or "").strip()
    engine_label = "Gemini 3 Flash AI"
    raw_decisions: list[dict[str, Any]] = []

    if effective_key:
        try:
            prompt = _build_gemini_prompt(
                research_items, cash, total_equity, positions, market=market
            )
            raw_decisions, used_model = _call_gemini(prompt, effective_key)
            engine_label = f"Gemini AI ({used_model})"
        except Exception as exc:
            logger.warning("Gemini API call failed, using fallback researcher: %s", exc)
            engine_label = "Fallback Research Engine (Gemini unavailable)"
            raw_decisions = _fallback_research_decisions(research_items, positions, market=market)
    else:
        engine_label = "Fallback Research Engine (Add GEMINI_API_KEY for Gemini AI)"
        raw_decisions = _fallback_research_decisions(research_items, positions, market=market)

    executed_orders: list[dict[str, Any]] = []
    final_decisions: list[dict[str, Any]] = []
    buys_executed = 0

    for dec in raw_decisions:
        sym = str(dec.get("ticker") or "").strip().upper()
        if sym not in quote_map:
            continue
        item = quote_map[sym]
        price = float(item["price"])
        action = str(dec.get("action") or "HOLD").upper()
        thesis = str(dec.get("thesis") or "No thesis provided.").strip()
        risk_note = str(dec.get("risk_note") or "").strip()
        confidence = int(dec.get("confidence") or 65)
        is_extended = str(item.get("price_source") or "") == "EXTENDED_HOURS"
        max_buys_allowed = 1 if is_extended else 2
        alloc_cap = 10.0 if is_extended else 22.0
        alloc_pct = min(alloc_cap, max(5.0, float(dec.get("allocation_pct") or 14.0))) / 100.0

        executed = False
        qty = 0

        if action == "SELL" and sym in positions:
            pos = positions[sym]
            held_qty = int(pos["quantity"])
            avg_buy = float(pos["avg_buy_price"])
            pnl_pct = ((price - avg_buy) / avg_buy) * 100 if avg_buy > 0 else 0.0
            held_mins = _minutes_since(pos.get("updated_at") or pos.get("date"))
            sell_ratio = min(1.0, max(0.25, float(dec.get("allocation_pct") or 100) / 100.0))
            planned_qty = max(1, min(held_qty, int(round(held_qty * sell_ratio))))
            est_realized = (price - avg_buy) * planned_qty

            # Guard 1: Anti-whipsaw minimum hold time for noise zone (-2.5% .. +2.5%)
            if (
                held_mins is not None
                and held_mins < MIN_HOLD_MINUTES
                and AI_STOP_LOSS_PCT < pnl_pct < 2.5
            ):
                action = "HOLD"
                thesis = (
                    f"[Anti-whipsaw hold · {held_mins:.0f}m < {MIN_HOLD_MINUTES}m min hold, "
                    f"P&L {pnl_pct:+.2f}%] {thesis}"
                )
            # Guard 2: Don't panic-sell tiny <2.5% red noise dips unless thesis is high-conviction breakdown
            elif est_realized < 0 and pnl_pct > AI_STOP_LOSS_PCT and confidence < 85:
                action = "HOLD"
                thesis = (
                    f"[Holding minor drawdown · P&L {_fmt_signed_curr(curr, est_realized)} "
                    f"({pnl_pct:+.2f}%)] {thesis}"
                )
            # Guard 3: Don't micro-scalp tiny <1.2% gains
            elif est_realized >= 0 and pnl_pct < MIN_PROFIT_EXIT_PCT and confidence < 85:
                action = "HOLD"
                thesis = (
                    f"[Holding small gain · P&L {_fmt_signed_curr(curr, est_realized)} "
                    f"({pnl_pct:+.2f}%)] {thesis}"
                )
            else:
                try:
                    order, snapshot = store.execute_trade(
                        ticker=sym,
                        side="SELL",
                        quantity=planned_qty,
                        price=price,
                        price_source=str(item.get("price_source") or "CLOSING_PRICE"),
                        market_status=str(item.get("market_status") or "CLOSED"),
                    )
                    executed_orders.append(order)
                    cash = float(snapshot["cash_balance"])
                    positions = snapshot.get("positions", {})
                    qty = planned_qty
                    executed = True
                    realized = float(order.get("realized_pnl") or est_realized)
                    outcome_tag = "PROFIT" if realized >= 0 else "LOSS"
                    if realized < 0 and any(
                        phrase in thesis.lower()
                        for phrase in ("locking in gain", "lock in gain", "taking profit", "take profit")
                    ):
                        thesis = f"Cutting losing position ({_fmt_signed_curr(curr, realized)}, {pnl_pct:+.2f}%)."
                    thesis = (
                        f"[EXIT {outcome_tag} {_fmt_signed_curr(curr, realized)} / {pnl_pct:+.2f}%] "
                        f"{thesis}"
                    )
                except ValueError:
                    action = "HOLD"
                    qty = 0

        elif action == "BUY" and buys_executed < max_buys_allowed:
            rsi_val = float(item.get("rsi_14") or 50.0)
            day_chg = float(item.get("day_change_percent") or 0.0)
            sold_ago = recent_sell_mins.get(sym)
            min_conf = 78 if is_extended else 68

            if sold_ago is not None and sold_ago < REENTRY_COOLDOWN_MINUTES:
                action = "HOLD"
                thesis = (
                    f"[Re-entry cooldown · sold {sold_ago:.0f}m ago < {REENTRY_COOLDOWN_MINUTES}m] {thesis}"
                )
            elif rsi_val > MAX_BUY_RSI or day_chg > MAX_BUY_DAY_CHG_PCT:
                action = "HOLD"
                thesis = (
                    f"[Chasing blocked · RSI {rsi_val:.1f}, Day {day_chg:+.1f}%] {thesis}"
                )
            elif confidence < min_conf:
                action = "HOLD"
                thesis = (
                    f"[Low conviction for {'extended hours' if is_extended else 'entry'} · "
                    f"conf {confidence}% < {min_conf}%] {thesis}"
                )
            else:
                deployable_cash = max(0.0, cash - min_cash_reserve)
                existing_pos = positions.get(sym)
                current_val = int(existing_pos["quantity"]) * price if existing_pos else 0.0
                remaining_cap = max(0.0, max_per_stock - current_val)
                budget = min(deployable_cash, remaining_cap, total_equity * alloc_pct)
                qty = int(budget // price)
                if qty >= 1:
                    try:
                        order, snapshot = store.execute_trade(
                            ticker=sym,
                            side="BUY",
                            quantity=qty,
                            price=price,
                            price_source=str(item.get("price_source") or "CLOSING_PRICE"),
                            market_status=str(item.get("market_status") or "CLOSED"),
                        )
                        executed_orders.append(order)
                        cash = float(snapshot["cash_balance"])
                        positions = snapshot.get("positions", {})
                        buys_executed += 1
                        executed = True
                    except ValueError:
                        action = "HOLD"
                        qty = 0
                else:
                    action = "HOLD"

        else:
            action = "HOLD"

        final_decisions.append(
            {
                "competitor": "ai",
                "ticker": sym,
                "action": action,
                "quantity": qty,
                "price": price,
                "confidence": confidence,
                "thesis": thesis,
                "risk_note": risk_note,
                "pe_ratio": item.get("pe_ratio"),
                "rsi_14": item.get("rsi_14"),
                "headlines": item.get("headlines", [])[:2],
                "executed": executed,
            }
        )

    return {
        "competitor": "ai",
        "engine": engine_label,
        "decisions": final_decisions,
        "orders": executed_orders,
    }
