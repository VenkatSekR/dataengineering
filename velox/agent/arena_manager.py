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
from middleware.api_bridge import enrich_portfolio
from middleware.market import MarketDataService, get_nse_market_clock, normalize_nse_symbol

from .ai_researcher import run_ai_research_cycle
from .python_quant import run_python_quant_cycle
from .research_data import DEFAULT_ARENA_WATCHLIST, ResearchCollector

logger = logging.getLogger("velox.agent.arena")
IST = timezone(timedelta(hours=5, minutes=30))
AGENT_DIR = Path(__file__).resolve().parent


def _now_ist_iso() -> str:
    return datetime.now(IST).isoformat(timespec="seconds")


class ArenaManager:
    """Coordinates Human vs. AI Agent vs. Python Quant paper-trading portfolios."""

    def __init__(
        self,
        human_store: PortfolioStore,
        market_service: MarketDataService,
        agent_dir: Path | None = None,
    ) -> None:
        base_dir = agent_dir or AGENT_DIR
        self._lock = threading.RLock()
        self._run_lock = threading.Lock()
        self._market = market_service
        self._collector = ResearchCollector(market_service)

        self.human_store = human_store
        self.ai_store = PortfolioStore(base_dir / "portfolio_ai.json")
        self.python_store = PortfolioStore(base_dir / "portfolio_python.json")

        self._config_path = base_dir / "agent_config.json"
        self._logs_path = base_dir / "agent_logs.json"

        self._config = self._load_config()
        self._logs: list[dict[str, Any]] = self._load_logs()
        self._last_autopilot_ts: float = 0.0
        self._scheduler_stop = threading.Event()
        self._scheduler_thread: threading.Thread | None = None

    def _load_config(self) -> dict[str, Any]:
        default_cfg = {
            "autopilot_enabled": True,
            "interval_minutes": 30,
            "watchlist": list(DEFAULT_ARENA_WATCHLIST),
            "gemini_api_key": "",
            "last_run_at": None,
            "last_ai_engine": None,
            "last_python_engine": None,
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
            return str(self._config.get("gemini_api_key") or "").strip()

    def start_autopilot_scheduler(self) -> None:
        if self._scheduler_thread and self._scheduler_thread.is_alive():
            return
        self._scheduler_stop.clear()
        self._scheduler_thread = threading.Thread(
            target=self._autopilot_loop, daemon=True, name="velox-autopilot"
        )
        self._scheduler_thread.start()

    def stop_autopilot_scheduler(self) -> None:
        self._scheduler_stop.set()

    def _autopilot_loop(self) -> None:
        while not self._scheduler_stop.is_set():
            try:
                with self._lock:
                    enabled = bool(self._config.get("autopilot_enabled", True))
                    interval_sec = max(5, int(self._config.get("interval_minutes", 30))) * 60

                clock = get_nse_market_clock()
                now = time.time()
                if enabled and clock["market_open"] and (now - self._last_autopilot_ts >= interval_sec):
                    logger.info("NSE Open Autopilot running AI + Python Quant cycle...")
                    self.run_cycle("all")
                    self._last_autopilot_ts = time.time()
            except Exception as exc:
                logger.warning("Autopilot loop error (non-fatal): %s", exc)
            self._scheduler_stop.wait(60.0)

    def run_cycle(self, target: Literal["all", "ai", "python"] = "all") -> dict[str, Any]:
        with self._run_lock:
            with self._lock:
                watchlist = list(self._config.get("watchlist") or DEFAULT_ARENA_WATCHLIST)
            gemini_key = self._effective_gemini_key()

            research_items = self._collector.collect(watchlist)
            if not research_items:
                raise ValueError("Unable to collect NSE research data right now.")

            now_iso = _now_ist_iso()
            new_logs: list[dict[str, Any]] = []

            if target in ("all", "ai"):
                ai_res = run_ai_research_cycle(self.ai_store, research_items, api_key=gemini_key)
                with self._lock:
                    self._config["last_ai_engine"] = ai_res["engine"]
                for dec in ai_res["decisions"]:
                    new_logs.append({**dec, "engine": ai_res["engine"], "timestamp": now_iso})

            if target in ("all", "python"):
                py_res = run_python_quant_cycle(self.python_store, research_items)
                with self._lock:
                    self._config["last_python_engine"] = py_res["engine"]
                for dec in py_res["decisions"]:
                    new_logs.append({**dec, "engine": py_res["engine"], "timestamp": now_iso})

            # Prioritize executed trades at the top of this cycle's log batch
            new_logs.sort(key=lambda d: (0 if d.get("executed") else 1))

            with self._lock:
                self._config["last_run_at"] = now_iso
                self._save_json(self._config_path, self._config)
                self._logs = (new_logs + self._logs)[:120]
                self._save_json(self._logs_path, self._logs)

            self._last_autopilot_ts = time.time()
            return self.get_arena_state()

    def set_autopilot(self, enabled: bool, interval_minutes: int | None = None) -> dict[str, Any]:
        with self._lock:
            self._config["autopilot_enabled"] = bool(enabled)
            if interval_minutes is not None:
                self._config["interval_minutes"] = max(5, min(240, int(interval_minutes)))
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
                cleaned = [normalize_nse_symbol(s) for s in watchlist if s.strip()]
                if cleaned:
                    self._config["watchlist"] = list(dict.fromkeys(cleaned))[:15]
            self._save_json(self._config_path, self._config)
        return self.get_arena_state()

    def reset_arena(
        self,
        target: Literal["ai", "python", "bots", "all"] = "bots",
        starting_balance: float = DEFAULT_STARTING_BALANCE,
    ) -> dict[str, Any]:
        if target in ("ai", "bots", "all"):
            self.ai_store.reset(starting_balance)
        if target in ("python", "bots", "all"):
            self.python_store.reset(starting_balance)
        if target == "all":
            self.human_store.reset(starting_balance)

        with self._lock:
            if target == "all":
                self._logs = []
            elif target == "bots":
                self._logs = []
            elif target in ("ai", "python"):
                self._logs = [entry for entry in self._logs if entry.get("competitor") != target]
            self._save_json(self._logs_path, self._logs)
        return self.get_arena_state()

    def get_arena_state(self) -> dict[str, Any]:
        human_enriched = enrich_portfolio(self.human_store.get_snapshot(), self._market)
        ai_enriched = enrich_portfolio(self.ai_store.get_snapshot(), self._market)
        python_enriched = enrich_portfolio(self.python_store.get_snapshot(), self._market)

        competitors = [
            {
                "id": "human",
                "name": "You (Human)",
                "subtitle": "Manual Terminal Decisions",
                "color": "#059669",
                "portfolio": human_enriched,
            },
            {
                "id": "ai",
                "name": "Velox AI Agent",
                "subtitle": self._config.get("last_ai_engine") or "Gemini Research Strategist",
                "color": "#4F46E5",
                "portfolio": ai_enriched,
            },
            {
                "id": "python",
                "name": "Python Quant",
                "subtitle": "SMA 20/50 + RSI-14 + Momentum",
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
                    "open_positions": len(p["positions"]),
                }
            )
        leaderboard.sort(key=lambda item: item["total_equity"], reverse=True)
        for idx, row in enumerate(leaderboard, start=1):
            row["rank"] = idx

        with self._lock:
            cfg = dict(self._config)
            logs = list(self._logs[:60])

        return {
            "market_clock": get_nse_market_clock(),
            "leaderboard": leaderboard,
            "competitors": {c["id"]: c["portfolio"] for c in competitors},
            "logs": logs,
            "autopilot": {
                "enabled": bool(cfg.get("autopilot_enabled", True)),
                "interval_minutes": int(cfg.get("interval_minutes", 30)),
                "last_run_at": cfg.get("last_run_at"),
                "last_ai_engine": cfg.get("last_ai_engine"),
                "last_python_engine": cfg.get("last_python_engine"),
            },
            "gemini_configured": bool(self._effective_gemini_key()),
            "watchlist": list(cfg.get("watchlist") or DEFAULT_ARENA_WATCHLIST),
        }
