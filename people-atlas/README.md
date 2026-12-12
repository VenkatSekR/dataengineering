# People Atlas

People Atlas is the React + Python + Oracle employee directory. The Python API serves the React app's employee, department, and summary requests; Oracle stores the records. The existing data engineering practice files remain in the parent `dataengineering` directory.

## Stack

- React, Vite, and CSS for the frontend (`frontend/`)
- Python, FastAPI, and `python-oracledb` for the API (`backend/`)
- Oracle Database Free for employee and department data (`database/sql/`)
- Python setup scripts for the local Oracle container and 10,000-row dataset (`backend/scripts/`, `database/scripts/`)

## Run the app

From this directory, run:

```bash
./run.sh
```

The script toggles the app: it starts Colima, the `oracle-free` container, the Python API, and React when they are stopped; run it again to stop the app servers and Oracle container. Colima remains running. Open <http://127.0.0.1:5173>; API docs are at <http://127.0.0.1:8000/docs>. Logs and process IDs are stored in the ignored `.run/` folder.

If Oracle is unavailable or credentials are absent, the API uses a small in-memory HR sample so the interface can still be explored. Sample changes reset when the API restarts.

## Oracle setup

The local database credentials are kept in the ignored `people-atlas/.env` file. The existing file was moved with the app. The frontend does not contain database credentials.

For a fresh local Oracle Free container only, initialize the practice schema with:

```bash
cd people-atlas
python backend/scripts/init_oracle.py
```

To load the 10,000-row dataset once after schema setup:

```bash
python database/scripts/seed_10k.py
```

The seed operation creates 10,000 employees total, including the 25 classic sample employees. To shrink an existing larger dataset while keeping those classic sample employees, run:

```bash
python database/scripts/resize_to_10k.py
```

The resize script removes employees beyond the first 10,000 and clears manager references to rows it removes. The setup scripts expect the local Colima Docker context and an Oracle container named `oracle-free`.

## API routes

- `GET /api/health`
- `GET /api/employees?q=alex&department=60&page=1&pageSize=9`
- `POST /api/employees`
- `PUT /api/employees/{employee_id}`
- `DELETE /api/employees/{employee_id}`
- `GET /api/departments`
- `GET /api/summary`

## Folder map

```text
people-atlas/
├── backend/       FastAPI application and Python dependencies
├── database/      Oracle schema, seed SQL, and seed runner
├── frontend/      React and Vite application
└── archive/       Previous Node API and setup scripts retained for reference
```
