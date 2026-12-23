from __future__ import annotations

from typing import Any

from backend.portfolio import PortfolioStore


MAX_POSITION_WEIGHT = 0.20  # Max 20% of equity in any single stock
STOP_LOSS_PCT = -5.0        # Cut losers at -5%
TAKE_PROFIT_PCT = 9.0       # Lock gains at +9%


def _score_stock(item: dict[str, Any]) -> tuple[int, list[str]]:
    """Deterministic multi-factor technical scoring using SMA, RSI, Momentum, and Volume."""
    score = 0
    reasons: list[str] = []

    price = float(item["price"])
    sma_20 = float(item["sma_20"])
    sma_50 = float(item["sma_50"])
    rsi = item.get("rsi_14")
    mom_5d = float(item.get("momentum_5d_pct") or 0.0)
    mom_20d = float(item.get("momentum_20d_pct") or 0.0)
    vol_ratio = float(item.get("volume_ratio") or 1.0)

    # 1. Trend Alignment
    if sma_20 > sma_50:
        score += 2
        reasons.append(f"Golden trend (SMA20 ₹{sma_20} > SMA50 ₹{sma_50})")
    elif sma_20 < sma_50:
        score -= 1
        reasons.append(f"Downtrend (SMA20 ₹{sma_20} < SMA50 ₹{sma_50})")

    if price > sma_20:
        score += 1
        reasons.append(f"Price above SMA20 (+{round(((price - sma_20) / sma_20) * 100, 1)}%)")
    else:
        score -= 1
        reasons.append("Price below SMA20")

    # 2. RSI-14 Mean Reversion / Overbought Filter
    if rsi is not None:
        if rsi < 35:
            score += 2
            reasons.append(f"Oversold RSI ({rsi})")
        elif 40 <= rsi <= 64:
            score += 1
            reasons.append(f"Healthy RSI ({rsi})")
        elif rsi > 72:
            score -= 2
            reasons.append(f"Overbought RSI ({rsi})")

    # 3. Momentum + Volume Confirmation
    if mom_5d > 1.5 and vol_ratio >= 1.2:
        score += 1
        reasons.append(f"Volume breakout ({vol_ratio}x avg, 5D {mom_5d:+.1f}%)")
    elif mom_20d < -7.0:
        score -= 1
        reasons.append(f"Weak 20D momentum ({mom_20d:+.1f}%)")

    return score, reasons


def run_python_quant_cycle(
    store: PortfolioStore,
    research_items: list[dict[str, Any]],
) -> dict[str, Any]:
    """Run deterministic algorithmic strategy on portfolio_python.json."""
    snapshot = store.get_snapshot()
    cash = float(snapshot["cash_balance"])
    positions = snapshot.get("positions", {})

    quote_map = {item["symbol"]: item for item in research_items}
    market_val = sum(
        int(pos["quantity"]) * float(quote_map.get(sym, {}).get("price", pos["avg_buy_price"]))
        for sym, pos in positions.items()
    )
    total_equity = cash + market_val
    max_per_stock = total_equity * MAX_POSITION_WEIGHT

    decisions: list[dict[str, Any]] = []
    executed_orders: list[dict[str, Any]] = []

    scored: list[tuple[int, dict[str, Any], list[str]]] = []
    for item in research_items:
        sc, rsn = _score_stock(item)
        scored.append((sc, item, rsn))

    # First pass: evaluate exits on held positions (stop-loss, take-profit, or bearish flip)
    for sym, pos in list(positions.items()):
        item = quote_map.get(sym)
        if not item:
            continue
        price = float(item["price"])
        qty = int(pos["quantity"])
        avg_buy = float(pos["avg_buy_price"])
        pnl_pct = ((price - avg_buy) / avg_buy) * 100 if avg_buy > 0 else 0.0
        sc, rsn = _score_stock(item)

        sell_reason = None
        if pnl_pct <= STOP_LOSS_PCT:
            sell_reason = f"Stop-loss triggered ({pnl_pct:+.2f}% <= {STOP_LOSS_PCT}%)"
        elif pnl_pct >= TAKE_PROFIT_PCT:
            sell_reason = f"Take-profit target hit ({pnl_pct:+.2f}% >= +{TAKE_PROFIT_PCT}%)"
        elif sc <= -2:
            sell_reason = f"Bearish quant reversal (Score {sc}): " + "; ".join(rsn)

        if sell_reason:
            order, snapshot = store.execute_trade(
                ticker=sym,
                side="SELL",
                quantity=qty,
                price=price,
                price_source=str(item.get("price_source") or "CLOSING_PRICE"),
                market_status=str(item.get("market_status") or "CLOSED"),
            )
            executed_orders.append(order)
            cash = float(snapshot["cash_balance"])
            positions = snapshot.get("positions", {})
            decisions.append(
                {
                    "competitor": "python",
                    "ticker": sym,
                    "action": "SELL",
                    "quantity": qty,
                    "price": price,
                    "score": sc,
                    "thesis": sell_reason,
                    "rsi_14": item.get("rsi_14"),
                    "sma_20": item.get("sma_20"),
                    "sma_50": item.get("sma_50"),
                    "executed": True,
                }
            )

    # Second pass: buy highest-scoring opportunities within strict risk caps
    scored.sort(key=lambda tup: tup[0], reverse=True)
    buys_this_cycle = 0

    for sc, item, rsn in scored:
        sym = item["symbol"]
        price = float(item["price"])
        existing_pos = positions.get(sym)
        current_value = int(existing_pos["quantity"]) * price if existing_pos else 0.0

        if sc >= 3 and buys_this_cycle < 2 and current_value < max_per_stock * 0.85 and cash > price:
            budget = min(cash, max_per_stock - current_value, total_equity * 0.16)
            qty = int(budget // price)
            if qty >= 1:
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
                buys_this_cycle += 1
                decisions.append(
                    {
                        "competitor": "python",
                        "ticker": sym,
                        "action": "BUY",
                        "quantity": qty,
                        "price": price,
                        "score": sc,
                        "thesis": f"Quant Score {sc:+d}/6 — " + "; ".join(rsn),
                        "rsi_14": item.get("rsi_14"),
                        "sma_20": item.get("sma_20"),
                        "sma_50": item.get("sma_50"),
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
                    "quantity": 0,
                    "price": price,
                    "score": sc,
                    "thesis": f"Quant Score {sc:+d}/6 — " + "; ".join(rsn),
                    "rsi_14": item.get("rsi_14"),
                    "sma_20": item.get("sma_20"),
                    "sma_50": item.get("sma_50"),
                    "executed": False,
                }
            )

    return {
        "competitor": "python",
        "engine": "Python Quant (SMA20/50 + RSI-14 + Momentum)",
        "decisions": decisions,
        "orders": executed_orders,
    }
