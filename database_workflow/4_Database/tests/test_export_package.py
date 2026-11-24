"""Release export refuses accidental overwrite and unvalidated database contents."""

import argparse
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
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "4_Database"))
import export


class ExportChecks(unittest.TestCase):
    def args(self, path):
        return argparse.Namespace(
            output=path,
            dbname="test",
            psql="psql",
            pg_dump="pg_dump",
            pg_restore="pg_restore",
        )

    def test_existing_file_is_never_replaced(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "release.dump"
            target.write_bytes(b"existing")
            with patch.object(export, "validate") as validate:
                with self.assertRaises(ValueError):
                    export.export(self.args(target))
                validate.assert_not_called()
            self.assertEqual(target.read_bytes(), b"existing")

    def test_invalid_database_never_runs_dump(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "release.dump"
            with patch.object(
                export, "validate", side_effect=RuntimeError("Wrong release")
            ):
                with patch.object(export.subprocess, "run") as run:
                    with self.assertRaises(RuntimeError):
                        export.export(self.args(target))
                    run.assert_not_called()
            self.assertFalse(target.exists())


if __name__ == "__main__":
    unittest.main()
