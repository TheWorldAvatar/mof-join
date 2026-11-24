"""Keep source interpretation independent of database reconstruction."""

import subprocess
import sys
import unittest
from pathlib import Path

BASE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(BASE / "2_Interpretation"))
from interpretation.geometry_checks import resolve
from interpretation.mapping import DATASETS, FieldMapping
from interpretation.registry import SOURCES


class InterpretationBoundaryTests(unittest.TestCase):
    def test_standalone_interpretation_requires_no_database_modules(self):
        """Users can import the complete interpretation stage by itself."""
        code = """
import sys
sys.path.insert(0, sys.argv[1])
import interpret
from interpretation import geometry_checks
assert 'project' not in sys.modules
assert 'postgres' not in sys.modules
assert not any(key.startswith('reconstruction') for key in sys.modules)
"""
        subprocess.run(
            [sys.executable, "-I", "-c", code, str(BASE / "2_Interpretation")],
            check=True,
            capture_output=True,
            text=True,
        )

    def test_every_registered_dataset_has_colocated_fields_and_rules(self):
        """Each registered reader has discoverable definitions beside its rules."""
        self.assertEqual(len(SOURCES), 13)
        for name, source in SOURCES.items():
            with self.subTest(dataset=name):
                folder = DATASETS / name
                self.assertEqual(Path(source.__file__).parent, folder)
                self.assertEqual(FieldMapping(folder / "fields.yaml").dataset, name)

    def test_missing_geometry_does_not_promote_a_pending_property(self):
        row = dict(
            dataset="core2025",
            observations=[dict(status="needs_geometry_check", value=None)],
        )
        output = resolve(row, None)
        self.assertEqual(output, row["observations"])
        output[0]["status"] = "changed"
        self.assertEqual(row["observations"][0]["status"], "needs_geometry_check")
