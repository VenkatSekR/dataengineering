#!/usr/bin/env python3
"""Simple data profiler for the two CSV files in the repo.

Produces a JSON report at ./output/report.json and a merged Parquet at ./output/merged.parquet
"""
from pathlib import Path
import json
import sys

import pandas as pd


ROOT = Path(__file__).resolve().parents[1]
EMP1 = ROOT / "employees.csv"
EMP2 = ROOT / "employee_dat.csv"
OUT = ROOT / "output"
OUT.mkdir(exist_ok=True)


def load_csv(path: Path):
    if not path.exists():
        raise FileNotFoundError(f"Missing file: {path}")
    try:
        return pd.read_csv(path)
    except Exception as e:
        raise RuntimeError(f"Failed to read {path}: {e}")


def profile(df: pd.DataFrame):
    report = {}
    report["rows"] = int(df.shape[0])
    report["cols"] = int(df.shape[1])
    report["columns"] = list(df.columns.astype(str))
    report["dtypes"] = {c: str(dtype) for c, dtype in df.dtypes.items()}
    report["missing"] = {c: int(df[c].isna().sum()) for c in df.columns}
    report["unique"] = {c: int(df[c].nunique(dropna=True)) for c in df.columns}
    # simple stats for numeric cols
    numerics = df.select_dtypes(include=["number"]).columns.tolist()
    report["numeric_stats"] = {}
    if numerics:
        report["numeric_stats"] = df[numerics].describe().to_dict()
    return report


def main():
    try:
        a = load_csv(EMP1)
        b = load_csv(EMP2)
    except Exception as e:
        print(e, file=sys.stderr)
        sys.exit(2)

    # profile each
    ra = profile(a)
    rb = profile(b)

    # simple join attempt: try to align on employee id variants
    merged = None
    join_keys = ["employee_id", "employee_id"]
    if "employee_id" in a.columns and "employee_id" in b.columns:
        merged = pd.merge(a, b, on="employee_id", how="outer", suffixes=("_a", "_b"))

    report = {
        "file_a": str(EMP1.name),
        "file_b": str(EMP2.name),
        "profile_a": ra,
        "profile_b": rb,
        "merged_rows": int(merged.shape[0]) if merged is not None else None,
    }

    # duplicates check
    report["duplicates"] = {
        "a_duplicate_employee_id": int(a.duplicated(subset=["employee_id"]).sum()) if "employee_id" in a.columns else None,
        "b_duplicate_employee_id": int(b.duplicated(subset=["employee_id"]).sum()) if "employee_id" in b.columns else None,
    }

    # write outputs
    report_path = OUT / "report.json"
    with report_path.open("w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)

    print(f"Wrote report to {report_path}")

    if merged is not None:
        parquet_path = OUT / "merged.parquet"
        try:
            merged.to_parquet(parquet_path, index=False)
            print(f"Wrote merged parquet to {parquet_path}")
        except Exception as e:
            print(f"Could not write Parquet: {e}")


if __name__ == "__main__":
    main()
