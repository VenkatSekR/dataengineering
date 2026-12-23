from __future__ import annotations

import time
from datetime import datetime, timezone
from typing import TYPE_CHECKING

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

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


def enrich_portfolio(
    snapshot: dict,
    market_service: MarketDataService,
    market: str = "IN",
) -> dict:
    """Join stored portfolio positions with cached market quotes."""
    positions_dict: dict = snapshot.get("positions", {})
    tickers = list(positions_dict.keys())
    quotes = market_service.get_quotes(tickers, market=market) if tickers else {}

    enriched_positions = []
    invested_value = 0.0
    market_value = 0.0

    for ticker, pos in positions_dict.items():
        qty = int(pos["quantity"])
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

    enriched_positions.sort(key=lambda item: item["market_value"], reverse=True)
    starting_balance = round(float(snapshot["starting_balance"]), 2)
    cash_balance = round(float(snapshot["cash_balance"]), 2)
    invested_value = round(invested_value, 2)
    market_value = round(market_value, 2)
    total_equity = round(cash_balance + market_value, 2)
    unrealized_pnl_total = round(market_value - invested_value, 2)
    unrealized_pnl_pct_total = (
        round((unrealized_pnl_total / invested_value) * 100, 2) if invested_value > 0 else 0.0
    )

    orders = snapshot.get("orders", [])
    simulation = _compute_simulation_analytics(
        starting_balance=starting_balance,
        cash_balance=cash_balance,
        market_value=market_value,
        total_equity=total_equity,
        unrealized_pnl=unrealized_pnl_total,
        enriched_positions=enriched_positions,
        orders=orders,
    )

    return {
        "market": "US" if str(market).upper() == "US" else "IN",
        "currency": "USD" if str(market).upper() == "US" else "INR",
        "starting_balance": starting_balance,
        "cash_balance": cash_balance,
        "invested_value": invested_value,
        "market_value": market_value,
        "total_equity": total_equity,
        "unrealized_pnl": unrealized_pnl_total,
        "unrealized_pnl_pct": unrealized_pnl_pct_total,
        "positions": enriched_positions,
        "orders": orders,
        "simulation": simulation,
        "updated_at": snapshot.get("updated_at"),
    }


def _parse_iso_ts(raw: str | None, fallback: int) -> int:
    if not raw:
        return fallback
    try:
        return int(datetime.fromisoformat(raw).timestamp())
    except ValueError:
        return fallback


def _compute_simulation_analytics(
    *,
    starting_balance: float,
    cash_balance: float,
    market_value: float,
    total_equity: float,
    unrealized_pnl: float,
    enriched_positions: list[dict],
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

    # Allocation breakdown (holdings + cash reserve)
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

    # Chronological equity curve reconstruction
    now_ts = int(datetime.now(timezone.utc).timestamp())
    equity_curve: list[dict] = []
    chronological = list(reversed(orders))

    if chronological:
        first_ts = _parse_iso_ts(chronological[0].get("timestamp"), now_ts - 60)
        start_ts = min(first_ts - 60, now_ts - 120)
        equity_curve.append({"time": start_ts, "value": round(starting_balance, 2)})

        running_cash = starting_balance
        held_qty: dict[str, int] = {}
        last_price: dict[str, float] = {}
        prev_ts = start_ts

        for ord_item in chronological:
            sym = ord_item.get("ticker", "")
            qty = int(ord_item.get("quantity") or 0)
            px = float(ord_item.get("price") or 0.0)
            tot = float(ord_item.get("total") or 0.0)
            side = ord_item.get("side")

            if side == "BUY":
                running_cash -= tot
                held_qty[sym] = held_qty.get(sym, 0) + qty
            elif side == "SELL":
                running_cash += tot
                held_qty[sym] = max(0, held_qty.get(sym, 0) - qty)
            if px > 0:
                last_price[sym] = px

            mark_to_market = sum(
                q * last_price.get(s, 0.0) for s, q in held_qty.items() if q > 0
            )
            ts = _parse_iso_ts(ord_item.get("timestamp"), prev_ts + 1)
            if ts <= prev_ts:
                ts = prev_ts + 1
            prev_ts = ts
            equity_curve.append(
                {"time": ts, "value": round(running_cash + mark_to_market, 2)}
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
