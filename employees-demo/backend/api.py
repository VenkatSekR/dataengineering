import json
import os
from pathlib import Path

import oracledb
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

PROJECT_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(PROJECT_ROOT / "people-atlas" / ".env")

app = FastAPI(title="Employees practice API")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["GET"],
    allow_headers=["*"],
)


@app.get("/employees")
def get_employees():
    try:
        with oracledb.connect(
            user=os.getenv("ORACLE_USER"),
            password=os.getenv("ORACLE_PASSWORD"),
            dsn=os.getenv("ORACLE_CONNECT_STRING"),
        ) as connection:
            with connection.cursor() as cursor:
                cursor.execute("""
                    SELECT JSON_OBJECT(
                        KEY 'first_name' VALUE first_name,
                        KEY 'last_name' VALUE last_name,
                        KEY 'email' VALUE email
                    )
                    FROM employees
                    ORDER BY employee_id
                """)
                return [json.loads(row[0]) for row in cursor.fetchall()]
    except Exception as error:
        raise HTTPException(status_code=500, detail=f"Could not load employees: {error}") from error
