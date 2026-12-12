#!/usr/bin/env python3
"""
Mini ETL practice project.

What it does:
1. Creates sample CSV and JSON input files if they don't exist.
2. Reads employee data with pandas.
3. Cleans and filters the data.
4. Summarizes employees by country.
5. Writes CSV and JSON output files.

Run from Terminal:
    python3 practice_etl.py

Requires:
    python3 -m pip install pandas
"""

import csv
import json
import logging
from datetime import datetime
from pathlib import Path

import pandas as pd


# Keep project files together in a predictable folder.
BASE_DIR = Path(__file__).resolve().parent
INPUT_DIR = BASE_DIR / "input"
OUTPUT_DIR = BASE_DIR / "output"

CSV_FILE = INPUT_DIR / "employees.csv"
JSON_FILE = INPUT_DIR / "employee_updates.json"


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
    datefmt="%H:%M:%S",
)


def create_sample_files():
    """Create practice input files the first time the script runs."""
    INPUT_DIR.mkdir(parents=True, exist_ok=True)
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    if not CSV_FILE.exists():
        employees = [
            [101, "Ravi", "IT", 85000, "Bangalore", "India", 4],
            [102, "Priya", "HR", 65000, "Chennai", "India", 3],
            [103, "Arun", "IT", 92000, "Bangalore", "India", 5],
            [104, "Meena", "Finance", 78000, "Hyderabad", "India", 4],
            [105, "Karthik", "IT", 105000, "Pune", "India", 7],
            [106, "Divya", "Marketing", 72000, "Chennai", "India", 3],
            [107, "Suresh", "Finance", 88000, "Bangalore", "India", 6],
            [108, "Anjali", "HR", 70000, "Mumbai", "India", 4],
            [109, "Vijay", "IT", 98000, "Hyderabad", "India", 5],
            [110, "Nisha", "Marketing", 76000, "Pune", "India", 4],
            [111, "Emma", "IT", 112000, "London", "UK", 6],
            [112, "Noah", "Finance", 95000, "Manchester", "UK", 5],
            [113, "Olivia", "HR", 89000, "New York", "USA", 4],
        ]

        with CSV_FILE.open("w", newline="", encoding="utf-8") as file:
            writer = csv.writer(file)
            writer.writerow(
                ["id", "name", "department", "salary", "city", "country", "experience"]
            )
            writer.writerows(employees)

        logging.info("Created sample CSV: %s", CSV_FILE)

    if not JSON_FILE.exists():
        updates = [
            {"id": 101, "status": "active"},
            {"id": 105, "status": "promotion_review"},
            {"id": 109, "status": "active"},
            {"id": 113, "status": "on_leave"},
        ]

        with JSON_FILE.open("w", encoding="utf-8") as file:
            json.dump(updates, file, indent=2)

        logging.info("Created sample JSON: %s", JSON_FILE)


def calculate_bonus(salary, bonus_rate=0.10):
    """Return a bonus amount for a salary."""
    return round(salary * bonus_rate, 2)


def load_employee_data():
    """Read CSV data into a pandas DataFrame and validate required columns."""
    df = pd.read_csv(CSV_FILE)

    required_columns = {
        "id", "name", "department", "salary",
        "city", "country", "experience"
    }
    missing_columns = required_columns - set(df.columns)

    if missing_columns:
        raise ValueError(f"CSV is missing required columns: {sorted(missing_columns)}")

    # Remove rows without the fields needed for this exercise.
    df = df.dropna(subset=["id", "name", "salary", "country", "city"]).copy()

    # Standardize text fields and numeric fields.
    df["name"] = df["name"].astype(str).str.strip()
    df["country"] = df["country"].astype(str).str.strip()
    df["city"] = df["city"].astype(str).str.strip()
    df["salary"] = pd.to_numeric(df["salary"], errors="raise")
    df["id"] = df["id"].astype(int)

    return df


def load_json_updates():
    """Read a JSON list of employee status updates."""
    with JSON_FILE.open("r", encoding="utf-8") as file:
        updates = json.load(file)

    if not isinstance(updates, list):
        raise ValueError("The JSON file must contain a list of employee update objects.")

    return updates


def transform_data(df, updates):
    """Add bonus/status fields and create a high-salary subset."""
    # A dictionary makes it easy to look up a status using employee ID.
    status_by_id = {
        item["id"]: item["status"]
        for item in updates
        if "id" in item and "status" in item
    }

    df = df.copy()
    df["bonus"] = df["salary"].apply(calculate_bonus)
    df["status"] = df["id"].map(status_by_id).fillna("not_specified")

    # Example of a condition-based filter.
    high_earners = df[df["salary"] >= 90000].copy()

    # Example of a list comprehension for a simple transformation.
    high_earner_names = [
        name for name in high_earners["name"]
        if name
    ]

    logging.info("Loaded %d employees", len(df))
    logging.info("Found %d employees with salary >= 90000", len(high_earners))
    logging.info("High earners: %s", ", ".join(high_earner_names))

    return df, high_earners


def create_country_summary(df):
    """Summarize employee counts and average salary by country."""
    summary = (
        df.groupby("country", as_index=False)
        .agg(
            employee_count=("id", "count"),
            average_salary=("salary", "mean"),
            total_salary=("salary", "sum"),
        )
        .sort_values("employee_count", ascending=False)
    )

    summary["average_salary"] = summary["average_salary"].round(2)
    return summary


def save_outputs(df, high_earners, summary):
    """Export transformed data and reports."""
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    df.to_csv(OUTPUT_DIR / "employees_processed.csv", index=False)
    high_earners.to_csv(OUTPUT_DIR / "high_earners.csv", index=False)
    summary.to_csv(OUTPUT_DIR / "country_summary.csv", index=False)

    # Convert records to ordinary Python dictionaries before writing JSON.
    records = df.to_dict(orient="records")
    with (OUTPUT_DIR / "employees_processed.json").open(
        "w", encoding="utf-8"
    ) as file:
        json.dump(records, file, indent=2, ensure_ascii=False)

    logging.info("Saved output files to %s", OUTPUT_DIR)


def main():
    """Run the complete ETL workflow."""
    started_at = datetime.now()
    logging.info("ETL started at %s", started_at.strftime("%Y-%m-%d %H:%M:%S"))

    try:
        create_sample_files()
        employees = load_employee_data()
        updates = load_json_updates()

        processed, high_earners = transform_data(employees, updates)
        summary = create_country_summary(processed)
        save_outputs(processed, high_earners, summary)

        print("\nCountry summary:")
        print(summary.to_string(index=False))

        print("\nHigh earners:")
        print(high_earners[["id", "name", "salary", "bonus", "status"]].to_string(index=False))

        elapsed_seconds = (datetime.now() - started_at).total_seconds()
        logging.info("ETL completed successfully in %.2f seconds", elapsed_seconds)

    except (OSError, ValueError, KeyError, json.JSONDecodeError) as error:
        logging.exception("ETL failed: %s", error)
        raise


if __name__ == "__main__":
    main()
