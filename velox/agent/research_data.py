from __future__ import annotations

import logging
import math
import threading
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FuturesTimeout
from datetime import datetime, timezone
from typing import Any

import numpy as np
import pandas as pd
import yfinance as yf
from cachetools import TTLCache

from middleware.market import (
    MarketDataService,
    normalize_market,
    normalize_symbol,
)

logger = logging.getLogger("velox.agent.research")

DEFAULT_ARENA_WATCHLIST = [
    "RELIANCE.NS",
    "TCS.NS",
    "INFY.NS",
    "HDFCBANK.NS",
    "TATAMOTORS.NS",
    "ICICIBANK.NS",
    "SBIN.NS",
    "BHARTIARTL.NS",
    "ITC.NS",
    "ATHERENERG.NS",
]

DEFAULT_US_ARENA_WATCHLIST = [
    "AAPL",
    "NVDA",
    "TSLA",
    "MSFT",
    "AMZN",
    "GOOGL",
    "META",
    "AMD",
    "NFLX",
    "PLTR",
]


def _safe_float(val: Any, default: float | None = None) -> float | None:
    try:
        num = float(val)
        if math.isnan(num) or math.isinf(num):
            return default
        return round(num, 2)
    except (TypeError, ValueError):
        return default


def _compute_rsi(series: pd.Series, period: int = 14) -> float | None:
    if len(series) < period + 1:
        return None
    delta = series.diff()
    gain = delta.clip(lower=0.0)
    loss = (-delta).clip(lower=0.0)
    avg_gain = gain.rolling(window=period, min_periods=period).mean()
    avg_loss = loss.rolling(window=period, min_periods=period).mean()
    last_gain = float(avg_gain.iloc[-1])
    last_loss = float(avg_loss.iloc[-1])
    if math.isnan(last_gain) or math.isnan(last_loss):
        return None
    if last_loss == 0:
        return 100.0 if last_gain > 0 else 50.0
    rs = last_gain / last_loss
    return round(100.0 - (100.0 / (1.0 + rs)), 2)


