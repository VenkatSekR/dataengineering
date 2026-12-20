# Employees demo: React + FastAPI + Oracle

This folder contains the complete practice app. The API reads Oracle settings from `../people-atlas/.env`.

## Start it

Open two Terminal tabs, both in this `employees-demo` folder.

**Tab 1 — API**

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn api:app --reload
```

**Tab 2 — React website**

```bash
cd frontend
npm install
npm run dev
```

Open the React URL printed by Vite (usually http://localhost:5173). The API docs are at http://127.0.0.1:8000/docs.

The Oracle database needs to be running, and `people-atlas/.env` needs valid `ORACLE_USER`, `ORACLE_PASSWORD`, and `ORACLE_CONNECT_STRING` values.
