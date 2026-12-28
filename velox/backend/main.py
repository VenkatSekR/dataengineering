from __future__ import annotations

import logging
import sys
import threading
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Query, Request, Response
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

VELOX_ROOT = Path(__file__).resolve().parent.parent
if str(VELOX_ROOT) not in sys.path:
    sys.path.insert(0, str(VELOX_ROOT))

from agent import ArenaManager  # noqa: E402
from agent.ai_researcher import get_gemini_cooldowns  # noqa: E402
from backend.auth import AUTH_COOKIE_NAME, SESSION_TTL_SECONDS, AuthManager  # noqa: E402
from backend.portfolio import DEFAULT_STARTING_BALANCE, PortfolioStore  # noqa: E402
from backend.telemetry import telemetry_store  # noqa: E402
from middleware import (  # noqa: E402
    PRESET_STOCKS,
    US_PRESET_STOCKS,
    AngelSmartAPIClient,
    MarketDataService,
    configure_middleware,
    enrich_portfolio,
    get_market_clock,
    normalize_market,
    normalize_symbol,
)

logger = logging.getLogger("velox")

auth_manager = AuthManager()
smartapi_client = AngelSmartAPIClient()
market_service = MarketDataService(smartapi_client=smartapi_client)
portfolio_store = PortfolioStore()
portfolio_us_store = PortfolioStore(
    VELOX_ROOT / "backend" / "portfolio_us.json", currency_symbol="$"
)
arena_manager = ArenaManager(portfolio_store, market_service, market="IN")
arena_us_manager = ArenaManager(portfolio_us_store, market_service, market="US")


def _market_ctx(market: str):
    mkt = normalize_market(market)
    if mkt == "US":
        return mkt, portfolio_us_store, arena_us_manager, US_PRESET_STOCKS
    return mkt, portfolio_store, arena_manager, PRESET_STOCKS


@asynccontextmanager
async def lifespan(_: FastAPI):
    pin_hint = auth_manager.get_initial_pin_hint()
    if pin_hint:
        logger.warning("Velox PIN initialized in backend/auth_config.json: %s", pin_hint)
    threading.Thread(target=market_service.warm_presets, daemon=True).start()
    threading.Thread(
        target=smartapi_client.auto_connect_if_enabled,
        args=([p["symbol"] for p in PRESET_STOCKS],),
        daemon=True,
    ).start()
    arena_manager.start_autopilot_scheduler()
    arena_us_manager.start_autopilot_scheduler()
    yield
    arena_manager.stop_autopilot_scheduler()
    arena_us_manager.stop_autopilot_scheduler()


app = FastAPI(title="Velox Paper Trading API", version="1.0.0", lifespan=lifespan)
configure_middleware(app, auth_manager)


class LoginRequest(BaseModel):
    pin: str = Field(..., min_length=1, max_length=64)


class ChangePinRequest(BaseModel):
    current_pin: str = Field(..., min_length=1, max_length=64)
    new_pin: str = Field(..., min_length=4, max_length=32)


class TradeRequest(BaseModel):
    ticker: str = Field(..., min_length=1, max_length=32)
    side: Literal["BUY", "SELL"]
    quantity: float = Field(..., gt=0, le=10_000_000)
    product: Literal["DELIVERY", "INTRADAY"] = "DELIVERY"


class SquareOffRequest(BaseModel):
    target: Literal["human", "bots", "all"] = "human"


class ResetRequest(BaseModel):
    starting_balance: float = Field(default=DEFAULT_STARTING_BALANCE, gt=0, le=1_000_000_000)


def _client_ip(request: Request) -> str:
    peer = request.client.host if request.client else "unknown"
    # Only trust forwarding headers when coming through local reverse proxy / cloudflared tunnel
    if peer in ("127.0.0.1", "::1", "localhost"):
        forwarded = request.headers.get("cf-connecting-ip") or request.headers.get("x-forwarded-for")
        if forwarded:
            return forwarded.split(",")[0].strip()
    return peer


