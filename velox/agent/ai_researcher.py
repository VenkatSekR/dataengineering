from __future__ import annotations

import json
import logging
import os
import threading
import time
from datetime import datetime, timedelta
from typing import Any, Literal
from zoneinfo import ZoneInfo

import requests

from backend.portfolio import PortfolioStore
from backend.telemetry import telemetry_store

from .risk_rules import (
    DAILY_LOSS_LIMIT_PCT,
    DEFAULT_STOP_LOSS_PCT,
    DEFAULT_TARGET_PCT,
    INTRADAY_MIN_HOLD_MINUTES,
    INTRADAY_REENTRY_COOLDOWN_MINUTES,
    INTRADAY_STOP_LOSS_PCT,
    INTRADAY_TARGET_PCT,
    MAX_BUY_DAY_CHG_PCT,
    MAX_BUY_RSI,
    MIN_HOLD_MINUTES,
    REENTRY_COOLDOWN_MINUTES,
    build_trade_lesson,
    calc_order_quantity,
    cash_reserve_pct,
    compute_daily_pnl_pct,
    compute_total_equity_from_snapshot,
    effective_position_weight,
    fmt_signed_curr,
    is_micro_account,
    minutes_since,
    recent_sell_cooldown_map,
)

logger = logging.getLogger("velox.agent.ai")

# Weighted rotation spreads traffic across working 500-RPD Flash-Lite models and healthy Flash models
GEMINI_MODELS = (
    "gemini-3.1-flash-lite",
    "gemini-flash-lite-latest",
    "gemini-3.5-flash-lite",
    "gemini-3.1-flash-lite",
    "gemini-flash-lite-latest",
    "gemini-3.5-flash-lite",
    "gemini-3.6-flash",
    "gemini-3-flash-preview",
    "gemini-2.5-flash",
)
MIN_PROFIT_EXIT_PCT = 1.5  # Avoid micro-scalps after brokerage/STT/DP friction

_ROUTER_LOCK = threading.Lock()
_ROUTER_INDEX = 0
_MODEL_COOLDOWN_UNTIL: dict[str, float] = {}
_DEAD_MODELS: set[str] = set()


def _seconds_until_pt_midnight() -> float:
    pt_now = datetime.now(ZoneInfo("America/Los_Angeles"))
    next_midnight = (pt_now + timedelta(days=1)).replace(
        hour=0, minute=2, second=0, microsecond=0
    )
    return max(300.0, (next_midnight - pt_now).total_seconds())


def _ordered_candidate_models() -> list[str]:
    """Return healthy models starting from round-robin cursor, never retrying 400/404 dead models."""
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
            if m in seen or m in _DEAD_MODELS:
                continue
            seen.add(m)
            if _MODEL_COOLDOWN_UNTIL.get(m, 0.0) > now:
                cooled.append(m)
            else:
                healthy.append(m)
        if healthy:
            return healthy
        if cooled:
            return cooled
        return list(dict.fromkeys(GEMINI_MODELS))


