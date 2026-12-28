from __future__ import annotations

import logging
import math
import threading
import time
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FuturesTimeout
from datetime import datetime, timedelta, timezone
from typing import Any, Literal
from zoneinfo import ZoneInfo

import yfinance as yf
from cachetools import TTLCache

logger = logging.getLogger("velox.market")

IST = timezone(timedelta(hours=5, minutes=30))
US_ET = ZoneInfo("America/New_York")
CACHE_TTL_SECONDS = 20
FX_CACHE_TTL_SECONDS = 300
DEFAULT_USD_INR_RATE = 92.85
YF_TIMEOUT_SECONDS = 8.0

MarketCode = Literal["IN", "US"]


def normalize_market(raw_market: str | None) -> MarketCode:
    return "US" if (raw_market or "").strip().upper() == "US" else "IN"


def _fmt_12h_ist(dt_ist: datetime) -> str:
    return dt_ist.strftime("%I:%M:%S %p IST").lstrip("0")


NSE_HOLIDAYS: set[str] = {
    # 2025-2027 NSE major equity holidays
    "2025-02-26", "2025-03-14", "2025-03-31", "2025-04-10", "2025-04-14",
    "2025-04-18", "2025-05-01", "2025-08-15", "2025-08-27", "2025-10-02",
    "2025-10-21", "2025-10-22", "2025-11-05", "2025-12-25",
    "2026-01-26", "2026-03-03", "2026-03-20", "2026-03-26", "2026-03-31",
    "2026-04-03", "2026-04-14", "2026-05-01", "2026-05-27", "2026-06-26",
    "2026-09-14", "2026-10-02", "2026-10-20", "2026-11-08", "2026-11-10",
    "2026-11-24", "2026-12-25",
    "2027-01-26", "2027-03-22", "2027-03-26", "2027-04-14", "2027-08-15",
    "2027-10-02", "2027-12-25",
}

US_HOLIDAYS: set[str] = {
    # 2025-2027 NYSE/Nasdaq full holidays
    "2025-01-01", "2025-01-20", "2025-02-17", "2025-04-18", "2025-05-26",
    "2025-06-19", "2025-07-04", "2025-09-01", "2025-11-27", "2025-12-25",
    "2026-01-01", "2026-01-19", "2026-02-16", "2026-04-03", "2026-05-25",
    "2026-06-19", "2026-07-03", "2026-09-07", "2026-11-26", "2026-12-25",
    "2027-01-01", "2027-01-18", "2027-02-15", "2027-03-26", "2027-05-31",
    "2027-06-18", "2027-07-05", "2027-09-06", "2027-11-25", "2027-12-24",
}


def get_nse_market_clock(now: datetime | None = None) -> dict[str, Any]:
    """Return Indian NSE Equity market clock status in IST (9:15 AM - 3:30 PM Mon-Fri, excl. holidays)."""
    now_ist = (now or datetime.now(IST)).astimezone(IST)
    ist_date = now_ist.strftime("%Y-%m-%d")
    is_trading_day = (now_ist.weekday() < 5) and (ist_date not in NSE_HOLIDAYS)
    open_dt = now_ist.replace(hour=9, minute=15, second=0, microsecond=0)
    close_dt = now_ist.replace(hour=15, minute=30, second=0, microsecond=0)
    pre_open_dt = now_ist.replace(hour=9, minute=0, second=0, microsecond=0)

    market_open = is_trading_day and (open_dt <= now_ist < close_dt)
    if market_open:
        status = "OPEN"
        price_source = "LIVE_MARKET"
    elif is_trading_day and pre_open_dt <= now_ist < open_dt:
        status = "PRE_OPEN"
        price_source = "CLOSING_PRICE"
    else:
        status = "CLOSED"
        price_source = "CLOSING_PRICE"

    ist_str = _fmt_12h_ist(now_ist)
    return {
        "market": "IN",
        "market_open": market_open,
        "market_status": status,
        "price_source": price_source,
        "local_time": ist_str,
        "ist_time": ist_str,
        "ist_date": now_ist.strftime("%Y-%m-%d"),
        "session_hours": "9:15 AM – 3:30 PM IST",
    }


