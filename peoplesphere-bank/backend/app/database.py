from __future__ import annotations

import logging
import os
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

from dotenv import dotenv_values

PROJECT_ROOT = Path(__file__).resolve().parents[2]
logger = logging.getLogger("peoplesphere.api")


class DatabaseUnavailable(RuntimeError):
    pass


def _settings() -> dict[str, str]:
    file_values = dotenv_values(PROJECT_ROOT / ".env")
    settings = {
        key: os.getenv(key) or str(file_values.get(key) or "")
        for key in (
            "ORACLE_HOST",
            "ORACLE_PORT",
            "ORACLE_SERVICE",
            "ORACLE_USER",
            "ORACLE_PASSWORD",
        )
    }
    missing = [key for key, value in settings.items() if not value]
    if missing:
        raise DatabaseUnavailable(f"Missing Oracle settings: {', '.join(missing)}")
    return settings


def _connect():
    settings = _settings()
    try:
        import oracledb
    except ImportError as error:
        raise DatabaseUnavailable("python-oracledb is not installed") from error
    dsn = oracledb.makedsn(
        settings["ORACLE_HOST"], int(settings["ORACLE_PORT"]), service_name=settings["ORACLE_SERVICE"]
    )
    return oracledb.connect(user=settings["ORACLE_USER"], password=settings["ORACLE_PASSWORD"], dsn=dsn)


def query_rows(statement: str, binds: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    connection = None
    cursor = None
    try:
        connection = _connect()
        cursor = connection.cursor()
        cursor.execute(statement, binds or {})
        names = [column[0].lower() for column in cursor.description or []]
        output = []
        for values in cursor.fetchall():
            row: dict[str, Any] = {}
            for name, value in zip(names, values):
                if isinstance(value, Decimal):
                    row[name] = float(value)
                elif isinstance(value, (datetime, date)):
                    row[name] = value.isoformat()
                else:
                    row[name] = value
            output.append(row)
        return output
    except Exception as error:
        logger.warning(
            "oracle_query_failed",
            extra={"event_fields": {"error_type": type(error).__name__}},
        )
        raise DatabaseUnavailable("Oracle database is unavailable") from None
    finally:
        if cursor is not None:
            cursor.close()
        if connection is not None:
            connection.close()