def _is_https(request: Request) -> bool:
    proto = request.headers.get("x-forwarded-proto", "")
    return request.url.scheme == "https" or proto.split(",")[0].strip().lower() == "https"


@app.get("/api/health")
def health():
    return {"status": "ok", "app": "Velox"}


@app.get("/api/auth/status")
def auth_status(request: Request):
    token = request.cookies.get(AUTH_COOKIE_NAME)
    return {"authenticated": auth_manager.verify_session_token(token)}


@app.post("/api/auth/login")
def auth_login(payload: LoginRequest, request: Request, response: Response):
    ip = _client_ip(request)
    ok, retry_after = auth_manager.verify_pin(payload.pin, ip)
    if retry_after > 0:
        raise HTTPException(
            status_code=429,
            detail=f"Too many failed PIN attempts. Try again in {retry_after}s.",
        )
    if not ok:
        raise HTTPException(status_code=401, detail="Incorrect PIN.")

    token = auth_manager.create_session_token()
    response.set_cookie(
        key=AUTH_COOKIE_NAME,
        value=token,
        max_age=SESSION_TTL_SECONDS,
        httponly=True,
        samesite="lax",
        secure=_is_https(request),
        path="/",
    )
    return {"authenticated": True}


@app.post("/api/auth/logout")
def auth_logout(response: Response):
    response.delete_cookie(key=AUTH_COOKIE_NAME, path="/")
    return {"authenticated": False}


@app.post("/api/auth/pin")
def update_pin(payload: ChangePinRequest, request: Request):
    ip = _client_ip(request)
    ok, retry_after = auth_manager.verify_pin(payload.current_pin, ip)
    if retry_after > 0:
        raise HTTPException(
            status_code=429,
            detail=f"Too many attempts. Try again in {retry_after}s.",
        )
    if not ok:
        raise HTTPException(status_code=401, detail="Current PIN is incorrect.")
    try:
        auth_manager.update_pin(payload.new_pin)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"updated": True}


@app.get("/api/presets")
def get_presets(market: str = Query(default="IN")):
    mkt, _, _, preset_list = _market_ctx(market)
    symbols = [p["symbol"] for p in preset_list]
    quotes = market_service.get_quotes(symbols, market=mkt)
    items = []
    for preset in preset_list:
        sym = preset["symbol"]
        q = quotes.get(sym, {})
        items.append(
            {
                **preset,
                "price": q.get("price"),
                "change_percent": q.get("change_percent"),
            }
        )
    return {
        "market": mkt,
        "presets": items,
        "usd_inr_rate": market_service.get_usd_inr_rate(),
        "market_clock": get_market_clock(mkt),
    }


@app.get("/api/search")
def search_stocks(q: str = Query(default="", max_length=40), market: str = Query(default="IN")):
    mkt = normalize_market(market)
    return {"market": mkt, "results": market_service.search_symbols(q, market=mkt)}


@app.get("/api/market/quote/{symbol}")
def get_quote(
    symbol: str,
    market: str = Query(default="IN"),
    force: bool = Query(default=False),
):
    try:
        return market_service.get_quote(symbol, market=market, force=force)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.get("/api/market/quotes")
def get_batch_quotes(symbols: str = Query(default=""), market: str = Query(default="IN")):
    symbol_list = [s.strip() for s in symbols.split(",") if s.strip()]
    if not symbol_list:
        return {"quotes": {}}
    return {"quotes": market_service.get_quotes(symbol_list, market=market)}


@app.get("/api/market/history/{symbol}")
def get_history(
    symbol: str,
    timeframe: str = Query(default="1M"),
    market: str = Query(default="IN"),
):
    try:
        return market_service.get_history(symbol, timeframe, market=market)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.get("/api/portfolio")
