from __future__ import annotations

import time
from datetime import datetime, timedelta, timezone
from typing import TYPE_CHECKING

IST = timezone(timedelta(hours=5, minutes=30))

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from backend.portfolio import calculate_charge_breakdown

from .market import MarketDataService

if TYPE_CHECKING:
    from backend.auth import AuthManager

PUBLIC_API_PATHS = {
    "/api/health",
    "/api/auth/status",
    "/api/auth/login",
    "/api/auth/logout",
}


def configure_middleware(app: FastAPI, auth_manager: AuthManager) -> None:
    """Attach scoped CORS, API session auth, security headers, and timing headers."""
    app.add_middleware(
        CORSMiddleware,
        allow_origin_regex=(
            r"^https?://(localhost|127\.0\.0\.1|192\.168\.\d+\.\d+|"
            r"10\.\d+\.\d+\.\d+|172\.(1[6-9]|2\d|3[01])\.\d+\.\d+)(:\d+)?$"
        ),
        allow_credentials=True,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["Content-Type", "Authorization"],
    )

    @app.middleware("http")
    async def security_and_auth_middleware(request: Request, call_next):
        start = time.perf_counter()
        path = request.url.path

        if (
            path.startswith("/api/")
            and request.method != "OPTIONS"
            and path not in PUBLIC_API_PATHS
        ):
            token = request.cookies.get("velox_session")
            if not token:
                auth_header = request.headers.get("authorization", "")
                if auth_header.lower().startswith("bearer "):
                    token = auth_header[7:].strip()

            if not auth_manager.verify_session_token(token):
                return JSONResponse(
                    status_code=401,
                    content={"detail": "Session locked. Enter your Velox PIN to continue."},
                )

        response = await call_next(request)
        elapsed_ms = (time.perf_counter() - start) * 1000
        response.headers["X-Process-Time-Ms"] = f"{elapsed_ms:.2f}"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "same-origin"
        if path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response


def _fmt_qty(val: float | int | None) -> float | int:
    q = round(float(val or 0.0), 4)
    return int(q) if abs(q - round(q)) < 1e-6 else q


