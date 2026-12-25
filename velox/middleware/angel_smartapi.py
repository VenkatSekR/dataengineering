from __future__ import annotations

import json
import logging
import os
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import requests

from backend.telemetry import telemetry_store

logger = logging.getLogger("velox.smartapi")

IST = timezone(timedelta(hours=5, minutes=30))
VELOX_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG_PATH = VELOX_ROOT / "backend" / "smartapi_config.json"
DEFAULT_MASTER_CACHE = VELOX_ROOT / ".runtime" / "nse_scrip_master.json"
SCRIP_MASTER_URL = "https://margincalculator.angelbroking.com/OpenAPI_File/files/OpenAPIScripMaster.json"

NSE_TIMEFRAME_MAP: dict[str, tuple[str, int]] = {
    "1MIN": ("ONE_MINUTE", 5),
    "1D": ("FIVE_MINUTE", 5),
    "1W": ("FIFTEEN_MINUTE", 7),
    "1M": ("ONE_HOUR", 35),
    "1Y": ("ONE_DAY", 365),
}

SYMBOL_BASE_ALIASES: dict[str, list[str]] = {
    "TATAMOTORS": ["TATAMOTORS", "TMPV"],
    "ZOMATO": ["ZOMATO", "ETERNAL"],
    "M&M": ["M&M"],
}

try:
    import pyotp
    from SmartApi import SmartConnect
    from SmartApi.smartWebSocketV2 import SmartWebSocketV2

    SMARTAPI_AVAILABLE = True
except Exception:
    pyotp = None  # type: ignore[assignment]
    SmartConnect = None  # type: ignore[assignment]
    SmartWebSocketV2 = None  # type: ignore[assignment]
    SMARTAPI_AVAILABLE = False


def _silence_sdk_logs() -> None:
    """Prevent smartapi-python/logzero from writing raw API keys and JWT headers to logs/."""
    try:
        import logzero  # type: ignore[import-untyped]

        logzero.logfile(None)
        logzero.loglevel(logging.CRITICAL)
        for handler in list(logzero.logger.handlers):
            if isinstance(handler, logging.FileHandler):
                logzero.logger.removeHandler(handler)
    except Exception:
        pass
    for name in ("smartConnect", "SmartApi", "smartapi", "smartWebSocketV2"):
        sdk_log = logging.getLogger(name)
        sdk_log.setLevel(logging.CRITICAL)
        for handler in list(sdk_log.handlers):
            if isinstance(handler, logging.FileHandler):
                sdk_log.removeHandler(handler)


_silence_sdk_logs()


def _clean_totp_secret(secret: str) -> str:
    return "".join(secret.split()).upper()


def _mask_client_id(cid: str) -> str:
    cleaned = (cid or "").strip()
    if len(cleaned) <= 3:
        return "*" * len(cleaned)
    return f"{cleaned[:2]}{'*' * (len(cleaned) - 3)}{cleaned[-1]}"