def get_us_market_clock(now: datetime | None = None) -> dict[str, Any]:
    """Return US Equities 23/5 market clock in Eastern Time (Sun 21:00 ET - Fri 20:00 ET)."""
    base_utc = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    now_et = base_utc.astimezone(US_ET)
    now_ist = base_utc.astimezone(IST)

    wd = now_et.weekday()  # Mon=0 .. Sun=6
    mins = now_et.hour * 60 + now_et.minute
    tz_abbr = now_et.tzname() or "ET"
    et_date = now_et.strftime("%Y-%m-%d")

    # Holiday close (full US exchange holidays)
    is_holiday = et_date in US_HOLIDAYS
    # Weekend close: Fri >= 20:00 ET, all Sat, Sun < 21:00 ET
    is_weekend_closed = (wd == 4 and mins >= 20 * 60) or (wd == 5) or (wd == 6 and mins < 21 * 60)
    # Daily 1h maintenance pause: Mon-Thu 20:00 - 21:00 ET
    is_maintenance = (wd in (0, 1, 2, 3)) and (20 * 60 <= mins < 21 * 60)

    if is_holiday or is_weekend_closed:
        market_open = False
        status = "CLOSED"
        price_source = "CLOSING_PRICE"
    elif is_maintenance:
        market_open = False
        status = "PAUSE"
        price_source = "CLOSING_PRICE"
    elif wd < 5 and (9 * 60 + 30 <= mins < 16 * 60):
        market_open = True
        status = "OPEN"
        price_source = "LIVE_MARKET"
    elif wd < 5 and (4 * 60 <= mins < 9 * 60 + 30):
        market_open = True
        status = "PRE_MARKET"
        price_source = "EXTENDED_HOURS"
    elif wd < 5 and (16 * 60 <= mins < 20 * 60):
        market_open = True
        status = "AFTER_HOURS"
        price_source = "EXTENDED_HOURS"
    else:
        market_open = True
        status = "OVERNIGHT_23_5"
        price_source = "EXTENDED_HOURS"

    return {
        "market": "US",
        "market_open": market_open,
        "market_status": status,
        "price_source": price_source,
        "local_time": f"{now_et.strftime('%H:%M:%S')} {tz_abbr}",
        "ist_time": _fmt_12h_ist(now_ist),
        "ist_date": now_et.strftime("%Y-%m-%d"),
        "session_hours": "23/5 (09:30–16:00 ET Core)",
    }


def get_market_clock(market: str = "IN", now: datetime | None = None) -> dict[str, Any]:
    return get_us_market_clock(now) if normalize_market(market) == "US" else get_nse_market_clock(now)


def get_next_market_open(market: str = "IN", after_dt: datetime | None = None) -> datetime:
    """Return the next DateTime (UTC-aware) when the specified market opens."""
    base = (after_dt or datetime.now(timezone.utc)).astimezone(timezone.utc)
    mkt = normalize_market(market)

    if mkt == "IN":
        cur_ist = base.astimezone(IST)
        for day_offset in range(0, 10):
            cand_day = cur_ist + timedelta(days=day_offset)
            if cand_day.weekday() >= 5 or cand_day.strftime("%Y-%m-%d") in NSE_HOLIDAYS:
                continue
            open_ist = cand_day.replace(hour=9, minute=15, second=0, microsecond=0)
            if open_ist > cur_ist:
                return open_ist
        return cur_ist + timedelta(days=1)

    cur_et = base.astimezone(US_ET)
    if get_us_market_clock(base)["market_open"]:
        return cur_et

    candidates: list[datetime] = []
    for day_offset in range(0, 10):
        cand_day = cur_et + timedelta(days=day_offset)
        cand_str = cand_day.strftime("%Y-%m-%d")
        next_day = cand_day + timedelta(days=1)
        next_str = next_day.strftime("%Y-%m-%d")
        wd_c = cand_day.weekday()

        if wd_c < 5 and cand_str not in US_HOLIDAYS:
            open_04 = cand_day.replace(hour=4, minute=0, second=0, microsecond=0)
            if open_04 > cur_et:
                candidates.append(open_04)
        if next_day.weekday() < 5 and next_str not in US_HOLIDAYS and wd_c in (6, 0, 1, 2, 3):
            open_21 = cand_day.replace(hour=21, minute=0, second=0, microsecond=0)
            if open_21 > cur_et:
                candidates.append(open_21)

    return min(candidates) if candidates else cur_et + timedelta(days=1)


PRESET_STOCKS = [
    {"symbol": "RELIANCE.NS", "short": "RELIANCE", "name": "Reliance Industries Ltd"},
    {"symbol": "TCS.NS", "short": "TCS", "name": "Tata Consultancy Services Ltd"},
    {"symbol": "INFY.NS", "short": "INFY", "name": "Infosys Ltd"},
    {"symbol": "HDFCBANK.NS", "short": "HDFCBANK", "name": "HDFC Bank Ltd"},
    {"symbol": "TATAMOTORS.NS", "short": "TATAMOTORS", "name": "Tata Motors Ltd"},
]

US_PRESET_STOCKS = [
    {"symbol": "AAPL", "short": "AAPL", "name": "Apple Inc."},
    {"symbol": "NVDA", "short": "NVDA", "name": "NVIDIA Corp."},
    {"symbol": "TSLA", "short": "TSLA", "name": "Tesla, Inc."},
    {"symbol": "MSFT", "short": "MSFT", "name": "Microsoft Corp."},
    {"symbol": "AMZN", "short": "AMZN", "name": "Amazon.com, Inc."},
]

