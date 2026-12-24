from __future__ import annotations

import json
import logging
import os
import threading
import time
from datetime import datetime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo

import requests

from backend.portfolio import PortfolioStore

from .risk_rules import (
    DAILY_LOSS_LIMIT_PCT,
    DEFAULT_STOP_LOSS_PCT,
    DEFAULT_TARGET_PCT,
    MAX_BUY_DAY_CHG_PCT,
    MAX_BUY_RSI,
    MAX_POSITION_WEIGHT,
    MIN_HOLD_MINUTES,
    REENTRY_COOLDOWN_MINUTES,
    build_trade_lesson,
    cash_reserve_pct,
    compute_daily_pnl_pct,
    fmt_signed_curr,
    minutes_since,
    recent_sell_cooldown_map,
)

logger = logging.getLogger("velox.agent.ai")

# Weighted rotation spreads traffic across 500-RPD Flash-Lite models and 20-RPD Flash models
GEMINI_MODELS = (
    "gemini-3.1-flash-lite",
    "gemini-3.5-flash-lite",
    "gemini-3.8-flash",
    "gemini-3.1-flash-lite",
    "gemini-3.5-flash-lite",
    "gemini-3.7-flash",
    "gemini-3.1-flash-lite",
    "gemini-3.5-flash-lite",
    "gemini-3.6-flash",
    "gemini-3.5-flash",
    "gemini-3-flash-preview",
    "gemini-2.5-flash-lite",
    "gemini-flash-lite-latest",
)
MIN_PROFIT_EXIT_PCT = 1.5  # Avoid micro-scalps after brokerage/STT/DP friction

_ROUTER_LOCK = threading.Lock()
_ROUTER_INDEX = 0
_MODEL_COOLDOWN_UNTIL: dict[str, float] = {}


def _seconds_until_pt_midnight() -> float:
    pt_now = datetime.now(ZoneInfo("America/Los_Angeles"))
    next_midnight = (pt_now + timedelta(days=1)).replace(
        hour=0, minute=2, second=0, microsecond=0
    )
    return max(300.0, (next_midnight - pt_now).total_seconds())


def _ordered_candidate_models() -> list[str]:
    """Return healthy models starting from round-robin cursor, excluding cooled-down models."""
    now = time.time()
    with _ROUTER_LOCK:
        global _ROUTER_INDEX
        start = _ROUTER_INDEX
        _ROUTER_INDEX = (_ROUTER_INDEX + 1) % len(GEMINI_MODELS)
        rotated = list(GEMINI_MODELS[start:]) + list(GEMINI_MODELS[:start])
        seen: set[str] = set()
        healthy: list[str] = []
        cooled: list[str] = []
        for m in rotated:
            if m in seen:
                continue
            seen.add(m)
            if _MODEL_COOLDOWN_UNTIL.get(m, 0.0) > now:
                cooled.append(m)
            else:
                healthy.append(m)
        return healthy if healthy else cooled


def _mark_model_cooldown(model: str, status_code: int, body_text: str = "") -> None:
    low = body_text.lower()
    if status_code in (400, 404):
        secs = 86400.0
    elif status_code == 429:
        if any(k in low for k in ("perday", "per_day", "requestsperday", "daily")):
            secs = _seconds_until_pt_midnight()
        else:
            secs = 75.0
    else:
        secs = 120.0
    with _ROUTER_LOCK:
        _MODEL_COOLDOWN_UNTIL[model] = time.time() + secs


