import json
from pathlib import Path

import oracledb
from dotenv import load_dotenv
from fastapi import FastAPI
import os

env_path = Path("../people-atlas/.env").resolve()
load_dotenv(env_path)

app = FastAPI()


@app.get("/employees")
def get_employees():
    with oracledb.connect(
        user=os.getenv("ORACLE_USER"),
        password=os.getenv("ORACLE_PASSWORD"),
        dsn=os.getenv("ORACLE_CONNECT_STRING"),
    ) as connection:
        with connection.cursor() as cursor:
            cursor.execute("""
                SELECT JSON_OBJECT(
                    KEY 'first_name' VALUE first_name,
                    KEY 'last_name'  VALUE last_name,
                    KEY 'email'      VALUE email
                )
                FROM employees
            """)
            return [json.loads(row[0]) for row in cursor.fetchall()]