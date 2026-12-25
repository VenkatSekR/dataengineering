from __future__ import annotations

import json
import os
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Literal
from zoneinfo import ZoneInfo

IST = timezone(timedelta(hours=5, minutes=30))
PT_TZ = ZoneInfo("America/Los_Angeles")
DEFAULT_TELEMETRY_PATH = Path(__file__).resolve().parent / "telemetry.json"


def _now_ist_iso() -> str:
    return datetime.now(IST).isoformat(timespec="seconds")


def _today_pt_str() -> str:
    return datetime.now(PT_TZ).strftime("%Y-%m-%d")


def _model_rpd_limit(model_name: str) -> int:
    low = model_name.lower()
    if "lite" in low:
        return 500
    return 20


def _empty_run_bucket() -> dict[str, Any]:
    return {
        "total": 0,
        "success": 0,
        "failed": 0,
        "orders_executed": 0,
        "last_run_at": None,
        "last_error": "",
    }


def _empty_market_runs() -> dict[str, dict[str, dict[str, Any]]]:
    return {
        "ai": {"INTRADAY": _empty_run_bucket(), "INTERDAY": _empty_run_bucket()},
        "python": {"INTRADAY": _empty_run_bucket(), "INTERDAY": _empty_run_bucket()},
    }


def _empty_smart_ep() -> dict[str, Any]:
    return {
        "calls": 0,
        "success": 0,
        "failed": 0,
        "total_latency_ms": 0.0,
        "last_status": "",
        "last_error": "",
        "last_at": None,
    }


def _default_state() -> dict[str, Any]:
    return {
        "gemini": {
            "total_calls": 0,
            "success_calls": 0,
            "failed_calls": 0,
            "rate_limited_429": 0,
            "prompt_tokens": 0,
            "output_tokens": 0,
            "total_tokens": 0,
            "total_latency_ms": 0.0,
            "today_date": _today_pt_str(),
            "today_calls": 0,
            "today_success": 0,
            "today_failed": 0,
            "last_model": None,
            "last_status": None,
            "last_error": "",
            "last_call_at": None,
            "models": {},
        },
        "smartapi": {
            "total_calls": 0,
            "success_calls": 0,
            "failed_calls": 0,
            "total_latency_ms": 0.0,
            "last_status": "",
            "last_error": "",
            "last_call_at": None,
            "endpoints": {
                "login": _empty_smart_ep(),
                "quotes_rest": _empty_smart_ep(),
                "history_candles": _empty_smart_ep(),
                "scrip_master": _empty_smart_ep(),
            },
        },
        "runs": {
            "IN": _empty_market_runs(),
            "US": _empty_market_runs(),
        },
        "seeded_from_logs": False,
        "events": [],
        "updated_at": _now_ist_iso(),
    }


