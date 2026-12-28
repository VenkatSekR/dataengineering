from __future__ import annotations

import logging
import math
import threading
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FuturesTimeout
from datetime import datetime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo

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
    "INFY.NS",
    "HDFCBANK.NS",
    "TATAMOTORS.NS",
    "ICICIBANK.NS",
    "SBIN.NS",
    "ITC.NS",
    "BEL.NS",
    "NTPC.NS",
    "TATAPOWER.NS",
]

DEFAULT_US_ARENA_WATCHLIST = [
    "AAPL",
    "NVDA",
    "TSLA",
    "MSFT",
    "AMZN",
    "PLTR",
    "AMD",
    "SOFI",
    "INTC",
    "BAC",
    "F",
    "PFE",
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


NEGATIVE_NEWS_WORDS = (
    "fraud", "lawsuit", "probe", "sebi", "sec ", "bankrupt", "default",
    "downgrade", "slump", "crash", "miss", "warning", "cut guidance", "investigation",
)
POSITIVE_NEWS_WORDS = (
    "beat", "surge", "record", "upgrade", "expansion", "approval", "profit", "rally", "contract",
)


def _classify_news_risk(headlines: list[str]) -> str:
    text = " ".join(headlines).lower()
    if not text:
        return "NEUTRAL"
    neg_hits = sum(1 for w in NEGATIVE_NEWS_WORDS if w in text)
    pos_hits = sum(1 for w in POSITIVE_NEWS_WORDS if w in text)
    if neg_hits >= 2:
        return "HIGH_RISK"
    if neg_hits == 1 and pos_hits == 0:
        return "CAUTION"
    if pos_hits >= 1 and neg_hits == 0:
        return "POSITIVE"
    return "NEUTRAL"


class ResearchCollector:
    """Fetches technical indicators (EMA/SMA/RSI/VWAP), liquidity, regime, and headlines."""

    def __init__(self, market_service: MarketDataService) -> None:
        self._market = market_service
        self._lock = threading.RLock()
        self._research_cache: TTLCache[tuple[str, str], dict[str, Any]] = TTLCache(maxsize=256, ttl=60)
        self._regime_cache: TTLCache[str, dict[str, Any]] = TTLCache(maxsize=8, ttl=300)
        self._executor = ThreadPoolExecutor(max_workers=6, thread_name_prefix="research")

    def get_market_regime(self, market: str = "IN") -> dict[str, Any]:
        """Evaluate overall market direction via benchmark index (NIFTY 50 for IN, S&P 500 for US)."""
        mkt = normalize_market(market)
        with self._lock:
            cached = self._regime_cache.get(mkt)
            if cached is not None:
                return cached

        bench_sym = "SPY" if mkt == "US" else "^NSEI"
        bench_name = "S&P 500 (SPY)" if mkt == "US" else "NIFTY 50"
        try:
            q = self._market.get_quote(bench_sym, market=mkt)
            px = float(q["price"])
            day_chg = float(q.get("change_percent") or 0.0)
            df = yf.Ticker(bench_sym).history(period="1y", interval="1d", auto_adjust=False)
            if df is not None and not df.empty:
                closes = df["Close"].dropna().astype(float)
                ema_20 = round(float(closes.ewm(span=20, adjust=False).mean().iloc[-1]), 2)
                ema_50 = round(float(closes.ewm(span=50, adjust=False).mean().iloc[-1]), 2)
                sma_200 = (
                    round(float(closes.tail(200).mean()), 2)
                    if len(closes) >= 200
                    else round(float(closes.mean()), 2)
                )
            else:
                ema_20 = ema_50 = sma_200 = px

            if px > ema_20 and ema_20 >= ema_50 and px >= sma_200:
                regime = "BULLISH"
            elif px < ema_20 and (ema_20 < ema_50 or px < sma_200 or day_chg <= -1.2):
                regime = "BEARISH"
            else:
                regime = "NEUTRAL"

            result = {
                "market": mkt,
                "index_symbol": bench_sym,
                "index_name": bench_name,
                "price": px,
                "day_change_pct": day_chg,
                "ema_20": ema_20,
                "ema_50": ema_50,
                "sma_200": sma_200,
                "regime": regime,
            }
            with self._lock:
                self._regime_cache[mkt] = result
            return result
        except Exception as exc:
            logger.debug("Market regime check fallback (%s): %s", mkt, exc)
            return {
                "market": mkt,
                "index_symbol": bench_sym,
                "index_name": bench_name,
                "price": 0.0,
                "day_change_pct": 0.0,
                "ema_20": 0.0,
                "ema_50": 0.0,
                "sma_200": 0.0,
                "regime": "NEUTRAL",
            }

    def _collect_one_sync(self, raw_symbol: str, market: str = "IN") -> dict[str, Any]:
        mkt = normalize_market(market)
        symbol = normalize_symbol(raw_symbol, mkt)
        quote = self._market.get_quote(symbol, market=mkt)
        resolved = str(quote.get("resolved_symbol") or symbol)
        if mkt == "IN" and resolved.endswith("-EQ"):
            resolved = f"{resolved[:-3]}.NS"
        elif mkt == "IN" and resolved.upper() in ("NIFTY 50", "NIFTY"):
            resolved = "^NSEI"

        ticker = yf.Ticker(resolved)
        df = ticker.history(period="1y", interval="1d", auto_adjust=False)
        if df is None or df.empty:
            raise ValueError(f"Insufficient daily history for {symbol}")

        df = df.dropna(subset=["Close"])
        closes = df["Close"].astype(float)
        volumes = df["Volume"].astype(float) if "Volume" in df.columns else pd.Series([0.0] * len(df))

        price = float(quote["price"])
        sma_20 = round(float(closes.tail(20).mean()), 2) if len(closes) >= 20 else round(float(closes.mean()), 2)
        sma_50 = round(float(closes.tail(50).mean()), 2) if len(closes) >= 50 else sma_20
        sma_200 = round(float(closes.tail(200).mean()), 2) if len(closes) >= 200 else sma_50
        ema_20 = round(float(closes.ewm(span=20, adjust=False).mean().iloc[-1]), 2)
        ema_50 = round(float(closes.ewm(span=50, adjust=False).mean().iloc[-1]), 2)
        rsi_14 = _compute_rsi(closes, 14)

        # Intraday VWAP anchor (best-effort from latest session 5m bars)
        vwap = price
        try:
            intraday = ticker.history(
                period="1d", interval="5m", auto_adjust=False, prepost=(mkt == "US")
            )
            if intraday is not None and not intraday.empty:
                intra = intraday.dropna(subset=["High", "Low", "Close", "Volume"])
                vol_s = intra["Volume"].astype(float)
                vol_sum = float(vol_s.sum())
                if vol_sum > 0:
                    tp = (intra["High"].astype(float) + intra["Low"].astype(float) + intra["Close"].astype(float)) / 3.0
                    vwap = round(float((tp * vol_s).sum() / vol_sum), 2)
        except Exception:
            vwap = price

        above_vwap = price >= vwap if vwap > 0 else True
        vwap_diff_pct = round(((price - vwap) / vwap) * 100, 2) if vwap > 0 else 0.0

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

        # Volume Confirmation: pace-adjust intraday partial bars against completed 20D avg volume
        mkt_status = str(quote.get("market_status") or "CLOSED")
        if len(volumes) >= 2:
            prior_vols = volumes.iloc[:-1]
            avg_vol_20 = float(prior_vols.tail(20).mean()) if len(prior_vols) >= 1 else float(volumes.mean())
            raw_last_vol = float(volumes.iloc[-1])
            prev_full_vol = float(volumes.iloc[-2])

            if mkt_status == "PRE_MARKET":
                effective_vol = prev_full_vol
            elif mkt_status == "OPEN":
                if mkt == "US":
                    now_local = datetime.now(ZoneInfo("America/New_York"))
                    open_mins = 9 * 60 + 30
                    total_session_mins = 390.0
                else:
                    now_local = datetime.now(timezone(timedelta(hours=5, minutes=30)))
                    open_mins = 9 * 60 + 15
                    total_session_mins = 375.0
                elapsed_mins = (now_local.hour * 60 + now_local.minute) - open_mins
                if elapsed_mins >= 20 and raw_last_vol > 0:
                    pace_mult = min(8.0, total_session_mins / float(elapsed_mins))
                    effective_vol = raw_last_vol * pace_mult
                else:
                    effective_vol = prev_full_vol
            else:
                effective_vol = raw_last_vol if raw_last_vol > 0 else prev_full_vol
        else:
            avg_vol_20 = float(volumes.mean())
            effective_vol = float(volumes.iloc[-1]) if len(volumes) > 0 else 0.0

        volume_ratio = round(effective_vol / avg_vol_20, 2) if avg_vol_20 > 0 else 1.0
        avg_daily_turnover = round(avg_vol_20 * price, 2)
        # Liquidity filter: >= ₹5 Cr/day in IN or >= $25M/day in US (best-effort if Yahoo reports 0 volume)
        min_turnover = 25_000_000.0 if mkt == "US" else 50_000_000.0
        liquid = True if avg_vol_20 <= 0 else (avg_daily_turnover >= min_turnover)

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

        news_risk = _classify_news_risk(headlines)

        return {
            "symbol": symbol,
            "name": quote.get("name", symbol.replace(".NS", "")),
            "price": price,
            "day_change_percent": quote.get("change_percent", 0.0),
            "price_source": quote.get("price_source", "CLOSING_PRICE"),
            "market_status": quote.get("market_status", "CLOSED"),
            "sma_20": sma_20,
            "sma_50": sma_50,
            "sma_200": sma_200,
            "ema_20": ema_20,
            "ema_50": ema_50,
            "vwap": vwap,
            "above_vwap": above_vwap,
            "vwap_diff_pct": vwap_diff_pct,
            "rsi_14": rsi_14,
            "momentum_5d_pct": mom_5d,
            "momentum_20d_pct": mom_20d,
            "volume_ratio": volume_ratio,
            "avg_daily_turnover": avg_daily_turnover,
            "liquid": liquid,
            "volatility_20d_pct": volatility_20d,
            "support_20d": low_20d,
            "resistance_20d": high_20d,
            "sector": sector,
            "pe_ratio": pe_ratio,
            "market_cap_cr": market_cap_cr,
            "high_52w": high_52w,
            "low_52w": low_52w,
            "headlines": headlines,
            "news_risk": news_risk,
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
