from __future__ import annotations

from typing import Any, Literal

from backend.portfolio import PortfolioStore

from .risk_rules import (
    DAILY_LOSS_LIMIT_PCT,
    DEFAULT_STOP_LOSS_PCT,
    DEFAULT_TARGET_PCT,
    INTRADAY_MIN_HOLD_MINUTES,
    INTRADAY_REENTRY_COOLDOWN_MINUTES,
    INTRADAY_STOP_LOSS_PCT,
    INTRADAY_TARGET_PCT,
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


def _score_stock(
    item: dict[str, Any],
    curr: str = "₹",
    market_regime: dict[str, Any] | None = None,
) -> tuple[int, list[str]]:
    """Multi-factor quant scoring using 20EMA/50EMA/200SMA, RSI, Volume, VWAP, Liquidity & News."""
    score = 0
    reasons: list[str] = []

    price = float(item["price"])
    ema_20 = float(item.get("ema_20") or item.get("sma_20") or price)
    ema_50 = float(item.get("ema_50") or item.get("sma_50") or ema_20)
    sma_200 = float(item.get("sma_200") or ema_50)
    rsi = item.get("rsi_14")
    mom_5d = float(item.get("momentum_5d_pct") or 0.0)
    vol_ratio = float(item.get("volume_ratio") or 1.0)
    above_vwap = bool(item.get("above_vwap", True))
    news_risk = str(item.get("news_risk") or "NEUTRAL")
    regime = str((market_regime or {}).get("regime") or "NEUTRAL").upper()

    # 1. Trend Filter: 20 EMA, 50 EMA, 200 SMA
    if ema_20 > ema_50:
        score += 2
        reasons.append(f"EMA trend (20EMA {curr}{ema_20} > 50EMA {curr}{ema_50})")
    else:
        score -= 1
        reasons.append(f"Weak EMA (20EMA {curr}{ema_20} < 50EMA {curr}{ema_50})")

    if price >= sma_200:
        score += 1
        reasons.append(f"Above 200SMA ({curr}{sma_200})")
    else:
        score -= 1
        reasons.append(f"Below 200SMA ({curr}{sma_200})")

    # 2. Momentum (RSI-14: avoid > 70, watch < 30-35)
    if rsi is not None:
        r_val = float(rsi)
        if r_val < 35 and price >= sma_200 * 0.96:
            score += 2
            reasons.append(f"Oversold bounce RSI ({r_val})")
        elif 40 <= r_val <= 65:
            score += 1
            reasons.append(f"Healthy RSI ({r_val})")
        elif r_val > MAX_BUY_RSI:
            score -= 2
            reasons.append(f"Overbought RSI ({r_val})")

    # 3. Volume Confirmation + Intraday VWAP Anchor
    if mom_5d > 1.0 and vol_ratio >= 1.15:
        score += 1
        reasons.append(f"Vol confirm ({vol_ratio}x)")
    elif mom_5d > 2.0 and vol_ratio < 0.70:
        score -= 1
        reasons.append(f"Low vol move ({vol_ratio}x)")

    if above_vwap:
        score += 1
        reasons.append("Above VWAP")

    # 4. News / Sentiment & Market Regime Adjustment
    if news_risk == "HIGH_RISK":
        score -= 3
        reasons.append("High news risk")
    elif regime == "BEARISH":
        score -= 1
        reasons.append("Bearish index regime")

    return score, reasons


def _run_python_intraday_cycle(
    store: PortfolioStore,
    research_items: list[dict[str, Any]],
    curr: str,
    market_regime: dict[str, Any] | None,
) -> dict[str, Any]:
    """Run Intraday (MIS) LONG & SHORT strategy using 5x IN / 4x US leverage and tight 1:2 R:R."""
    snapshot = store.get_snapshot()
    cash = float(snapshot["cash_balance"])
    intraday_positions = snapshot.get("intraday_positions", {})
    orders_history = snapshot.get("orders", [])
    lev = store.intraday_leverage()

    quote_map = {item["symbol"]: item for item in research_items}
    mkt_str = "US" if curr == "$" else "IN"
    is_us = curr == "$"
    total_equity = compute_total_equity_from_snapshot(snapshot, quote_map, lev)
    is_micro = is_micro_account(total_equity, mkt_str)
    max_margin_per_stock = total_equity * effective_position_weight(total_equity, mkt_str)
    min_cash_reserve = total_equity * cash_reserve_pct(market_regime, is_micro=is_micro)
    daily_pnl_pct = compute_daily_pnl_pct(snapshot, quote_map, total_equity, market=mkt_str)
    daily_loss_halted = daily_pnl_pct <= DAILY_LOSS_LIMIT_PCT
    recent_cooldown = recent_sell_cooldown_map(orders_history)
    regime_name = str((market_regime or {}).get("regime") or "NEUTRAL").upper()

    decisions: list[dict[str, Any]] = []
    executed_orders: list[dict[str, Any]] = []

    scored: list[tuple[int, dict[str, Any], list[str]]] = []
    for item in research_items:
        sc, rsn = _score_stock(item, curr=curr, market_regime=market_regime)
        scored.append((sc, item, rsn))

    # First pass: manage open intraday LONG & SHORT positions
    for sym, pos in list(intraday_positions.items()):
        item = quote_map.get(sym)
        if not item:
            continue
        price = float(item["price"])
        qty = float(pos["quantity"])
        avg_entry = float(pos["avg_entry_price"])
        direction = str(pos.get("direction", "LONG"))
        pnl_pct = (
            ((price - avg_entry) / avg_entry) * 100
            if direction == "LONG"
            else ((avg_entry - price) / avg_entry) * 100
        ) if avg_entry > 0 else 0.0
        est_pnl = (price - avg_entry) * qty if direction == "LONG" else (avg_entry - price) * qty
        held_mins = minutes_since(pos.get("updated_at") or pos.get("date"))
        sc, rsn = _score_stock(item, curr=curr, market_regime=market_regime)

        exit_reason = None
        if pnl_pct <= INTRADAY_STOP_LOSS_PCT:
            exit_reason = f"Intraday MIS SL hit (<= {INTRADAY_STOP_LOSS_PCT}%)"
        elif pnl_pct >= INTRADAY_TARGET_PCT:
            exit_reason = f"Intraday MIS 1:2+ target reached (>= +{INTRADAY_TARGET_PCT}%)"
        elif direction == "LONG" and sc <= -2 and (held_mins is None or held_mins >= INTRADAY_MIN_HOLD_MINUTES):
            exit_reason = f"Bearish intraday reversal (Score {sc})"
        elif direction == "SHORT" and sc >= 2 and (held_mins is None or held_mins >= INTRADAY_MIN_HOLD_MINUTES):
            exit_reason = f"Bullish short-cover reversal (Score {sc:+d})"

        if exit_reason:
            close_side: Literal["BUY", "SELL"] = "SELL" if direction == "LONG" else "BUY"
            try:
                order, snapshot = store.execute_trade(
                    ticker=sym,
                    side=close_side,
                    quantity=qty,
                    price=price,
                    price_source=str(item.get("price_source") or "LIVE_MARKET"),
                    market_status=str(item.get("market_status") or "OPEN"),
                    apply_charges=True,
                    product="INTRADAY",
                )
            except ValueError:
                continue
            executed_orders.append(order)
            cash = float(snapshot["cash_balance"])
            intraday_positions = snapshot.get("intraday_positions", {})
            charges = float(order.get("charges") or 0.0)
            realized = float(order["realized_pnl"]) if order.get("realized_pnl") is not None else est_pnl
            tag = "PROFIT" if realized >= 0 else "LOSS"
            lesson = build_trade_lesson(sym, curr, realized, pnl_pct, held_mins, item)
            decisions.append(
                {
                    "competitor": "python",
                    "ticker": sym,
                    "action": close_side,
                    "product": "INTRADAY",
                    "direction": direction,
                    "quantity": qty,
                    "price": price,
                    "charges": charges,
                    "lesson": lesson,
                    "score": sc,
                    "thesis": f"[MIS {direction} EXIT {tag} {fmt_signed_curr(curr, realized)} / {pnl_pct:+.2f}% · Fee {curr}{charges:.2f}] {exit_reason}",
                    "rsi_14": item.get("rsi_14"),
                    "sma_20": item.get("sma_20"),
                    "sma_50": item.get("sma_50"),
                    "vwap": item.get("vwap"),
                    "sma_200": item.get("sma_200"),
                    "executed": True,
                }
            )

    # Second pass: open new Intraday LONG (momentum >= +2 above VWAP) or SHORT (<= -2 below VWAP)
    scored.sort(key=lambda tup: abs(tup[0]), reverse=True)
    trades_opened = 0

    for sc, item, rsn in scored:
        sym = item["symbol"]
        if sym in intraday_positions:
            continue
        price = float(item["price"])
        above_vwap = bool(item.get("above_vwap", True))
        rsi_val = float(item.get("rsi_14") or 50.0)
        liquid_ok = bool(item.get("liquid", True))
        news_risk = str(item.get("news_risk") or "NEUTRAL")
        cooldown_ago = recent_cooldown.get(sym)
        in_cooldown = cooldown_ago is not None and cooldown_ago < INTRADAY_REENTRY_COOLDOWN_MINUTES
        deployable_cash = max(0.0, cash - min_cash_reserve)

        want_long = sc >= (3 if regime_name == "BEARISH" else 2) and above_vwap and rsi_val <= MAX_BUY_RSI and news_risk != "HIGH_RISK"
        want_short = sc <= (-2 if regime_name == "BEARISH" else -3) and (not above_vwap) and rsi_val >= 30.0

        if (
            not daily_loss_halted
            and not in_cooldown
            and liquid_ok
            and trades_opened < (3 if (is_micro and cash > total_equity * 0.50) else 2)
            and (want_long or want_short)
            and deployable_cash >= (1.0 / lev if is_us else (price / lev))
        ):
            margin_alloc = 0.28 if is_micro else 0.16
            margin_budget = min(deployable_cash, max_margin_per_stock, total_equity * margin_alloc)
            qty = calc_order_quantity(
                margin_budget,
                price,
                fractional=is_us,
                leverage=lev,
                existing_pos=False,
                deployable_cash=deployable_cash,
                total_equity=total_equity,
                is_micro=is_micro,
            )
            if qty > 0:
                side: Literal["BUY", "SELL"] = "BUY" if want_long else "SELL"
                direction = "LONG" if side == "BUY" else "SHORT"
                try:
                    order, snapshot = store.execute_trade(
                        ticker=sym,
                        side=side,
                        quantity=qty,
                        price=price,
                        price_source=str(item.get("price_source") or "LIVE_MARKET"),
                        market_status=str(item.get("market_status") or "OPEN"),
                        apply_charges=True,
                        product="INTRADAY",
                    )
                except ValueError:
                    continue
                executed_orders.append(order)
                cash = float(snapshot["cash_balance"])
                intraday_positions = snapshot.get("intraday_positions", {})
                trades_opened += 1
                charges = float(order.get("charges") or 0.0)
                margin_used = float(order.get("margin_used") or 0.0)
                sl_px = round(
                    price * (1.0 + INTRADAY_STOP_LOSS_PCT / 100.0)
                    if direction == "LONG"
                    else price * (1.0 - INTRADAY_STOP_LOSS_PCT / 100.0),
                    2,
                )
                tgt_px = round(
                    price * (1.0 + INTRADAY_TARGET_PCT / 100.0)
                    if direction == "LONG"
                    else price * (1.0 - INTRADAY_TARGET_PCT / 100.0),
                    2,
                )
                decisions.append(
                    {
                        "competitor": "python",
                        "ticker": sym,
                        "action": side,
                        "product": "INTRADAY",
                        "direction": direction,
                        "quantity": qty,
                        "price": price,
                        "charges": charges,
                        "stop_loss_price": sl_px,
                        "target_price": tgt_px,
                        "score": sc,
                        "thesis": f"[MIS {direction} {lev:.0f}x · Margin {curr}{margin_used:,.0f} · SL {curr}{sl_px} · Target {curr}{tgt_px} · Fee {curr}{charges:.2f}] Quant {sc:+d} — " + "; ".join(rsn),
                        "rsi_14": item.get("rsi_14"),
                        "sma_20": item.get("sma_20"),
                        "sma_50": item.get("sma_50"),
                        "vwap": item.get("vwap"),
                        "sma_200": item.get("sma_200"),
                        "executed": True,
                    }
                )
                continue

        if not any(d["ticker"] == sym for d in decisions):
            decisions.append(
                {
                    "competitor": "python",
                    "ticker": sym,
                    "action": "HOLD",
                    "product": "INTRADAY",
                    "quantity": 0,
                    "price": price,
                    "score": sc,
                    "thesis": f"[MIS Scan] Quant {sc:+d} — " + "; ".join(rsn),
                    "rsi_14": item.get("rsi_14"),
                    "sma_20": item.get("sma_20"),
                    "sma_50": item.get("sma_50"),
                    "vwap": item.get("vwap"),
                    "sma_200": item.get("sma_200"),
                    "executed": False,
                }
            )

    return {
        "competitor": "python",
        "engine": f"Python Quant MIS ({lev:.0f}x Long/Short + VWAP)",
        "decisions": decisions,
        "orders": executed_orders,
    }


def run_python_quant_cycle(
    store: PortfolioStore,
    research_items: list[dict[str, Any]],
    market: str | None = None,
    market_regime: dict[str, Any] | None = None,
    trading_style: Literal["SWING", "INTRADAY"] = "SWING",
) -> dict[str, Any]:
    """Run deterministic algorithmic strategy enforcing all 13 institutional rules."""
    if market is not None:
        curr = "$" if str(market).upper() == "US" else "₹"
    else:
        curr = getattr(store, "_currency_symbol", "₹")

    if str(trading_style).upper() == "INTRADAY":
        return _run_python_intraday_cycle(store, research_items, curr, market_regime)

    snapshot = store.get_snapshot()
    cash = float(snapshot["cash_balance"])
    positions = snapshot.get("positions", {})
    orders_history = snapshot.get("orders", [])

    quote_map = {item["symbol"]: item for item in research_items}
    mkt_str = "US" if curr == "$" else "IN"
    is_us = curr == "$"
    total_equity = compute_total_equity_from_snapshot(snapshot, quote_map, store.intraday_leverage())
    is_micro = is_micro_account(total_equity, mkt_str)
    max_per_stock = total_equity * effective_position_weight(total_equity, mkt_str)
    min_cash_reserve = total_equity * cash_reserve_pct(market_regime, is_micro=is_micro)
    daily_pnl_pct = compute_daily_pnl_pct(snapshot, quote_map, total_equity, market=mkt_str)
    daily_loss_halted = daily_pnl_pct <= DAILY_LOSS_LIMIT_PCT
    recent_sell_mins = recent_sell_cooldown_map(orders_history)
    regime_name = str((market_regime or {}).get("regime") or "NEUTRAL").upper()

    decisions: list[dict[str, Any]] = []
    executed_orders: list[dict[str, Any]] = []

    scored: list[tuple[int, dict[str, Any], list[str]]] = []
    for item in research_items:
        sc, rsn = _score_stock(item, curr=curr, market_regime=market_regime)
        scored.append((sc, item, rsn))

    # First pass: evaluate exits on held positions (fixed SL, 1:2 R:R target, or confirmed reversal)
    for sym, pos in list(positions.items()):
        item = quote_map.get(sym)
        if not item:
            continue
        price = float(item["price"])
        qty = float(pos["quantity"])
        avg_buy = float(pos["avg_buy_price"])
        pnl_pct = ((price - avg_buy) / avg_buy) * 100 if avg_buy > 0 else 0.0
        est_pnl = (price - avg_buy) * qty
        held_mins = minutes_since(pos.get("updated_at") or pos.get("date"))
        sc, rsn = _score_stock(item, curr=curr, market_regime=market_regime)

        sell_reason = None
        if pnl_pct <= DEFAULT_STOP_LOSS_PCT:
            sell_reason = f"Fixed stop-loss triggered (<= {DEFAULT_STOP_LOSS_PCT}%)"
        elif pnl_pct >= DEFAULT_TARGET_PCT:
            sell_reason = f"1:2+ R:R target reached (>= +{DEFAULT_TARGET_PCT}%)"
        elif sc <= -2 and (held_mins is None or held_mins >= MIN_HOLD_MINUTES):
            sell_reason = f"Bearish quant reversal (Score {sc}): " + "; ".join(rsn)

        if sell_reason:
            try:
                order, snapshot = store.execute_trade(
                    ticker=sym,
                    side="SELL",
                    quantity=qty,
                    price=price,
                    price_source=str(item.get("price_source") or "CLOSING_PRICE"),
                    market_status=str(item.get("market_status") or "CLOSED"),
                    apply_charges=True,
                )
            except ValueError:
                continue
            executed_orders.append(order)
            cash = float(snapshot["cash_balance"])
            positions = snapshot.get("positions", {})
            charges = float(order.get("charges") or 0.0)
            realized = float(order["realized_pnl"]) if order.get("realized_pnl") is not None else est_pnl
            tag = "PROFIT" if realized >= 0 else "LOSS"
            lesson = build_trade_lesson(sym, curr, realized, pnl_pct, held_mins, item)
            decisions.append(
                {
                    "competitor": "python",
                    "ticker": sym,
                    "action": "SELL",
                    "quantity": qty,
                    "price": price,
                    "charges": charges,
                    "lesson": lesson,
                    "score": sc,
                    "thesis": f"[EXIT {tag} {fmt_signed_curr(curr, realized)} / {pnl_pct:+.2f}% · Fee {curr}{charges:.2f}] {sell_reason}",
                    "rsi_14": item.get("rsi_14"),
                    "sma_20": item.get("sma_20"),
                    "sma_50": item.get("sma_50"),
                    "vwap": item.get("vwap"),
                    "sma_200": item.get("sma_200"),
                    "executed": True,
                }
            )

    # Second pass: buy highest-scoring opportunities within strict risk, liquidity & session caps
    scored.sort(key=lambda tup: tup[0], reverse=True)
    buys_this_cycle = 0

    for sc, item, rsn in scored:
        sym = item["symbol"]
        price = float(item["price"])
        is_extended = str(item.get("price_source") or "") == "EXTENDED_HOURS"
        min_buy_score = 4 if (is_extended or regime_name == "BEARISH") else 3
        max_buys_allowed = 1 if (is_extended or regime_name == "BEARISH") else 2
        buy_alloc = 0.09 if is_extended else (0.12 if regime_name == "BEARISH" else 0.16)

        existing_pos = positions.get(sym)
        current_value = float(existing_pos["quantity"]) * price if existing_pos else 0.0
        sold_ago = recent_sell_mins.get(sym)
        in_cooldown = sold_ago is not None and sold_ago < REENTRY_COOLDOWN_MINUTES
        rsi_ok = item.get("rsi_14") is None or float(item["rsi_14"]) <= MAX_BUY_RSI
        liquid_ok = bool(item.get("liquid", True))
        news_ok = str(item.get("news_risk") or "NEUTRAL") != "HIGH_RISK"
        deployable_cash = max(0.0, cash - min_cash_reserve)
        eff_buy_alloc = 0.14 if is_extended else (0.18 if regime_name == "BEARISH" else (0.28 if is_micro else buy_alloc))

        if (
            not daily_loss_halted
            and not in_cooldown
            and rsi_ok
            and liquid_ok
            and news_ok
            and sc >= min_buy_score
            and buys_this_cycle < (3 if (is_micro and cash > total_equity * 0.50 and regime_name != "BEARISH") else max_buys_allowed)
            and current_value < max_per_stock * 0.85
            and (deployable_cash >= 1.0 if is_us else deployable_cash > price)
        ):
            budget = min(deployable_cash, max_per_stock - current_value, total_equity * eff_buy_alloc)
            qty = calc_order_quantity(
                budget,
                price,
                fractional=is_us,
                leverage=1.0,
                existing_pos=bool(existing_pos),
                deployable_cash=deployable_cash,
                total_equity=total_equity,
                is_micro=is_micro,
            )
            if qty > 0:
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
                except ValueError:
                    continue
                executed_orders.append(order)
                cash = float(snapshot["cash_balance"])
                positions = snapshot.get("positions", {})
                buys_this_cycle += 1
                charges = float(order.get("charges") or 0.0)
                sl_px = round(price * (1.0 + DEFAULT_STOP_LOSS_PCT / 100.0), 2)
                tgt_px = round(price * (1.0 + DEFAULT_TARGET_PCT / 100.0), 2)
                decisions.append(
                    {
                        "competitor": "python",
                        "ticker": sym,
                        "action": "BUY",
                        "quantity": qty,
                        "price": price,
                        "charges": charges,
                        "stop_loss_price": sl_px,
                        "target_price": tgt_px,
                        "score": sc,
                        "thesis": f"[SL {curr}{sl_px} · Target {curr}{tgt_px} (1:2.1 R:R) · Fee {curr}{charges:.2f}] Quant {sc:+d} — " + "; ".join(rsn),
                        "rsi_14": item.get("rsi_14"),
                        "sma_20": item.get("sma_20"),
                        "sma_50": item.get("sma_50"),
                        "vwap": item.get("vwap"),
                        "sma_200": item.get("sma_200"),
                        "executed": True,
                    }
                )
                continue

        if not any(d["ticker"] == sym for d in decisions):
            hold_note = (
                f"[Daily loss limit ({daily_pnl_pct:+.2f}%)] "
                if daily_loss_halted
                else (
                    f"[1 sh {curr}{price:.0f} > max position cap] "
                    if sc >= min_buy_score and buys_this_cycle < max_buys_allowed and price > total_equity * 0.35
                    else ""
                )
            )
            decisions.append(
                {
                    "competitor": "python",
                    "ticker": sym,
                    "action": "HOLD",
                    "quantity": 0,
                    "price": price,
                    "score": sc,
                    "thesis": f"{hold_note}Quant {sc:+d} — " + "; ".join(rsn),
                    "rsi_14": item.get("rsi_14"),
                    "sma_20": item.get("sma_20"),
                    "sma_50": item.get("sma_50"),
                    "vwap": item.get("vwap"),
                    "sma_200": item.get("sma_200"),
                    "executed": False,
                }
            )

    return {
        "competitor": "python",
        "engine": "Python Quant (EMA20/50 + 200SMA + VWAP + RSI)",
        "decisions": decisions,
        "orders": executed_orders,
    }
