from __future__ import annotations

import logging
import math
import threading
import time
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FuturesTimeout
from datetime import datetime, timedelta, timezone
from typing import Any

import yfinance as yf
from cachetools import TTLCache

logger = logging.getLogger("velox.market")

IST = timezone(timedelta(hours=5, minutes=30))
CACHE_TTL_SECONDS = 20
YF_TIMEOUT_SECONDS = 8.0


def get_nse_market_clock(now: datetime | None = None) -> dict[str, Any]:
    """Return Indian NSE Equity market clock status in IST (09:15 - 15:30 Mon-Fri)."""
    now_ist = (now or datetime.now(IST)).astimezone(IST)
    is_weekday = now_ist.weekday() < 5
    open_dt = now_ist.replace(hour=9, minute=15, second=0, microsecond=0)
    close_dt = now_ist.replace(hour=15, minute=30, second=0, microsecond=0)
    pre_open_dt = now_ist.replace(hour=9, minute=0, second=0, microsecond=0)

    market_open = is_weekday and (open_dt <= now_ist < close_dt)
    if market_open:
        status = "OPEN"
        price_source = "LIVE_MARKET"
    elif is_weekday and pre_open_dt <= now_ist < open_dt:
        status = "PRE_OPEN"
        price_source = "CLOSING_PRICE"
    else:
        status = "CLOSED"
        price_source = "CLOSING_PRICE"

    return {
        "market_open": market_open,
        "market_status": status,
        "price_source": price_source,
        "ist_time": now_ist.strftime("%H:%M:%S IST"),
        "ist_date": now_ist.strftime("%Y-%m-%d"),
        "session_hours": "09:15 – 15:30 IST",
    }

