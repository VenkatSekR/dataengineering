from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
import threading
import time
from collections import defaultdict
from pathlib import Path
from typing import Any

AUTH_COOKIE_NAME = "velox_session"
SESSION_TTL_SECONDS = 60 * 60 * 24 * 7  # 7 days
MAX_FAILED_ATTEMPTS = 6
LOCKOUT_SECONDS = 60


class AuthManager:
    """PIN-based authentication with signed session cookies and rate limiting."""

    def __init__(self, config_path: str | Path | None = None) -> None:
        self._lock = threading.RLock()
        self._path = (
            Path(config_path)
            if config_path
            else Path(__file__).resolve().parent / "auth_config.json"
        )
        self._failed_attempts: dict[str, list[float]] = defaultdict(list)
        self._config: dict[str, Any] = self._load_or_init()

    @staticmethod
    def _hash_pin(pin: str, salt: str) -> str:
        dk = hashlib.pbkdf2_hmac(
            "sha256", pin.encode("utf-8"), salt.encode("utf-8"), 120_000
        )
        return dk.hex()

    def _load_or_init(self) -> dict[str, Any]:
        env_pin = os.environ.get("VELOX_PIN", "").strip()

        if self._path.exists():
            try:
                data = json.loads(self._path.read_text(encoding="utf-8"))
                if (
                    isinstance(data, dict)
                    and "pin_hash" in data
                    and "salt" in data
                    and "secret_key" in data
                ):
                    if env_pin:
                        data["pin_hash"] = self._hash_pin(env_pin, data["salt"])
                        data["pin_source"] = "env"
                    return data
            except (json.JSONDecodeError, OSError):
                pass

        # Auto-generate a 6-digit PIN if VELOX_PIN env var is not set
        initial_pin = env_pin or f"{secrets.randbelow(900000) + 100000}"
        salt = secrets.token_hex(16)
        secret_key = secrets.token_hex(32)
        config: dict[str, Any] = {
            "pin_hash": self._hash_pin(initial_pin, salt),
            "salt": salt,
            "secret_key": secret_key,
            "pin_source": "env" if env_pin else "generated",
            # Only stored on initial generation so user can see/retrieve their first PIN
            "initial_pin_hint": None if env_pin else initial_pin,
        }
        tmp = self._path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(config, indent=2), encoding="utf-8")
        os.replace(tmp, self._path)
        return config

    def get_initial_pin_hint(self) -> str | None:
        with self._lock:
            return self._config.get("initial_pin_hint")

    def verify_pin(self, pin: str, client_ip: str = "unknown") -> tuple[bool, int]:
        """Verify PIN with per-IP sliding window rate limiting. Returns (ok, retry_after_sec)."""
        now = time.time()
        with self._lock:
            # Prune stale IPs to bound _failed_attempts memory growth
            if len(self._failed_attempts) > 64:
                stale_ips = [
                    ip for ip, ts_list in list(self._failed_attempts.items())
                    if not any(now - t < LOCKOUT_SECONDS for t in ts_list)
                ]
                for ip in stale_ips:
                    self._failed_attempts.pop(ip, None)

            attempts = [t for t in self._failed_attempts[client_ip] if now - t < LOCKOUT_SECONDS]
            self._failed_attempts[client_ip] = attempts
            if len(attempts) >= MAX_FAILED_ATTEMPTS:
                retry_after = int(max(1, LOCKOUT_SECONDS - (now - attempts[0])))
                return False, retry_after

            candidate_hash = self._hash_pin(pin.strip(), self._config["salt"])
            ok = hmac.compare_digest(candidate_hash, self._config["pin_hash"])
            if ok:
                self._failed_attempts.pop(client_ip, None)
                return True, 0

            self._failed_attempts[client_ip].append(now)
            return False, 0

    def create_session_token(self) -> str:
        with self._lock:
            issued_at = str(int(time.time()))
            nonce = secrets.token_hex(12)
            payload = f"{issued_at}.{nonce}"
            sig = hmac.new(
                self._config["secret_key"].encode("utf-8"),
                payload.encode("utf-8"),
                hashlib.sha256,
            ).hexdigest()
            return f"{payload}.{sig}"

    def verify_session_token(self, token: str | None) -> bool:
        if not token:
            return False
        parts = token.split(".")
        if len(parts) != 3:
            return False
        issued_str, nonce, sig = parts
        try:
            issued_at = int(issued_str)
        except ValueError:
            return False
        if time.time() - issued_at > SESSION_TTL_SECONDS:
            return False

        payload = f"{issued_str}.{nonce}"
        with self._lock:
            expected_sig = hmac.new(
                self._config["secret_key"].encode("utf-8"),
                payload.encode("utf-8"),
                hashlib.sha256,
            ).hexdigest()
        return hmac.compare_digest(sig, expected_sig)

    def update_pin(self, new_pin: str) -> None:
        cleaned = new_pin.strip()
        if len(cleaned) < 4 or len(cleaned) > 32:
            raise ValueError("PIN must be between 4 and 32 characters.")
        with self._lock:
            salt = secrets.token_hex(16)
            self._config["salt"] = salt
            self._config["pin_hash"] = self._hash_pin(cleaned, salt)
            self._config["pin_source"] = "custom"
            self._config["initial_pin_hint"] = None
            tmp = self._path.with_suffix(".json.tmp")
            tmp.write_text(json.dumps(self._config, indent=2), encoding="utf-8")
            os.replace(tmp, self._path)
