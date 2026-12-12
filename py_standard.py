
#!/usr/bin/env python3
"""
Script: employee_etl.py
Purpose: Read employee data, transform it, and save the output.
"""

# 1. Imports
import logging
from pathlib import Path

import pandas as pd


# 2. Configuration
INPUT_FILE = Path("input/employees.csv")
OUTPUT_FILE = Path("output/employees_processed.csv")


# 3. Logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s"
)


# 4. Functions
def load_data(file_path):
    """Read the input CSV file."""
    logging.info("Reading input file: %s", file_path)
    return pd.read_csv(file_path)


def transform_data(df):
    """Apply transformations to the DataFrame."""
    df = df.copy()
    df["salary"] = pd.to_numeric(df["salary"], errors="raise")
    df = df[df["salary"] >= 50000]
    return df


def save_data(df, file_path):
    """Save the transformed DataFrame."""
    file_path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(file_path, index=False)
    logging.info("Output saved: %s", file_path)


# 5. Main workflow
def main():
    """Execute the ETL workflow."""
    df = load_data(INPUT_FILE)
    transformed_df = transform_data(df)
    save_data(transformed_df, OUTPUT_FILE)

    logging.info("ETL completed successfully.")


# 6. Entry point
if __name__ == "__main__":
    main()


Remember this order
Section	        What belongs there
1. Imports	    Libraries such as pandas, json, csv
2. Configuration	    File paths, settings, constants
3. Logging	        Progress and error messages
4. Functions	    Reusable operations
5. main()	        Calls functions in the correct sequence
6. Entry point	    Starts the program


Five rules worth following:

1. Use snake_case for variables and functions: load_data(), employee_count.
2. Use UPPER_SNAKE_CASE for constants: INPUT_FILE, BATCH_SIZE.
3. Keep functions focused: one function should do one main job.
4. Use pathlib.Path for file paths rather than manually concatenating strings.
5. Avoid putting the entire program at the top level. Put the workflow in main() and start it with the entry-point check.