"""Compare accelerated matching with pymatgen on cell and chemical variants."""

import json
import sys
import unittest
import zlib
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

import numpy as np

BASE = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(BASE / "4_Database"), str(BASE / "3_Analysis_and_Linking")]
from geometry.compare import comparison_metric
from geometry.periodic_graph import structure
from geometry.prepared_matcher import PreparedMatcher, reduced
from test_scientific import payload


def encode_structure(value):
    """Encode a test model using the comparison kernel's coordinate schema."""
    labels = sorted({str(s.specie.symbol) + ":0" for s in value})
    return zlib.compress(
        json.dumps(
            dict(
                cell=list(value.lattice.parameters),
                labels=labels,
                kinds=[labels.index(s.specie.symbol + ":0") for s in value],
                fractional=value.frac_coords.tolist(),
            )
        ).encode()
    )


class PreparedMatcherTests(unittest.TestCase):
    def test_matches_reference_for_cell_and_chemical_variants(self):
        """Cell changes, supercells and atom order must not change acceptance."""
        original = structure(payload())
        translated = original.copy()
        translated.translate_sites(range(len(original)), [0.25, 0.3, 0.1])
        supercell = original.copy()
        supercell.make_supercell([2, 1, 1])
        alternate = original.copy()
        alternate.make_supercell([[0, 1, 0], [0, 0, 1], [1, 0, 0]])
        reordered = original.from_sites(list(reversed(original)))
        displaced = original.copy()
        displaced.translate_sites([0], [0.2, 0, 0])
        variants = [
            translated,
            supercell,
            alternate,
            reordered,
            displaced,
            structure(payload(cell=[10.5, 11.55, 12.6, 90, 90, 90])),
            structure(payload(cell=[15, 11, 12, 75, 90, 90])),
            structure(payload(species=["C:0", "Cu:0"])),
        ]
        policy = json.loads(
            (BASE / "3_Analysis_and_Linking/geometry/comparison.json").read_text()
        )
        before = original.as_dict()
        for variant in variants:
            raw = (encode_structure(original), encode_structure(variant))
            a, b = map(structure, raw)
            for mode in ("strict", "relaxed"):
                with self.subTest(mode=mode, sites=len(b), cell=b.lattice.parameters):
                    expected = comparison_metric(a, b, policy[mode])
                    actual = comparison_metric(a, b, policy[mode], raw)
                    self.assertEqual(expected["match"], actual["match"])
                    for direction in ("forward", "reverse"):
                        if expected[direction] is None:
                            self.assertIsNone(actual[direction])
                        else:
                            np.testing.assert_allclose(
                                expected[direction], actual[direction], atol=1e-8
                            )
        self.assertEqual(original.as_dict(), before)

    def test_cached_reduction_cannot_be_mutated_by_matching(self):
        raw = payload()
        a = structure(raw)
        reduced.cache_clear()
        matcher = PreparedMatcher((raw, raw), (a, a))
        first = matcher._get_reduced_structure(a)
        expected = first.as_dict()
        first.scale_lattice(first.volume * 2)
        first.translate_sites([0], [0.3, 0, 0])
        self.assertEqual(matcher._get_reduced_structure(a).as_dict(), expected)
        self.assertGreater(reduced.cache_info().hits, 0)

    def test_incompatible_lattice_skips_assignment_allocation(self):
        a = structure(payload())
        b = structure(payload(cell=[18, 19, 20, 80, 90, 90]))
        matcher = PreparedMatcher((), (), ltol=0.0001, angle_tol=0.01)
        with patch.object(matcher, "_get_mask", side_effect=AssertionError):
            self.assertIsNone(matcher._strict_match(a, b, 1))


if __name__ == "__main__":
    unittest.main()
