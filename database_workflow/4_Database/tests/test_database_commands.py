"""Check stage-4 command routing and complete revised-release exports."""

import argparse
import contextlib
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

BASE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(BASE / "4_Database"))
import build
import export
from validation import commands


class DatabaseCommands(unittest.TestCase):
    def test_public_help_runs_from_another_directory(self):
        commands = [
            ["4_Database/build.py", "--help"],
            ["4_Database/build.py", "network", "--help"],
            ["4_Database/build.py", "replay", "--help"],
            ["4_Database/build.py", "revised", "--help"],
            ["4_Database/build.py", "curated", "--help"],
            ["4_Database/build.py", "check", "--help"],
            ["4_Database/build.py", "validate", "--help"],
            ["4_Database/export.py", "--help"],
            ["4_Database/support/package.py", "--help"],
            ["4_Database/validation/compare_content.py", "--help"],
        ]
        for script, *options in commands:
            with self.subTest(command=[script, *options]):
                result = subprocess.run(
                    [sys.executable, str(BASE / script), *options],
                    cwd="/tmp",
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn("usage:", result.stdout)

    def test_network_command_receives_only_loader_arguments(self):
        with patch("loaders.network.main", return_value=0) as loader:
            self.assertEqual(build.main(["network", "--input", "bundle"]), 0)
        loader.assert_called_once_with(["--input", "bundle"])

    def test_revised_build_selects_revised_workflow(self):
        sys.path.insert(0, str(BASE))
        with patch("workflow.main", return_value=0) as run:
            self.assertEqual(build.main(["revised", "--dbname", "test"]), 0)
        run.assert_called_once_with(["run", "--mode", "revised", "--dbname", "test"])

    def test_validation_rejects_partial_revised_schema(self):
        pg = Mock()
        pg.query.return_value = "mofs_reported"
        with patch.object(commands, "validate_base") as base:
            with self.assertRaisesRegex(ValueError, "Incomplete"):
                commands.validate(pg, Path("/tmp/unused"))
            base.assert_not_called()

    def test_revised_validation_cannot_pass_failed_retention_checks(self):
        pg = Mock()
        pg.query.return_value = "mofs_reported\nmofs_release"
        with tempfile.TemporaryDirectory() as tmp:
            with (
                patch.object(commands, "validate_base", return_value={"passed": True}),
                patch.object(
                    commands,
                    "validate_release",
                    return_value={
                        "checks": {"all_13_sources": False},
                    },
                ),
            ):
                with self.assertRaisesRegex(RuntimeError, "validation failed"):
                    commands.validate(pg, Path(tmp))

    def test_revised_export_includes_reported_records_and_uses_same_connection(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "release.dump"
            args = argparse.Namespace(
                output=target,
                dbname="test",
                psql="psql",
                pg_dump="pg_dump",
                pg_restore="pg_restore",
                host="/tmp/pg",
                port=55599,
                username="user",
            )
            calls = []

            def run(command, **kwargs):
                calls.append(command)
                if command[0] == "pg_dump":
                    Path(command[command.index("--file") + 1]).write_bytes(b"archive")
                    return Mock(returncode=0)
                return Mock(
                    stdout="\n".join(
                        "1; 1 1 SCHEMA - " + name + " user"
                        for name in export.REVISED_SCHEMAS
                    )
                )

            with (
                patch.object(
                    export,
                    "validate",
                    return_value={
                        "passed": True,
                        "kind": "revised",
                    },
                ),
                patch.object(export.subprocess, "run", side_effect=run),
            ):
                result = export.export(args)
            self.assertIn("mofs_reported", result["schemas"])
            self.assertIn("mofs_release", result["schemas"])
            self.assertEqual(len(result["schemas"]), 10)
            for option, value in [("--host", "/tmp/pg"), ("--port", "55599")]:
                self.assertEqual(calls[0][calls[0].index(option) + 1], value)
            self.assertEqual(target.read_bytes(), b"archive")
            self.assertEqual(
                json.loads(target.with_suffix(".dump.json").read_text()), result
            )

    def test_incomplete_export_is_not_published(self):
        with tempfile.TemporaryDirectory() as tmp:
            args = argparse.Namespace(
                output=Path(tmp) / "release.dump",
                dbname="test",
                psql="psql",
                pg_dump="pg_dump",
                pg_restore="pg_restore",
            )
            with (
                patch.object(export, "validate", return_value={"kind": "revised"}),
                patch.object(export.subprocess, "run", return_value=Mock(stdout="")),
            ):
                with self.assertRaisesRegex(RuntimeError, "Missing schema"):
                    export.export(args)
            self.assertFalse(args.output.exists())
            self.assertFalse(args.output.with_suffix(".dump.json").exists())


if __name__ == "__main__":
    with contextlib.redirect_stderr(io.StringIO()):
        unittest.main()