class TelemetryStore:
    """Thread-safe persistent telemetry for Gemini AI, Angel One SmartAPI & Arena bot runs."""

    def __init__(self, file_path: Path | None = None) -> None:
        self._lock = threading.RLock()
        self._path = Path(file_path) if file_path else DEFAULT_TELEMETRY_PATH
        self._data: dict[str, Any] = self._load_or_init()

    def _load_or_init(self) -> dict[str, Any]:
        base = _default_state()
        if self._path.exists():
            try:
                loaded = json.loads(self._path.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    if isinstance(loaded.get("gemini"), dict):
                        base["gemini"].update(loaded["gemini"])
                        if not isinstance(base["gemini"].get("models"), dict):
                            base["gemini"]["models"] = {}
                    if isinstance(loaded.get("smartapi"), dict):
                        loaded_eps = loaded["smartapi"].get("endpoints")
                        base["smartapi"].update(
                            {k: v for k, v in loaded["smartapi"].items() if k != "endpoints"}
                        )
                        if isinstance(loaded_eps, dict):
                            for ep_k, ep_def in base["smartapi"]["endpoints"].items():
                                if isinstance(loaded_eps.get(ep_k), dict):
                                    ep_def.update(loaded_eps[ep_k])
                    if isinstance(loaded.get("runs"), dict):
                        for mkt in ("IN", "US"):
                            m_loaded = loaded["runs"].get(mkt)
                            if isinstance(m_loaded, dict):
                                for comp in ("ai", "python"):
                                    c_loaded = m_loaded.get(comp)
                                    if isinstance(c_loaded, dict):
                                        for st_k in ("INTRADAY", "INTERDAY"):
                                            st_loaded = c_loaded.get(st_k)
                                            if isinstance(st_loaded, dict):
                                                base["runs"][mkt][comp][st_k].update(st_loaded)
                    if isinstance(loaded.get("events"), list):
                        base["events"] = loaded["events"][:60]
                    base["seeded_from_logs"] = bool(loaded.get("seeded_from_logs", False))
                    base["updated_at"] = loaded.get("updated_at") or _now_ist_iso()
                    return base
            except (json.JSONDecodeError, OSError):
                pass
        self._write_disk(base)
        return base

    def _write_disk(self, payload: dict[str, Any]) -> None:
        tmp = self._path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        os.replace(tmp, self._path)

    def _push_event(
        self,
        service: Literal["GEMINI", "SMARTAPI", "ARENA"],
        label: str,
        status: Literal["OK", "FAIL", "429"],
        detail: str = "",
        latency_ms: float | None = None,
    ) -> None:
        events: list[dict[str, Any]] = self._data.setdefault("events", [])
        events.insert(
            0,
            {
                "timestamp": _now_ist_iso(),
                "service": service,
                "label": label,
                "status": status,
                "detail": detail[:220],
                "latency_ms": round(latency_ms, 1) if latency_ms is not None else None,
            },
        )
        del events[60:]

    def _roll_gemini_daily_if_needed(self) -> None:
        today = _today_pt_str()
        g = self._data["gemini"]
        if g.get("today_date") != today:
            g["today_date"] = today
            g["today_calls"] = 0
            g["today_success"] = 0
            g["today_failed"] = 0
        for m_stats in g.get("models", {}).values():
            if m_stats.get("daily_date") != today:
                m_stats["daily_date"] = today
                m_stats["daily_calls"] = 0

    def record_gemini_call(
        self,
        *,
        model: str,
        success: bool,
        status_code: int | None = None,
        latency_ms: float = 0.0,
        prompt_tokens: int = 0,
        output_tokens: int = 0,
        total_tokens: int = 0,
        error: str = "",
    ) -> None:
        now = _now_ist_iso()
        today = _today_pt_str()
        with self._lock:
            self._roll_gemini_daily_if_needed()
            g = self._data["gemini"]
            g["total_calls"] += 1
            g["today_calls"] += 1
            g["total_latency_ms"] = round(float(g.get("total_latency_ms") or 0.0) + max(0.0, latency_ms), 1)
            g["last_model"] = model
            g["last_status"] = status_code
            g["last_call_at"] = now

            if success:
                g["success_calls"] += 1
                g["today_success"] += 1
                g["prompt_tokens"] += max(0, int(prompt_tokens))
                g["output_tokens"] += max(0, int(output_tokens))
                g["total_tokens"] += max(0, int(total_tokens or (prompt_tokens + output_tokens)))
                g["last_error"] = ""
            else:
                g["failed_calls"] += 1
                g["today_failed"] += 1
                if status_code == 429:
                    g["rate_limited_429"] += 1
                g["last_error"] = error[:220]

            models = g.setdefault("models", {})
            ms = models.setdefault(
                model,
                {
                    "calls": 0,
                    "success": 0,
                    "failed": 0,
                    "rate_limited_429": 0,
                    "prompt_tokens": 0,
                    "output_tokens": 0,
                    "total_latency_ms": 0.0,
                    "daily_date": today,
                    "daily_calls": 0,
                    "rpd_limit_hint": _model_rpd_limit(model),
                    "last_status": None,
                    "last_used_at": None,
                },
            )
            ms["calls"] += 1
            ms["daily_date"] = today
            ms["daily_calls"] += 1
            ms["total_latency_ms"] = round(float(ms.get("total_latency_ms") or 0.0) + max(0.0, latency_ms), 1)
            ms["last_status"] = status_code
            ms["last_used_at"] = now
            if success:
                ms["success"] += 1
                ms["prompt_tokens"] += max(0, int(prompt_tokens))
                ms["output_tokens"] += max(0, int(output_tokens))
            else:
                ms["failed"] += 1
                if status_code == 429:
                    ms["rate_limited_429"] += 1

            ev_status: Literal["OK", "FAIL", "429"] = "OK" if success else ("429" if status_code == 429 else "FAIL")
            ev_detail = (
                f"{prompt_tokens + output_tokens} tok"
                if success and (prompt_tokens + output_tokens) > 0
                else (error or f"HTTP {status_code or '?'}")
            )
            self._push_event("GEMINI", model, ev_status, ev_detail, latency_ms)
            self._data["updated_at"] = now
            self._write_disk(self._data)

    def record_smartapi_call(
        self,
        *,
        endpoint: Literal["login", "quotes_rest", "history_candles", "scrip_master"],
        success: bool,
        latency_ms: float = 0.0,
        detail: str = "",
        error: str = "",
    ) -> None:
        now = _now_ist_iso()
        with self._lock:
            s = self._data["smartapi"]
            s["total_calls"] += 1
            s["total_latency_ms"] = round(float(s.get("total_latency_ms") or 0.0) + max(0.0, latency_ms), 1)
            s["last_call_at"] = now
            s["last_status"] = "OK" if success else "FAIL"
            if success:
                s["success_calls"] += 1
                s["last_error"] = ""
            else:
                s["failed_calls"] += 1
                s["last_error"] = error[:220]

            eps = s.setdefault("endpoints", {})
            ep = eps.setdefault(endpoint, _empty_smart_ep())
            ep["calls"] += 1
            ep["total_latency_ms"] = round(float(ep.get("total_latency_ms") or 0.0) + max(0.0, latency_ms), 1)
            ep["last_at"] = now
            ep["last_status"] = "OK" if success else "FAIL"
            if success:
                ep["success"] += 1
                ep["last_error"] = ""
            else:
                ep["failed"] += 1
                ep["last_error"] = error[:220]

            # Avoid spamming ring buffer on every 5s quote REST call if identical; log failures and key calls
            if (not success) or endpoint in ("login", "history_candles", "scrip_master"):
                self._push_event(
                    "SMARTAPI",
                    endpoint,
                    "OK" if success else "FAIL",
                    detail if success else error,
                    latency_ms,
                )
            self._data["updated_at"] = now
            self._write_disk(self._data)

    def record_bot_run(
        self,
        *,
        market: str,
        competitor: Literal["ai", "python"],
        trading_style: str,
        success: bool,
        orders_executed: int = 0,
        error: str = "",
    ) -> None:
        mkt = "US" if str(market).upper() == "US" else "IN"
        style_key = "INTRADAY" if str(trading_style).upper() == "INTRADAY" else "INTERDAY"
        now = _now_ist_iso()
        with self._lock:
            runs = self._data.setdefault("runs", {"IN": _empty_market_runs(), "US": _empty_market_runs()})
            mkt_runs = runs.setdefault(mkt, _empty_market_runs())
            comp_runs = mkt_runs.setdefault(
                competitor, {"INTRADAY": _empty_run_bucket(), "INTERDAY": _empty_run_bucket()}
            )
            bucket = comp_runs.setdefault(style_key, _empty_run_bucket())
            bucket["total"] += 1
            if success:
                bucket["success"] += 1
                bucket["orders_executed"] += max(0, int(orders_executed))
                bucket["last_error"] = ""
            else:
                bucket["failed"] += 1
                bucket["last_error"] = error[:220]
            bucket["last_run_at"] = now

            comp_label = "AI Agent" if competitor == "ai" else "Python Quant"
            self._push_event(
                "ARENA",
                f"{mkt} {comp_label} ({style_key})",
                "OK" if success else "FAIL",
                f"{orders_executed} trade(s) filled" if success else error,
            )
            self._data["updated_at"] = now
            self._write_disk(self._data)

    def seed_runs_from_logs_if_empty(self, market: str, logs: list[dict[str, Any]]) -> None:
        """One-time backfill from existing agent_logs so prior runs appear cleanly."""
        mkt = "US" if str(market).upper() == "US" else "IN"
        with self._lock:
            runs = self._data.setdefault("runs", {"IN": _empty_market_runs(), "US": _empty_market_runs()})
            mkt_runs = runs.setdefault(mkt, _empty_market_runs())
            existing_total = sum(
                int(mkt_runs[c][s].get("total") or 0)
                for c in ("ai", "python")
                for s in ("INTRADAY", "INTERDAY")
            )
            if existing_total > 0 or not logs:
                return

            seen_cycles: set[tuple[str, str, str]] = set()
            for entry in logs:
                comp = entry.get("competitor")
                ts = str(entry.get("timestamp") or "")
                if comp not in ("ai", "python") or not ts:
                    continue
                style_key = "INTRADAY" if str(entry.get("product") or "").upper() == "INTRADAY" else "INTERDAY"
                key = (comp, ts, style_key)
                bucket = mkt_runs[comp][style_key]
                if key not in seen_cycles:
                    seen_cycles.add(key)
                    bucket["total"] += 1
                    bucket["success"] += 1
                    if not bucket["last_run_at"]:
                        bucket["last_run_at"] = ts
                if entry.get("executed"):
                    bucket["orders_executed"] += 1

            self._data["seeded_from_logs"] = True
            self._data["updated_at"] = _now_ist_iso()
            self._write_disk(self._data)

    def get_snapshot(
        self,
        *,
        smartapi_status: dict[str, Any] | None = None,
        gemini_cooldowns: dict[str, float] | None = None,
        gemini_configured: bool = False,
        arena_in_autopilot: dict[str, Any] | None = None,
        arena_us_autopilot: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        with self._lock:
            self._roll_gemini_daily_if_needed()
            data = json.loads(json.dumps(self._data))

        g = data["gemini"]
        g_tot = int(g["total_calls"] or 0)
        g_ok = int(g["success_calls"] or 0)
        g["success_rate_pct"] = round((g_ok / g_tot) * 100, 1) if g_tot > 0 else 100.0
        g["avg_latency_ms"] = round(float(g["total_latency_ms"] or 0.0) / g_tot, 1) if g_tot > 0 else 0.0
        g["configured"] = gemini_configured

        cooldowns = gemini_cooldowns or {}
        models_list: list[dict[str, Any]] = []
        for m_name, ms in (g.get("models") or {}).items():
            m_tot = int(ms["calls"] or 0)
            m_ok = int(ms["success"] or 0)
            rpd_lim = int(ms.get("rpd_limit_hint") or _model_rpd_limit(m_name))
            daily_calls = int(ms.get("daily_calls") or 0)
            models_list.append(
                {
                    "model": m_name,
                    **ms,
                    "success_rate_pct": round((m_ok / m_tot) * 100, 1) if m_tot > 0 else 100.0,
                    "avg_latency_ms": round(float(ms.get("total_latency_ms") or 0.0) / m_tot, 1) if m_tot > 0 else 0.0,
                    "rpd_limit_hint": rpd_lim,
                    "daily_utilization_pct": round(min(100.0, (daily_calls / rpd_lim) * 100), 1) if rpd_lim > 0 else 0.0,
                    "cooldown_remaining_sec": max(0, int(round(cooldowns.get(m_name, 0.0)))),
                }
            )
        models_list.sort(key=lambda x: x["calls"], reverse=True)
        g["models_list"] = models_list

        s = data["smartapi"]
        s_tot = int(s["total_calls"] or 0)
        s_ok = int(s["success_calls"] or 0)
        s["success_rate_pct"] = round((s_ok / s_tot) * 100, 1) if s_tot > 0 else 100.0
        s["avg_latency_ms"] = round(float(s["total_latency_ms"] or 0.0) / s_tot, 1) if s_tot > 0 else 0.0
        s["live"] = smartapi_status or {}
        for ep_stats in (s.get("endpoints") or {}).values():
            ep_tot = int(ep_stats["calls"] or 0)
            ep_ok = int(ep_stats["success"] or 0)
            ep_stats["success_rate_pct"] = round((ep_ok / ep_tot) * 100, 1) if ep_tot > 0 else 100.0
            ep_stats["avg_latency_ms"] = round(float(ep_stats["total_latency_ms"] or 0.0) / ep_tot, 1) if ep_tot > 0 else 0.0

        # Enrich runs summary with combined totals and rates
        runs = data["runs"]
        combined = {
            "ai": {"INTRADAY": _empty_run_bucket(), "INTERDAY": _empty_run_bucket()},
            "python": {"INTRADAY": _empty_run_bucket(), "INTERDAY": _empty_run_bucket()},
        }
        for mkt in ("IN", "US"):
            for comp in ("ai", "python"):
                for style_k in ("INTRADAY", "INTERDAY"):
                    b = runs[mkt][comp][style_k]
                    tot = int(b["total"] or 0)
                    ok = int(b["success"] or 0)
                    b["success_rate_pct"] = round((ok / tot) * 100, 1) if tot > 0 else 100.0
                    c_b = combined[comp][style_k]
                    c_b["total"] += tot
                    c_b["success"] += ok
                    c_b["failed"] += int(b["failed"] or 0)
                    c_b["orders_executed"] += int(b["orders_executed"] or 0)
                    if b.get("last_run_at") and (not c_b["last_run_at"] or b["last_run_at"] > c_b["last_run_at"]):
                        c_b["last_run_at"] = b["last_run_at"]

        for comp in ("ai", "python"):
            for style_k in ("INTRADAY", "INTERDAY"):
                cb = combined[comp][style_k]
                cb["success_rate_pct"] = round((cb["success"] / cb["total"]) * 100, 1) if cb["total"] > 0 else 100.0

        data["runs_combined"] = combined
        data["autopilot"] = {
            "IN": arena_in_autopilot or {},
            "US": arena_us_autopilot or {},
        }
        return data

    def reset_stats(self) -> dict[str, Any]:
        with self._lock:
            self._data = _default_state()
            self._data["seeded_from_logs"] = True
            self._write_disk(self._data)
        return self.get_snapshot()


telemetry_store = TelemetryStore()