def enrich_portfolio(
    snapshot: dict,
    market_service: MarketDataService,
    market: str = "IN",
) -> dict:
    """Join stored portfolio positions with cached market quotes."""
    positions_dict: dict = snapshot.get("positions", {})
    intraday_dict: dict = snapshot.get("intraday_positions", {})
    tickers = list(set(list(positions_dict.keys()) + list(intraday_dict.keys())))
    quotes = market_service.get_quotes(tickers, market=market) if tickers else {}

    enriched_positions = []
    invested_value = 0.0
    market_value = 0.0

    for ticker, pos in positions_dict.items():
        qty = _fmt_qty(pos["quantity"])
        avg_price = float(pos["avg_buy_price"])
        quote = quotes.get(ticker)
        current_price = float(quote["price"]) if quote else avg_price
        cost_basis = round(qty * avg_price, 2)
        pos_market_val = round(qty * current_price, 2)
        unrealized_pnl = round(pos_market_val - cost_basis, 2)
        unrealized_pnl_pct = (
            round((unrealized_pnl / cost_basis) * 100, 2) if cost_basis > 0 else 0.0
        )

        invested_value += cost_basis
        market_value += pos_market_val

        enriched_positions.append(
            {
                "ticker": ticker,
                "name": quote["name"] if quote else ticker.replace(".NS", ""),
                "product": "DELIVERY",
                "direction": "LONG",
                "quantity": qty,
                "avg_buy_price": round(avg_price, 2),
                "current_price": round(current_price, 2),
                "day_change": quote.get("change", 0.0) if quote else 0.0,
                "day_change_percent": quote.get("change_percent", 0.0) if quote else 0.0,
                "cost_basis": cost_basis,
                "market_value": pos_market_val,
                "unrealized_pnl": unrealized_pnl,
                "unrealized_pnl_pct": unrealized_pnl_pct,
                "date": pos.get("date") or pos.get("updated_at"),
            }
        )

    enriched_intraday = []
    intraday_margin_used = 0.0
    intraday_notional_value = 0.0
    intraday_unrealized_pnl = 0.0
    default_lev = 4.0 if str(market).upper() == "US" else 5.0

    for ticker, pos in intraday_dict.items():
        qty = _fmt_qty(pos["quantity"])
        avg_entry = float(pos["avg_entry_price"])
        direction = str(pos.get("direction", "LONG"))
        leverage = float(pos.get("leverage", default_lev))
        margin_blocked = round(float(pos.get("margin_blocked", round((qty * avg_entry) / leverage, 2))), 2)
        quote = quotes.get(ticker)
        current_price = float(quote["price"]) if quote else avg_entry
        cost_basis = round(qty * avg_entry, 2)
        pos_notional = round(qty * current_price, 2)
        pnl = (
            round((current_price - avg_entry) * qty, 2)
            if direction == "LONG"
            else round((avg_entry - current_price) * qty, 2)
        )
        pnl_pct = round((pnl / cost_basis) * 100, 2) if cost_basis > 0 else 0.0
        margin_roi_pct = round((pnl / margin_blocked) * 100, 2) if margin_blocked > 0 else 0.0

        intraday_margin_used += margin_blocked
        intraday_notional_value += pos_notional
        intraday_unrealized_pnl += pnl

        enriched_intraday.append(
            {
                "ticker": ticker,
                "name": quote["name"] if quote else ticker.replace(".NS", ""),
                "product": "INTRADAY",
                "direction": direction,
                "leverage": leverage,
                "quantity": qty,
                "avg_entry_price": round(avg_entry, 2),
                "avg_buy_price": round(avg_entry, 2),
                "current_price": round(current_price, 2),
                "day_change": quote.get("change", 0.0) if quote else 0.0,
                "day_change_percent": quote.get("change_percent", 0.0) if quote else 0.0,
                "margin_blocked": margin_blocked,
                "cost_basis": cost_basis,
                "market_value": pos_notional,
                "unrealized_pnl": pnl,
                "unrealized_pnl_pct": pnl_pct,
                "margin_roi_pct": margin_roi_pct,
                "date": pos.get("date") or pos.get("updated_at"),
            }
        )

    enriched_positions.sort(key=lambda item: item["market_value"], reverse=True)
    enriched_intraday.sort(key=lambda item: abs(item["unrealized_pnl"]), reverse=True)
    starting_balance = round(float(snapshot["starting_balance"]), 2)
    cash_balance = round(float(snapshot["cash_balance"]), 2)
    invested_value = round(invested_value, 2)
    market_value = round(market_value, 2)
    intraday_margin_used = round(intraday_margin_used, 2)
    intraday_notional_value = round(intraday_notional_value, 2)
    intraday_unrealized_pnl = round(intraday_unrealized_pnl, 2)
    total_equity = round(cash_balance + market_value + intraday_margin_used + intraday_unrealized_pnl, 2)
    unrealized_pnl_total = round((market_value - invested_value) + intraday_unrealized_pnl, 2)
    deployed_capital = round(invested_value + intraday_margin_used, 2)
    unrealized_pnl_pct_total = (
        round((unrealized_pnl_total / deployed_capital) * 100, 2) if deployed_capital > 0 else 0.0
    )

    orders = snapshot.get("orders", [])
    liquidation_summary = _compute_liquidation_summary(
        market="US" if str(market).upper() == "US" else "IN",
        cash_balance=cash_balance,
        invested_value=invested_value,
        market_value=market_value,
        intraday_margin_used=intraday_margin_used,
        intraday_unrealized_pnl=intraday_unrealized_pnl,
        total_equity=total_equity,
        unrealized_pnl_total=unrealized_pnl_total,
        enriched_positions=enriched_positions,
        enriched_intraday=enriched_intraday,
    )
    simulation = _compute_simulation_analytics(
        market="US" if str(market).upper() == "US" else "IN",
        starting_balance=starting_balance,
        cash_balance=cash_balance,
        market_value=market_value,
        total_equity=total_equity,
        unrealized_pnl=unrealized_pnl_total,
        enriched_positions=enriched_positions,
        enriched_intraday=enriched_intraday,
        orders=orders,
    )

    return {
        "market": "US" if str(market).upper() == "US" else "IN",
        "currency": "USD" if str(market).upper() == "US" else "INR",
        "starting_balance": starting_balance,
        "cash_balance": cash_balance,
        "invested_value": invested_value,
        "market_value": market_value,
        "intraday_margin_used": intraday_margin_used,
        "intraday_notional_value": intraday_notional_value,
        "intraday_unrealized_pnl": intraday_unrealized_pnl,
        "total_equity": total_equity,
        "unrealized_pnl": unrealized_pnl_total,
        "unrealized_pnl_pct": unrealized_pnl_pct_total,
        "positions": enriched_positions,
        "intraday_positions": enriched_intraday,
        "orders": orders,
        "liquidation_summary": liquidation_summary,
        "simulation": simulation,
        "updated_at": snapshot.get("updated_at"),
    }


