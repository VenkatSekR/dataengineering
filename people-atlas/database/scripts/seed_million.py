from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from dotenv import dotenv_values

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def main() -> None:
    config = {key: value for key, value in dotenv_values(PROJECT_ROOT / ".env").items() if value is not None}
    password = config.get("ORACLE_PASSWORD")
    if not password:
        raise SystemExit("ORACLE_PASSWORD is missing from people-atlas/.env")
    seed_sql = (PROJECT_ROOT / "database" / "sql" / "seed_global_million.sql").read_text()
    sql = f'''SET DEFINE OFF
SET FEEDBACK ON
SET TIMING ON
WHENEVER SQLERROR EXIT SQL.SQLCODE
ALTER SESSION SET CONTAINER = FREEPDB1;
CONNECT people_app/"{password}"@localhost:1521/FREEPDB1
{seed_sql}
EXIT
'''
    result = subprocess.run(
        ["docker", "--context", "colima", "exec", "-i", "-u", "oracle", "oracle-free", "sqlplus", "-s", "/ as sysdba"],
        input=sql, text=True, capture_output=True, env=os.environ.copy(), check=False,
    )
    print(result.stdout, end="")
    if result.stderr:
        print(result.stderr, end="", file=sys.stderr)
    if result.returncode:
        raise SystemExit(result.returncode)


if __name__ == "__main__":
    main()