POPULAR_NSE_UNIVERSE = PRESET_STOCKS + [
    {"symbol": "ICICIBANK.NS", "short": "ICICIBANK", "name": "ICICI Bank Ltd"},
    {"symbol": "SBIN.NS", "short": "SBIN", "name": "State Bank of India"},
    {"symbol": "BHARTIARTL.NS", "short": "BHARTIARTL", "name": "Bharti Airtel Ltd"},
    {"symbol": "ITC.NS", "short": "ITC", "name": "ITC Ltd"},
    {"symbol": "LT.NS", "short": "LT", "name": "Larsen & Toubro Ltd"},
    {"symbol": "WIPRO.NS", "short": "WIPRO", "name": "Wipro Ltd"},
    {"symbol": "BAJFINANCE.NS", "short": "BAJFINANCE", "name": "Bajaj Finance Ltd"},
    {"symbol": "ASIANPAINT.NS", "short": "ASIANPAINT", "name": "Asian Paints Ltd"},
    {"symbol": "MARUTI.NS", "short": "MARUTI", "name": "Maruti Suzuki India Ltd"},
    {"symbol": "SUNPHARMA.NS", "short": "SUNPHARMA", "name": "Sun Pharmaceutical Industries"},
    {"symbol": "TITAN.NS", "short": "TITAN", "name": "Titan Company Ltd"},
    {"symbol": "KOTAKBANK.NS", "short": "KOTAKBANK", "name": "Kotak Mahindra Bank Ltd"},
    {"symbol": "AXISBANK.NS", "short": "AXISBANK", "name": "Axis Bank Ltd"},
    {"symbol": "HCLTECH.NS", "short": "HCLTECH", "name": "HCL Technologies Ltd"},
    {"symbol": "ADANIENT.NS", "short": "ADANIENT", "name": "Adani Enterprises Ltd"},
    {"symbol": "NTPC.NS", "short": "NTPC", "name": "NTPC Ltd"},
    {"symbol": "ONGC.NS", "short": "ONGC", "name": "Oil & Natural Gas Corp"},
    {"symbol": "POWERGRID.NS", "short": "POWERGRID", "name": "Power Grid Corp of India"},
    {"symbol": "TRENT.NS", "short": "TRENT", "name": "Trent Ltd"},
    {"symbol": "HAL.NS", "short": "HAL", "name": "Hindustan Aeronautics Ltd"},
    {"symbol": "ZOMATO.NS", "short": "ZOMATO", "name": "Zomato / Eternal Ltd"},
    {"symbol": "ATHERENERG.NS", "short": "ATHERENERG", "name": "Ather Energy Ltd"},
    {"symbol": "OLAELEC.NS", "short": "OLAELEC", "name": "Ola Electric Mobility Ltd"},
    {"symbol": "SWIGGY.NS", "short": "SWIGGY", "name": "Swiggy Ltd"},
    {"symbol": "PAYTM.NS", "short": "PAYTM", "name": "One 97 Communications Ltd"},
    {"symbol": "IRCTC.NS", "short": "IRCTC", "name": "IRCTC Ltd"},
    {"symbol": "INDIGO.NS", "short": "INDIGO", "name": "InterGlobe Aviation Ltd"},
    {"symbol": "JIOFIN.NS", "short": "JIOFIN", "name": "Jio Financial Services Ltd"},
    {"symbol": "SUZLON.NS", "short": "SUZLON", "name": "Suzlon Energy Ltd"},
    {"symbol": "BEL.NS", "short": "BEL", "name": "Bharat Electronics Ltd"},
    {"symbol": "TATAPOWER.NS", "short": "TATAPOWER", "name": "Tata Power Co Ltd"},
]

POPULAR_US_UNIVERSE = US_PRESET_STOCKS + [
    {"symbol": "GOOGL", "short": "GOOGL", "name": "Alphabet Inc."},
    {"symbol": "META", "short": "META", "name": "Meta Platforms, Inc."},
    {"symbol": "AMD", "short": "AMD", "name": "Advanced Micro Devices"},
    {"symbol": "NFLX", "short": "NFLX", "name": "Netflix, Inc."},
    {"symbol": "PLTR", "short": "PLTR", "name": "Palantir Technologies"},
    {"symbol": "AVGO", "short": "AVGO", "name": "Broadcom Inc."},
    {"symbol": "COIN", "short": "COIN", "name": "Coinbase Global, Inc."},
    {"symbol": "UBER", "short": "UBER", "name": "Uber Technologies, Inc."},
    {"symbol": "JPM", "short": "JPM", "name": "JPMorgan Chase & Co."},
    {"symbol": "COST", "short": "COST", "name": "Costco Wholesale Corp."},
    {"symbol": "SPY", "short": "SPY", "name": "SPDR S&P 500 ETF Trust"},
    {"symbol": "QQQ", "short": "QQQ", "name": "Invesco QQQ Trust"},
    {"symbol": "ARM", "short": "ARM", "name": "Arm Holdings plc"},
    {"symbol": "INTC", "short": "INTC", "name": "Intel Corporation"},
    {"symbol": "SOFI", "short": "SOFI", "name": "SoFi Technologies, Inc."},
    {"symbol": "BAC", "short": "BAC", "name": "Bank of America Corp."},
    {"symbol": "F", "short": "F", "name": "Ford Motor Company"},
    {"symbol": "PFE", "short": "PFE", "name": "Pfizer Inc."},
    {"symbol": "BRK-B", "short": "BRK-B", "name": "Berkshire Hathaway Inc."},
    {"symbol": "SFTBY", "short": "SFTBY", "name": "SoftBank Group Corp (ADR)"},
]