def _build_gemini_prompt(
    research_items: list[dict[str, Any]],
    cash_balance: float,
    total_equity: float,
    positions: dict[str, Any],
    market: str = "IN",
    market_regime: dict[str, Any] | None = None,
    lessons: list[str] | None = None,
    daily_pnl_pct: float = 0.0,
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
            "ema_20": item.get("ema_20"),
            "ema_50": item.get("ema_50"),
            "sma_200": item.get("sma_200"),
            "vwap": item.get("vwap"),
            "above_vwap": item.get("above_vwap"),
            "rsi_14": item.get("rsi_14"),
            "mom_5d_pct": item.get("momentum_5d_pct"),
            "mom_20d_pct": item.get("momentum_20d_pct"),
            "volume_ratio": item.get("volume_ratio"),
            "liquid": item.get("liquid", True),
            "news_risk": item.get("news_risk", "NEUTRAL"),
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
        held_mins = minutes_since(pos.get("updated_at") or pos.get("date"))
        held_summary[sym] = {
            "qty": qty,
            "avg_buy": avg_buy,
            "current_price": cur_px,
            "unrealized_pnl": unr_pnl,
            "unrealized_pnl_pct": unr_pct,
            "position_status": "IN_PROFIT" if unr_pnl >= 0 else "IN_LOSS",
            "held_minutes": round(held_mins, 1) if held_mins is not None else None,
        }

    regime_txt = (
        f"{market_regime.get('index_name', 'Index')}={market_regime.get('regime', 'NEUTRAL')} "
        f"(px {market_regime.get('price')}, 20EMA {market_regime.get('ema_20')}, "
        f"50EMA {market_regime.get('ema_50')}, 200SMA {market_regime.get('sma_200')}, "
        f"day {market_regime.get('day_change_pct')}%)"
        if market_regime
        else "NEUTRAL"
    )
    reserve_pct = int(cash_reserve_pct(market_regime) * 100)
    is_micro = (total_equity < 5000.0) if is_us else (total_equity < 25000.0)
    max_single_cap = total_equity * (0.35 if is_micro else MAX_POSITION_WEIGHT)
    deployable_cash_est = max(0.0, cash_balance - total_equity * (reserve_pct / 100.0))
    max_afford_px = round(min(deployable_cash_est, max_single_cap), 2)
    lessons_block = (
        f"Recent Self-Review Lessons (do NOT repeat past mistakes): {json.dumps(lessons[:6])}\n"
        if lessons
        else ""
    )
    session_note = (
        f"Session: {market_status} ({price_source}). During EXTENDED_HOURS / PRE_MARKET, "
        "liquidity is thinner — be extra selective (<=10% allocation, max 1 buy)."
        if price_source == "EXTENDED_HOURS"
        else f"Session: {market_status} ({price_source})."
    )

    return (
        f"You are Velox AI, an institutional {mkt_label} portfolio manager running a disciplined simulation.\n"
        f"Cash: {curr}{cash_balance:,.2f} | Equity: {curr}{total_equity:,.2f} | Day P&L: {daily_pnl_pct:+.2f}% | "
        f"Max 1-Share Price Affordable: {curr}{max_afford_px:,.2f} | {session_note}\n"
        f"Market Regime: {regime_txt}\n"
        f"Current Open Positions (with live P&L): {json.dumps(held_summary)}\n"
        f"{lessons_block}"
        f"Live {mkt_label} Market Research Data:\n{json.dumps(compact_market, indent=2)}\n\n"
        "STRICT TRADING PLAYBOOK:\n"
        "1. Market Regime & Cash Buffer: Respect the benchmark regime. Keep >= "
        f"{reserve_pct}% cash buffer when setups are unclear or BEARISH.\n"
        "2. Trend + Momentum + VWAP + Volume + Liquidity: Prefer stocks with 20 EMA > 50 EMA and Price >= 200 SMA, "
        "RSI <= 70 (or oversold bounce < 35), high volume confirmation (volume_ratio >= 1.1), price >= VWAP intraday, "
        "liquid=true, and no HIGH_RISK negative news.\n"
        f"3. Position Sizing & Whole Shares: Only BUY stocks priced <= {curr}{max_afford_px:,.2f} so at least 1 whole share fits! "
        "Target 12-18% sizing (20% max, 35% max for 1 whole share on small accounts). Fixed -4.0% SL vs +8.5% target (1:2+ R:R).\n"
        "4. Profit/Loss Honesty & Anti-Churn (Brokerage/STT/DP fees apply): Always verify `position_status` and `unrealized_pnl_pct`. "
        "NEVER say locking in gains if `position_status` is `IN_LOSS`. Do NOT sell positions held < 90m unless hitting stop-loss, "
        "and avoid micro-scalping < 1.5% gains.\n"
        "5. Propose at most 2 high-conviction BUY decisions (or HOLD cash if unclear) and justified SELL exits.\n"
        "Return ONLY valid JSON matching this exact schema:\n"
        f'{{"decisions": [{{"ticker": "{sample_ticker}", "action": "BUY"|"SELL"|"HOLD", '
        '"allocation_pct": 14, "confidence": 78, "thesis": "2-sentence research rationale", '
        '"risk_note": "1-sentence key risk"}]}'
    )


def _call_gemini(prompt: str, api_key: str) -> tuple[list[dict[str, Any]], str]:
    last_error: Exception | None = None
    for model in _ordered_candidate_models():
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
            if resp.status_code in (400, 404, 429, 503):
                _mark_model_cooldown(model, resp.status_code, resp.text or "")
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
    market_regime: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Fundamental + technical + VWAP + sentiment fallback when Gemini is unavailable."""
    curr = "$" if str(market).upper() == "US" else "₹"
    regime = str((market_regime or {}).get("regime") or "NEUTRAL").upper()
    scored: list[tuple[float, dict[str, Any], str]] = []

    for item in research_items:
        price = float(item["price"])
        ema_20 = float(item.get("ema_20") or item.get("sma_20") or price)
        ema_50 = float(item.get("ema_50") or item.get("sma_50") or ema_20)
        sma_200 = float(item.get("sma_200") or ema_50)
        rsi = float(item.get("rsi_14") or 50.0)
        vol_ratio = float(item.get("volume_ratio") or 1.0)
        above_vwap = bool(item.get("above_vwap", True))
        news_risk = str(item.get("news_risk") or "NEUTRAL")
        pe = item.get("pe_ratio")

        score = 0.0
        notes: list[str] = []

        if ema_20 > ema_50 and price >= sma_200:
            score += 2.0
            notes.append("20EMA > 50EMA above 200SMA")
        elif price < sma_200 and ema_20 < ema_50:
            score -= 2.0
            notes.append("below 200SMA downtrend")

        if 38 <= rsi <= 65:
            score += 1.0
            notes.append(f"RSI {rsi}")
        elif rsi < 34 and price >= sma_200 * 0.96:
            score += 1.5
            notes.append(f"oversold bounce watch RSI {rsi}")
        elif rsi > 70:
            score -= 2.0
            notes.append(f"overbought RSI {rsi}")

        if vol_ratio >= 1.15:
            score += 1.0
            notes.append(f"volume {vol_ratio}x")
        if above_vwap:
            score += 0.5
            notes.append("above VWAP")

        if pe is not None and 0 < float(pe) < 28:
            score += 0.5
            notes.append(f"P/E {pe}")
        if news_risk == "POSITIVE":
            score += 1.0
            notes.append("positive news")
        elif news_risk == "HIGH_RISK":
            score -= 3.0
            notes.append("negative headline risk")
        elif news_risk == "CAUTION":
            score -= 1.0
            notes.append("caution news")

        summary = "; ".join(notes) if notes else f"neutral setup near {curr}{price}"
        scored.append((score, item, summary))

    scored.sort(key=lambda t: t[0], reverse=True)
    decisions: list[dict[str, Any]] = []
    buys_planned = 0
    min_buy_sc = 3.5 if regime == "BEARISH" else 2.5

    for sc, item, summary in scored:
        sym = item["symbol"]
        held = sym in positions
        if held and sc <= -1.5:
            decisions.append(
                {
                    "ticker": sym,
                    "action": "SELL",
                    "allocation_pct": 100,
                    "confidence": 78,
                    "thesis": f"Exiting {item['name']} on weakening setup ({summary}).",
                    "risk_note": "Could miss rebound if index reverses.",
                }
            )
        elif not held and sc >= min_buy_sc and buys_planned < (1 if regime == "BEARISH" else 2):
            buys_planned += 1
            decisions.append(
                {
                    "ticker": sym,
                    "action": "BUY",
                    "allocation_pct": 14,
                    "confidence": min(88, int(62 + sc * 6)),
                    "thesis": f"Entering {item['name']} ({item.get('sector')}) backed by {summary}.",
                    "risk_note": f"Fixed SL {curr}{round(float(item['price']) * 0.96, 2)} · Target {curr}{round(float(item['price']) * 1.085, 2)}.",
                }
            )
        else:
            decisions.append(
                {
                    "ticker": sym,
                    "action": "HOLD",
                    "allocation_pct": 0,
                    "confidence": 60,
                    "thesis": f"Holding {item['name']} ({summary}).",
                    "risk_note": "Waiting for stronger trend + volume confirmation.",
                }
            )
    return decisions


def run_ai_research_cycle(
    store: PortfolioStore,
    research_items: list[dict[str, Any]],
    api_key: str | None = None,
    market: str = "IN",
    market_regime: dict[str, Any] | None = None,
    lessons: list[str] | None = None,
) -> dict[str, Any]:
    """Run Gemini AI (or fallback) market research cycle enforcing all 13 institutional rules."""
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
    max_per_stock = total_equity * MAX_POSITION_WEIGHT
    reserve_pct = cash_reserve_pct(market_regime)
    min_cash_reserve = total_equity * reserve_pct
    daily_pnl_pct = compute_daily_pnl_pct(snapshot, quote_map, total_equity)
    daily_loss_halted = daily_pnl_pct <= DAILY_LOSS_LIMIT_PCT
    recent_sell_mins = recent_sell_cooldown_map(orders_history)
    regime_name = str((market_regime or {}).get("regime") or "NEUTRAL").upper()

    effective_key = (api_key or os.environ.get("GEMINI_API_KEY") or "").strip()
    engine_label = "Gemini 3 Flash AI"
    raw_decisions: list[dict[str, Any]] = []

    if effective_key:
        try:
            prompt = _build_gemini_prompt(
                research_items,
                cash,
                total_equity,
                positions,
                market=market,
                market_regime=market_regime,
                lessons=lessons,
                daily_pnl_pct=daily_pnl_pct,
            )
            raw_decisions, used_model = _call_gemini(prompt, effective_key)
            engine_label = f"Gemini AI ({used_model})"
        except Exception as exc:
            logger.warning("Gemini API call failed, using fallback researcher: %s", exc)
            engine_label = "Fallback Research Engine (Gemini unavailable)"
            raw_decisions = _fallback_research_decisions(
                research_items, positions, market=market, market_regime=market_regime
            )
    else:
        engine_label = "Fallback Research Engine (Add GEMINI_API_KEY for Gemini AI)"
        raw_decisions = _fallback_research_decisions(
            research_items, positions, market=market, market_regime=market_regime
        )

    raw_by_sym = {
        str(dec.get("ticker") or "").strip().upper(): dec
        for dec in raw_decisions
        if str(dec.get("ticker") or "").strip()
    }

    # Auto-enforce fixed stop-loss / 1:2 R:R take-profit on held positions even if AI skips them
    for sym, pos in positions.items():
        if sym in quote_map:
            px = float(quote_map[sym]["price"])
            avg = float(pos["avg_buy_price"])
            pct = ((px - avg) / avg) * 100 if avg > 0 else 0.0
            cur_action = str((raw_by_sym.get(sym) or {}).get("action") or "HOLD").upper()
            if pct <= DEFAULT_STOP_LOSS_PCT and cur_action != "SELL":
                raw_decisions.insert(
                    0,
                    {
                        "ticker": sym,
                        "action": "SELL",
                        "allocation_pct": 100,
                        "confidence": 95,
                        "thesis": f"Fixed {DEFAULT_STOP_LOSS_PCT}% stop-loss triggered ({pct:+.2f}%).",
                        "risk_note": "Capital preservation stop-loss.",
                    },
                )
            elif pct >= DEFAULT_TARGET_PCT and cur_action != "SELL":
                raw_decisions.insert(
                    0,
                    {
                        "ticker": sym,
                        "action": "SELL",
                        "allocation_pct": 100,
                        "confidence": 92,
                        "thesis": f"1:2+ R:R profit target reached ({pct:+.2f}% >= +{DEFAULT_TARGET_PCT}%).",
                        "risk_note": "Locking full target gain.",
                    },
                )

    executed_orders: list[dict[str, Any]] = []
    final_decisions: list[dict[str, Any]] = []
    processed_syms: set[str] = set()
    buys_executed = 0

    for dec in raw_decisions:
        sym = str(dec.get("ticker") or "").strip().upper()
        if sym not in quote_map or sym in processed_syms:
            continue
        processed_syms.add(sym)

        item = quote_map[sym]
        price = float(item["price"])
        action = str(dec.get("action") or "HOLD").upper()
        thesis = str(dec.get("thesis") or "No thesis provided.").strip()
        risk_note = str(dec.get("risk_note") or "").strip()
        confidence = int(dec.get("confidence") or 65)
        is_extended = str(item.get("price_source") or "") == "EXTENDED_HOURS"
        max_buys_allowed = 1 if (is_extended or regime_name == "BEARISH") else 2
        alloc_cap = 10.0 if is_extended else (14.0 if regime_name == "BEARISH" else 18.0)
        alloc_pct = min(alloc_cap, max(5.0, float(dec.get("allocation_pct") or 14.0))) / 100.0

        executed = False
        qty = 0
        charges = 0.0
        lesson: str | None = None
        stop_loss_px: float | None = None
        target_px: float | None = None

        if action == "SELL" and sym in positions:
            pos = positions[sym]
            held_qty = int(pos["quantity"])
            avg_buy = float(pos["avg_buy_price"])
            pnl_pct = ((price - avg_buy) / avg_buy) * 100 if avg_buy > 0 else 0.0
            held_mins = minutes_since(pos.get("updated_at") or pos.get("date"))
            sell_ratio = min(1.0, max(0.25, float(dec.get("allocation_pct") or 100) / 100.0))
            planned_qty = max(1, min(held_qty, int(round(held_qty * sell_ratio))))
            est_realized = (price - avg_buy) * planned_qty

            if (
                held_mins is not None
                and held_mins < MIN_HOLD_MINUTES
                and DEFAULT_STOP_LOSS_PCT < pnl_pct < 2.5
            ):
                action = "HOLD"
                thesis = (
                    f"[Anti-whipsaw hold · {held_mins:.0f}m < {MIN_HOLD_MINUTES}m min hold, "
                    f"P&L {pnl_pct:+.2f}%] {thesis}"
                )
            elif est_realized < 0 and pnl_pct > DEFAULT_STOP_LOSS_PCT and confidence < 85:
                action = "HOLD"
                thesis = (
                    f"[Holding within {DEFAULT_STOP_LOSS_PCT}% SL · P&L "
                    f"{fmt_signed_curr(curr, est_realized)} ({pnl_pct:+.2f}%)] {thesis}"
                )
            elif est_realized >= 0 and pnl_pct < MIN_PROFIT_EXIT_PCT and confidence < 85:
                action = "HOLD"
                thesis = (
                    f"[Holding toward +{DEFAULT_TARGET_PCT}% target · P&L "
                    f"{fmt_signed_curr(curr, est_realized)} ({pnl_pct:+.2f}%)] {thesis}"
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
                        apply_charges=True,
                    )
                    executed_orders.append(order)
                    cash = float(snapshot["cash_balance"])
                    positions = snapshot.get("positions", {})
                    qty = planned_qty
                    charges = float(order.get("charges") or 0.0)
                    executed = True
                    realized = float(order.get("realized_pnl") or est_realized)
                    outcome_tag = "PROFIT" if realized >= 0 else "LOSS"
                    if realized < 0 and any(
                        phrase in thesis.lower()
                        for phrase in ("locking in gain", "lock in gain", "taking profit", "take profit")
                    ):
                        thesis = f"Cutting losing position ({fmt_signed_curr(curr, realized)}, {pnl_pct:+.2f}%)."
                    lesson = build_trade_lesson(sym, curr, realized, pnl_pct, held_mins, item)
                    thesis = (
                        f"[EXIT {outcome_tag} {fmt_signed_curr(curr, realized)} / {pnl_pct:+.2f}% · "
                        f"Fee {curr}{charges:.2f}] {thesis}"
                    )
                except ValueError:
                    action = "HOLD"
                    qty = 0

        elif action == "BUY" and buys_executed < max_buys_allowed:
            rsi_val = float(item.get("rsi_14") or 50.0)
            day_chg = float(item.get("day_change_percent") or 0.0)
            ema_20 = float(item.get("ema_20") or item.get("sma_20") or price)
            ema_50 = float(item.get("ema_50") or item.get("sma_50") or ema_20)
            sma_200 = float(item.get("sma_200") or ema_50)
            vol_ratio = float(item.get("volume_ratio") or 1.0)
            is_liquid = bool(item.get("liquid", True))
            news_risk = str(item.get("news_risk") or "NEUTRAL")
            sold_ago = recent_sell_mins.get(sym)
            min_conf = 78 if (is_extended or regime_name == "BEARISH") else 68

            if daily_loss_halted:
                action = "HOLD"
                thesis = (
                    f"[Daily loss limit active ({daily_pnl_pct:+.2f}% <= {DAILY_LOSS_LIMIT_PCT}%)] {thesis}"
                )
            elif not is_liquid:
                action = "HOLD"
                thesis = f"[Liquidity filter · insufficient daily turnover] {thesis}"
            elif news_risk == "HIGH_RISK":
                action = "HOLD"
                thesis = f"[News risk filter · negative headline catalyst] {thesis}"
            elif sold_ago is not None and sold_ago < REENTRY_COOLDOWN_MINUTES:
                action = "HOLD"
                thesis = (
                    f"[Re-entry cooldown · sold {sold_ago:.0f}m ago < {REENTRY_COOLDOWN_MINUTES}m] {thesis}"
                )
            elif rsi_val > MAX_BUY_RSI or day_chg > MAX_BUY_DAY_CHG_PCT:
                action = "HOLD"
                thesis = (
                    f"[Momentum cap · RSI {rsi_val:.1f} (> {MAX_BUY_RSI}) or Day {day_chg:+.1f}%] {thesis}"
                )
            elif price < sma_200 and ema_20 < ema_50:
                action = "HOLD"
                thesis = (
                    f"[Trend filter · below 200SMA ({curr}{sma_200}) & 20EMA < 50EMA] {thesis}"
                )
            elif float(item.get("momentum_5d_pct") or 0.0) > 2.0 and vol_ratio < 0.70:
                action = "HOLD"
                thesis = (
                    f"[Volume confirmation missing · paced vol {vol_ratio}x < 0.70x] {thesis}"
                )
            elif confidence < min_conf:
                action = "HOLD"
                thesis = (
                    f"[Low conviction · conf {confidence}% < {min_conf}% ({regime_name})] {thesis}"
                )
            else:
                deployable_cash = max(0.0, cash - min_cash_reserve)
                existing_pos = positions.get(sym)
                current_val = int(existing_pos["quantity"]) * price if existing_pos else 0.0
                remaining_cap = max(0.0, max_per_stock - current_val)
                budget = min(deployable_cash, remaining_cap, total_equity * alloc_pct)
                qty = int(budget // price)
                is_micro = (total_equity < 5000.0) if is_us else (total_equity < 25000.0)
                if (
                    qty == 0
                    and is_micro
                    and not existing_pos
                    and price <= deployable_cash
                    and price <= total_equity * 0.35
                ):
                    qty = 1
                if qty >= 1:
                    try:
                        order, snapshot = store.execute_trade(
                            ticker=sym,
                            side="BUY",
                            quantity=qty,
                            price=price,
                            price_source=str(item.get("price_source") or "CLOSING_PRICE"),
                            market_status=str(item.get("market_status") or "CLOSED"),
                            apply_charges=True,
                        )
                        executed_orders.append(order)
                        cash = float(snapshot["cash_balance"])
                        positions = snapshot.get("positions", {})
                        buys_executed += 1
                        executed = True
                        charges = float(order.get("charges") or 0.0)
                        stop_loss_px = round(price * (1.0 + DEFAULT_STOP_LOSS_PCT / 100.0), 2)
                        target_px = round(price * (1.0 + DEFAULT_TARGET_PCT / 100.0), 2)
                        thesis = (
                            f"[SL {curr}{stop_loss_px} · Target {curr}{target_px} (1:2.1 R:R) · "
                            f"Fee {curr}{charges:.2f}] {thesis}"
                        )
                    except ValueError:
                        action = "HOLD"
                        qty = 0
                else:
                    action = "HOLD"
                    thesis = (
                        f"[Whole-share cap · 1 sh {curr}{price:.2f} > max budget {curr}{budget:.2f}] {thesis}"
                    )

        else:
            action = "HOLD"

        final_decisions.append(
            {
                "competitor": "ai",
                "ticker": sym,
                "action": action,
                "quantity": qty,
                "price": price,
                "charges": charges,
                "stop_loss_price": stop_loss_px,
                "target_price": target_px,
                "lesson": lesson,
                "confidence": confidence,
                "thesis": thesis,
                "risk_note": risk_note,
                "pe_ratio": item.get("pe_ratio"),
                "rsi_14": item.get("rsi_14"),
                "vwap": item.get("vwap"),
                "ema_20": item.get("ema_20"),
                "sma_200": item.get("sma_200"),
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
