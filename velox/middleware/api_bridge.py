from __future__ import annotations

import time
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


def enrich_portfolio(snapshot: dict, market_service: MarketDataService) -> dict:
    """Join stored portfolio positions with 20s TTL-cached market quotes."""
    positions_dict: dict = snapshot.get("positions", {})
    tickers = list(positions_dict.keys())
    quotes = market_service.get_quotes(tickers) if tickers else {}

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
    cash_balance = round(float(snapshot["cash_balance"]), 2)
    invested_value = round(invested_value, 2)
    market_value = round(market_value, 2)
    unrealized_pnl_total = round(market_value - invested_value, 2)
    unrealized_pnl_pct_total = (
        round((unrealized_pnl_total / invested_value) * 100, 2) if invested_value > 0 else 0.0
    )

    return {
        "starting_balance": round(float(snapshot["starting_balance"]), 2),
        "cash_balance": cash_balance,
        "invested_value": invested_value,
        "market_value": market_value,
        "total_equity": round(cash_balance + market_value, 2),
        "unrealized_pnl": unrealized_pnl_total,
        "unrealized_pnl_pct": unrealized_pnl_pct_total,
        "positions": enriched_positions,
        "orders": snapshot.get("orders", []),
        "updated_at": snapshot.get("updated_at"),
    }