def get_portfolio(market: str = Query(default="IN")):
    mkt, store, _, _ = _market_ctx(market)
    snapshot = store.get_snapshot()
    data = enrich_portfolio(snapshot, market_service, market=mkt)
    data["usd_inr_rate"] = market_service.get_usd_inr_rate()
    data["market_clock"] = get_market_clock(mkt)
    return data


@app.post("/api/trade")
def execute_trade(payload: TradeRequest, market: str = Query(default="IN")):
    try:
        mkt, store, _, _ = _market_ctx(market)
        ticker = normalize_symbol(payload.ticker, mkt)
        quote = market_service.get_quote(ticker, market=mkt)
        price = float(quote["price"])
        order, snapshot = store.execute_trade(
            ticker=ticker,
            side=payload.side,
            quantity=payload.quantity,
            price=price,
            price_source=str(quote.get("price_source") or "LIVE_MARKET"),
            market_status=str(quote.get("market_status") or "OPEN"),
            apply_charges=(payload.product == "INTRADAY"),
            product=payload.product,
        )
        portfolio_data = enrich_portfolio(snapshot, market_service, market=mkt)
        fx_rate = market_service.get_usd_inr_rate()
        portfolio_data["usd_inr_rate"] = fx_rate
        portfolio_data["market_clock"] = get_market_clock(mkt)
        return {
            "order": order,
            "quote": quote,
            "portfolio": portfolio_data,
            "usd_inr_rate": fx_rate,
        }
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/intraday/square-off")
def square_off_intraday_positions(payload: SquareOffRequest, market: str = Query(default="IN")):
    try:
        mkt, store, mgr, _ = _market_ctx(market)
        res = mgr.square_off_intraday(target=payload.target, price_source="MANUAL_SQUARE_OFF")
        portfolio_data = enrich_portfolio(store.get_snapshot(), market_service, market=mkt)
        fx_rate = market_service.get_usd_inr_rate()
        portfolio_data["usd_inr_rate"] = fx_rate
        portfolio_data["market_clock"] = get_market_clock(mkt)
        return {
            **res,
            "portfolio": portfolio_data,
            "arena": mgr.get_arena_state(),
            "usd_inr_rate": fx_rate,
        }
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


class ArenaRunRequest(BaseModel):
    competitor: Literal["all", "ai", "python"] = "all"


class ArenaAutopilotRequest(BaseModel):
    enabled: bool
    interval_minutes: int | None = Field(default=None, ge=5, le=240)
    trading_style: Literal["SWING", "INTRADAY"] | None = None


class ArenaResetRequest(BaseModel):
    target: Literal["ai", "python", "bots", "all"] = "bots"
    starting_balance: float = Field(default=DEFAULT_STARTING_BALANCE, gt=0, le=1_000_000_000)


class ArenaConfigRequest(BaseModel):
    gemini_api_key: str | None = Field(default=None, max_length=256)
    watchlist: list[str] | None = None


class SmartApiConnectRequest(BaseModel):
    api_key: str | None = Field(default=None, max_length=128)
    client_id: str | None = Field(default=None, max_length=64)
    mpin: str | None = Field(default=None, max_length=32)
    totp_secret: str | None = Field(default=None, max_length=128)


class SmartApiDisconnectRequest(BaseModel):
    clear_credentials: bool = False


@app.get("/api/smartapi/status")
def smartapi_status():
    return smartapi_client.get_status()


@app.post("/api/smartapi/connect")
def smartapi_connect(payload: SmartApiConnectRequest):
    try:
        status = smartapi_client.connect(
            api_key=payload.api_key,
            client_id=payload.client_id,
            mpin=payload.mpin,
            totp_secret=payload.totp_secret,
            preset_symbols=[p["symbol"] for p in PRESET_STOCKS],
        )
        market_service.clear_in_cache()
        return status
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/smartapi/disconnect")
def smartapi_disconnect(payload: SmartApiDisconnectRequest | None = None):
    clear = bool(payload.clear_credentials) if payload else False
    status = smartapi_client.disconnect(clear_credentials=clear)
    market_service.clear_in_cache()
    return status