def _holding_days(raw_date: str | None) -> int:
    if not raw_date:
        return 0
    try:
        dt = datetime.fromisoformat(str(raw_date))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return max(0, (datetime.now(timezone.utc) - dt.astimezone(timezone.utc)).days)
    except ValueError:
        return 0


def _compute_liquidation_summary(
    *,
    market: str,
    cash_balance: float,
    invested_value: float,
    market_value: float,
    intraday_margin_used: float,
    intraday_unrealized_pnl: float,
    total_equity: float,
    unrealized_pnl_total: float,
    enriched_positions: list[dict],
    enriched_intraday: list[dict],
) -> dict:
    """Calculate live total liquid credit to bank if all current holdings are sold now,
    separating Intraday (MIS), Short-Term Delivery (<365d), and Long-Term Delivery (>=365d).
    """
    curr = "$" if market == "US" else "₹"
    totals = {
        "brokerage": 0.0,
        "stt": 0.0,
        "exchange_sebi": 0.0,
        "gst": 0.0,
        "stamp_duty": 0.0,
        "dp_charge": 0.0,
        "spread_cost": 0.0,
        "sec_taf": 0.0,
    }
    per_holding: list[dict] = []
    bucket_pnls = {"INTRADAY": 0.0, "STCG": 0.0, "LTCG": 0.0}

    for pos in enriched_positions:
        mv = float(pos["market_value"])
        bd = calculate_charge_breakdown("SELL", mv, currency_symbol=curr, product="DELIVERY")
        for k in totals:
            totals[k] += bd[k]
        days_held = _holding_days(pos.get("date"))
        tax_bucket = "LTCG" if days_held >= 365 else "STCG"
        net_pos_pnl = round(float(pos["unrealized_pnl"]) - bd["total"], 2)
        bucket_pnls[tax_bucket] += net_pos_pnl
        per_holding.append(
            {
                "ticker": pos["ticker"],
                "name": pos["name"],
                "product": "DELIVERY",
                "direction": "LONG",
                "days_held": days_held,
                "tax_bucket": tax_bucket,
                "quantity": pos["quantity"],
                "cost_basis": pos["cost_basis"],
                "gross_proceeds": mv,
                "unrealized_pnl": pos["unrealized_pnl"],
                "unrealized_pnl_pct": pos["unrealized_pnl_pct"],
                "deductions": bd["total"],
                "net_credit": round(mv - bd["total"], 2),
                "breakdown": bd,
            }
        )

    for pos in enriched_intraday:
        notional = float(pos["market_value"])
        close_side = "SELL" if pos.get("direction", "LONG") == "LONG" else "BUY"
        bd = calculate_charge_breakdown(close_side, notional, currency_symbol=curr, product="INTRADAY")
        for k in totals:
            totals[k] += bd[k]
        gross_release = round(float(pos["margin_blocked"]) + float(pos["unrealized_pnl"]), 2)
        net_pos_pnl = round(float(pos["unrealized_pnl"]) - bd["total"], 2)
        bucket_pnls["INTRADAY"] += net_pos_pnl
        per_holding.append(
            {
                "ticker": pos["ticker"],
                "name": pos["name"],
                "product": "INTRADAY",
                "direction": pos.get("direction", "LONG"),
                "days_held": 0,
                "tax_bucket": "INTRADAY",
                "quantity": pos["quantity"],
                "cost_basis": pos["margin_blocked"],
                "gross_proceeds": gross_release,
                "unrealized_pnl": pos["unrealized_pnl"],
                "unrealized_pnl_pct": pos["unrealized_pnl_pct"],
                "deductions": bd["total"],
                "net_credit": round(gross_release - bd["total"], 2),
                "breakdown": bd,
            }
        )

    rounded_totals = {k: round(v, 2) for k, v in totals.items()}
    total_deductions = round(sum(rounded_totals.values()), 2)
    intraday_release_value = round(intraday_margin_used + intraday_unrealized_pnl, 2)
    gross_holdings_proceeds = round(market_value + intraday_release_value, 2)
    net_holdings_proceeds = round(gross_holdings_proceeds - total_deductions, 2)
    net_credit_to_bank = round(max(0.0, cash_balance + net_holdings_proceeds), 2)
    net_pnl_after_deductions = round(unrealized_pnl_total - total_deductions, 2)

    intraday_rate = 30.0 if market == "IN" else 22.0
    stcg_rate = 20.0 if market == "IN" else 22.0
    ltcg_rate = 12.5 if market == "IN" else 15.0
    ltcg_exemption = 125000.0 if market == "IN" else 0.0

    # Capital gains & intraday tax apply only on net gains (overall net loss => ₹0 / $0 tax)
    intraday_pnl = round(bucket_pnls["INTRADAY"], 2)
    stcg_pnl = round(bucket_pnls["STCG"], 2)
    ltcg_pnl = round(bucket_pnls["LTCG"], 2)

    if net_pnl_after_deductions <= 0:
        intraday_tax = 0.0
        stcg_tax = 0.0
        ltcg_tax = 0.0
    else:
        # Offset any bucket losses proportionally across profitable buckets before LTCG exemption
        pos_total = max(0.0, intraday_pnl) + max(0.0, stcg_pnl) + max(0.0, ltcg_pnl)
        neg_total = max(0.0, -intraday_pnl) + max(0.0, -stcg_pnl) + max(0.0, -ltcg_pnl)
        offset_ratio = max(0.0, (pos_total - neg_total) / pos_total) if pos_total > 0 else 0.0
        eff_intra = max(0.0, intraday_pnl) * offset_ratio
        eff_stcg = max(0.0, stcg_pnl) * offset_ratio
        eff_ltcg = max(0.0, ltcg_pnl) * offset_ratio
        intraday_tax = round(eff_intra * (intraday_rate / 100.0), 2)
        stcg_tax = round(eff_stcg * (stcg_rate / 100.0), 2)
        ltcg_tax = round(max(0.0, eff_ltcg - ltcg_exemption) * (ltcg_rate / 100.0), 2)

    est_total_tax = round(intraday_tax + stcg_tax + ltcg_tax, 2)
    post_tax_bank_credit = round(max(0.0, net_credit_to_bank - est_total_tax), 2)
    status = (
        "PROFIT"
        if net_pnl_after_deductions > 0.005
        else ("LOSS" if net_pnl_after_deductions < -0.005 else "FLAT")
    )

    return {
        "market": market,
        "has_positions": len(per_holding) > 0,
        "holdings_count": len(per_holding),
        "delivery_count": len(enriched_positions),
        "intraday_count": len(enriched_intraday),
        "cash_balance": cash_balance,
        "cost_basis_total": round(invested_value + intraday_margin_used, 2),
        "delivery_sell_value": market_value,
        "intraday_release_value": intraday_release_value,
        "gross_holdings_proceeds": gross_holdings_proceeds,
        "gross_equity": total_equity,
        "gross_pnl": unrealized_pnl_total,
        "deductions": {
            **rounded_totals,
            "total": total_deductions,
        },
        "net_holdings_proceeds": net_holdings_proceeds,
        "net_pnl_after_deductions": net_pnl_after_deductions,
        "net_credit_to_bank": net_credit_to_bank,
        "tax_rate_pct": stcg_rate,
        "est_stcg_tax": est_total_tax,
        "tax_breakdown": {
            "intraday_net_pnl": intraday_pnl,
            "intraday_rate_pct": intraday_rate,
            "intraday_tax": intraday_tax,
            "stcg_net_pnl": stcg_pnl,
            "stcg_rate_pct": stcg_rate,
            "stcg_tax": stcg_tax,
            "ltcg_net_pnl": ltcg_pnl,
            "ltcg_rate_pct": ltcg_rate,
            "ltcg_exemption": ltcg_exemption,
            "ltcg_tax": ltcg_tax,
            "total_tax": est_total_tax,
        },
        "post_tax_bank_credit": post_tax_bank_credit,
        "status": status,
        "per_holding": per_holding,
    }


