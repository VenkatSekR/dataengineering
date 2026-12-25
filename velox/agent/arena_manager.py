from __future__ import annotations

import json
import logging
import os
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Literal

from backend.portfolio import DEFAULT_STARTING_BALANCE, PortfolioStore
from backend.telemetry import telemetry_store
from middleware.api_bridge import enrich_portfolio
from middleware.market import (
    MarketDataService,
    US_ET,
    get_market_clock,
    get_next_market_open,
    normalize_market,
    normalize_symbol,
)

from .ai_researcher import run_ai_research_cycle
from .python_quant import run_python_quant_cycle
from .research_data import (
    DEFAULT_ARENA_WATCHLIST,
    DEFAULT_US_ARENA_WATCHLIST,
    ResearchCollector,
)

logger = logging.getLogger("velox.agent.arena")
IST = timezone(timedelta(hours=5, minutes=30))
AGENT_DIR = Path(__file__).resolve().parent


def _now_ist_iso() -> str:
    return datetime.now(IST).isoformat(timespec="seconds")


def _parse_iso_dt(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(value)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=IST)
        return dt
    except ValueError:
        return None


class ArenaManager:
    """Coordinates Human vs. AI Agent vs. Python Quant paper-trading portfolios for IN or US."""

    def __init__(
        self,
        human_store: PortfolioStore,
        market_service: MarketDataService,
        market: str = "IN",
        agent_dir: Path | None = None,
    ) -> None:
        base_dir = agent_dir or AGENT_DIR
        self.market = normalize_market(market)
        self._is_us = self.market == "US"
        curr = "$" if self._is_us else "₹"
        prefix = "us_" if self._is_us else ""

        self._lock = threading.RLock()
        self._run_lock = threading.Lock()
        self._market = market_service
        self._collector = ResearchCollector(market_service)

        self.human_store = human_store
        self.ai_store = PortfolioStore(
            base_dir / f"portfolio_{prefix}ai.json", currency_symbol=curr
        )
        self.python_store = PortfolioStore(
            base_dir / f"portfolio_{prefix}python.json", currency_symbol=curr
        )

        self._shared_in_config_path = base_dir / "agent_config.json"
        self._config_path = base_dir / f"agent_{prefix}config.json"
        self._logs_path = base_dir / f"agent_{prefix}logs.json"

        self._default_watchlist = (
            list(DEFAULT_US_ARENA_WATCHLIST) if self._is_us else list(DEFAULT_ARENA_WATCHLIST)
        )
        self._config = self._load_config()
        self._logs: list[dict[str, Any]] = self._load_logs()
        telemetry_store.seed_runs_from_logs_if_empty(self.market, self._logs)
        last_dt = _parse_iso_dt(self._config.get("last_run_at"))
        self._last_autopilot_ts: float = last_dt.timestamp() if last_dt else 0.0
        self._scheduler_stop = threading.Event()
        self._scheduler_thread: threading.Thread | None = None

    def _load_config(self) -> dict[str, Any]:
        default_cfg = {
            "autopilot_enabled": True,
            "interval_minutes": 30,
            "trading_style": "SWING",
            "watchlist": list(self._default_watchlist),
            "gemini_api_key": "",
            "last_run_at": None,
            "last_ai_engine": None,
            "last_python_engine": None,
            "lessons": [],
        }
        if self._config_path.exists():
            try:
                loaded = json.loads(self._config_path.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    default_cfg.update(loaded)
            except (json.JSONDecodeError, OSError):
                pass
        self._save_json(self._config_path, default_cfg)
        return default_cfg

    def _load_logs(self) -> list[dict[str, Any]]:
        if self._logs_path.exists():
            try:
                raw = json.loads(self._logs_path.read_text(encoding="utf-8"))
                if isinstance(raw, list):
                    return raw[:120]
            except (json.JSONDecodeError, OSError):
                pass
        return []

    @staticmethod
    def _save_json(path: Path, payload: Any) -> None:
        tmp = path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        os.replace(tmp, path)

    def _effective_gemini_key(self) -> str:
        env_key = os.environ.get("GEMINI_API_KEY", "").strip()
        if env_key:
            return env_key
        with self._lock:
            own_key = str(self._config.get("gemini_api_key") or "").strip()
            if own_key:
                return own_key
        # Share IN Gemini key seamlessly with US config if not set separately
        if self._is_us and self._shared_in_config_path.exists():
            try:
                shared = json.loads(self._shared_in_config_path.read_text(encoding="utf-8"))
                return str(shared.get("gemini_api_key") or "").strip()
            except (json.JSONDecodeError, OSError):
                pass
        return ""

    def start_autopilot_scheduler(self) -> None:
        if self._scheduler_thread and self._scheduler_thread.is_alive():
            return
        self._scheduler_stop.clear()
        self._scheduler_thread = threading.Thread(
            target=self._autopilot_loop,
            daemon=True,
            name=f"velox-autopilot-{self.market.lower()}",
        )
        self._scheduler_thread.start()

    def stop_autopilot_scheduler(self) -> None:
        self._scheduler_stop.set()

    def _is_eod_square_off_window(self) -> bool:
        if self._is_us:
            now_et = datetime.now(US_ET)
            mins = now_et.hour * 60 + now_et.minute
            return now_et.weekday() < 5 and (15 * 60 + 50 <= mins <= 16 * 60 + 5)
        now_ist = datetime.now(IST)
        mins = now_ist.hour * 60 + now_ist.minute
        return now_ist.weekday() < 5 and (15 * 60 + 15 <= mins <= 15 * 60 + 35)

    def _has_open_intraday(self) -> bool:
        for st in (self.human_store, self.ai_store, self.python_store):
            if st.get_snapshot().get("intraday_positions"):
                return True
        return False

    def square_off_intraday(
        self,
        target: Literal["human", "bots", "all"] = "human",
        price_source: str = "MANUAL_SQUARE_OFF",
        market_status: str | None = None,
    ) -> dict[str, Any]:
        """Square off open Intraday (MIS) positions across selected portfolios."""
        with self._run_lock:
            stores: list[tuple[str, PortfolioStore]] = []
            if target in ("human", "all"):
                stores.append(("human", self.human_store))
            if target in ("bots", "all"):
                stores.extend([("ai", self.ai_store), ("python", self.python_store)])

            all_tickers: set[str] = set()
            for _, st in stores:
                all_tickers.update((st.get_snapshot().get("intraday_positions") or {}).keys())

            quotes = self._market.get_quotes(list(all_tickers), market=self.market) if all_tickers else {}
            price_map = {sym: float(q["price"]) for sym, q in quotes.items() if q.get("price")}
            clock = get_market_clock(self.market)
            eff_status = market_status or str(clock.get("market_status") or "OPEN")

            closed_orders: list[dict[str, Any]] = []
            now_iso = _now_ist_iso()
            new_logs: list[dict[str, Any]] = []

            for comp_id, st in stores:
                orders = st.square_off_intraday(
                    price_map=price_map,
                    price_source=price_source,
                    market_status=eff_status,
                    apply_charges=True,
                )
                closed_orders.extend(orders)
                if comp_id in ("ai", "python"):
                    for ord_item in orders:
                        rpnl = float(ord_item["realized_pnl"]) if ord_item.get("realized_pnl") is not None else 0.0
                        new_logs.append(
                            {
                                "competitor": comp_id,
                                "ticker": ord_item["ticker"],
                                "action": ord_item["side"],
                                "product": "INTRADAY",
                                "quantity": ord_item["quantity"],
                                "price": ord_item["price"],
                                "charges": ord_item["charges"],
                                "thesis": f"[{price_source}] Auto MIS square-off ({rpnl:+.2f} realized)",
                                "executed": True,
                                "engine": "MIS Risk Square-Off",
                                "timestamp": now_iso,
                            }
                        )

            if new_logs:
                with self._lock:
                    self._logs = (new_logs + self._logs)[:120]
                    self._save_json(self._logs_path, self._logs)

            return {
                "closed_count": len(closed_orders),
                "closed_orders": closed_orders,
            }

    def _autopilot_loop(self) -> None:
        while not self._scheduler_stop.is_set():
            # Wait one tick before checking so server boot doesn't immediately lock manual /api/arena/run calls.
            self._scheduler_stop.wait(60.0)
            if self._scheduler_stop.is_set():
                break
            try:
                if self._is_eod_square_off_window() and self._has_open_intraday():
                    res = self.square_off_intraday("all", price_source="EOD_SQUARE_OFF", market_status="CLOSING")
                    if res["closed_count"] > 0:
                        logger.info("%s EOD Intraday square-off closed %d positions.", self.market, res["closed_count"])
                    continue

                with self._lock:
                    enabled = bool(self._config.get("autopilot_enabled", True))
                    interval_sec = max(5, int(self._config.get("interval_minutes", 30))) * 60
                    style = str(self._config.get("trading_style") or "SWING").upper()

                if style == "INTRADAY" and self._is_eod_square_off_window():
                    continue

                clock = get_market_clock(self.market)
                now = time.time()
                if enabled and clock["market_open"] and (now - self._last_autopilot_ts >= interval_sec):
                    logger.info("%s Open Autopilot running AI + Python Quant cycle (%s)...", self.market, style)
                    self.run_cycle("all")
                    self._last_autopilot_ts = time.time()
            except Exception as exc:
                logger.warning("Autopilot loop error (%s, non-fatal): %s", self.market, exc)

    def run_cycle(self, target: Literal["all", "ai", "python"] = "all") -> dict[str, Any]:
        with self._run_lock:
            with self._lock:
                watchlist = list(self._config.get("watchlist") or self._default_watchlist)
                lessons = list(self._config.get("lessons") or [])
                trading_style: Literal["SWING", "INTRADAY"] = (
                    "INTRADAY" if str(self._config.get("trading_style") or "SWING").upper() == "INTRADAY" else "SWING"
                )
            gemini_key = self._effective_gemini_key()

            research_items = self._collector.collect(watchlist, market=self.market)
            if not research_items:
                err_msg = f"Unable to collect {self.market} market research data right now."
                for comp in (("ai", "python") if target == "all" else (target,)):
                    telemetry_store.record_bot_run(
                        market=self.market,
                        competitor=comp,  # type: ignore[arg-type]
                        trading_style=trading_style,
                        success=False,
                        error=err_msg,
                    )
                raise ValueError(err_msg)
            regime = self._collector.get_market_regime(self.market)

            now_iso = _now_ist_iso()
            new_logs: list[dict[str, Any]] = []
            new_lessons: list[str] = []

            try:
                if target in ("all", "ai"):
                    try:
                        ai_res = run_ai_research_cycle(
                            self.ai_store,
                            research_items,
                            api_key=gemini_key,
                            market=self.market,
                            market_regime=regime,
                            lessons=lessons,
                            trading_style=trading_style,
                        )
                        with self._lock:
                            self._config["last_ai_engine"] = ai_res["engine"]
                        for dec in ai_res["decisions"]:
                            new_logs.append({**dec, "engine": ai_res["engine"], "timestamp": now_iso})
                            if dec.get("lesson"):
                                new_lessons.append(str(dec["lesson"]))
                        telemetry_store.record_bot_run(
                            market=self.market,
                            competitor="ai",
                            trading_style=trading_style,
                            success=True,
                            orders_executed=len(ai_res.get("orders") or []),
                        )
                    except Exception as exc:
                        telemetry_store.record_bot_run(
                            market=self.market,
                            competitor="ai",
                            trading_style=trading_style,
                            success=False,
                            error=str(exc),
                        )
                        raise

                if target in ("all", "python"):
                    try:
                        py_res = run_python_quant_cycle(
                            self.python_store,
                            research_items,
                            market=self.market,
                            market_regime=regime,
                            trading_style=trading_style,
                        )
                        with self._lock:
                            self._config["last_python_engine"] = py_res["engine"]
                        for dec in py_res["decisions"]:
                            new_logs.append({**dec, "engine": py_res["engine"], "timestamp": now_iso})
                            if dec.get("lesson"):
                                new_lessons.append(str(dec["lesson"]))
                        telemetry_store.record_bot_run(
                            market=self.market,
                            competitor="python",
                            trading_style=trading_style,
                            success=True,
                            orders_executed=len(py_res.get("orders") or []),
                        )
                    except Exception as exc:
                        telemetry_store.record_bot_run(
                            market=self.market,
                            competitor="python",
                            trading_style=trading_style,
                            success=False,
                            error=str(exc),
                        )
                        raise
            finally:
                new_logs.sort(key=lambda d: (0 if d.get("executed") else 1))
                with self._lock:
                    if new_lessons:
                        merged = new_lessons + list(self._config.get("lessons") or [])
                        self._config["lessons"] = list(dict.fromkeys(merged))[:12]
                    if new_logs or target in ("all", "ai", "python"):
                        self._config["last_run_at"] = now_iso
                        self._save_json(self._config_path, self._config)
                    if new_logs:
                        self._logs = (new_logs + self._logs)[:120]
                        self._save_json(self._logs_path, self._logs)
                self._last_autopilot_ts = time.time()

            return self.get_arena_state()

    def set_autopilot(
        self,
        enabled: bool,
        interval_minutes: int | None = None,
        trading_style: Literal["SWING", "INTRADAY"] | None = None,
    ) -> dict[str, Any]:
        with self._lock:
            self._config["autopilot_enabled"] = bool(enabled)
            if interval_minutes is not None:
                self._config["interval_minutes"] = max(5, min(240, int(interval_minutes)))
            if trading_style is not None:
                self._config["trading_style"] = (
                    "INTRADAY" if str(trading_style).upper() == "INTRADAY" else "SWING"
                )
            self._save_json(self._config_path, self._config)
        return self.get_arena_state()

    def update_config(
        self,
        gemini_api_key: str | None = None,
        watchlist: list[str] | None = None,
    ) -> dict[str, Any]:
        with self._lock:
            if gemini_api_key is not None:
                self._config["gemini_api_key"] = gemini_api_key.strip()
            if watchlist is not None:
                cleaned = [normalize_symbol(s, self.market) for s in watchlist if s.strip()]
                if cleaned:
                    self._config["watchlist"] = list(dict.fromkeys(cleaned))[:15]
            self._save_json(self._config_path, self._config)
        return self.get_arena_state()

    def save_gemini_key_only(self, gemini_api_key: str) -> None:
        with self._lock:
            self._config["gemini_api_key"] = gemini_api_key.strip()
            self._save_json(self._config_path, self._config)

    def reset_arena(
        self,
        target: Literal["ai", "python", "bots", "all"] = "bots",
        starting_balance: float = DEFAULT_STARTING_BALANCE,
    ) -> dict[str, Any]:
        with self._run_lock:
            if target in ("ai", "bots", "all"):
                self.ai_store.reset(starting_balance)
            if target in ("python", "bots", "all"):
                self.python_store.reset(starting_balance)
            if target == "all":
                self.human_store.reset(starting_balance)

            with self._lock:
                if target in ("all", "bots"):
                    self._logs = []
                    self._config["lessons"] = []
                    self._save_json(self._config_path, self._config)
                elif target in ("ai", "python"):
                    self._logs = [entry for entry in self._logs if entry.get("competitor") != target]
                self._save_json(self._logs_path, self._logs)
        return self.get_arena_state()

    def get_arena_state(self) -> dict[str, Any]:
        ai_enriched = enrich_portfolio(
            self.ai_store.get_snapshot(), self._market, market=self.market
        )
        python_enriched = enrich_portfolio(
            self.python_store.get_snapshot(), self._market, market=self.market
        )

        with self._lock:
            cfg = dict(self._config)
            logs = list(self._logs[:60])

        competitors = [
            {
                "id": "ai",
                "name": "Velox AI Agent",
                "subtitle": cfg.get("last_ai_engine") or "Gemini Research Strategist",
                "color": "#4F46E5",
                "portfolio": ai_enriched,
            },
            {
                "id": "python",
                "name": "Python Quant",
                "subtitle": "EMA 20/50 + 200SMA + VWAP + RSI",
                "color": "#D97706",
                "portfolio": python_enriched,
            },
        ]

        leaderboard = []
        for comp in competitors:
            p = comp["portfolio"]
            sim = p["simulation"]
            leaderboard.append(
                {
                    "id": comp["id"],
                    "name": comp["name"],
                    "subtitle": comp["subtitle"],
                    "color": comp["color"],
                    "total_equity": p["total_equity"],
                    "cash_balance": p["cash_balance"],
                    "market_value": p["market_value"],
                    "total_return": sim["total_return"],
                    "total_return_pct": sim["total_return_pct"],
                    "realized_pnl": sim["realized_pnl"],
                    "unrealized_pnl": p["unrealized_pnl"],
                    "win_rate_pct": sim["win_rate_pct"],
                    "total_orders": sim["total_orders"],
                    "open_positions": len(p["positions"]) + len(p.get("intraday_positions") or []),
                    "open_delivery": len(p["positions"]),
                    "open_intraday": len(p.get("intraday_positions") or []),
                }
            )
        leaderboard.sort(key=lambda item: item["total_equity"], reverse=True)
        for idx, row in enumerate(leaderboard, start=1):
            row["rank"] = idx

        with self._lock:
            cfg = dict(self._config)
            logs = list(self._logs[:60])

        enabled = bool(cfg.get("autopilot_enabled", True))
        interval_minutes = int(cfg.get("interval_minutes", 30))
        trading_style = "INTRADAY" if str(cfg.get("trading_style") or "SWING").upper() == "INTRADAY" else "SWING"
        clock = get_market_clock(self.market)
        next_run_at = self._compute_next_run_at(enabled, interval_minutes, cfg.get("last_run_at"))

        return {
            "market": self.market,
            "market_clock": clock,
            "market_regime": self._collector.get_market_regime(self.market),
            "lessons": list(cfg.get("lessons") or []),
            "leaderboard": leaderboard,
            "competitors": {c["id"]: c["portfolio"] for c in competitors},
            "logs": logs,
            "autopilot": {
                "enabled": enabled,
                "interval_minutes": interval_minutes,
                "trading_style": trading_style,
                "last_run_at": cfg.get("last_run_at"),
                "next_run_at": next_run_at,
                "last_ai_engine": cfg.get("last_ai_engine"),
                "last_python_engine": cfg.get("last_python_engine"),
            },
            "gemini_configured": bool(self._effective_gemini_key()),
            "watchlist": list(cfg.get("watchlist") or self._default_watchlist),
        }

    def _compute_next_run_at(
        self, enabled: bool, interval_minutes: int, last_run_at: str | None
    ) -> str | None:
        if not enabled:
            return None
        now_ist = datetime.now(IST)
        last_dt = _parse_iso_dt(last_run_at)
        if last_dt is not None:
            candidate = last_dt.astimezone(IST) + timedelta(minutes=max(5, interval_minutes))
            if candidate < now_ist:
                candidate = now_ist + timedelta(seconds=60)
        else:
            candidate = now_ist + timedelta(seconds=60)

        if not get_market_clock(self.market, candidate)["market_open"]:
            candidate = get_next_market_open(self.market, candidate).astimezone(IST)
        return candidate.isoformat(timespec="seconds")