class AngelSmartAPIClient:
    """Thread-safe Angel One SmartAPI market data feed (REST + SmartWebSocketV2) for IN NSE."""

    def __init__(
        self,
        config_path: Path | None = None,
        master_cache_path: Path | None = None,
    ) -> None:
        self._lock = threading.RLock()
        self._connect_lock = threading.Lock()
        self._scrip_lock = threading.Lock()
        self._rest_quote_lock = threading.Lock()
        self._hist_lock = threading.Lock()
        self._config_path = config_path or DEFAULT_CONFIG_PATH
        self._master_path = master_cache_path or DEFAULT_MASTER_CACHE
        self._master_path.parent.mkdir(parents=True, exist_ok=True)

        self._config: dict[str, Any] = self._load_config()
        self._smart_api: Any = None
        self._jwt_token: str = ""
        self._feed_token: str = ""
        self._connected: bool = False
        self._last_error: str = ""
        self._last_hist_ts: float = 0.0
        self._last_rest_quote_ts: float = 0.0

        # Symbol <-> Token maps
        self._sym_to_info: dict[str, dict[str, str]] = {}
        self._token_to_sym: dict[str, str] = {}
        self._scrip_loaded_at: float = 0.0

        # WebSocket streaming state
        self._sws: Any = None
        self._ws_thread: threading.Thread | None = None
        self._ws_connected: bool = False
        self._reconnect_scheduled: bool = False
        self._reconnect_attempts: int = 0
        self._subscribed_tokens: set[str] = set()
        self._live_ticks: dict[str, dict[str, Any]] = {}
        self._tick_count: int = 0
        self._last_tick_at: str = ""

    def _load_config(self) -> dict[str, Any]:
        cfg = {
            "enabled": False,
            "api_key": os.environ.get("ANGEL_API_KEY", "").strip(),
            "client_id": os.environ.get("ANGEL_CLIENT_ID", "").strip(),
            "mpin": os.environ.get("ANGEL_MPIN", "").strip(),
            "totp_secret": os.environ.get("ANGEL_TOTP_SECRET", "").strip(),
        }
        if self._config_path.exists():
            try:
                loaded = json.loads(self._config_path.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    for k in ("enabled", "api_key", "client_id", "mpin", "totp_secret"):
                        if k in loaded and loaded[k] not in (None, ""):
                            cfg[k] = loaded[k]
            except (json.JSONDecodeError, OSError):
                pass
        return cfg

    def _save_config(self) -> None:
        tmp = self._config_path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(self._config, indent=2), encoding="utf-8")
        os.replace(tmp, self._config_path)

    def is_configured(self) -> bool:
        with self._lock:
            return bool(
                self._config.get("api_key")
                and self._config.get("client_id")
                and self._config.get("mpin")
                and self._config.get("totp_secret")
            )

    def is_active(self) -> bool:
        with self._lock:
            return bool(
                SMARTAPI_AVAILABLE
                and self._config.get("enabled")
                and self._connected
                and self._smart_api is not None
            )

    def get_status(self) -> dict[str, Any]:
        with self._lock:
            return {
                "sdk_installed": SMARTAPI_AVAILABLE,
                "configured": self.is_configured(),
                "enabled": bool(self._config.get("enabled", False)),
                "connected": self._connected,
                "ws_connected": self._ws_connected,
                "client_id_masked": _mask_client_id(str(self._config.get("client_id") or "")),
                "subscribed_count": len(self._subscribed_tokens),
                "tick_count": self._tick_count,
                "last_tick_at": self._last_tick_at,
                "scrip_count": len(self._sym_to_info),
                "last_error": self._last_error,
            }

    def auto_connect_if_enabled(self, preset_symbols: list[str] | None = None) -> None:
        with self._lock:
            should_connect = bool(self._config.get("enabled")) and self.is_configured()
        if not should_connect:
            return
        try:
            self.connect(preset_symbols=preset_symbols)
        except Exception as exc:
            logger.warning("SmartAPI startup auto-connect failed (falling back to Yahoo): %s", exc)

    def _ensure_scrip_master(self, force: bool = False) -> None:
        with self._scrip_lock:
            now = time.time()
            with self._lock:
                if not force and self._sym_to_info and (now - self._scrip_loaded_at < 86400):
                    return

            records: list[dict[str, Any]] | None = None
            if not force and self._master_path.exists():
                age = now - self._master_path.stat().st_mtime
                if age < 86400:
                    try:
                        records = json.loads(self._master_path.read_text(encoding="utf-8"))
                    except (json.JSONDecodeError, OSError):
                        records = None

            if records is None:
                logger.info("Downloading Angel One OpenAPIScripMaster.json (NSE filter)...")
                t0 = time.perf_counter()
                try:
                    resp = requests.get(SCRIP_MASTER_URL, timeout=25)
                    resp.raise_for_status()
                    raw_list = resp.json()
                    telemetry_store.record_smartapi_call(
                        endpoint="scrip_master",
                        success=True,
                        latency_ms=(time.perf_counter() - t0) * 1000.0,
                        detail=f"{len(raw_list)} instruments",
                    )
                except Exception as exc:
                    telemetry_store.record_smartapi_call(
                        endpoint="scrip_master",
                        success=False,
                        latency_ms=(time.perf_counter() - t0) * 1000.0,
                        error=str(exc),
                    )
                    raise
                records = []
                for item in raw_list:
                    exch = str(item.get("exch_seg") or "")
                    tsym = str(item.get("symbol") or "")
                    itype = str(item.get("instrumenttype") or "")
                    if exch == "NSE" and (tsym.endswith("-EQ") or itype == "AMXIDX"):
                        records.append(
                            {
                                "token": str(item.get("token") or ""),
                                "symbol": tsym,
                                "name": str(item.get("name") or tsym.replace("-EQ", "")),
                                "exch_seg": exch,
                                "instrumenttype": itype,
                            }
                        )
                tmp = self._master_path.with_suffix(".json.tmp")
                tmp.write_text(json.dumps(records), encoding="utf-8")
                os.replace(tmp, self._master_path)

            sym_map: dict[str, dict[str, str]] = {}
            tok_map: dict[str, str] = {}
            for row in records:
                tsym = str(row.get("symbol") or "").upper()
                tok = str(row.get("token") or "").strip()
                name = str(row.get("name") or "").strip()
                if not tsym or not tok:
                    continue
                if tsym.endswith("-EQ"):
                    base = tsym[:-3]
                    ns_sym = f"{base}.NS"
                    info = {"symbol": ns_sym, "tradingsymbol": tsym, "token": tok, "name": name or base, "exchange": "NSE"}
                    sym_map[ns_sym] = info
                    tok_map[tok] = ns_sym
                elif tsym in ("NIFTY 50", "NIFTY") or tok == "99926000":
                    info = {"symbol": "^NSEI", "tradingsymbol": tsym, "token": tok, "name": "NIFTY 50", "exchange": "NSE"}
                    sym_map["^NSEI"] = info
                    tok_map[tok] = "^NSEI"

            with self._lock:
                self._sym_to_info = sym_map
                self._token_to_sym = tok_map
                self._scrip_loaded_at = time.time()
            logger.info("Loaded %d NSE equity/index instruments from Angel One master.", len(sym_map))

    def resolve_symbol(self, raw_symbol: str) -> dict[str, str] | None:
        cleaned = raw_symbol.strip().upper()
        if not cleaned:
            return None
        if not cleaned.startswith("^") and "." not in cleaned:
            cleaned = f"{cleaned}.NS"
        self._ensure_scrip_master()
        with self._lock:
            if cleaned in self._sym_to_info:
                return self._sym_to_info[cleaned]
            base = cleaned.replace(".NS", "").replace(".BO", "")
            for alias in SYMBOL_BASE_ALIASES.get(base, []):
                cand = f"{alias}.NS"
                if cand in self._sym_to_info:
                    return self._sym_to_info[cand]
        return None

    def connect(
        self,
        api_key: str | None = None,
        client_id: str | None = None,
        mpin: str | None = None,
        totp_secret: str | None = None,
        preset_symbols: list[str] | None = None,
    ) -> dict[str, Any]:
        if not SMARTAPI_AVAILABLE:
            raise ValueError("SmartAPI Python packages not installed (smartapi-python, pyotp, websocket-client).")

        with self._connect_lock:
            with self._lock:
                if api_key is not None and api_key.strip():
                    self._config["api_key"] = api_key.strip()
                if client_id is not None and client_id.strip():
                    self._config["client_id"] = client_id.strip()
                if mpin is not None and mpin.strip():
                    self._config["mpin"] = mpin.strip()
                if totp_secret is not None and totp_secret.strip():
                    self._config["totp_secret"] = _clean_totp_secret(totp_secret)

                eff_api = str(self._config.get("api_key") or "").strip()
                eff_cid = str(self._config.get("client_id") or "").strip()
                eff_pin = str(self._config.get("mpin") or "").strip()
                eff_totp = _clean_totp_secret(str(self._config.get("totp_secret") or ""))
                existing_tokens = list(self._subscribed_tokens)

            if not (eff_api and eff_cid and eff_pin and eff_totp):
                raise ValueError("All 4 SmartAPI fields are required: API Key, Client ID, MPIN, and TOTP Secret.")

            try:
                totp_code = pyotp.TOTP(eff_totp).now()
            except Exception as exc:
                with self._lock:
                    self._last_error = f"Invalid TOTP Base32 secret: {exc}"
                raise ValueError(self._last_error) from exc

            t0 = time.perf_counter()
            try:
                smart_api = SmartConnect(api_key=eff_api)
                _silence_sdk_logs()
                session = smart_api.generateSession(eff_cid, eff_pin, totp_code)
                if not session or not session.get("status"):
                    msg = (session or {}).get("message") or "SmartAPI login rejected credentials."
                    with self._lock:
                        self._last_error = str(msg)
                        self._connected = False
                    telemetry_store.record_smartapi_call(
                        endpoint="login",
                        success=False,
                        latency_ms=(time.perf_counter() - t0) * 1000.0,
                        error=str(msg),
                    )
                    raise ValueError(f"Angel One login failed: {msg}")

                jwt_token = str(session["data"]["jwtToken"])
                feed_token = str(smart_api.getfeedToken())
                telemetry_store.record_smartapi_call(
                    endpoint="login",
                    success=True,
                    latency_ms=(time.perf_counter() - t0) * 1000.0,
                    detail="Session + feed token active",
                )
            except ValueError:
                raise
            except Exception as exc:
                with self._lock:
                    self._last_error = str(exc)
                    self._connected = False
                telemetry_store.record_smartapi_call(
                    endpoint="login",
                    success=False,
                    latency_ms=(time.perf_counter() - t0) * 1000.0,
                    error=str(exc),
                )
                raise ValueError(f"Angel One connection error: {exc}") from exc

            self._ensure_scrip_master()

            with self._lock:
                self._smart_api = smart_api
                self._jwt_token = jwt_token
                self._feed_token = feed_token
                self._connected = True
                self._reconnect_attempts = 0
                self._last_error = ""
                self._config["enabled"] = True
                self._save_config()

            initial_tokens: list[str] = list(existing_tokens)
            for sym in (preset_symbols or ["RELIANCE.NS", "TCS.NS", "INFY.NS", "HDFCBANK.NS", "TATAMOTORS.NS", "^NSEI"]):
                info = self.resolve_symbol(sym)
                if info and info["token"] not in initial_tokens:
                    initial_tokens.append(info["token"])

            self._start_websocket(initial_tokens)
            return self.get_status()

    def disconnect(self, clear_credentials: bool = False) -> dict[str, Any]:
        with self._lock:
            self._config["enabled"] = False
            if clear_credentials:
                self._config.update({"api_key": "", "client_id": "", "mpin": "", "totp_secret": ""})
            self._save_config()
            self._connected = False
            self._ws_connected = False
            self._smart_api = None
            sws = self._sws
            self._sws = None
            self._subscribed_tokens.clear()

        if sws is not None:
            try:
                sws.close_connection()
            except Exception:
                pass
        return self.get_status()

    def _start_websocket(self, tokens: list[str]) -> None:
        if not SMARTAPI_AVAILABLE:
            return
        with self._lock:
            if self._sws is not None:
                try:
                    self._sws.close_connection()
                except Exception:
                    pass
                self._sws = None
                self._ws_connected = False

            eff_api = str(self._config.get("api_key") or "")
            eff_cid = str(self._config.get("client_id") or "")
            jwt_token = self._jwt_token
            feed_token = self._feed_token
            if not (eff_api and eff_cid and jwt_token and feed_token):
                return

            unique_tokens = list(dict.fromkeys([t for t in tokens if t]))
            self._subscribed_tokens = set(unique_tokens)
            sws = SmartWebSocketV2(
                jwt_token,
                eff_api,
                eff_cid,
                feed_token,
                max_retry_attempt=3,
                retry_strategy=1,
                retry_delay=5,
                retry_multiplier=2,
                retry_duration=60,
            )
            _silence_sdk_logs()

            def on_open(_wsapp: Any) -> None:
                with self._lock:
                    if sws is not self._sws:
                        return
                    self._ws_connected = True
                    self._reconnect_attempts = 0
                    sub_list = list(self._subscribed_tokens)
                if sub_list:
                    try:
                        sws.subscribe("velox_nse", 2, [{"exchangeType": 1, "tokens": sub_list}])
                        logger.info("SmartWebSocketV2 subscribed to %d NSE tokens.", len(sub_list))
                    except Exception as exc:
                        logger.warning("WebSocket initial subscribe error: %s", exc)

            def on_data(_wsapp: Any, msg: Any) -> None:
                if not isinstance(msg, dict):
                    return
                tok = str(msg.get("token") or "").strip()
                ltp_raw = msg.get("last_traded_price")
                if not tok or ltp_raw is None:
                    return
                ltp = round(float(ltp_raw) / 100.0, 2)
                if ltp <= 0:
                    return
                close_raw = msg.get("closed_price")
                high_raw = msg.get("high_price_of_the_day")
                low_raw = msg.get("low_price_of_the_day")
                vol_raw = msg.get("volume_trade_for_the_day")

                tick = {
                    "price": ltp,
                    "previous_close": round(float(close_raw) / 100.0, 2) if close_raw else 0.0,
                    "day_high": round(float(high_raw) / 100.0, 2) if high_raw else ltp,
                    "day_low": round(float(low_raw) / 100.0, 2) if low_raw else ltp,
                    "volume": int(vol_raw or 0),
                    "ts": time.time(),
                    "provider": "SMARTAPI_WS",
                }
                with self._lock:
                    self._live_ticks[tok] = tick
                    self._tick_count += 1
                    self._last_tick_at = datetime.now(IST).strftime("%I:%M:%S %p IST").lstrip("0")

            def on_error(_wsapp: Any, err: Any) -> None:
                logger.warning("SmartWebSocketV2 error: %s", err)
                with self._lock:
                    if sws is not self._sws:
                        return
                    self._ws_connected = False
                    self._last_error = str(err)
                self._schedule_ws_reconnect()

            def on_close(_wsapp: Any) -> None:
                with self._lock:
                    if sws is not self._sws:
                        return
                    self._ws_connected = False
                self._schedule_ws_reconnect()

            sws.on_open = on_open
            sws.on_data = on_data
            sws.on_error = on_error
            sws.on_close = on_close
            self._sws = sws

            self._ws_thread = threading.Thread(
                target=sws.connect, daemon=True, name="velox-smartapi-ws"
            )
            self._ws_thread.start()

    def _schedule_ws_reconnect(self) -> None:
        with self._lock:
            if (
                self._reconnect_scheduled
                or not self._connected
                or not self._config.get("enabled")
                or self._reconnect_attempts >= 5
            ):
                return
            self._reconnect_scheduled = True
            self._reconnect_attempts += 1
            delay = min(60, 10 * self._reconnect_attempts)

        def _worker() -> None:
            try:
                time.sleep(delay)
                with self._lock:
                    should_run = bool(
                        self._connected and self._config.get("enabled") and not self._ws_connected
                    )
                    tokens = list(self._subscribed_tokens)
                if should_run:
                    logger.info("Attempting SmartWebSocketV2 reconnect (attempt %d)...", self._reconnect_attempts)
                    self._start_websocket(tokens)
            finally:
                with self._lock:
                    self._reconnect_scheduled = False

        threading.Thread(target=_worker, daemon=True, name="velox-smartapi-reconnect").start()

    def _subscribe_tokens(self, tokens: list[str]) -> None:
        if not tokens:
            return
        with self._lock:
            new_tokens = [t for t in tokens if t and t not in self._subscribed_tokens]
            if not new_tokens:
                return
            sws = self._sws
            ws_up = self._ws_connected
            if not (sws is not None and ws_up):
                self._subscribed_tokens.update(new_tokens)
                return
        try:
            sws.subscribe("velox_nse", 2, [{"exchangeType": 1, "tokens": new_tokens}])
            with self._lock:
                self._subscribed_tokens.update(new_tokens)
        except Exception as exc:
            logger.debug("SmartWebSocketV2 dynamic subscribe skipped: %s", exc)

    def _refresh_session_if_needed(self, resp: Any) -> bool:
        msg = str((resp or {}).get("message") or "").lower()
        code = str((resp or {}).get("errorCode") or (resp or {}).get("errorcode") or "").upper()
        if (
            code in ("AG8001", "AG8002", "AG8003")
            or "invalid token" in msg
            or "token is expired" in msg
            or "session expired" in msg
            or "tokenexception" in msg
        ):
            logger.info("SmartAPI token expired; refreshing session...")
            self.connect()
            return True
        return False

    def get_quotes(self, symbols: list[str], clock: dict[str, Any]) -> dict[str, dict[str, Any]]:
        """Fetch live NSE quotes using WS ticks + single-batch REST FULL quote for missing tokens."""
        if not self.is_active():
            return {}

        market_open = bool(clock.get("market_open", False))
        results: dict[str, dict[str, Any]] = {}
        rest_needed: list[tuple[str, dict[str, str]]] = []
        now_ts = time.time()

        for sym in symbols:
            info = self.resolve_symbol(sym)
            if not info:
                continue
            tok = info["token"]
            with self._lock:
                tick = self._live_ticks.get(tok)
            if tick and (now_ts - tick["ts"] < 10.0) and market_open:
                price = float(tick["price"])
                prev_close = float(tick["previous_close"] or price)
                change = round(price - prev_close, 2)
                chg_pct = round((change / prev_close) * 100, 2) if prev_close > 0 else 0.0
                results[sym] = {
                    "symbol": sym,
                    "resolved_symbol": info["tradingsymbol"],
                    "name": info["name"],
                    "price": round(price, 2),
                    "previous_close": round(prev_close, 2),
                    "change": change,
                    "change_percent": chg_pct,
                    "day_high": round(float(tick["day_high"] or price), 2),
                    "day_low": round(float(tick["day_low"] or price), 2),
                    "volume": int(tick["volume"] or 0),
                    "currency": "INR",
                    "exchange": "NSE",
                    "as_of_date": clock["ist_date"],
                    **clock,
                    "provider": "SMARTAPI_WS",
                    "stale": False,
                    "cached": False,
                    "fetched_at": datetime.now(timezone.utc).isoformat(),
                }
            else:
                rest_needed.append((sym, info))

        if rest_needed:
            self._subscribe_tokens([info["token"] for _, info in rest_needed])
            for chunk_start in range(0, len(rest_needed), 50):
                chunk = rest_needed[chunk_start : chunk_start + 50]
                tokens = [info["token"] for _, info in chunk]
                if not tokens:
                    continue
                with self._rest_quote_lock:
                    elapsed = time.time() - self._last_rest_quote_ts
                    if elapsed < 1.05:
                        time.sleep(1.05 - elapsed)
                    with self._lock:
                        smart_api = self._smart_api
                    if smart_api is None:
                        break
                    t0 = time.perf_counter()
                    try:
                        try:
                            resp = smart_api.getMarketData("FULL", {"NSE": tokens})
                        except Exception as exc:
                            if self._refresh_session_if_needed({"message": str(exc)}):
                                with self._lock:
                                    smart_api = self._smart_api
                                resp = smart_api.getMarketData("FULL", {"NSE": tokens})
                            else:
                                raise
                        self._last_rest_quote_ts = time.time()
                        if not (resp or {}).get("status") and self._refresh_session_if_needed(resp):
                            with self._lock:
                                smart_api = self._smart_api
                            resp = smart_api.getMarketData("FULL", {"NSE": tokens})
                            self._last_rest_quote_ts = time.time()

                        fetched = ((resp or {}).get("data") or {}).get("fetched") or []
                        ok_rest = bool((resp or {}).get("status"))
                        telemetry_store.record_smartapi_call(
                            endpoint="quotes_rest",
                            success=ok_rest,
                            latency_ms=(time.perf_counter() - t0) * 1000.0,
                            detail=f"{len(fetched)} quotes",
                            error="" if ok_rest else str((resp or {}).get("message") or "Quote REST failed"),
                        )
                        by_tok = {str(item.get("symbolToken") or ""): item for item in fetched}
                        for sym, info in chunk:
                            row = by_tok.get(info["token"])
                            if not row:
                                continue
                            ltp = float(row.get("ltp") or 0.0)
                            close_px = float(row.get("close") or ltp)
                            price = ltp if (market_open and ltp > 0) else (close_px if close_px > 0 else ltp)
                            if price <= 0:
                                continue
                            prev_close = close_px if close_px > 0 else price
                            change = round(price - prev_close, 2)
                            chg_pct = round((change / prev_close) * 100, 2) if prev_close > 0 else 0.0
                            results[sym] = {
                                "symbol": sym,
                                "resolved_symbol": info["tradingsymbol"],
                                "name": info["name"],
                                "price": round(price, 2),
                                "previous_close": round(prev_close, 2),
                                "change": change,
                                "change_percent": chg_pct,
                                "day_high": round(float(row.get("high") or price), 2),
                                "day_low": round(float(row.get("low") or price), 2),
                                "volume": int(row.get("tradeVolume") or 0),
                                "currency": "INR",
                                "exchange": "NSE",
                                "as_of_date": clock["ist_date"],
                                **clock,
                                "provider": "SMARTAPI_REST",
                                "stale": False,
                                "cached": False,
                                "fetched_at": datetime.now(timezone.utc).isoformat(),
                            }
                    except Exception as exc:
                        self._last_rest_quote_ts = time.time()
                        telemetry_store.record_smartapi_call(
                            endpoint="quotes_rest",
                            success=False,
                            latency_ms=(time.perf_counter() - t0) * 1000.0,
                            error=str(exc),
                        )
                        logger.warning("SmartAPI batch quote error (falling back to Yahoo): %s", exc)
        return results

    def get_history(self, raw_symbol: str, timeframe: str = "1M") -> dict[str, Any] | None:
        if not self.is_active():
            return None
        info = self.resolve_symbol(raw_symbol)
        if not info:
            return None
        tf = "1MIN" if timeframe.strip() == "1m" else timeframe.strip().upper()
        interval_name, days_back = NSE_TIMEFRAME_MAP.get(tf, ("ONE_HOUR", 35))
        now_ist = datetime.now(IST)
        from_ist = now_ist - timedelta(days=days_back)

        with self._hist_lock:
            elapsed = time.time() - self._last_hist_ts
            if elapsed < 0.36:
                time.sleep(0.36 - elapsed)
            with self._lock:
                smart_api = self._smart_api
            if smart_api is None:
                return None

            params = {
                "exchange": "NSE",
                "symboltoken": info["token"],
                "interval": interval_name,
                "fromdate": from_ist.strftime("%Y-%m-%d %H:%M"),
                "todate": now_ist.strftime("%Y-%m-%d %H:%M"),
            }
            t0 = time.perf_counter()
            try:
                try:
                    resp = smart_api.getCandleData(params)
                except Exception as exc:
                    if self._refresh_session_if_needed({"message": str(exc)}):
                        with self._lock:
                            smart_api = self._smart_api
                        resp = smart_api.getCandleData(params)
                    else:
                        raise
                self._last_hist_ts = time.time()
                if not (resp or {}).get("status") and self._refresh_session_if_needed(resp):
                    with self._lock:
                        smart_api = self._smart_api
                    resp = smart_api.getCandleData(params)
                    self._last_hist_ts = time.time()
                ok_hist = bool((resp or {}).get("status"))
                rows_hist = (resp or {}).get("data") or []
                telemetry_store.record_smartapi_call(
                    endpoint="history_candles",
                    success=ok_hist,
                    latency_ms=(time.perf_counter() - t0) * 1000.0,
                    detail=f"{info['symbol']} {tf} ({len(rows_hist)} bars)",
                    error="" if ok_hist else str((resp or {}).get("message") or "Candle API failed"),
                )
            except Exception as exc:
                self._last_hist_ts = time.time()
                telemetry_store.record_smartapi_call(
                    endpoint="history_candles",
                    success=False,
                    latency_ms=(time.perf_counter() - t0) * 1000.0,
                    error=str(exc),
                )
                logger.warning("SmartAPI history error for %s: %s", info["symbol"], exc)
                return None

        rows = (resp or {}).get("data") or []
        if not rows:
            return None

        if tf in ("1MIN", "1D"):
            latest_date = str(rows[-1][0])[:10]
            rows = [r for r in rows if str(r[0])[:10] == latest_date]

        candles: list[dict[str, Any]] = []
        seen_ts: set[int] = set()
        for r in rows:
            try:
                dt = datetime.fromisoformat(str(r[0]))
                ts = int(dt.timestamp())
                if ts in seen_ts:
                    continue
                seen_ts.add(ts)
                o, h, l, c = round(float(r[1]), 2), round(float(r[2]), 2), round(float(r[3]), 2), round(float(r[4]), 2)
                v = int(r[5] or 0)
                if min(o, h, l, c) <= 0:
                    continue
                candles.append({"time": ts, "open": o, "high": max(h, o, c), "low": min(l, o, c), "close": c, "volume": v})
            except Exception:
                continue

        if not candles:
            return None
        candles.sort(key=lambda b: b["time"])
        return {
            "symbol": info["symbol"],
            "market": "IN",
            "timeframe": tf,
            "interval": interval_name,
            "candles": candles,
            "provider": "SMARTAPI_HIST",
            "stale": False,
            "cached": False,
            "fetched_at": datetime.now(timezone.utc).isoformat(),
        }

    def search_symbols(self, query: str) -> list[dict[str, str]]:
        q = query.strip().upper()
        if not q or not self._sym_to_info:
            return []
        matches: list[dict[str, str]] = []
        with self._lock:
            for sym, info in self._sym_to_info.items():
                if sym.startswith("^"):
                    continue
                short = sym.replace(".NS", "")
                if q in short or q in info["name"].upper():
                    matches.append({"symbol": sym, "short": short, "name": info["name"]})
                    if len(matches) >= 10:
                        break
        return matches
