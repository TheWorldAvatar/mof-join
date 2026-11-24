"""Distinguish redundant periodic images from genuinely conflicting atom sites."""

import json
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
sys.path.insert(0, str(BASE / "3_Analysis_and_Linking"))
from geometry.fast_coordinates import fingerprint
from test_network import CIF


class CIFNormalizationTests(unittest.TestCase):
    def test_multiword_audit_repair_does_not_repair_coordinate_errors(self):
        source = CIF.format(a=10, b=11, c=12)
        source = source.replace(
            "data_example", "data_example\n_audit_creation_method fapswitch 2.2"
        )
        # Insert after whichever data block name the fixture uses.
        if "fapswitch" not in source:
            lines = source.splitlines()
            lines.insert(1, "_audit_creation_method fapswitch 2.2")
            source = "\n".join(lines) + "\n"
        result = fingerprint(source.encode())
        self.assertEqual(result["status"], "ordered_expanded")
        self.assertEqual(
            result["parser_repairs"], ["quoted_multiword_audit_creation_method"]
        )
        broken = source.replace(
            "fapswitch 2.2", "fapswitch 2.2\n_cell_invalid unquoted broken content"
        )
        self.assertEqual(fingerprint(broken.encode())["status"], "parse_error")

    def test_symmetry_and_translated_images_are_not_extra_atoms(self):
        source = """data_sites
_cell_length_a 10
_cell_length_b 11
_cell_length_c 12
_cell_angle_alpha 90
_cell_angle_beta 90
_cell_angle_gamma 90
_symmetry_space_group_name_H-M 'P -1'
loop_
_space_group_symop_operation_xyz
'x,y,z'
'-x,-y,-z'
loop_
_atom_site_label
_atom_site_type_symbol
_atom_site_fract_x
_atom_site_fract_y
_atom_site_fract_z
_atom_site_occupancy
C1 C 0.1 0.2 0.3 1
C1A C -0.1 -0.2 -0.3 1
C1B C 1.1 0.2 0.3 1
Zn1 Zn 0 0 0 1
"""
        result = fingerprint(source.encode())
        self.assertEqual(result["status"], "ordered_expanded")
        self.assertEqual(json.loads(result["composition"]), {"C": 2, "Zn": 1})
        self.assertGreater(result["collapsed_periodic_images"], 0)
        duplicate = source + "C2 C 0.1 0.2 0.3 1\n"
        self.assertEqual(
            fingerprint(duplicate.encode())["status"],
            "duplicate_unwrapped_source_sites",
        )
        conflict = source.replace("C1A C", "C1A N")
        self.assertEqual(
            fingerprint(conflict.encode())["status"],
            "conflicting_periodic_site_species",
        )
        disorder = source.replace("C1A C -0.1 -0.2 -0.3 1", "C1A C -0.1 -0.2 -0.3 0.5")
        self.assertEqual(
            fingerprint(disorder.encode())["status"], "disorder_or_partial_occupancy"
        )
