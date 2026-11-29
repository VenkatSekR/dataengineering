# Dataengineering workspace

This workspace contains two CSV files: `employees.csv` and `employee_dat.csv`.

scripts/profile_data.py - simple profiler that reads both CSVs, writes a JSON report to `output/report.json` and an optional `output/merged.parquet` if the files can be merged on `employee_id`.

Requirements are listed in `requirements.txt`.

How to run:

```bash
python3 scripts/profile_data.py
```

Output will be created in the `output/` folder.
