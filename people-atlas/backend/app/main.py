from __future__ import annotations

import os
from contextlib import asynccontextmanager
from datetime import date
from pathlib import Path
from typing import Any

import oracledb
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Query, Response
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field, field_validator

PROJECT_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(PROJECT_ROOT / ".env")

DEPARTMENTS = [
    {"department_id": 10, "department_name": "Administration", "location": "New York, USA"},
    {"department_id": 20, "department_name": "Marketing", "location": "New York, USA"},
    {"department_id": 30, "department_name": "Purchasing", "location": "Seattle, USA"},
    {"department_id": 40, "department_name": "Human Resources", "location": "Toronto, Canada"},
    {"department_id": 50, "department_name": "Shipping", "location": "Seattle, USA"},
    {"department_id": 60, "department_name": "IT", "location": "Southlake, USA"},
    {"department_id": 70, "department_name": "Public Relations", "location": "Toronto, Canada"},
    {"department_id": 80, "department_name": "Sales", "location": "Oxford, UK"},
    {"department_id": 90, "department_name": "Executive", "location": "Seattle, USA"},
    {"department_id": 100, "department_name": "Finance", "location": "Seattle, USA"},
    {"department_id": 110, "department_name": "Engineering East", "location": "Berlin, Germany"},
    {"department_id": 120, "department_name": "Engineering West", "location": "London, UK"},
    {"department_id": 130, "department_name": "Customer Success", "location": "Mumbai, India"},
    {"department_id": 140, "department_name": "Data & AI", "location": "Bengaluru, India"},
    {"department_id": 150, "department_name": "Product", "location": "Tokyo, Japan"},
    {"department_id": 160, "department_name": "Operations APAC", "location": "Singapore"},
    {"department_id": 170, "department_name": "Design", "location": "Sydney, Australia"},
    {"department_id": 180, "department_name": "Partnerships", "location": "São Paulo, Brazil"},
    {"department_id": 190, "department_name": "Sales LATAM", "location": "Mexico City, Mexico"},
    {"department_id": 200, "department_name": "People Operations", "location": "Nairobi, Kenya"},
    {"department_id": 210, "department_name": "Security", "location": "Dubai, UAE"},
    {"department_id": 220, "department_name": "Research", "location": "Vancouver, Canada"},
    {"department_id": 230, "department_name": "Revenue Operations", "location": "Paris, France"},
    {"department_id": 240, "department_name": "Logistics", "location": "Seoul, South Korea"},
]

# Small fallback dataset keeps the UI usable when Oracle is not configured.
SAMPLE_PEOPLE = [
    (100, "Steven", "King", "SKING", "AD_PRES", 24000, None, 90, None),
    (101, "Neena", "Kochhar", "NKOCHHAR", "AD_VP", 17000, 100, 90, None),
    (102, "Lex", "De Haan", "LDEHAAN", "AD_VP", 17000, 100, 90, None),
    (103, "Alexander", "Hunold", "AHUNOLD", "IT_PROG", 9000, 102, 60, None),
    (104, "Bruce", "Ernst", "BERNST", "IT_PROG", 6000, 103, 60, None),
    (105, "David", "Austin", "DAUSTIN", "IT_PROG", 4800, 103, 60, None),
    (106, "Valli", "Pataballa", "VPATABAL", "IT_PROG", 4800, 103, 60, None),
    (107, "Diana", "Lorentz", "DLORENTZ", "IT_PROG", 4200, 103, 60, None),
    (108, "Nancy", "Greenberg", "NGREENBE", "FI_MGR", 12008, 101, 100, None),
    (109, "Daniel", "Faviet", "DFAVIET", "FI_ACCOUNT", 9000, 108, 100, None),
    (110, "John", "Chen", "JCHEN", "FI_ACCOUNT", 8200, 108, 100, None),
    (114, "Den", "Raphaely", "DRAPHEAL", "PU_MAN", 11000, 100, 30, None),
    (118, "Kevin", "Mourgos", "KMOURGOS", "ST_MAN", 5800, 100, 50, None),
    (120, "Jennifer", "Whalen", "JWHALEN", "AD_ASST", 4400, 101, 10, None),
    (121, "Pat", "Fay", "PFAY", "MK_REP", 6000, 122, 20, None),
    (122, "Michael", "Hartstein", "MHARTSTE", "MK_MAN", 13000, 100, 20, None),
    (123, "Susan", "Mavris", "SMAVRIS", "HR_REP", 6500, 101, 40, None),
    (124, "Hermann", "Baer", "HBAER", "PR_REP", 10000, 101, 70, None),
]
people: list[dict[str, Any]] = [
    {"employee_id": row[0], "first_name": row[1], "last_name": row[2], "email": row[3],
     "phone_number": None, "hire_date": "2005-01-01", "job_id": row[4], "salary": row[5],
     "commission_pct": row[8], "manager_id": row[6], "department_id": row[7]}
    for row in SAMPLE_PEOPLE
]
pool: oracledb.ConnectionPool | None = None


