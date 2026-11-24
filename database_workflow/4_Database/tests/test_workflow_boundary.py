"""Keep fresh execution independent of archived database reconstruction."""

import json
import subprocess
import sys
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


class WorkflowBoundaryTests(unittest.TestCase):
    """The main entry point must load even when compatibility code is unavailable."""

    def test_fresh_plan_without_legacy_imports(self):
        """Block all compatibility imports in an independent Python process."""
        program = """
import importlib.abc
import sys
class BlockLegacy(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname == 'legacy' or fullname.startswith('legacy.'):
            raise AssertionError('Fresh execution imported compatibility code')
sys.meta_path.insert(0, BlockLegacy())
from workflow import main
raise SystemExit(main(['plan', '--mode', 'research']))
"""
        result = subprocess.run(
            [sys.executable, "-c", program],
            cwd=BASE,
            check=True,
            capture_output=True,
            text=True,
        )
        plan = json.loads(result.stdout)
        self.assertEqual(plan["mode"], "research_network")
        self.assertFalse(plan["release_eligible"])
        self.assertEqual(len(plan["stages"]), 4)
        self.assertIn("bounds each phase", plan["workers"])


if __name__ == "__main__":
    unittest.main()