class ResearchCollector:
    """Fetches technical indicators, fundamentals, and recent headlines for NSE stocks."""

    def __init__(self, market_service: MarketDataService) -> None:
        self._market = market_service
        self._lock = threading.RLock()
        self._research_cache: TTLCache[tuple[str, str], dict[str, Any]] = TTLCache(maxsize=256, ttl=60)
        self._executor = ThreadPoolExecutor(max_workers=6, thread_name_prefix="research")

    def _collect_one_sync(self, raw_symbol: str, market: str = "IN") -> dict[str, Any]:
        mkt = normalize_market(market)
        symbol = normalize_symbol(raw_symbol, mkt)
        quote = self._market.get_quote(symbol, market=mkt)
        resolved = quote.get("resolved_symbol") or symbol

        ticker = yf.Ticker(resolved)
        df = ticker.history(period="4mo", interval="1d", auto_adjust=False)
        if df is None or df.empty:
            raise ValueError(f"Insufficient daily history for {symbol}")

        df = df.dropna(subset=["Close"])
        closes = df["Close"].astype(float)
        volumes = df["Volume"].astype(float) if "Volume" in df.columns else pd.Series([0.0] * len(df))

        price = float(quote["price"])
        sma_20 = round(float(closes.tail(20).mean()), 2) if len(closes) >= 20 else round(float(closes.mean()), 2)
        sma_50 = round(float(closes.tail(50).mean()), 2) if len(closes) >= 50 else sma_20
        rsi_14 = _compute_rsi(closes, 14)

        mom_5d = (
            round(((price - float(closes.iloc[-6])) / float(closes.iloc[-6])) * 100, 2)
            if len(closes) >= 6 and float(closes.iloc[-6]) > 0
            else 0.0
        )
        mom_20d = (
            round(((price - float(closes.iloc[-21])) / float(closes.iloc[-21])) * 100, 2)
            if len(closes) >= 21 and float(closes.iloc[-21]) > 0
            else 0.0
        )

        avg_vol_20 = float(volumes.tail(20).mean()) if len(volumes) >= 20 else float(volumes.mean())
        last_vol = float(volumes.iloc[-1]) if len(volumes) > 0 else 0.0
        volume_ratio = round(last_vol / avg_vol_20, 2) if avg_vol_20 > 0 else 1.0

        returns = closes.pct_change().dropna()
        volatility_20d = (
            round(float(returns.tail(20).std() * np.sqrt(252) * 100), 2)
            if len(returns) >= 5
            else 0.0
        )

        high_20d = round(float(df["High"].tail(20).max()), 2) if "High" in df.columns else price
        low_20d = round(float(df["Low"].tail(20).min()), 2) if "Low" in df.columns else price

        # Fundamentals (best-effort; never crash if Yahoo omits fields)
        sector = "US Equity" if mkt == "US" else "NSE Equity"
        pe_ratio = None
        market_cap_cr = None
        high_52w = None
        low_52w = None
        try:
            info = ticker.info or {}
            sector = str(info.get("sector") or info.get("industry") or "NSE Equity")
            pe_ratio = _safe_float(info.get("trailingPE") or info.get("forwardPE"))
            mcap = _safe_float(info.get("marketCap"))
            if mcap:
                market_cap_cr = round(mcap / 1e7, 0)
            high_52w = _safe_float(info.get("fiftyTwoWeekHigh"))
            low_52w = _safe_float(info.get("fiftyTwoWeekLow"))
        except Exception:
            pass

        # Recent news headlines (best-effort)
        headlines: list[str] = []
        try:
            raw_news = getattr(ticker, "news", None) or []
            for item in raw_news[:4]:
                title = (
                    item.get("title")
                    or (item.get("content") or {}).get("title")
                    or ""
                )
                title = str(title).strip()
                if title:
                    headlines.append(title)
        except Exception:
            pass

        return {
            "symbol": symbol,
            "name": quote.get("name", symbol.replace(".NS", "")),
            "price": price,
            "day_change_percent": quote.get("change_percent", 0.0),
            "price_source": quote.get("price_source", "CLOSING_PRICE"),
            "market_status": quote.get("market_status", "CLOSED"),
            "sma_20": sma_20,
            "sma_50": sma_50,
            "rsi_14": rsi_14,
            "momentum_5d_pct": mom_5d,
            "momentum_20d_pct": mom_20d,
            "volume_ratio": volume_ratio,
            "volatility_20d_pct": volatility_20d,
            "support_20d": low_20d,
            "resistance_20d": high_20d,
            "sector": sector,
            "pe_ratio": pe_ratio,
            "market_cap_cr": market_cap_cr,
            "high_52w": high_52w,
            "low_52w": low_52w,
            "headlines": headlines,
            "researched_at": datetime.now(timezone.utc).isoformat(),
        }

    def collect(self, symbols: list[str], market: str = "IN") -> list[dict[str, Any]]:
        mkt = normalize_market(market)
        results: list[dict[str, Any]] = []
        missing: list[str] = []

        with self._lock:
            for raw in symbols:
                sym = normalize_symbol(raw, mkt)
                key = (mkt, sym)
                cached = self._research_cache.get(key)
                if cached is not None:
                    results.append(cached)
                else:
                    missing.append(sym)

        if missing:
            futures = {sym: self._executor.submit(self._collect_one_sync, sym, mkt) for sym in missing}
            for sym, fut in futures.items():
                try:
                    item = fut.result(timeout=10.0)
                    with self._lock:
                        self._research_cache[(mkt, sym)] = item
                    results.append(item)
                except (FuturesTimeout, Exception) as exc:
                    logger.warning("Research collection skipped for %s (%s): %s", sym, mkt, exc)

        by_sym = {r["symbol"]: r for r in results}
        ordered = []
        for raw in symbols:
            sym = normalize_symbol(raw, mkt)
            if sym in by_sym:
                ordered.append(by_sym[sym])
        return ordered