@app.post("/api/portfolio/reset")
def reset_portfolio(payload: ResetRequest, market: str = Query(default="IN")):
    try:
        mkt, store, _, _ = _market_ctx(market)
        snapshot = store.reset(payload.starting_balance)
        data = enrich_portfolio(snapshot, market_service, market=mkt)
        fx_rate = market_service.get_usd_inr_rate()
        data["usd_inr_rate"] = fx_rate
        data["market_clock"] = get_market_clock(mkt)
        return {"portfolio": data, "usd_inr_rate": fx_rate}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/arena")
def get_arena(market: str = Query(default="IN")):
    _, _, mgr, _ = _market_ctx(market)
    state = mgr.get_arena_state()
    state["usd_inr_rate"] = market_service.get_usd_inr_rate()
    return state


@app.post("/api/arena/run")
def run_arena(payload: ArenaRunRequest, market: str = Query(default="IN")):
    try:
        _, _, mgr, _ = _market_ctx(market)
        state = mgr.run_cycle(payload.competitor)
        state["usd_inr_rate"] = market_service.get_usd_inr_rate()
        return state
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/arena/autopilot")
def toggle_arena_autopilot(payload: ArenaAutopilotRequest, market: str = Query(default="IN")):
    _, _, mgr, _ = _market_ctx(market)
    state = mgr.set_autopilot(payload.enabled, payload.interval_minutes, payload.trading_style)
    state["usd_inr_rate"] = market_service.get_usd_inr_rate()
    return state


@app.post("/api/arena/reset")
def reset_arena(payload: ArenaResetRequest, market: str = Query(default="IN")):
    try:
        mkt, store, mgr, _ = _market_ctx(market)
        state = mgr.reset_arena(payload.target, payload.starting_balance)
        fx_rate = market_service.get_usd_inr_rate()
        state["usd_inr_rate"] = fx_rate
        if payload.target == "all":
            human_port = enrich_portfolio(store.get_snapshot(), market_service, market=mkt)
            human_port["usd_inr_rate"] = fx_rate
            human_port["market_clock"] = get_market_clock(mkt)
            state["human_portfolio"] = human_port
        return state
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/arena/config")
def update_arena_config(payload: ArenaConfigRequest, market: str = Query(default="IN")):
    try:
        mkt, _, mgr, _ = _market_ctx(market)
        if payload.gemini_api_key is not None:
            other_mgr = arena_us_manager if mkt == "IN" else arena_manager
            other_mgr.save_gemini_key_only(payload.gemini_api_key)
        state = mgr.update_config(
            gemini_api_key=payload.gemini_api_key,
            watchlist=payload.watchlist,
        )
        state["usd_inr_rate"] = market_service.get_usd_inr_rate()
        return state
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/telemetry")
def get_telemetry():
    in_state = arena_manager.get_arena_state()
    us_state = arena_us_manager.get_arena_state()
    return telemetry_store.get_snapshot(
        smartapi_status=smartapi_client.get_status(),
        gemini_cooldowns=get_gemini_cooldowns(),
        gemini_configured=bool(in_state.get("gemini_configured") or us_state.get("gemini_configured")),
        arena_in_autopilot=in_state.get("autopilot"),
        arena_us_autopilot=us_state.get("autopilot"),
    )


@app.post("/api/telemetry/reset")
def reset_telemetry():
    telemetry_store.reset_stats()
    return get_telemetry()


# Serve built React frontend if present
FRONTEND_DIST = VELOX_ROOT / "frontend" / "dist"
if FRONTEND_DIST.exists():
    assets_dir = FRONTEND_DIST / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

    @app.get("/{full_path:path}")
    def serve_spa(full_path: str):
        if full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="API route not found")
        target = FRONTEND_DIST / full_path
        if full_path and target.is_file():
            return FileResponse(target)
        return FileResponse(FRONTEND_DIST / "index.html")
