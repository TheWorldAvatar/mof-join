"""Tests discriminate cell conventions from genuinely different periodic nets."""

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

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "3_Analysis_and_Linking"))
import networkx as nx
import numpy as np
from geometry.periodic_graph import (
    compare_graphs,
    compare_graphs_fast,
    compare_graphs_pruned,
    verify_mapping,
)


def fixture():
    g = nx.complete_graph(5)
    for i in g:
        g.nodes[i].update(species=f"test{i}", colour=f"test{i}")
    for i, j in g.edges:
        g.edges[i, j].update(shift=(0, 0, 0), mask=7)
    for edge, v in zip([(1, 2), (1, 3), (1, 4)], np.eye(3, dtype=int)):
        g.edges[edge]["shift"] = tuple(v)
    return g


def run(comparator=compare_graphs):
    a = fixture()
    identity = dict(zip(a, a))
    assert verify_mapping(a, a, identity)
    b = a.copy()
    u = np.array([[1, 1, 0], [0, 1, 0], [0, 0, -1]])
    gauges = {i: np.array([i, -2 * i, 3 * i]) for i in a}
    for i, j in b.edges:
        b.edges[i, j]["shift"] = tuple(
            np.array(a.edges[i, j]["shift"]) @ u + gauges[j] - gauges[i]
        )
    assert comparator(a, b)["match"]
    # Same quotient, same element labels, different lattice winding.
    bad = a.copy()
    bad.edges[2, 3]["shift"] = (1, 0, 0)
    assert not comparator(a, bad)["match"]
    # An index-two winding change is not an equivalent primitive cell basis.
    doubled = a.copy()
    for i, j in doubled.edges:
        x, y, z = doubled.edges[i, j]["shift"]
        doubled.edges[i, j]["shift"] = (2 * x, y, z)
    assert not comparator(a, doubled)["match"]
    wrong_element = a.copy()
    wrong_element.nodes[1]["species"] = "different"
    assert not comparator(a, wrong_element)["match"]
    wrong_cutoff = a.copy()
    wrong_cutoff.edges[1, 2]["mask"] = 6
    assert not comparator(a, wrong_cutoff)["match"]
    print("6 periodic-graph discrimination checks passed")


class PeriodicGraphChecks(unittest.TestCase):
    def test_periodic_graph_discrimination(self):
        for comparator in [compare_graphs, compare_graphs_fast, compare_graphs_pruned]:
            with self.subTest(algorithm=comparator.__name__):
                run(comparator)


if __name__ == "__main__":
    unittest.main()