PRESET_STOCKS = [
    {"symbol": "RELIANCE.NS", "short": "RELIANCE", "name": "Reliance Industries Ltd"},
    {"symbol": "TCS.NS", "short": "TCS", "name": "Tata Consultancy Services Ltd"},
    {"symbol": "INFY.NS", "short": "INFY", "name": "Infosys Ltd"},
    {"symbol": "HDFCBANK.NS", "short": "HDFCBANK", "name": "HDFC Bank Ltd"},
    {"symbol": "TATAMOTORS.NS", "short": "TATAMOTORS", "name": "Tata Motors Ltd"},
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

SYMBOL_NAME_MAP = {item["symbol"]: item["name"] for item in POPULAR_NSE_UNIVERSE}

# Alternate NSE ticker aliases if Yahoo Finance changes or migrates a symbol
SYMBOL_ALIASES: dict[str, list[str]] = {
    "TATAMOTORS.NS": ["TATAMOTORS.NS", "TMPV.NS"],
    "ZOMATO.NS": ["ZOMATO.NS", "ETERNAL.NS"],
}

TIMEFRAME_CONFIG: dict[str, tuple[str, str]] = {
    "1D": ("1d", "5m"),
    "1W": ("5d", "15m"),
    "1M": ("1mo", "1h"),
    "1Y": ("1y", "1d"),
}


def normalize_nse_symbol(raw_symbol: str) -> str:
    cleaned = raw_symbol.strip().upper()
    if not cleaned:
        raise ValueError("Ticker symbol cannot be empty.")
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
    """In-memory 20s TTL cached market data service backed by yfinance."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._quote_cache: TTLCache[str, dict[str, Any]] = TTLCache(
            maxsize=256, ttl=CACHE_TTL_SECONDS
        )
        self._live_quote_cache: TTLCache[str, dict[str, Any]] = TTLCache(
            maxsize=256, ttl=2
        )
        self._history_cache: TTLCache[tuple[str, str], dict[str, Any]] = TTLCache(
            maxsize=512, ttl=CACHE_TTL_SECONDS
        )
        self._search_cache: TTLCache[str, list[dict[str, str]]] = TTLCache(
            maxsize=256, ttl=300
        )
        # Fallback stale cache so temporary Yahoo timeouts/closures never crash the UI
        self._stale_quotes: dict[str, dict[str, Any]] = {}
        self._stale_history: dict[tuple[str, str], dict[str, Any]] = {}
        self._resolved_symbols: dict[str, str] = {}
        self._executor = ThreadPoolExecutor(max_workers=8, thread_name_prefix="yf")

    def _candidate_symbols(self, symbol: str) -> list[str]:
        if symbol in self._resolved_symbols:
            resolved = self._resolved_symbols[symbol]
            candidates = [resolved] + [s for s in SYMBOL_ALIASES.get(symbol, [symbol]) if s != resolved]
            return candidates
        return SYMBOL_ALIASES.get(symbol, [symbol])

    def _fetch_quote_sync(self, symbol: str) -> dict[str, Any]:
        last_error: Exception | None = None
        clock = get_nse_market_clock()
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
                currency = "INR"
                exchange = "NSE"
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
                        currency = str(fast_info.get("currency") or "INR")
                        exchange = str(fast_info.get("exchange") or "NSE")
                    except Exception:
                        pass

                # During open market, skip heavy daily history if fast_info already has live tick + prev_close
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

                # Follow India NSE clock: live price when open, official closing price when closed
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

                self._resolved_symbols[symbol] = candidate
                return {
                    "symbol": symbol,
                    "resolved_symbol": candidate,
                    "name": SYMBOL_NAME_MAP.get(symbol, symbol.replace(".NS", "")),
                    "price": round(price, 2),
                    "previous_close": round(prev_close, 2),
                    "change": change,
                    "change_percent": change_pct,
                    "day_high": round(day_high or price, 2),
                    "day_low": round(day_low or price, 2),
                    "volume": volume,
                    "currency": currency,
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

    def get_quote(self, raw_symbol: str, force: bool = False) -> dict[str, Any]:
        symbol = normalize_nse_symbol(raw_symbol)
        clock = get_nse_market_clock()
        cache = self._live_quote_cache if clock["market_open"] else self._quote_cache
        if not force:
            with self._lock:
                cached = cache.get(symbol)
                if cached is not None:
                    return {**cached, **clock, "cached": True}

        future = self._executor.submit(self._fetch_quote_sync, symbol)
        try:
            data = future.result(timeout=YF_TIMEOUT_SECONDS)
            with self._lock:
                cache[symbol] = data
                self._quote_cache[symbol] = data
                self._stale_quotes[symbol] = data
            return data
        except (FuturesTimeout, Exception) as exc:
            logger.warning("Falling back to stale quote for %s: %s", symbol, exc)
            with self._lock:
                stale = self._stale_quotes.get(symbol)
                if stale is not None:
                    return {**stale, **clock, "cached": True, "stale": True}
            raise ValueError(f"Unable to fetch quote for {symbol}. Verify ticker and network connectivity.")

    def get_quotes(self, symbols: list[str], force: bool = False) -> dict[str, dict[str, Any]]:
        normalized = [normalize_nse_symbol(s) for s in symbols if s.strip()]
        clock = get_nse_market_clock()
        cache = self._live_quote_cache if clock["market_open"] else self._quote_cache
        results: dict[str, dict[str, Any]] = {}
        missing: list[str] = []

        if not force:
            with self._lock:
                for sym in normalized:
                    cached = cache.get(sym)
                    if cached is not None:
                        results[sym] = {**cached, **clock, "cached": True}
                    else:
                        missing.append(sym)
        else:
            missing = normalized

        if not missing:
            return results

        futures = {sym: self._executor.submit(self._fetch_quote_sync, sym) for sym in missing}
        for sym, future in futures.items():
            try:
                data = future.result(timeout=YF_TIMEOUT_SECONDS)
                with self._lock:
                    cache[sym] = data
                    self._quote_cache[sym] = data
                    self._stale_quotes[sym] = data
                results[sym] = data
            except Exception as exc:
                logger.warning("Batch quote fallback for %s: %s", sym, exc)
                with self._lock:
                    stale = self._stale_quotes.get(sym)
                    if stale is not None:
                        results[sym] = {**stale, **clock, "cached": True, "stale": True}
        return results

    def _fetch_history_sync(self, symbol: str, timeframe: str) -> dict[str, Any]:
        period, interval = TIMEFRAME_CONFIG[timeframe]
        last_error: Exception | None = None

        for candidate in self._candidate_symbols(symbol):
            try:
                ticker = yf.Ticker(candidate)
                df = ticker.history(period=period, interval=interval, auto_adjust=False)

                # If 1D is empty (market closed, weekend, or holiday), grab 5d/5m and take the latest trading day
                if timeframe == "1D" and (df is None or df.empty):
                    df = ticker.history(period="5d", interval="5m", auto_adjust=False)
                    if df is not None and not df.empty:
                        latest_date = df.index[-1].date()
                        df = df[df.index.date == latest_date]

                # Secondary fallback for illiquid/after-hours tickers
                if df is None or df.empty:
                    df = ticker.history(period="1mo", interval="1d", auto_adjust=False)

                if df is None or df.empty:
                    continue

                df = df.dropna(subset=["Open", "High", "Low", "Close"])
                if df.empty:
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

                self._resolved_symbols[symbol] = candidate
                return {
                    "symbol": symbol,
                    "timeframe": timeframe,
                    "interval": interval,
                    "candles": candles,
                    "stale": False,
                    "cached": False,
                    "fetched_at": datetime.now(timezone.utc).isoformat(),
                }
            except Exception as exc:
                last_error = exc
                logger.warning("History fetch failed for %s (%s): %s", symbol, candidate, exc)

        raise ValueError(f"Chart history unavailable for {symbol} ({timeframe})" + (f": {last_error}" if last_error else ""))

    def get_history(self, raw_symbol: str, timeframe: str = "1M") -> dict[str, Any]:
        symbol = normalize_nse_symbol(raw_symbol)
        tf = timeframe.upper()
        if tf not in TIMEFRAME_CONFIG:
            tf = "1M"

        cache_key = (symbol, tf)
        with self._lock:
            cached = self._history_cache.get(cache_key)
            if cached is not None:
                return {**cached, "cached": True}

        future = self._executor.submit(self._fetch_history_sync, symbol, tf)
        try:
            data = future.result(timeout=YF_TIMEOUT_SECONDS)
            with self._lock:
                self._history_cache[cache_key] = data
                self._stale_history[cache_key] = data
            return data
        except (FuturesTimeout, Exception) as exc:
            logger.warning("Falling back to stale history for %s %s: %s", symbol, tf, exc)
            with self._lock:
                stale = self._stale_history.get(cache_key)
                if stale is not None:
                    return {**stale, "cached": True, "stale": True}
            raise ValueError(f"Unable to load chart history for {symbol}.")

    def _search_yahoo_sync(self, query: str) -> list[dict[str, str]]:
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
            nse_items: list[dict[str, str]] = []
            bse_items: list[dict[str, str]] = []
            for item in quotes:
                sym = str(item.get("symbol") or "").upper()
                if not sym.endswith((".NS", ".BO")):
                    continue
                name = str(
                    item.get("shortname")
                    or item.get("longname")
                    or sym.replace(".NS", "").replace(".BO", "")
                )
                entry = {
                    "symbol": sym,
                    "short": sym.replace(".NS", "").replace(".BO", ""),
                    "name": name,
                }
                SYMBOL_NAME_MAP.setdefault(sym, name)
                if sym.endswith(".NS"):
                    nse_items.append(entry)
                else:
                    bse_items.append(entry)
            return nse_items + bse_items
        except Exception as exc:
            logger.debug("Yahoo search failed for %s: %s", query, exc)
            return []

    def search_symbols(self, query: str) -> list[dict[str, str]]:
        q = query.strip().upper()
        if not q:
            return POPULAR_NSE_UNIVERSE[:8]

        with self._lock:
            cached = self._search_cache.get(q)
            if cached is not None:
                return cached

        matches: list[dict[str, str]] = []
        seen: set[str] = set()
        for item in POPULAR_NSE_UNIVERSE:
            if q in item["symbol"] or q in item["short"] or q in item["name"].upper():
                matches.append(item)
                seen.add(item["symbol"])

        # Query Yahoo Finance live search for any unlisted/new NSE stocks (e.g., ATHER, SWIGGY, MRF)
        if len(q) >= 2 and len(matches) < 5:
            try:
                remote = self._executor.submit(self._search_yahoo_sync, q).result(timeout=4.5)
                for item in remote:
                    if item["symbol"] not in seen:
                        matches.append(item)
                        seen.add(item["symbol"])
            except Exception:
                pass

        if not matches and len(q) >= 2:
            normalized = normalize_nse_symbol(q)
            matches.append(
                {
                    "symbol": normalized,
                    "short": normalized.replace(".NS", "").replace(".BO", ""),
                    "name": f"NSE: {normalized}",
                }
            )

        result = matches[:10]
        with self._lock:
            self._search_cache[q] = result
        return result

    def warm_presets(self) -> None:
        """Warm cache in background at startup so initial clicks are instantaneous."""
        symbols = [p["symbol"] for p in PRESET_STOCKS]
        try:
            self.get_quotes(symbols)
            self.get_history(symbols[0], "1D")
            self.get_history(symbols[0], "1M")
        except Exception as exc:
            logger.debug("Warmup partial failure (non-fatal): %s", exc)
        time.sleep(0)