def _mark_model_cooldown(model: str, status_code: int | None, body_text: str = "") -> None:
    low = body_text.lower()
    with _ROUTER_LOCK:
        if status_code in (400, 404):
            _DEAD_MODELS.add(model)
            _MODEL_COOLDOWN_UNTIL[model] = time.time() + 86400.0
            return
        if status_code == 429:
            secs = (
                _seconds_until_pt_midnight()
                if any(k in low for k in ("perday", "per_day", "requestsperday", "daily"))
                else 75.0
            )
        elif status_code in (500, 502, 503, 504):
            secs = 180.0
        else:
            secs = 120.0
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
    trading_style: Literal["SWING", "INTRADAY"] = "SWING",
) -> str:
    is_us = str(market).upper() == "US"
    is_intraday = str(trading_style).upper() == "INTRADAY"
    lev = 4.0 if is_us else 5.0
    curr = "$" if is_us else "₹"
    mkt_label = "US Equities (NYSE/NASDAQ)" if is_us else "Indian NSE Equities"
    sample_ticker = "AAPL" if is_us else "RELIANCE.NS"
    price_map = {item["symbol"]: float(item["price"]) for item in research_items}
    price_source = str(research_items[0].get("price_source") or "LIVE_MARKET") if research_items else "LIVE_MARKET"
    market_status = str(research_items[0].get("market_status") or "OPEN") if research_items else "OPEN"

    compact_market = []
    for item in research_items:
        px = float(item["price"])
        rsi_v = float(item.get("rsi_14") or 50.0)
        d_chg = float(item.get("day_change_percent") or 0.0)
        e20 = float(item.get("ema_20") or item.get("sma_20") or px)
        e50 = float(item.get("ema_50") or item.get("sma_50") or e20)
        s200 = float(item.get("sma_200") or e50)
        abv_vwap = bool(item.get("above_vwap", True))
        vol_r = float(item.get("volume_ratio") or 1.0)
        mom5 = float(item.get("momentum_5d_pct") or 0.0)
        liq = bool(item.get("liquid", True))
        n_risk = str(item.get("news_risk") or "NEUTRAL")

        buy_ok = (
            liq
            and n_risk != "HIGH_RISK"
            and rsi_v <= MAX_BUY_RSI
            and d_chg <= MAX_BUY_DAY_CHG_PCT
            and not (mom5 > 2.0 and vol_r < 0.70)
            and (is_intraday or px >= s200 or e20 >= e50)
        )
        short_ok = is_intraday and liq and (not abv_vwap) and (rsi_v >= 30.0)
        compact_market.append(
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
                "above_vwap": abv_vwap,
                "rsi_14": item.get("rsi_14"),
                "mom_5d_pct": item.get("momentum_5d_pct"),
                "mom_20d_pct": item.get("momentum_20d_pct"),
                "volume_ratio": item.get("volume_ratio"),
                "liquid": liq,
                "news_risk": n_risk,
                "buy_eligible": buy_ok,
                "short_eligible": short_ok,
                "pe_ratio": item.get("pe_ratio"),
                "high_52w": item.get("high_52w"),
                "low_52w": item.get("low_52w"),
                "headlines": item.get("headlines", [])[:3],
            }
        )
    held_summary = {}
    for sym, pos in positions.items():
        qty = float(pos["quantity"])
        if is_intraday:
            avg_buy = float(pos.get("avg_entry_price") or pos.get("avg_buy_price") or 0.0)
            direction = str(pos.get("direction", "LONG"))
            cur_px = price_map.get(sym, avg_buy)
            unr_pnl = round(
                ((cur_px - avg_buy) * qty) if direction == "LONG" else ((avg_buy - cur_px) * qty),
                2,
            )
            unr_pct = (
                round((((cur_px - avg_buy) / avg_buy) if direction == "LONG" else ((avg_buy - cur_px) / avg_buy)) * 100, 2)
                if avg_buy > 0
                else 0.0
            )
        else:
            avg_buy = float(pos["avg_buy_price"])
            direction = "LONG"
            cur_px = price_map.get(sym, avg_buy)
            unr_pnl = round((cur_px - avg_buy) * qty, 2)
            unr_pct = round(((cur_px - avg_buy) / avg_buy) * 100, 2) if avg_buy > 0 else 0.0
        held_mins = minutes_since(pos.get("updated_at") or pos.get("date"))
        held_summary[sym] = {
            "qty": qty,
            "direction": direction,
            "avg_price": avg_buy,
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
    is_micro = is_micro_account(total_equity, market)
    reserve_pct = int(cash_reserve_pct(market_regime, is_micro=is_micro) * 100)
    pos_weight = effective_position_weight(total_equity, market)
    max_single_cap = total_equity * (0.45 if (is_micro and is_intraday) else pos_weight)
    deployable_cash_est = max(0.0, cash_balance - total_equity * (reserve_pct / 100.0))
    max_afford_px = round(min(deployable_cash_est, max_single_cap) * (lev if is_intraday else 1.0), 2)
    cash_pct = round((cash_balance / total_equity) * 100, 1) if total_equity > 0 else 100.0
    lessons_block = (
        f"Recent Self-Review Lessons (do NOT repeat past mistakes): {json.dumps(lessons[:6])}\n"
        if lessons
        else ""
    )
    session_note = (
        f"Session: {market_status} ({price_source}). During EXTENDED_HOURS / PRE_MARKET, "
        "liquidity is thinner — be extra selective (<=14% allocation, max 1-2 trades)."
        if price_source == "EXTENDED_HOURS"
        else f"Session: {market_status} ({price_source})."
    )

    if is_us:
        sizing_line = (
            "Fractional US shares (>= 0.001 sh, min $1 order) are ENABLED — ALL US tickers fit regardless of share price! "
            f"Target {'20-32%' if is_micro else '14-20%'} per stock."
        )
    else:
        sizing_line = (
            f"Whole-share NSE sizing: target stocks priced <= {curr}{max_afford_px:,.2f} notional so >= 1 whole share fits! "
            f"Target {'22-35%' if is_micro else '14-20%'} margin/capital per stock."
        )

    deploy_directive = (
        f"IMPORTANT CAPITAL UTILIZATION: You currently have {cash_pct:.1f}% idle cash ({curr}{cash_balance:,.2f}) "
        f"and {len(held_summary)} open position(s). Actively scan ALL unheld tickers in the research list and propose "
        "up to 2-3 high-probability BUY or Intraday MIS SHORT trades alongside reviewing held positions — do NOT only return HOLD for held stocks!"
        if cash_pct > max(35.0, reserve_pct + 15.0)
        else "5. Propose up to 2 high-conviction entries and justified exits."
    )

    style_rules = (
        f"PRODUCT MODE: INTRADAY MIS ({lev:.0f}x leverage, both LONG & SHORT allowed, auto square-off before close, ₹0 DP fee).\n"
        f"- BUY opens a leveraged LONG (above VWAP, strong 20EMA>50EMA or oversold bounce) OR covers an open SHORT.\n"
        f"- SELL opens a leveraged SHORT (below VWAP, 20EMA<50EMA, bearish momentum) OR closes an open LONG.\n"
        f"- {sizing_line}\n"
        f"- Tight Risk: -{abs(INTRADAY_STOP_LOSS_PCT)}% SL vs +{INTRADAY_TARGET_PCT}% target (1:2.1+ R:R), "
        f"minimum {INTRADAY_MIN_HOLD_MINUTES}m hold unless SL hits."
        if is_intraday
        else (
            f"3. Position Sizing: {sizing_line} Fixed -4.0% SL vs +8.5% target (1:2+ R:R).\n"
            "4. Profit/Loss Honesty & Anti-Churn (Brokerage/STT/DP fees apply): Always verify `position_status` and `unrealized_pnl_pct`. "
            "NEVER say locking in gains if `position_status` is `IN_LOSS`. Do NOT sell positions held < 90m unless hitting stop-loss, "
            "and avoid micro-scalping < 1.5% gains."
        )
    )

    return (
        f"You are Velox AI, an institutional {mkt_label} portfolio manager optimizing risk-adjusted growth.\n"
        f"Cash: {curr}{cash_balance:,.2f} ({cash_pct:.1f}% idle) | Equity: {curr}{total_equity:,.2f} | Day P&L: {daily_pnl_pct:+.2f}% | "
        f"Max 1-Order Notional: {curr}{max_afford_px:,.2f} | {session_note}\n"
        f"Market Regime: {regime_txt}\n"
        f"Current Open Positions (with live P&L): {json.dumps(held_summary)}\n"
        f"{lessons_block}"
        f"Live {mkt_label} Market Research Data:\n{json.dumps(compact_market, indent=2)}\n\n"
        "STRICT TRADING PLAYBOOK:\n"
        "1. Market Regime & Cash Buffer: Respect the benchmark regime. Keep >= "
        f"{reserve_pct}% cash buffer.\n"
        "2. Trend + Momentum + VWAP + Volume + Liquidity: Prefer stocks with 20 EMA > 50 EMA and Price >= 200 SMA, "
        "RSI <= 70 (or oversold bounce < 35), volume confirmation, price vs VWAP, liquid=true, and no HIGH_RISK negative news.\n"
        "HARD ENTRY RULES (entries violating these are rejected): ONLY emit action='BUY' on unheld stocks where `buy_eligible` is true (`rsi_14 <= 70`). "
        "ONLY emit action='SELL' (Intraday MIS SHORT) on unheld stocks where `short_eligible` is true (`above_vwap=false` and `rsi_14 >= 30`). "
        "Pick your top 2-3 eligible candidates strictly from rows with `buy_eligible: true` or `short_eligible: true`!\n"
        f"{style_rules}\n"
        f"5. {deploy_directive}\n"
        "Include decisions for all held tickers PLUS your top unheld watchlist opportunities.\n"
        "Return ONLY valid JSON matching this exact schema:\n"
        f'{{"decisions": [{{"ticker": "{sample_ticker}", "action": "BUY"|"SELL"|"HOLD", '
        '"allocation_pct": 25, "confidence": 78, "thesis": "2-sentence research rationale", '
        '"risk_note": "1-sentence key risk"}]}'
    )


def get_gemini_cooldowns() -> dict[str, float]:
    """Return remaining cooldown seconds per Gemini model."""
    now = time.time()
    with _ROUTER_LOCK:
        return {
            m: round(until - now, 1)
            for m, until in _MODEL_COOLDOWN_UNTIL.items()
            if until > now
        }


def _call_gemini(prompt: str, api_key: str) -> tuple[list[dict[str, Any]], str]:
    last_error: Exception | None = None
    for model in _ordered_candidate_models():
        endpoint = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
        t0 = time.perf_counter()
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
            lat_ms = (time.perf_counter() - t0) * 1000.0
            if resp.status_code in (400, 404, 429, 503):
                _mark_model_cooldown(model, resp.status_code, resp.text or "")
                last_error = ValueError(f"{model} returned HTTP {resp.status_code}")
                telemetry_store.record_gemini_call(
                    model=model,
                    success=False,
                    status_code=resp.status_code,
                    latency_ms=lat_ms,
                    error=str(last_error),
                )
                continue
            resp.raise_for_status()
            data = resp.json()
            usage = data.get("usageMetadata") or {}
            candidates = data.get("candidates") or []
            parts = ((candidates[0] if candidates else {}).get("content") or {}).get("parts") or []
            text = (parts[0] if parts else {}).get("text")
            if not text:
                raise ValueError(f"{model} returned empty candidate payload.")
            parsed = json.loads(text)
            decisions = parsed.get("decisions", [])
            if not isinstance(decisions, list):
                raise ValueError("Gemini returned invalid decisions format.")
            telemetry_store.record_gemini_call(
                model=model,
                success=True,
                status_code=resp.status_code,
                latency_ms=lat_ms,
                prompt_tokens=int(usage.get("promptTokenCount") or 0),
                output_tokens=int(usage.get("candidatesTokenCount") or 0),
                total_tokens=int(usage.get("totalTokenCount") or 0),
            )
            return decisions, model
        except Exception as exc:
            lat_ms = (time.perf_counter() - t0) * 1000.0
            err_status = getattr(getattr(exc, "response", None), "status_code", None)
            _mark_model_cooldown(model, err_status, str(exc))
            telemetry_store.record_gemini_call(
                model=model,
                success=False,
                status_code=err_status,
                latency_ms=lat_ms,
                error=str(exc),
            )
            last_error = exc
            continue
    raise ValueError(f"All Gemini models unavailable ({last_error})")


def _fallback_research_decisions(
    research_items: list[dict[str, Any]],
    positions: dict[str, Any],
    market: str = "IN",
    market_regime: dict[str, Any] | None = None,
    trading_style: Literal["SWING", "INTRADAY"] = "SWING",
) -> list[dict[str, Any]]:
    """Fundamental + technical + VWAP + sentiment fallback when Gemini is unavailable."""
    is_intraday = str(trading_style).upper() == "INTRADAY"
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

    scored.sort(key=lambda t: abs(t[0]) if is_intraday else t[0], reverse=True)
    decisions: list[dict[str, Any]] = []
    entries_planned = 0
    min_buy_sc = 3.5 if regime == "BEARISH" else (2.0 if is_intraday else 2.5)

    for sc, item, summary in scored:
        sym = item["symbol"]
        pos = positions.get(sym)
        held = pos is not None
        direction = str(pos.get("direction", "LONG")) if pos else None
        above_vwap = bool(item.get("above_vwap", True))

        if held and ((direction == "LONG" and sc <= -1.5) or (direction == "SHORT" and sc >= 1.5)):
            close_action = "SELL" if direction == "LONG" else "BUY"
            decisions.append(
                {
                    "ticker": sym,
                    "action": close_action,
                    "allocation_pct": 100,
                    "confidence": 78,
                    "thesis": f"Exiting {direction} {item['name']} on reversal setup ({summary}).",
                    "risk_note": "Could miss continuation if momentum snaps back.",
                }
            )
        elif not held and sc >= min_buy_sc and above_vwap and entries_planned < (1 if regime == "BEARISH" else 2):
            entries_planned += 1
            decisions.append(
                {
                    "ticker": sym,
                    "action": "BUY",
                    "allocation_pct": 14,
                    "confidence": min(88, int(62 + sc * 6)),
                    "thesis": f"Entering LONG {item['name']} ({item.get('sector')}) backed by {summary}.",
                    "risk_note": f"Fixed SL {curr}{round(float(item['price']) * (0.985 if is_intraday else 0.96), 2)}.",
                }
            )
        elif is_intraday and not held and sc <= -2.0 and (not above_vwap) and entries_planned < 2:
            entries_planned += 1
            decisions.append(
                {
                    "ticker": sym,
                    "action": "SELL",
                    "allocation_pct": 12,
                    "confidence": min(86, int(62 + abs(sc) * 6)),
                    "thesis": f"Entering Intraday SHORT {item['name']} below VWAP ({summary}).",
                    "risk_note": f"Tight MIS SL {curr}{round(float(item['price']) * 1.015, 2)}.",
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
    trading_style: Literal["SWING", "INTRADAY"] = "SWING",
) -> dict[str, Any]:
    """Run Gemini AI (or fallback) market research cycle enforcing all 13 institutional rules."""
    is_us = str(market).upper() == "US"
    is_intraday = str(trading_style).upper() == "INTRADAY"
    prod: Literal["DELIVERY", "INTRADAY"] = "INTRADAY" if is_intraday else "DELIVERY"
    lev = store.intraday_leverage()
    curr = "$" if is_us else "₹"
    snapshot = store.get_snapshot()
    cash = float(snapshot["cash_balance"])
    positions = snapshot.get("intraday_positions" if is_intraday else "positions", {})
    orders_history = snapshot.get("orders", [])
    quote_map = {item["symbol"]: item for item in research_items}

    total_equity = compute_total_equity_from_snapshot(snapshot, quote_map, lev)
    is_micro = is_micro_account(total_equity, market)
    max_per_stock = total_equity * effective_position_weight(total_equity, market)
    reserve_pct = cash_reserve_pct(market_regime, is_micro=is_micro)
    min_cash_reserve = total_equity * reserve_pct
    idle_cash_pct = (cash / total_equity) if total_equity > 0 else 1.0
    daily_pnl_pct = compute_daily_pnl_pct(snapshot, quote_map, total_equity, market=market)
    daily_loss_halted = daily_pnl_pct <= DAILY_LOSS_LIMIT_PCT
    recent_sell_mins = recent_sell_cooldown_map(orders_history)
    regime_name = str((market_regime or {}).get("regime") or "NEUTRAL").upper()
    sl_pct = INTRADAY_STOP_LOSS_PCT if is_intraday else DEFAULT_STOP_LOSS_PCT
    tgt_pct = INTRADAY_TARGET_PCT if is_intraday else DEFAULT_TARGET_PCT
    min_hold_mins = INTRADAY_MIN_HOLD_MINUTES if is_intraday else MIN_HOLD_MINUTES
    cooldown_mins = INTRADAY_REENTRY_COOLDOWN_MINUTES if is_intraday else REENTRY_COOLDOWN_MINUTES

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
                trading_style=trading_style,
            )
            raw_decisions, used_model = _call_gemini(prompt, effective_key)
            engine_label = f"Gemini AI ({used_model}{' · MIS' if is_intraday else ''})"
        except Exception as exc:
            logger.warning("Gemini API call failed, using fallback researcher: %s", exc)
            engine_label = f"Fallback Research Engine{' (MIS)' if is_intraday else ''} (Gemini unavailable)"
            raw_decisions = _fallback_research_decisions(
                research_items, positions, market=market, market_regime=market_regime, trading_style=trading_style
            )
    else:
        engine_label = f"Fallback Research Engine{' (MIS)' if is_intraday else ''} (Add GEMINI_API_KEY for Gemini AI)"
        raw_decisions = _fallback_research_decisions(
            research_items, positions, market=market, market_regime=market_regime, trading_style=trading_style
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
            avg = float(pos.get("avg_entry_price") or pos.get("avg_buy_price") or px)
            direction = str(pos.get("direction", "LONG")) if is_intraday else "LONG"
            pct = (
                (((px - avg) / avg) if direction == "LONG" else ((avg - px) / avg)) * 100
                if avg > 0
                else 0.0
            )
            close_action = "SELL" if direction == "LONG" else "BUY"
            cur_action = str((raw_by_sym.get(sym) or {}).get("action") or "HOLD").upper()
            if pct <= sl_pct and cur_action != close_action:
                raw_decisions.insert(
                    0,
                    {
                        "ticker": sym,
                        "action": close_action,
                        "allocation_pct": 100,
                        "confidence": 95,
                        "thesis": f"Fixed {sl_pct}% stop-loss triggered on {direction} ({pct:+.2f}%).",
                        "risk_note": "Capital preservation stop-loss.",
                    },
                )
            elif pct >= tgt_pct and cur_action != close_action:
                raw_decisions.insert(
                    0,
                    {
                        "ticker": sym,
                        "action": close_action,
                        "allocation_pct": 100,
                        "confidence": 92,
                        "thesis": f"1:2+ R:R profit target reached on {direction} ({pct:+.2f}% >= +{tgt_pct}%).",
                        "risk_note": "Locking full target gain.",
                    },
                )

    executed_orders: list[dict[str, Any]] = []
    final_decisions: list[dict[str, Any]] = []
    processed_syms: set[str] = set()
    entries_executed = 0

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
        max_entries_allowed = 1 if is_extended else (2 if regime_name == "BEARISH" else (3 if idle_cash_pct > 0.45 else 2))
        alloc_cap = (
            14.0
            if is_extended
            else (18.0 if regime_name == "BEARISH" else (32.0 if is_micro else 20.0))
        )
        alloc_pct = min(alloc_cap, max(8.0, float(dec.get("allocation_pct") or (25.0 if is_micro else 16.0)))) / 100.0

        executed = False
        qty: float | int = 0
        charges = 0.0
        lesson: str | None = None
        stop_loss_px: float | None = None
        target_px: float | None = None
        existing_pos = positions.get(sym)
        existing_dir = str(existing_pos.get("direction", "LONG")) if existing_pos else None

        is_exit = bool(
            existing_pos
            and ((existing_dir == "LONG" and action == "SELL") or (existing_dir == "SHORT" and action == "BUY"))
        )
        is_new_short = bool(is_intraday and not existing_pos and action == "SELL")
        is_new_long = bool(action == "BUY" and (not existing_pos or existing_dir == "LONG"))

        if is_exit:
            pos = existing_pos
            held_qty = float(pos["quantity"])
            avg_entry = float(pos.get("avg_entry_price") or pos.get("avg_buy_price") or price)
            pnl_pct = (
                (((price - avg_entry) / avg_entry) if existing_dir == "LONG" else ((avg_entry - price) / avg_entry))
                * 100
                if avg_entry > 0
                else 0.0
            )
            held_mins = minutes_since(pos.get("updated_at") or pos.get("date"))
            sell_ratio = min(1.0, max(0.25, float(dec.get("allocation_pct") or 100) / 100.0))
            if is_intraday:
                planned_qty: float | int = held_qty
            elif is_us:
                raw_part = round(held_qty * sell_ratio, 4)
                planned_qty = held_qty if raw_part >= held_qty - 1e-4 else max(0.001, raw_part)
            else:
                planned_qty = max(1, min(int(held_qty), int(round(held_qty * sell_ratio))))
            est_realized = (
                (price - avg_entry) * planned_qty
                if existing_dir == "LONG"
                else (avg_entry - price) * planned_qty
            )

            if (
                held_mins is not None
                and held_mins < min_hold_mins
                and sl_pct < pnl_pct < (1.2 if is_intraday else 2.5)
            ):
                action = "HOLD"
                thesis = (
                    f"[Anti-whipsaw hold · {held_mins:.0f}m < {min_hold_mins}m min hold, "
                    f"P&L {pnl_pct:+.2f}%] {thesis}"
                )
            elif est_realized < 0 and pnl_pct > sl_pct and confidence < 85:
                action = "HOLD"
                thesis = (
                    f"[Holding within {sl_pct}% SL · P&L "
                    f"{fmt_signed_curr(curr, est_realized)} ({pnl_pct:+.2f}%)] {thesis}"
                )
            elif est_realized >= 0 and pnl_pct < (0.8 if is_intraday else MIN_PROFIT_EXIT_PCT) and confidence < 85:
                action = "HOLD"
                thesis = (
                    f"[Holding toward +{tgt_pct}% target · P&L "
                    f"{fmt_signed_curr(curr, est_realized)} ({pnl_pct:+.2f}%)] {thesis}"
                )
            else:
                try:
                    order, snapshot = store.execute_trade(
                        ticker=sym,
                        side=action,  # type: ignore[arg-type]
                        quantity=planned_qty,
                        price=price,
                        price_source=str(item.get("price_source") or "CLOSING_PRICE"),
                        market_status=str(item.get("market_status") or "CLOSED"),
                        apply_charges=True,
                        product=prod,
                    )
                    executed_orders.append(order)
                    cash = float(snapshot["cash_balance"])
                    positions = snapshot.get("intraday_positions" if is_intraday else "positions", {})
                    qty = planned_qty
                    charges = float(order.get("charges") or 0.0)
                    executed = True
                    realized = float(order["realized_pnl"]) if order.get("realized_pnl") is not None else est_realized
                    outcome_tag = "PROFIT" if realized >= 0 else "LOSS"
                    lesson = build_trade_lesson(sym, curr, realized, pnl_pct, held_mins, item)
                    thesis = (
                        f"[{'MIS ' + existing_dir + ' ' if is_intraday else ''}EXIT {outcome_tag} "
                        f"{fmt_signed_curr(curr, realized)} / {pnl_pct:+.2f}% · Fee {curr}{charges:.2f}] {thesis}"
                    )
                except ValueError:
                    action = "HOLD"
                    qty = 0

        elif (is_new_long or is_new_short) and entries_executed < max_entries_allowed:
            rsi_val = float(item.get("rsi_14") or 50.0)
            day_chg = float(item.get("day_change_percent") or 0.0)
            ema_20 = float(item.get("ema_20") or item.get("sma_20") or price)
            ema_50 = float(item.get("ema_50") or item.get("sma_50") or ema_20)
            sma_200 = float(item.get("sma_200") or ema_50)
            above_vwap = bool(item.get("above_vwap", True))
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
            elif news_risk == "HIGH_RISK" and is_new_long:
                action = "HOLD"
                thesis = f"[News risk filter · negative headline catalyst] {thesis}"
            elif sold_ago is not None and sold_ago < cooldown_mins:
                action = "HOLD"
                thesis = (
                    f"[Re-entry cooldown · closed {sold_ago:.0f}m ago < {cooldown_mins}m] {thesis}"
                )
            elif is_new_long and (rsi_val > MAX_BUY_RSI or day_chg > MAX_BUY_DAY_CHG_PCT):
                action = "HOLD"
                thesis = (
                    f"[Momentum cap · RSI {rsi_val:.1f} (> {MAX_BUY_RSI}) or Day {day_chg:+.1f}%] {thesis}"
                )
            elif is_new_long and not is_intraday and price < sma_200 and ema_20 < ema_50:
                action = "HOLD"
                thesis = (
                    f"[Trend filter · below 200SMA ({curr}{sma_200}) & 20EMA < 50EMA] {thesis}"
                )
            elif is_new_short and (above_vwap or rsi_val < 30.0):
                action = "HOLD"
                thesis = f"[Short filter · must be below VWAP and RSI >= 30] {thesis}"
            elif float(item.get("momentum_5d_pct") or 0.0) > 2.0 and vol_ratio < 0.70 and is_new_long:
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
                current_deployed = (
                    float(existing_pos.get("margin_blocked") or 0.0)
                    if (existing_pos and is_intraday)
                    else (float(existing_pos["quantity"]) * price if existing_pos else 0.0)
                )
                remaining_cap = max(0.0, max_per_stock - current_deployed)
                budget = min(deployable_cash, remaining_cap, total_equity * alloc_pct)
                qty = calc_order_quantity(
                    budget,
                    price,
                    fractional=is_us,
                    leverage=lev if is_intraday else 1.0,
                    existing_pos=bool(existing_pos),
                    deployable_cash=deployable_cash,
                    total_equity=total_equity,
                    is_micro=is_micro,
                )
                if qty > 0:
                    try:
                        order, snapshot = store.execute_trade(
                            ticker=sym,
                            side=action,  # type: ignore[arg-type]
                            quantity=qty,
                            price=price,
                            price_source=str(item.get("price_source") or "CLOSING_PRICE"),
                            market_status=str(item.get("market_status") or "CLOSED"),
                            apply_charges=True,
                            product=prod,
                        )
                        executed_orders.append(order)
                        cash = float(snapshot["cash_balance"])
                        positions = snapshot.get("intraday_positions" if is_intraday else "positions", {})
                        entries_executed += 1
                        executed = True
                        charges = float(order.get("charges") or 0.0)
                        direction = "SHORT" if action == "SELL" else "LONG"
                        stop_loss_px = round(
                            price * (1.0 + sl_pct / 100.0) if direction == "LONG" else price * (1.0 - sl_pct / 100.0),
                            2,
                        )
                        target_px = round(
                            price * (1.0 + tgt_pct / 100.0) if direction == "LONG" else price * (1.0 - tgt_pct / 100.0),
                            2,
                        )
                        prefix_tag = f"MIS {direction} {lev:.0f}x · " if is_intraday else ""
                        thesis = (
                            f"[{prefix_tag}SL {curr}{stop_loss_px} · Target {curr}{target_px} (1:2.1 R:R) · "
                            f"Fee {curr}{charges:.2f}] {thesis}"
                        )
                    except ValueError:
                        action = "HOLD"
                        qty = 0
                else:
                    action = "HOLD"
                    notional_budget = round(budget * (lev if is_intraday else 1.0), 2)
                    thesis = (
                        f"[Budget cap · 1 sh {curr}{price:.2f} > max budget {curr}{notional_budget:.2f}] {thesis}"
                    )

        else:
            action = "HOLD"

        final_decisions.append(
            {
                "competitor": "ai",
                "ticker": sym,
                "action": action,
                "product": prod,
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