@asynccontextmanager
async def lifespan(_: FastAPI):
    global pool
    user = os.getenv("ORACLE_USER")
    password = os.getenv("ORACLE_PASSWORD")
    connect_string = os.getenv("ORACLE_CONNECT_STRING")
    if user and password and connect_string:
        try:
            pool = oracledb.create_pool(user=user, password=password, dsn=connect_string, min=1, max=5, increment=1)
            with pool.acquire() as connection:
                connection.ping()
            print("Oracle connection pool ready")
        except Exception as exc:
            if pool:
                pool.close()
            pool = None
            print(f"Oracle unavailable; using sample data: {exc}")
    yield
    if pool:
        pool.close()


app = FastAPI(title="People Atlas API", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://127.0.0.1:5173", "http://localhost:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)


class EmployeeInput(BaseModel):
    employee_id: int | None = None
    first_name: str = Field(min_length=1, max_length=20)
    last_name: str = Field(min_length=1, max_length=25)
    email: str = Field(min_length=1, max_length=25)
    phone_number: str | None = None
    hire_date: date
    job_id: str = Field(min_length=1, max_length=40)
    salary: float = Field(ge=0)
    commission_pct: float | None = None
    manager_id: int | None = None
    department_id: int

    @field_validator("commission_pct", "manager_id", "employee_id", mode="before")
    @classmethod
    def empty_optional_numbers_are_null(cls, value):
        return None if value == "" else value


EMPLOYEE_SELECT = """SELECT e.employee_id, e.first_name, e.last_name, e.email, e.phone_number,
    TO_CHAR(e.hire_date, 'YYYY-MM-DD') AS hire_date, e.job_id, e.salary, e.commission_pct,
    e.manager_id, e.department_id, d.department_name, d.location
    FROM employees e LEFT JOIN departments d ON e.department_id = d.department_id"""
SORT_COLUMNS = {
    "employee_id": "e.employee_id", "first_name": "e.first_name", "last_name": "e.last_name",
    "job_id": "e.job_id", "department_name": "d.department_name", "location": "d.location",
    "hire_date": "e.hire_date", "salary": "e.salary",
}


def run_query(sql: str, binds: dict[str, Any] | None = None, *, commit: bool = False) -> list[dict[str, Any]]:
    if pool is None:
        raise RuntimeError("Oracle is not connected")
    with pool.acquire() as connection:
        with connection.cursor() as cursor:
            cursor.execute(sql, binds or {})
            rows = cursor.fetchall() if cursor.description else []
            result = [dict(zip((column[0].lower() for column in cursor.description), row)) for row in rows] if cursor.description else []
        if commit:
            connection.commit()
        return result


def employee_from_sample(person: dict[str, Any]) -> dict[str, Any]:
    department = next((d for d in DEPARTMENTS if d["department_id"] == person["department_id"]), None)
    return {**person, "department_name": department["department_name"] if department else "Unassigned",
            "location": department["location"] if department else "—"}


def get_employee(employee_id: int) -> dict[str, Any] | None:
    if pool:
        rows = run_query(f"{EMPLOYEE_SELECT} WHERE e.employee_id = :id", {"id": employee_id})
        return rows[0] if rows else None
    person = next((p for p in people if p["employee_id"] == employee_id), None)
    return employee_from_sample(person) if person else None


@app.get("/api/health")
def health():
    return {"status": "ok", "database": "oracle" if pool else "sample", "departments": len(DEPARTMENTS)}


@app.get("/api/departments")
def departments():
    if pool:
        return run_query("SELECT department_id, department_name, location FROM departments ORDER BY department_name")
    return DEPARTMENTS


@app.get("/api/summary")
def summary():
    if pool:
        totals = run_query("""SELECT COUNT(*) AS total_people, COUNT(DISTINCT e.department_id) AS team_count,
            ROUND(AVG(e.salary)) AS avg_salary,
            SUM(CASE WHEN e.hire_date >= TRUNC(SYSDATE, 'MM') THEN 1 ELSE 0 END) AS new_this_month,
            COUNT(DISTINCT d.location) AS office_count FROM employees e
            LEFT JOIN departments d ON e.department_id = d.department_id""")[0]
        totals["locations"] = run_query("""SELECT d.location, COUNT(*) AS headcount FROM employees e
            JOIN departments d ON e.department_id = d.department_id GROUP BY d.location
            ORDER BY headcount DESC FETCH FIRST 6 ROWS ONLY""")
        return totals
    salary_total = sum(float(person["salary"] or 0) for person in people)
    counts: dict[str, int] = {}
    for person in people:
        dept = next((d for d in DEPARTMENTS if d["department_id"] == person["department_id"]), None)
        if dept:
            counts[dept["location"]] = counts.get(dept["location"], 0) + 1
    return {"total_people": len(people), "team_count": len({p["department_id"] for p in people}),
            "avg_salary": round(salary_total / len(people)) if people else 0, "new_this_month": 0,
            "office_count": len({d["location"] for d in DEPARTMENTS}),
            "locations": [{"location": k, "headcount": v} for k, v in sorted(counts.items(), key=lambda x: -x[1])[:6]]}


@app.get("/api/employees")
def list_employees(q: str = "", department: int | None = None, page: int = Query(1, ge=1),
                   pageSize: int = Query(9, ge=1, le=100), sort: str = "employee_id", dir: str = "asc"):
    q = q.strip()[:100]
    if pool:
        filters: list[str] = []
        binds: dict[str, Any] = {}
        if q:
            searchable = ["e.first_name || ' ' || e.last_name", "e.employee_id", "e.first_name", "e.last_name",
                          "e.email", "e.job_id", "d.department_name", "d.location"]
            filters.append("(" + " OR ".join(f"LOWER(TO_CHAR({column})) LIKE :search" for column in searchable) + ")")
            binds["search"] = f"%{q.lower()}%"
        if department is not None:
            filters.append("e.department_id = :department")
            binds["department"] = department
        where = f"WHERE {' AND '.join(filters)}" if filters else ""
        total = run_query(f"SELECT COUNT(*) AS total FROM employees e LEFT JOIN departments d ON e.department_id = d.department_id {where}", binds)[0]["total"]
        order = SORT_COLUMNS.get(sort, "e.employee_id")
        direction = "DESC" if dir.lower() == "desc" else "ASC"
        binds.update(offset=(page - 1) * pageSize, page_size=pageSize)
        rows = run_query(f"{EMPLOYEE_SELECT} {where} ORDER BY {order} {direction}, e.employee_id ASC OFFSET :offset ROWS FETCH NEXT :page_size ROWS ONLY", binds)
        return {"data": rows, "total": total, "page": page, "pageSize": pageSize}
    query_text = q.lower()
    results = [employee_from_sample(p) for p in people]
    results = [p for p in results if (not query_text or any(query_text in str(p.get(key, "")).lower()
               for key in ("first_name", "last_name", "email", "job_id", "department_name", "location", "employee_id")))
               and (department is None or p["department_id"] == department)]
    sort_key = sort if sort in {"first_name", "last_name", "job_id", "department_name", "location", "hire_date", "salary"} else "employee_id"
    results.sort(key=lambda item: (item.get(sort_key) is None, item.get(sort_key)), reverse=dir.lower() == "desc")
    return {"data": results[(page - 1) * pageSize:page * pageSize], "total": len(results), "page": page, "pageSize": pageSize}


def validate_department(department_id: int) -> None:
    if pool:
        if not run_query("SELECT department_id FROM departments WHERE department_id = :id", {"id": department_id}):
            raise HTTPException(400, "Department does not exist.")
    elif not any(d["department_id"] == department_id for d in DEPARTMENTS):
        raise HTTPException(400, "Department does not exist.")


@app.post("/api/employees", status_code=201)
def create_employee(data: EmployeeInput):
    validate_department(data.department_id)
    values = data.model_dump()
    values["email"] = values["email"].upper()
    values["job_id"] = values["job_id"].upper()
    if pool:
        employee_id = values.pop("employee_id") or run_query("SELECT NVL(MAX(employee_id), 0) + 1 AS next_id FROM employees")[0]["next_id"]
        run_query("""INSERT INTO employees (employee_id, first_name, last_name, email, phone_number, hire_date,
            job_id, salary, commission_pct, manager_id, department_id) VALUES
            (:id, :first_name, :last_name, :email, :phone_number, :hire_date, :job_id, :salary,
            :commission_pct, :manager_id, :department_id)""", {"id": employee_id, **values}, commit=True)
    else:
        employee_id = values.pop("employee_id") or max((p["employee_id"] for p in people), default=199) + 1
        if any(p["employee_id"] == employee_id for p in people):
            raise HTTPException(409, f"Employee {employee_id} already exists.")
        people.append({"employee_id": employee_id, **values, "hire_date": values["hire_date"].isoformat()})
    return get_employee(employee_id)


@app.put("/api/employees/{employee_id}")
def update_employee(employee_id: int, data: EmployeeInput):
    validate_department(data.department_id)
    values = data.model_dump(exclude={"employee_id"})
    values["email"] = values["email"].upper()
    values["job_id"] = values["job_id"].upper()
    if pool:
        values["hire_date"] = values["hire_date"]
        values["id"] = employee_id
        run_query("""UPDATE employees SET first_name=:first_name, last_name=:last_name, email=:email,
            phone_number=:phone_number, hire_date=:hire_date, job_id=:job_id, salary=:salary,
            commission_pct=:commission_pct, manager_id=:manager_id, department_id=:department_id
            WHERE employee_id=:id""", values, commit=True)
    else:
        person = next((p for p in people if p["employee_id"] == employee_id), None)
        if not person:
            raise HTTPException(404, "Employee not found.")
        person.update({**values, "hire_date": values["hire_date"].isoformat()})
    employee = get_employee(employee_id)
    if not employee:
        raise HTTPException(404, "Employee not found.")
    return employee


@app.delete("/api/employees/{employee_id}", status_code=204)
def delete_employee(employee_id: int):
    if pool:
        run_query("DELETE FROM employees WHERE employee_id = :id", {"id": employee_id}, commit=True)
    else:
        people[:] = [person for person in people if person["employee_id"] != employee_id]
    return Response(status_code=204)
