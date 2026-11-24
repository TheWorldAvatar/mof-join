"""Check worker isolation and disk-index behaviour used by collection-scale runs."""

import sys
import tempfile
import time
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
from runtime.storage import DiskMap, DiskSet, DiskSets
from runtime.workers import completed_map, ordered_map

PARENT_ONLY = False


def worker_state(value):
    """A spawned worker must not inherit mutable parent-process state."""
    import multiprocessing

    return value, PARENT_ONLY, multiprocessing.get_start_method()


def delayed_result(value):
    """Make the first task deliberately slower than the remaining tasks."""
    if value == 0:
        time.sleep(2)
    return value


class MemoryExecutionTests(unittest.TestCase):
    def test_completed_map_does_not_wait_for_first_slow_pair(self):
        results = list(completed_map(delayed_result, range(6), workers=2))
        self.assertEqual(sorted(results), list(range(6)))
        self.assertNotEqual(results[0], 0)

    def test_workers_start_without_parent_state(self):
        global PARENT_ONLY
        PARENT_ONLY = True
        try:
            result = list(ordered_map(worker_state, range(4), workers=2))
        finally:
            PARENT_ONLY = False
        self.assertEqual(result, [(i, False, "spawn") for i in range(4)])

    def test_disk_indexes_preserve_uniqueness_and_write_through_sets(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            mapping = DiskMap(root / "map.sqlite")
            mapping["a"] = {"value": 1}
            mapping["a"] = {"value": 2}
            mapping["b", None] = [3]
            self.assertEqual(len(mapping), 2)
            self.assertEqual(mapping.pop("a"), {"value": 2})
            self.assertNotIn("a", mapping)
            self.assertEqual(mapping["b", None], [3])
            pairs = DiskSet(root / "pairs.sqlite")
            self.assertTrue(pairs.add(("a", "b")))
            self.assertFalse(pairs.add(("a", "b")))
            self.assertEqual(list(pairs), [("a", "b")])
            groups = DiskSets(root / "groups.sqlite")
            groups["a"].update(["b", "b", "c"])
            groups["a"].add("d")
            self.assertEqual(set(groups["a"]), {"b", "c", "d"})
            self.assertEqual(len(groups["missing"]), 0)
            self.assertEqual([k for k, _ in groups.items()], ["a"])
            for index in (mapping, pairs, groups):
                index.close()


if __name__ == "__main__":
    unittest.main()
