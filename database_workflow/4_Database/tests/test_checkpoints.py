"""Check durable recovery and strict rejection of corrupted completed evidence."""

import json
import os
import signal
import subprocess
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
sys.path.insert(0, str(BASE / "3_Analysis_and_Linking"))
from linking.network import identity, read_rows
from runtime.checkpoints import cache_rows, rows
from structure_descriptors.runner import load_cache


class CheckpointTests(unittest.TestCase):
    def test_kill_recovers_completed_lines_and_ignores_only_torn_tail(self):
        """Kill a separate writer without allowing its cleanup handlers to run."""
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "features.checkpoint.jsonl"
            code = """import sys,time
sys.path.insert(0,sys.argv[1])
from runtime.checkpoints import Journal
with Journal(sys.argv[2]) as journal:
    for i in range(3): journal.append({"result":i})
    journal.stream.write(b'{"result":')
    journal.stream.flush()
    print("ready",flush=True)
    time.sleep(30)
"""
            process = subprocess.Popen(
                [
                    sys.executable,
                    "-u",
                    "-c",
                    code,
                    str(BASE / "3_Analysis_and_Linking"),
                    str(path),
                ],
                stdout=subprocess.PIPE,
                text=True,
            )
            try:
                self.assertEqual(process.stdout.readline().strip(), "ready")
                os.kill(process.pid, signal.SIGKILL)
                process.wait(timeout=5)
            finally:
                if process.poll() is None:
                    process.kill()
                    process.wait()
                process.stdout.close()
            self.assertEqual(list(rows(path)), [{"result": i} for i in range(3)])
            self.assertEqual(
                list(cache_rows(Path(temporary), read_rows)), list(rows(path))
            )

    def test_corrupted_completed_result_cannot_be_reused(self):
        """A synchronized but changed scientific result is a fatal cache error."""
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "features.checkpoint.jsonl"
            method = {"engine": "fragments"}
            row = dict(
                engine="fragments",
                method_signature=identity(method),
                source_sha256="source",
                derived_cif_sha256="derived",
                result={"status": "completed"},
            )
            row["content_sha256"] = identity(row)
            path.write_text(json.dumps(row) + "\n")
            self.assertEqual(len(load_cache({"cache": path}, method)), 1)
            row["result"]["status"] = "changed"
            path.write_text(json.dumps(row) + "\n")
            with self.assertRaisesRegex(ValueError, "checksum"):
                load_cache({"cache": path}, method)
            path.write_text("{broken}\n")
            with self.assertRaises(json.JSONDecodeError):
                list(rows(path))