def _parse_iso_ts(raw: str | None, fallback: int) -> int:
    if not raw:
        return fallback
    try:
        dt = datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=IST)
        return int(dt.timestamp())
    except ValueError:
        return fallback


def _compute_simulation_analytics(
    *,
    market: str = "IN",
    starting_balance: float,
    cash_balance: float,
    market_value: float,
    total_equity: float,
    unrealized_pnl: float,
    enriched_positions: list[dict],
    enriched_intraday: list[dict],
    orders: list[dict],
) -> dict:
    buy_orders = 0
    sell_orders = 0
    total_turnover = 0.0
    realized_pnl_total = 0.0
    closed_pnls: list[dict] = []

    for ord_item in orders:
        side = ord_item.get("side")
        total_turnover += float(ord_item.get("total") or 0.0)
        if side == "BUY":
            buy_orders += 1
        elif side == "SELL":
            sell_orders += 1
        rpnl = ord_item.get("realized_pnl")
        if rpnl is not None:
            val = float(rpnl)
            realized_pnl_total += val
            closed_pnls.append(
                {
                    "ticker": ord_item.get("ticker", ""),
                    "realized_pnl": round(val, 2),
                    "timestamp": ord_item.get("timestamp", ""),
                }
            )

    winning_trades = sum(1 for c in closed_pnls if c["realized_pnl"] > 0)
    losing_trades = sum(1 for c in closed_pnls if c["realized_pnl"] < 0)
    closed_count = len(closed_pnls)
    win_rate_pct = round((winning_trades / closed_count) * 100, 1) if closed_count > 0 else 0.0

    best_trade = max(closed_pnls, key=lambda c: c["realized_pnl"]) if closed_pnls else None
    worst_trade = min(closed_pnls, key=lambda c: c["realized_pnl"]) if closed_pnls else None

    total_return = round(total_equity - starting_balance, 2)
    total_return_pct = (
        round((total_return / starting_balance) * 100, 2) if starting_balance > 0 else 0.0
    )

    # Allocation breakdown (delivery holdings + intraday margin + cash reserve)
    allocation = []
    for pos in enriched_positions:
        val = float(pos["market_value"])
        pct = round((val / total_equity) * 100, 1) if total_equity > 0 else 0.0
        allocation.append(
            {
                "label": pos["ticker"].replace(".NS", ""),
                "ticker": pos["ticker"],
                "value": round(val, 2),
                "pct": pct,
                "pnl": pos["unrealized_pnl"],
                "pnl_pct": pos["unrealized_pnl_pct"],
                "is_cash": False,
            }
        )
    for pos in enriched_intraday:
        equity_slice = round(float(pos["margin_blocked"]) + float(pos["unrealized_pnl"]), 2)
        pct = round((max(0.0, equity_slice) / total_equity) * 100, 1) if total_equity > 0 else 0.0
        dir_tag = "S" if pos.get("direction") == "SHORT" else "L"
        allocation.append(
            {
                "label": f"{pos['ticker'].replace('.NS', '')} MIS-{dir_tag}",
                "ticker": pos["ticker"],
                "value": max(0.0, equity_slice),
                "pct": pct,
                "pnl": pos["unrealized_pnl"],
                "pnl_pct": pos["unrealized_pnl_pct"],
                "is_cash": False,
            }
        )
    if cash_balance > 0 or not allocation:
        cash_pct = round((cash_balance / total_equity) * 100, 1) if total_equity > 0 else 100.0
        allocation.append(
            {
                "label": "Cash Reserve",
                "ticker": None,
                "value": round(cash_balance, 2),
                "pct": cash_pct,
                "pnl": 0.0,
                "pnl_pct": 0.0,
                "is_cash": True,
            }
        )

    # Chronological equity curve reconstruction (supports Delivery + Intraday MIS Long & Short)
    now_ts = int(datetime.now(timezone.utc).timestamp())
    equity_curve: list[dict] = []
    leverage = 4.0 if str(market).upper() == "US" else 5.0
    chronological = sorted(orders, key=lambda o: _parse_iso_ts(o.get("timestamp"), 0))

    if chronological:
        first_ts = _parse_iso_ts(chronological[0].get("timestamp"), now_ts - 60)
        start_ts = min(first_ts - 60, now_ts - 120)
        equity_curve.append({"time": start_ts, "value": round(starting_balance, 2)})

        running_cash = starting_balance
        held_qty: dict[str, float] = {}
        open_intraday: dict[str, dict] = {}
        last_price: dict[str, float] = {}
        prev_ts = start_ts

        for ord_item in chronological:
            sym = ord_item.get("ticker", "")
            qty = float(ord_item.get("quantity") or 0)
            px = float(ord_item.get("price") or 0.0)
            tot = float(ord_item.get("total") or 0.0)
            charges = float(ord_item.get("charges") or 0.0)
            side = ord_item.get("side")
            prod = ord_item.get("product", "DELIVERY")

            if prod == "INTRADAY":
                pos = open_intraday.get(sym)
                is_opening = (
                    pos is None
                    or (pos["direction"] == "LONG" and side == "BUY")
                    or (pos["direction"] == "SHORT" and side == "SELL")
                )
                raw_margin = ord_item.get("margin_used")
                if is_opening:
                    margin_used = float(raw_margin) if raw_margin is not None else round(tot / leverage, 2)
                    running_cash = max(0.0, running_cash - (margin_used + charges))
                    if pos:
                        old_q = pos["qty"]
                        new_q = old_q + qty
                        pos["avg"] = ((old_q * pos["avg"]) + tot) / new_q if new_q > 0 else px
                        pos["qty"] = new_q
                        pos["margin"] += margin_used
                    else:
                        open_intraday[sym] = {
                            "direction": "LONG" if side == "BUY" else "SHORT",
                            "qty": qty,
                            "avg": px,
                            "margin": margin_used,
                        }
                else:
                    if raw_margin is not None:
                        margin_used = float(raw_margin)
                    elif pos["qty"] > 0 and qty >= pos["qty"]:
                        margin_used = pos["margin"]
                    else:
                        margin_used = round(pos["margin"] * (qty / max(1e-6, pos["qty"])), 2)
                    close_q = min(qty, pos["qty"])
                    fallback_rpnl = (
                        (px - pos["avg"]) * close_q
                        if pos["direction"] == "LONG"
                        else (pos["avg"] - px) * close_q
                    )
                    rpnl = (
                        float(ord_item["realized_pnl"])
                        if ord_item.get("realized_pnl") is not None
                        else fallback_rpnl
                    )
                    running_cash = max(0.0, running_cash + margin_used + rpnl)
                    rem_q = round(max(0.0, pos["qty"] - qty), 4)
                    if rem_q <= 1e-6:
                        del open_intraday[sym]
                    else:
                        pos["qty"] = rem_q
                        pos["margin"] = max(0.0, pos["margin"] - margin_used)
            elif side == "BUY":
                running_cash = max(0.0, running_cash - (tot + charges))
                held_qty[sym] = round(held_qty.get(sym, 0.0) + qty, 4)
            elif side == "SELL":
                running_cash = max(0.0, running_cash + (tot - charges))
                held_qty[sym] = round(max(0.0, held_qty.get(sym, 0.0) - qty), 4)
            if px > 0:
                last_price[sym] = px

            delivery_mtm = sum(
                q * last_price.get(s, 0.0) for s, q in held_qty.items() if q > 0
            )
            intraday_mtm = sum(
                pos["margin"]
                + (
                    (last_price.get(s, pos["avg"]) - pos["avg"]) * pos["qty"]
                    if pos["direction"] == "LONG"
                    else (pos["avg"] - last_price.get(s, pos["avg"])) * pos["qty"]
                )
                for s, pos in open_intraday.items()
                if pos["qty"] > 0
            )
            ts = _parse_iso_ts(ord_item.get("timestamp"), prev_ts + 1)
            if ts <= prev_ts:
                ts = prev_ts + 1
            prev_ts = ts
            equity_curve.append(
                {"time": ts, "value": round(running_cash + delivery_mtm + intraday_mtm, 2)}
            )

        final_ts = max(now_ts, prev_ts + 1)
        equity_curve.append({"time": final_ts, "value": round(total_equity, 2)})
    else:
        equity_curve = [
            {"time": now_ts - 3600, "value": round(starting_balance, 2)},
            {"time": now_ts, "value": round(total_equity, 2)},
        ]

    return {
        "starting_balance": starting_balance,
        "total_equity": total_equity,
        "total_return": total_return,
        "total_return_pct": total_return_pct,
        "realized_pnl": round(realized_pnl_total, 2),
        "unrealized_pnl": unrealized_pnl,
        "total_orders": len(orders),
        "buy_orders": buy_orders,
        "sell_orders": sell_orders,
        "closed_trades": closed_count,
        "winning_trades": winning_trades,
        "losing_trades": losing_trades,
        "win_rate_pct": win_rate_pct,
        "total_turnover": round(total_turnover, 2),
        "best_trade": best_trade,
        "worst_trade": worst_trade,
        "allocation": allocation,
        "equity_curve": equity_curve,
    }