SYMBOL_NAME_MAP = {
    item["symbol"]: item["name"] for item in (POPULAR_NSE_UNIVERSE + POPULAR_US_UNIVERSE)
}

SYMBOL_ALIASES: dict[str, list[str]] = {
    "TATAMOTORS.NS": ["TATAMOTORS.NS", "TMPV.NS"],
    "ZOMATO.NS": ["ZOMATO.NS", "ETERNAL.NS"],
}

TIMEFRAME_CONFIG: dict[str, tuple[str, str]] = {
    "1MIN": ("1d", "1m"),
    "1D": ("1d", "5m"),
    "1W": ("5d", "15m"),
    "1M": ("1mo", "1h"),
    "1Y": ("1y", "1d"),
}


def normalize_timeframe(raw_tf: str) -> str:
    cleaned = (raw_tf or "1M").strip()
    if cleaned == "1m":
        return "1MIN"
    tf = cleaned.upper()
    return tf if tf in TIMEFRAME_CONFIG else "1M"

US_EXCHANGE_CODES = {
    "NMS", "NYQ", "NGM", "NCM", "ASE", "PCX", "BTS", "NAS", "NYS",
    "PNK", "OTC", "OQB", "OQX", "OBB",
}


def normalize_symbol(raw_symbol: str, market: str = "IN") -> str:
    cleaned = raw_symbol.strip().upper()
    if not cleaned:
        raise ValueError("Ticker symbol cannot be empty.")
    if normalize_market(market) == "US":
        return cleaned
    if cleaned.startswith("^") or "." in cleaned:
        return cleaned
    return f"{cleaned}.NS"


def _safe_float(value: Any, default: float = 0.0) -> float:
    try:
        num = float(value)
        if math.isnan(num) or math.isinf(num):
            return default
        return num
    except (TypeError, ValueError):
        return default


def _safe_int(value: Any, default: int = 0) -> int:
    try:
        num = float(value)
        if math.isnan(num) or math.isinf(num):
            return default
        return int(num)
    except (TypeError, ValueError):
        return default


