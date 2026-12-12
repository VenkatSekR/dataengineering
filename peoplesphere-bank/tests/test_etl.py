from __future__ import annotations

import csv
import json
import tempfile
import unittest
from pathlib import Path

from etl.run_daily import run


class DailyPipelineTests(unittest.TestCase):
    def test_runs_domains_in_parallel_and_writes_accepted_and_rejected_rows(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            input_root = root / "incoming"
            output_root = root / "output"
            log_file = root / "logs" / "etl.jsonl"

            samples_root = Path(__file__).parent.parent / "etl" / "samples"
            for domain_folder in samples_root.iterdir():
                target = input_root / domain_folder.name
                target.mkdir(parents=True)
                sample = domain_folder / "daily.csv"
                (target / sample.name).write_bytes(sample.read_bytes())

            retail_file = input_root / "retail_banking" / "daily.csv"
            with retail_file.open("a", encoding="utf-8") as file:
                file.write("SYNTH-PERSON-003,ACC-BAD,TXN-BAD,not-a-number,USD,2026-12-11T13:00:00Z\n")

            results = run(input_root, output_root, log_file)

            self.assertEqual(len(results), 4)
            self.assertTrue(all(result["status"] == "success" for result in results))
            retail = next(result for result in results if result["domain"] == "retail_banking")
            self.assertEqual(retail["input_rows"], 2)
            self.assertEqual(retail["accepted_rows"], 1)
            self.assertEqual(retail["rejected_rows"], 1)

            curated = output_root / "curated" / "retail_banking" / f'batch_id={retail["batch_id"]}' / "records.csv"
            with curated.open(newline="", encoding="utf-8") as file:
                self.assertEqual(len(list(csv.DictReader(file))), 1)
            rejects = output_root / "clean" / "retail_banking" / retail["batch_id"] / "rejects.csv"
            with rejects.open(newline="", encoding="utf-8") as file:
                rejected_rows = list(csv.DictReader(file))
            self.assertIn("amount", rejected_rows[0]["reason"])

            events = [json.loads(line) for line in log_file.read_text(encoding="utf-8").splitlines()]
            self.assertTrue(any(event["event"] == "stage_finished" for event in events))
            self.assertTrue(any(event["event"] == "clean_finished" for event in events))
            self.assertEqual(sum(event.get("event") == "pipeline_finished" for event in events), 4)

            rerun_results = run(input_root, output_root, log_file)
            rerun_retail = next(result for result in rerun_results if result["domain"] == "retail_banking")
            self.assertEqual(rerun_retail["batch_id"], retail["batch_id"])
            self.assertEqual(
                len(list((output_root / "curated" / "retail_banking").glob("batch_id=*/records.csv"))),
                1,
            )

    def test_missing_domain_input_is_reported_as_skipped(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            results = run(root / "empty", root / "output", root / "logs" / "etl.jsonl")
            self.assertEqual(len(results), 4)
            self.assertTrue(all(result["status"] == "skipped" for result in results))


if __name__ == "__main__":
    unittest.main()
