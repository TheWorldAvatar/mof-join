"""Check that diagnostic sampling preserves source values and named row locators."""

import gzip
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path[:0] = [
    str(Path(__file__).resolve().parents[2] / stage)
    for stage in (
        "1_Extraction",
        "2_Interpretation",
        "3_Analysis_and_Linking",
        "4_Database",
    )
]

BASE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(BASE / "1_Extraction"))
from helpers.rehearsal import SampleSink


class RehearsalTests(unittest.TestCase):
    def test_sampling_keeps_original_locators_values_and_counts(self):
        """A keyed source record must remain addressable after downsampling."""
        dataset = dict(
            id="example",
            version="sample",
            rehearsal=dict(
                structures=[],
                shared_names=["TARGET"],
                tables=[dict(artifact="file.json", locator="file.json", row_count=20)],
            ),
        )
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "records.jsonl.gz"
            sink = SampleSink(dataset, path)
            sink.start(dict(file="file.json", sha256="hash", bytes=100))
            rows = [
                (f"key{i}", {"name": "TARGET" if i == 9 else str(i)})
                for i in range(1, 21)
            ]
            sink.table("file.json", "json", iter(rows), None, "primary")
            sink.close()
            with gzip.open(path, "rt") as stream:
                records = [json.loads(line) for line in stream]
            retained = {
                r["locator"]: r["payload"] for r in records if r["kind"] == "record"
            }
            self.assertEqual(retained["key9"], {"name": "TARGET"})
            self.assertIn("key20", retained)
            self.assertLess(len(retained), 20)
            self.assertEqual(sink.sampling[0]["original_rows"], 20)
            self.assertIn(dict(ordinal=9, locator="key9"), sink.sampling[0]["retained"])