class MarketDataService:
    """In-memory cached market data service supporting India (NSE / SmartAPI) and US (23/5) equities."""

    def __init__(self, smartapi_client: Any = None) -> None:
        self._lock = threading.RLock()
        self._smartapi = smartapi_client
        self._quote_cache: TTLCache[tuple[str, str], dict[str, Any]] = TTLCache(
            maxsize=512, ttl=CACHE_TTL_SECONDS
        )
        self._live_quote_cache: TTLCache[tuple[str, str], dict[str, Any]] = TTLCache(
            maxsize=512, ttl=2
        )
        self._history_cache: TTLCache[tuple[str, str, str], dict[str, Any]] = TTLCache(
            maxsize=1024, ttl=CACHE_TTL_SECONDS
        )
        self._search_cache: TTLCache[tuple[str, str], list[dict[str, str]]] = TTLCache(
            maxsize=512, ttl=300
        )
        self._fx_cache: TTLCache[str, float] = TTLCache(maxsize=8, ttl=FX_CACHE_TTL_SECONDS)
        self._stale_fx_rate: float = DEFAULT_USD_INR_RATE
        self._stale_quotes: dict[tuple[str, str], dict[str, Any]] = {}
        self._stale_history: dict[tuple[str, str, str], dict[str, Any]] = {}
        self._resolved_symbols: dict[str, str] = {}
        self._executor = ThreadPoolExecutor(max_workers=10, thread_name_prefix="yf")

    def set_smartapi_client(self, client: Any) -> None:
        self._smartapi = client

    def clear_in_cache(self) -> None:
        with self._lock:
            for cache in (self._quote_cache, self._live_quote_cache):
                for k in [key for key in list(cache.keys()) if key[0] == "IN"]:
                    cache.pop(k, None)
            for k in [key for key in list(self._history_cache.keys()) if key[0] == "IN"]:
                self._history_cache.pop(k, None)

    def _candidate_symbols(self, symbol: str) -> list[str]:
        if symbol in self._resolved_symbols:
            resolved = self._resolved_symbols[symbol]
            candidates = [resolved] + [s for s in SYMBOL_ALIASES.get(symbol, [symbol]) if s != resolved]
            return candidates
        return SYMBOL_ALIASES.get(symbol, [symbol])

    def _fetch_quote_sync(self, symbol: str, market: MarketCode) -> dict[str, Any]:
        last_error: Exception | None = None
        clock = get_market_clock(market)
        market_open = bool(clock["market_open"])

        for candidate in self._candidate_symbols(symbol):
            try:
                ticker = yf.Ticker(candidate)
                fast_info = getattr(ticker, "fast_info", None)

                live_price = 0.0
                close_price = 0.0
                prev_close = 0.0
                day_high = 0.0
                day_low = 0.0
                volume = 0
                currency = "USD" if market == "US" else "INR"
                exchange = "US" if market == "US" else "NSE"
                as_of_date = clock["ist_date"]

                if fast_info is not None:
                    try:
                        live_price = _safe_float(fast_info.get("lastPrice"))
                        prev_close = _safe_float(
                            fast_info.get("previousClose") or fast_info.get("regularMarketPreviousClose")
                        )
                        day_high = _safe_float(fast_info.get("dayHigh"))
                        day_low = _safe_float(fast_info.get("dayLow"))
                        volume = _safe_int(fast_info.get("lastVolume"))
                        currency = str(fast_info.get("currency") or currency)
                        exchange = str(fast_info.get("exchange") or exchange)
                    except Exception:
                        pass

                if market == "US" and clock.get("price_source") == "EXTENDED_HOURS":
                    try:
                        ext_hist = ticker.history(
                            period="2d", interval="1m", auto_adjust=False, prepost=True
                        )
                        if ext_hist is not None and not ext_hist.empty:
                            ext_close_series = ext_hist["Close"].dropna()
                            if not ext_close_series.empty:
                                ext_price = _safe_float(ext_close_series.iloc[-1])
                                if ext_price > 0:
                                    # Keep regularMarketPreviousClose when available; only fallback if missing
                                    reg_prev = _safe_float(
                                        fast_info.get("regularMarketPreviousClose") if fast_info is not None else 0.0
                                    )
                                    if reg_prev > 0:
                                        prev_close = reg_prev
                                    elif prev_close <= 0 and live_price > 0:
                                        prev_close = live_price
                                    live_price = ext_price
                                    try:
                                        as_of_date = ext_close_series.index[-1].strftime("%Y-%m-%d")
                                    except Exception:
                                        pass
                                    today_bars = ext_hist[ext_hist.index.date == ext_close_series.index[-1].date()]
                                    if not today_bars.empty:
                                        day_high = _safe_float(today_bars["High"].max(), ext_price)
                                        day_low = _safe_float(today_bars["Low"].min(), ext_price)
                                        ext_vol = _safe_int(today_bars["Volume"].sum())
                                        if ext_vol > 0:
                                            volume = ext_vol
                    except Exception as exc:
                        logger.debug("Extended-hours quote lookup skipped for %s: %s", candidate, exc)

                need_daily_hist = (not market_open) or live_price <= 0 or prev_close <= 0
                hist = (
                    ticker.history(period="5d", interval="1d", auto_adjust=False)
                    if need_daily_hist
                    else None
                )

                if hist is not None and not hist.empty:
                    hist = hist.dropna(subset=["Close"])
                    if not hist.empty:
                        latest = hist.iloc[-1]
                        close_price = _safe_float(latest.get("Close"))
                        try:
                            as_of_date = hist.index[-1].strftime("%Y-%m-%d")
                        except Exception:
                            pass
                        if prev_close <= 0 or not market_open:
                            if len(hist) >= 2:
                                prev_close = _safe_float(hist.iloc[-2].get("Close"))
                            elif prev_close <= 0:
                                prev_close = _safe_float(latest.get("Open"), close_price)
                        if day_high <= 0 or not market_open:
                            day_high = _safe_float(latest.get("High"), close_price)
                        if day_low <= 0 or not market_open:
                            day_low = _safe_float(latest.get("Low"), close_price)
                        if volume <= 0 or not market_open:
                            volume = _safe_int(latest.get("Volume"))

                if market_open:
                    price = live_price if live_price > 0 else close_price
                else:
                    price = close_price if close_price > 0 else live_price

                if price <= 0:
                    continue

                if prev_close <= 0:
                    prev_close = price

                change = round(price - prev_close, 2)
                change_pct = round((change / prev_close) * 100, 2) if prev_close > 0 else 0.0

                with self._lock:
                    self._resolved_symbols[symbol] = candidate
                    resolved_name = SYMBOL_NAME_MAP.get(symbol, symbol.replace(".NS", ""))
                return {
                    "symbol": symbol,
                    "resolved_symbol": candidate,
                    "name": resolved_name,
                    "price": round(price, 2),
                    "previous_close": round(prev_close, 2),
                    "change": change,
                    "change_percent": change_pct,
                    "day_high": round(day_high or price, 2),
                    "day_low": round(day_low or price, 2),
                    "volume": volume,
                    "currency": "USD" if market == "US" else currency,
                    "exchange": "NSE" if symbol.endswith(".NS") else exchange,
                    "as_of_date": as_of_date,
                    **clock,
                    "stale": False,
                    "cached": False,
                    "fetched_at": datetime.now(timezone.utc).isoformat(),
                }
            except Exception as exc:
                last_error = exc
                logger.warning("Quote fetch failed for %s (%s): %s", symbol, candidate, exc)

        raise ValueError(f"Market quote unavailable for {symbol}" + (f": {last_error}" if last_error else ""))

    def get_quote(self, raw_symbol: str, market: str = "IN", force: bool = False) -> dict[str, Any]:
        mkt = normalize_market(market)
        symbol = normalize_symbol(raw_symbol, mkt)
        clock = get_market_clock(mkt)
        cache = self._live_quote_cache if clock["market_open"] else self._quote_cache
        key = (mkt, symbol)

        if not force:
            with self._lock:
                cached = cache.get(key)
                if cached is not None:
                    return {**cached, **clock, "cached": True}

        if mkt == "IN" and self._smartapi is not None and self._smartapi.is_active():
            try:
                smart_res = self._smartapi.get_quotes([symbol], clock)
                if symbol in smart_res:
                    data = smart_res[symbol]
                    with self._lock:
                        cache[key] = data
                        self._quote_cache[key] = data
                        self._stale_quotes[key] = data
                    return data
            except Exception as exc:
                logger.debug("SmartAPI quote fallback for %s: %s", symbol, exc)

        future = self._executor.submit(self._fetch_quote_sync, symbol, mkt)
        try:
            data = future.result(timeout=YF_TIMEOUT_SECONDS)
            with self._lock:
                cache[key] = data
                self._quote_cache[key] = data
                self._stale_quotes[key] = data
            return data
        except (FuturesTimeout, Exception) as exc:
            logger.warning("Falling back to stale quote for %s (%s): %s", symbol, mkt, exc)
            with self._lock:
                stale = self._stale_quotes.get(key)
                if stale is not None:
                    return {**stale, **clock, "cached": True, "stale": True}
            raise ValueError(f"Unable to fetch quote for {symbol}. Verify ticker and network connectivity.")

    def get_quotes(self, symbols: list[str], market: str = "IN", force: bool = False) -> dict[str, dict[str, Any]]:
        mkt = normalize_market(market)
        normalized = [normalize_symbol(s, mkt) for s in symbols if s.strip()]
        clock = get_market_clock(mkt)
        cache = self._live_quote_cache if clock["market_open"] else self._quote_cache
        results: dict[str, dict[str, Any]] = {}
        missing: list[str] = []

        pending = list(normalized)
        if not force:
            with self._lock:
                pending = []
                for sym in normalized:
                    key = (mkt, sym)
                    cached = cache.get(key)
                    if cached is not None:
                        results[sym] = {**cached, **clock, "cached": True}
                    else:
                        pending.append(sym)

        if pending and mkt == "IN" and self._smartapi is not None and self._smartapi.is_active():
            try:
                smart_res = self._smartapi.get_quotes(pending, clock)
                with self._lock:
                    for sym, data in smart_res.items():
                        key = (mkt, sym)
                        cache[key] = data
                        self._quote_cache[key] = data
                        self._stale_quotes[key] = data
                        results[sym] = data
                missing = [s for s in pending if s not in results]
            except Exception as exc:
                logger.debug("SmartAPI batch fallback: %s", exc)
                missing = list(pending)
        else:
            missing = pending

        if not missing:
            return results

        futures = {sym: self._executor.submit(self._fetch_quote_sync, sym, mkt) for sym in missing}
        for sym, future in futures.items():
            key = (mkt, sym)
            try:
                data = future.result(timeout=YF_TIMEOUT_SECONDS)
                with self._lock:
                    cache[key] = data
                    self._quote_cache[key] = data
                    self._stale_quotes[key] = data
                results[sym] = data
            except Exception as exc:
                logger.warning("Batch quote fallback for %s (%s): %s", sym, mkt, exc)
                with self._lock:
                    stale = self._stale_quotes.get(key)
                    if stale is not None:
                        results[sym] = {**stale, **clock, "cached": True, "stale": True}
        return results

    def _fetch_history_sync(self, symbol: str, timeframe: str, market: MarketCode) -> dict[str, Any]:
        period, interval = TIMEFRAME_CONFIG[timeframe]
        last_error: Exception | None = None
        use_prepost = market == "US" and timeframe in ("1MIN", "1D", "1W")

        for candidate in self._candidate_symbols(symbol):
            try:
                used_interval = interval
                ticker = yf.Ticker(candidate)
                df = ticker.history(
                    period=period, interval=interval, auto_adjust=False, prepost=use_prepost
                )
                if df is not None and not df.empty:
                    df = df.dropna(subset=["Open", "High", "Low", "Close"])

                if timeframe in ("1MIN", "1D") and (df is None or df.empty):
                    fallback_interval = "1m" if timeframe == "1MIN" else "5m"
                    df = ticker.history(
                        period="5d", interval=fallback_interval, auto_adjust=False, prepost=use_prepost
                    )
                    if df is not None and not df.empty:
                        df = df.dropna(subset=["Open", "High", "Low", "Close"])
                        if not df.empty:
                            used_interval = fallback_interval
                            latest_date = df.index[-1].date()
                            df = df[df.index.date == latest_date]

                if df is None or df.empty:
                    df = ticker.history(period="1mo", interval="1d", auto_adjust=False)
                    if df is not None and not df.empty:
                        df = df.dropna(subset=["Open", "High", "Low", "Close"])
                        if not df.empty:
                            used_interval = "1d"

                if df is None or df.empty:
                    continue

                seen_times: set[int] = set()
                candles: list[dict[str, Any]] = []
                for idx, row in df.iterrows():
                    ts = int(idx.timestamp())
                    if ts in seen_times:
                        continue
                    seen_times.add(ts)
                    o = round(_safe_float(row.get("Open")), 2)
                    h = round(_safe_float(row.get("High")), 2)
                    l = round(_safe_float(row.get("Low")), 2)
                    c = round(_safe_float(row.get("Close")), 2)
                    v = _safe_int(row.get("Volume"))
                    if min(o, h, l, c) <= 0:
                        continue
                    candles.append(
                        {
                            "time": ts,
                            "open": o,
                            "high": max(h, o, c),
                            "low": min(l, o, c),
                            "close": c,
                            "volume": v,
                        }
                    )

                candles.sort(key=lambda bar: bar["time"])
                if not candles:
                    continue

                with self._lock:
                    self._resolved_symbols[symbol] = candidate
                return {
                    "symbol": symbol,
                    "market": market,
                    "timeframe": timeframe,
                    "interval": used_interval,
                    "candles": candles,
                    "stale": False,
                    "cached": False,
                    "fetched_at": datetime.now(timezone.utc).isoformat(),
                }
            except Exception as exc:
                last_error = exc
                logger.warning("History fetch failed for %s (%s): %s", symbol, candidate, exc)

        raise ValueError(f"Chart history unavailable for {symbol} ({timeframe})" + (f": {last_error}" if last_error else ""))

    def get_history(self, raw_symbol: str, timeframe: str = "1M", market: str = "IN") -> dict[str, Any]:
        mkt = normalize_market(market)
        symbol = normalize_symbol(raw_symbol, mkt)
        tf = normalize_timeframe(timeframe)

        cache_key = (mkt, symbol, tf)
        with self._lock:
            cached = self._history_cache.get(cache_key)
            if cached is not None:
                return {**cached, "cached": True}

        if mkt == "IN" and self._smartapi is not None and self._smartapi.is_active():
            try:
                smart_hist = self._smartapi.get_history(symbol, tf)
                if smart_hist is not None and smart_hist.get("candles"):
                    with self._lock:
                        self._history_cache[cache_key] = smart_hist
                        self._stale_history[cache_key] = smart_hist
                    return smart_hist
            except Exception as exc:
                logger.debug("SmartAPI history fallback for %s: %s", symbol, exc)

        future = self._executor.submit(self._fetch_history_sync, symbol, tf, mkt)
        try:
            data = future.result(timeout=YF_TIMEOUT_SECONDS)
            with self._lock:
                self._history_cache[cache_key] = data
                self._stale_history[cache_key] = data
            return data
        except (FuturesTimeout, Exception) as exc:
            logger.warning("Falling back to stale history for %s %s (%s): %s", symbol, tf, mkt, exc)
            with self._lock:
                stale = self._stale_history.get(cache_key)
                if stale is not None:
                    return {**stale, "cached": True, "stale": True}
            raise ValueError(f"Unable to load chart history for {symbol}.")

    def _search_yahoo_sync(self, query: str, market: MarketCode) -> list[dict[str, str]]:
        try:
            search = yf.Search(
                query,
                max_results=12,
                news_count=0,
                lists_count=0,
                enable_fuzzy_query=True,
                timeout=4.0,
            )
            quotes = getattr(search, "quotes", None) or []
            primary: list[dict[str, str]] = []
            secondary: list[dict[str, str]] = []

            for item in quotes:
                sym = str(item.get("symbol") or "").upper()
                exch = str(item.get("exchange") or "").upper()
                qtype = str(item.get("quoteType") or "").upper()
                if qtype and qtype not in ("EQUITY", "ETF", ""):
                    continue

                if market == "IN":
                    if not sym.endswith((".NS", ".BO")):
                        continue
                    short = sym.replace(".NS", "").replace(".BO", "")
                else:
                    if "." in sym or (exch and exch not in US_EXCHANGE_CODES):
                        continue
                    short = sym

                name = str(item.get("shortname") or item.get("longname") or short)
                entry = {"symbol": sym, "short": short, "name": name}
                with self._lock:
                    SYMBOL_NAME_MAP.setdefault(sym, name)

                if market == "IN" and sym.endswith(".NS"):
                    primary.append(entry)
                elif market == "US" and exch in ("NMS", "NYQ"):
                    primary.append(entry)
                else:
                    secondary.append(entry)
            return primary + secondary
        except Exception as exc:
            logger.debug("Yahoo search failed for %s (%s): %s", query, market, exc)
            return []

    def search_symbols(self, query: str, market: str = "IN") -> list[dict[str, str]]:
        mkt = normalize_market(market)
        q = query.strip().upper()
        universe = POPULAR_US_UNIVERSE if mkt == "US" else POPULAR_NSE_UNIVERSE
        if not q:
            return universe[:8]

        cache_key = (mkt, q)
        with self._lock:
            cached = self._search_cache.get(cache_key)
            if cached is not None:
                return cached

        matches: list[dict[str, str]] = []
        seen: set[str] = set()
        for item in universe:
            if q in item["symbol"] or q in item["short"] or q in item["name"].upper():
                matches.append(item)
                seen.add(item["symbol"])

        if mkt == "IN" and self._smartapi is not None and self._smartapi.is_active():
            for item in self._smartapi.search_symbols(q):
                if item["symbol"] not in seen:
                    matches.append(item)
                    seen.add(item["symbol"])

        if len(q) >= 2 and len(matches) < 5:
            try:
                remote = self._executor.submit(self._search_yahoo_sync, q, mkt).result(timeout=4.5)
                for item in remote:
                    if item["symbol"] not in seen:
                        matches.append(item)
                        seen.add(item["symbol"])
            except Exception:
                pass

        if not matches and len(q) >= 1:
            normalized = normalize_symbol(q, mkt)
            matches.append(
                {
                    "symbol": normalized,
                    "short": normalized.replace(".NS", "").replace(".BO", ""),
                    "name": f"{'US' if mkt == 'US' else 'NSE'}: {normalized}",
                }
            )

        result = matches[:10]
        with self._lock:
            self._search_cache[cache_key] = result
        return result

    def _fetch_usd_inr_sync(self) -> float:
        ticker = yf.Ticker("USDINR=X")
        rate = 0.0
        fast_info = getattr(ticker, "fast_info", None)
        if fast_info is not None:
            try:
                rate = _safe_float(fast_info.get("lastPrice"))
            except Exception:
                pass
        if rate <= 0:
            hist = ticker.history(period="5d", interval="1d", auto_adjust=False)
            if hist is not None and not hist.empty:
                close_s = hist["Close"].dropna()
                if not close_s.empty:
                    rate = _safe_float(close_s.iloc[-1])
        if rate <= 0:
            raise ValueError("USDINR=X unavailable")
        return round(rate, 4)

    def get_usd_inr_rate(self) -> float:
        """Return live cached USD->INR FX rate with 5m TTL and safe stale fallback."""
        with self._lock:
            cached = self._fx_cache.get("USDINR")
            if cached is not None:
                return cached
        try:
            rate = self._executor.submit(self._fetch_usd_inr_sync).result(timeout=YF_TIMEOUT_SECONDS)
            with self._lock:
                self._fx_cache["USDINR"] = rate
                self._stale_fx_rate = rate
            return rate
        except Exception as exc:
            logger.debug("USD/INR rate fallback to cached/default: %s", exc)
            with self._lock:
                return self._stale_fx_rate

    def warm_presets(self) -> None:
        """Warm IN + US presets in background at startup so initial clicks are instantaneous."""
        try:
            self.get_usd_inr_rate()
            self.get_quotes([p["symbol"] for p in PRESET_STOCKS], market="IN")
            self.get_quotes([p["symbol"] for p in US_PRESET_STOCKS], market="US")
            self.get_history(PRESET_STOCKS[0]["symbol"], "1M", market="IN")
            self.get_history(US_PRESET_STOCKS[0]["symbol"], "1M", market="US")
        except Exception as exc:
            logger.debug("Warmup partial failure (non-fatal): %s", exc)
        time.sleep(0)
