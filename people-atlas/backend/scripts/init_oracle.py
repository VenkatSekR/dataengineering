from __future__ import annotations

import os
import secrets
import subprocess
import sys
from pathlib import Path

from dotenv import dotenv_values

PROJECT_ROOT = Path(__file__).resolve().parents[2]
ENV_PATH = PROJECT_ROOT / ".env"
SQL_DIR = PROJECT_ROOT / "database" / "sql"


def main() -> None:
    config = {key: value for key, value in dotenv_values(ENV_PATH).items() if value is not None}
    password = config.get("ORACLE_PASSWORD") or f"Atlas_{secrets.token_hex(18)}!a7"
    config.update({
        "PORT": config.get("PORT", "8000"),
        "ORACLE_USER": "people_app",
        "ORACLE_PASSWORD": password,
        "ORACLE_CONNECT_STRING": config.get("ORACLE_CONNECT_STRING", "127.0.0.1:1521/FREEPDB1"),
    })
    ENV_PATH.write_text("".join(f"{key}={value}\n" for key, value in config.items()))
    ENV_PATH.chmod(0o600)

    schema = (SQL_DIR / "classic_schema.sql").read_text()
    sql = f'''SET DEFINE OFF
WHENEVER SQLERROR EXIT SQL.SQLCODE
ALTER SESSION SET CONTAINER = FREEPDB1;
CREATE TABLESPACE USERS DATAFILE '/opt/oracle/oradata/FREE/FREEPDB1/users01.dbf' SIZE 100M AUTOEXTEND ON NEXT 20M MAXSIZE 1G;
CREATE USER people_app IDENTIFIED BY "{password}" DEFAULT TABLESPACE USERS;
GRANT CREATE SESSION, CREATE TABLE TO people_app;
ALTER USER people_app QUOTA UNLIMITED ON USERS;
CONNECT people_app/"{password}"@localhost:1521/FREEPDB1
{schema}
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
    print("Created PEOPLE_APP and loaded the EMPLOYEES / DEPARTMENTS tables.")


if __name__ == "__main__":
    main()
