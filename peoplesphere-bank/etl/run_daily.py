from __future__ import annotations

import argparse
import csv
import hashlib
import json
import logging
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

from etl.domains import DOMAINS, Domain


class JsonLineFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        return json.dumps(
            {
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "level": record.levelname.lower(),
                "event": record.getMessage(),
                **getattr(record, "event_fields", {}),
            },
            separators=(",", ":"),
        )


def configure_logging(log_file: Path) -> None:
    log_file.parent.mkdir(parents=True, exist_ok=True)
    handler = logging.FileHandler(log_file, encoding="utf-8")
    handler.setFormatter(JsonLineFormatter())
    root = logging.getLogger()
    for existing_handler in root.handlers:
        existing_handler.close()
    root.handlers.clear()
    root.addHandler(handler)
    root.setLevel(logging.INFO)


def _event(logger: logging.Logger, name: str, **fields: Any) -> None:
    logger.info(name, extra={"event_fields": fields})


def batch_id_for(files: list[Path]) -> str:
    digest = hashlib.sha256()
    for path in sorted(files):
        digest.update(path.name.encode())
        digest.update(path.read_bytes())
    return digest.hexdigest()[:16]


def _write_rows(path: Path, fieldnames: list[str], rows: list[dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as output:
        writer = csv.DictWriter(output, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def process_domain(
    domain_name: str,
    input_root: Path,
    output_root: Path,
    logger: logging.Logger,
    oracle_settings: dict[str, str] | None = None,
) -> dict[str, Any]:
    domain: Domain = DOMAINS[domain_name]
    source_files = sorted((input_root / domain_name).glob("*.csv"))
    if not source_files:
        return {
            "domain": domain_name,
            "status": "skipped",
            "batch_id": None,
            "input_rows": 0,
            "accepted_rows": 0,
            "rejected_rows": 0,
            "reason": "no_csv_files",
        }

    batch_id = batch_id_for(source_files)
    staged: list[dict[str, str]] = []
    accepted: list[dict[str, str]] = []
    rejected: list[dict[str, str]] = []
    expected = set(domain.required_columns)
    for source in source_files:
        with source.open(newline="", encoding="utf-8-sig") as file:
            reader = csv.DictReader(file)
            if reader.fieldnames is None:
                raise ValueError(f"{source.name} has no header row")
            columns = {column.strip().lower() for column in reader.fieldnames}
            missing = expected - columns
            if missing:
                raise ValueError(f"{source.name} is missing columns: {', '.join(sorted(missing))}")
            for line_number, row in enumerate(reader, start=2):
                normalized_source = {key.strip().lower(): (value or "").strip() for key, value in row.items() if key}
                staged.append({"_source_file": source.name, "_source_line": str(line_number), **normalized_source})

    _event(logger, "stage_finished", batch_id=batch_id, domain=domain_name, input_rows=len(staged))
    for row in staged:
        try:
            normalized = domain.normalize({key: value for key, value in row.items() if not key.startswith("_")})
            empty = [column for column in domain.required_columns if not normalized.get(column)]
            if empty:
                raise ValueError(f"required fields are empty: {', '.join(empty)}")
            for numeric_column in ("amount", "requested_amount", "quantity", "execution_price"):
                if numeric_column in normalized and Decimal(normalized[numeric_column]) < 0:
                    raise ValueError(f"{numeric_column} cannot be negative")
            for positive_column in ("amount", "requested_amount", "quantity", "execution_price", "points"):
                if positive_column in normalized and Decimal(normalized[positive_column]) <= 0:
                    raise ValueError(f"{positive_column} must be greater than zero")
            accepted.append(normalized)
        except (ValueError, KeyError) as error:
            rejected.append(
                {
                    "_source_file": row["_source_file"],
                    "_source_line": row["_source_line"],
                    "reason": str(error),
                }
            )

    batch_dir = output_root / "stage" / domain_name / batch_id
    _write_rows(batch_dir / "records.csv", list(staged[0]), staged)
    clean_dir = output_root / "clean" / domain_name / batch_id
    if accepted:
        _write_rows(clean_dir / "records.csv", list(accepted[0]), accepted)
    else:
        _write_rows(clean_dir / "records.csv", list(domain.required_columns), [])
    _write_rows(clean_dir / "rejects.csv", ["_source_file", "_source_line", "reason"], rejected)
    _event(
        logger,
        "clean_finished",
        batch_id=batch_id,
        domain=domain_name,
        accepted_rows=len(accepted),
        rejected_rows=len(rejected),
    )

    curated_path = output_root / "curated" / domain_name / f"batch_id={batch_id}" / "records.csv"
    if accepted:
        _write_rows(curated_path, list(accepted[0]), accepted)
    else:
        _write_rows(curated_path, list(domain.required_columns), [])
    if oracle_settings is not None:
        from etl.oracle_loader import load_domain_to_oracle

        load_domain_to_oracle(
            domain_name,
            batch_id,
            len(staged),
            accepted,
            rejected,
            source_files,
            oracle_settings,
        )
    result = {
        "domain": domain_name,
        "status": "success",
        "batch_id": batch_id,
        "input_rows": len(staged),
        "accepted_rows": len(accepted),
        "rejected_rows": len(rejected),
        "curated_path": str(curated_path),
    }
    if oracle_settings is not None:
        result["database_status"] = "loaded"
    _event(logger, "pipeline_finished", **result)
    return result


def run(
    input_root: Path,
    output_root: Path,
    log_file: Path,
    max_workers: int = 4,
    load_oracle: bool = False,
) -> list[dict[str, Any]]:
    configure_logging(log_file)
    logger = logging.getLogger("peoplesphere.etl")
    oracle_config = None
    if load_oracle:
        from etl.oracle_loader import oracle_settings

        oracle_config = oracle_settings()
    results: list[dict[str, Any]] = []
    with ThreadPoolExecutor(max_workers=min(max_workers, len(DOMAINS))) as executor:
        futures = {
            executor.submit(process_domain, name, input_root, output_root, logger, oracle_config): name
            for name in DOMAINS
        }
        for future in as_completed(futures):
            domain_name = futures[future]
            try:
                results.append(future.result())
            except Exception:
                logging.getLogger("peoplesphere.etl").exception(
                    "pipeline_failed",
                    extra={"event_fields": {"domain": domain_name}},
                )
                results.append({"domain": domain_name, "status": "failed"})
    return sorted(results, key=lambda result: result["domain"])


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the four daily banking ETL pipelines in parallel.")
    parser.add_argument("--input-root", type=Path, default=Path("data/inbox"))
    parser.add_argument("--output-root", type=Path, default=Path("data"))
    parser.add_argument("--log-file", type=Path, default=Path("logs/etl.jsonl"))
    parser.add_argument("--max-workers", type=int, default=4)
    parser.add_argument(
        "--load-oracle",
        action="store_true",
        help="load accepted rows and ETL audit records into Oracle using project .env settings",
    )
    args = parser.parse_args()
    try:
        results = run(args.input_root, args.output_root, args.log_file, args.max_workers, args.load_oracle)
    except RuntimeError as error:
        parser.error(str(error))
    print(json.dumps(results, indent=2))
    return 1 if any(result["status"] == "failed" for result in results) else 0


if __name__ == "__main__":
    sys.exit(main())
