"""Test source lineage, property meaning and directed candidate resolution."""

import gzip
import io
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
sys.path[:0] = [str(BASE / "2_Interpretation"), str(BASE / "3_Analysis_and_Linking")]
from interpretation.common import result
from interpretation.datasets.core2025 import rules as core2025
from interpretation.evidence import Evidence
from interpretation.registry import resolve
from linking import source_relations
from linking.candidates import candidate_key


def interpret(source, fields, locator="sample.csv"):
    """Run the registered source module with a representative extraction context."""
    return resolve(source)[1].interpret(fields, {"role": "primary", "locator": locator})


class SourceInterpretationTests(unittest.TestCase):
    """Exercise meaningful positive cases, conflicts and unsafe false matches."""

    def test_every_source_has_a_module(self):
        """All thirteen sources have explicit, independently versioned rules."""
        for source in [
            "arc",
            "bio",
            "boyd",
            "core2019",
            "core2025",
            "csd",
            "mofsimplify",
            "mofxdb",
            "nist",
            "park",
            "qmof",
            "synmof",
            "ws24",
        ]:
            self.assertTrue(
                resolve(source)[1].source.__name__.endswith("." + source + ".rules")
            )

    def test_arc_db0_is_ancestry_not_an_exact_parent(self):
        """Retain full functionalization and representation suffixes."""
        out = interpret(
            "arc", {"filename": "DB0-m9_o14_o17_f0_sra.sym.43_repeat.cif", "DB_num": 0}
        )
        ancestry, variant = out["relationships"]
        self.assertEqual(ancestry["target"]["scheme"], "collection")
        self.assertEqual(ancestry["context"]["exact_parent"], "unresolved")
        self.assertEqual(variant["target"]["value"], "DB0-m9_o14_o17_f0_sra.sym.43")
        self.assertFalse(variant["automatic_merge"])

    def test_arc_origin_conflict_withholds_parent(self):
        """A contradicting metadata origin must not be silently overruled."""
        out = interpret("arc", {"filename": "DB0-m1_o1_f0_pcu", "DB_num": 5})
        self.assertFalse(out["relationships"])
        self.assertIn("origin_prefix_metadata_conflict", out["issues"])

    def test_arc_conditions_preserve_component_pressure(self):
        """Interpret mixture composition using the actual row, not rounded SI values."""
        out = interpret(
            "arc",
            {
                "filename": "x",
                "T/K": 298,
                "p/bar": 0.85,
                "p(g0)": 0.15,
                "p(g1)": 0.85,
                "mmol/g": 2,
            },
            "post_comb_vsa-N2.csv",
        )
        ctx = out["observations"][0]["context"]
        self.assertEqual(ctx["gas"], "N2")
        self.assertEqual(ctx["total_pressure_Pa"], 100000)
        self.assertEqual(ctx["component_pressure_Pa"], 85000)
        self.assertEqual(ctx["charge_model"], "REPEAT")

    def test_boyd_failure_marker_is_conditional(self):
        """363 is withheld only for the audited field and matching failure flag."""
        field = "excess_CO2_uptake_P0.15bar_T298K [mmol/g]"
        for flag, expected in [(-1, None), (0.5, 363)]:
            out = interpret("boyd", {field: 363, "void_fraction": flag})
            obs = next(x for x in out["observations"] if x["field"] == field)
            self.assertEqual(obs["value"], expected)
            self.assertEqual(obs["context"]["basis"], "excess")

    def test_boyd_binary_repeat_context(self):
        """Charge model, pressure role and gas survive the column interpretation."""
        out = interpret(
            "boyd", {"CO2_binary_uptake_REPEAT_chg_P0.15bar_T298K [mmol/g]": 1}
        )
        ctx = out["observations"][0]["context"]
        self.assertEqual(ctx["charge_model"], "REPEAT")
        self.assertEqual(ctx["pressure_role"], "component_partial")

    def test_core_provider_mapping_is_not_a_self_identifier(self):
        """Alternative CSD targets remain distinct claims, including suffixes."""
        out = interpret(
            "core2019",
            {"filename": "paper_clean", "Possible_List_CSD_of_CoRE": "ABCDEF ABCDEF01"},
        )
        self.assertEqual(
            [r["target"]["value"] for r in out["relationships"]], ["ABCDEF", "ABCDEF01"]
        )
        self.assertFalse(any(i["scheme"] == "csd_refcode" for i in out["identifiers"]))

    def test_core_topology_retains_method_parameters(self):
        """Topology labels cannot lose the cutoff used to compute them."""
        out = interpret(
            "core2019",
            {"filename": "ABCDEF", "topology": "pcu", "ring_cutoff": 12},
            "topologies_individual_with_domains.tsv",
        )
        topo = next(x for x in out["labels"] if x["property"] == "topology")
        self.assertEqual(topo["context"]["ring_cutoff"], 12)

    def test_core2025_diameters_are_not_swapped(self):
        """Keep supported diameter labels; withhold contradictory ordering."""
        out = interpret("core2025", {"Zeopp": {"LCD": 10, "PLD": 4, "LFPD": 8}})
        self.assertEqual([o["value"] for o in out["observations"]], [10, 4, 8])
        out = interpret("core2025", {"Zeopp": {"LCD": 4, "PLD": 10, "LFPD": 8}})
        self.assertTrue(all(o["value"] is None for o in out["observations"]))

    def test_core2025_area_needs_independent_geometry(self):
        """Reversal requires both dimensions and agreement with coordinate density."""
        self.assertEqual(
            core2025.area_mapping(100, 1000, 500, 1000, 2, 2), "reversed_consistent"
        )
        self.assertEqual(
            core2025.area_mapping(100, 1000, 500, 1000, 2, None), "unresolved"
        )
        self.assertEqual(
            core2025.area_mapping(100, 1000, 500, 1000, 2, 3), "unresolved"
        )
        out = interpret("core2025", {"Zeopp": {"GSA": 1000, "VSA": 500}})
        self.assertTrue(
            all(
                o["status"] == "requires_coordinate_area_check"
                for o in out["observations"]
            )
        )

    def test_mofsimplify_volume_is_not_density(self):
        """Two independent dimensional ratios identify the wrong meaning."""
        out = interpret(
            "mofsimplify",
            {
                "rho (g/cm^3)": 1000,
                "POAV (Å^3)": 500,
                "POAV_vol_frac": 0.5,
                "VSA (m^2/cm^3)": 200,
                "GSA (m^2/g)": 100,
                "CoRE_name": "ABCDEF_clean",
            },
        )
        self.assertEqual(
            out["observations"][0]["status"], "density_field_contains_volume_evidence"
        )
        self.assertEqual(out["relationships"][0]["target"]["value"], "ABCDEF_clean")

    def test_qmof_boyd_candidate_and_fragments(self):
        """Interpret filename prefixes without validating node chemistry."""
        out = interpret(
            "qmof",
            {
                "name": "boydwoo_str_m1_o10_o10_pcu_sym_11",
                "qmof_id": "qmof-123",
                "info": {
                    "source": "BoydWoo",
                    "synthesized": False,
                    "mofid": {"smiles_nodes": ["[Zn]"]},
                },
            },
        )
        parent = next(
            r
            for r in out["relationships"]
            if r["relation"] == "reported_calculation_source"
        )
        self.assertEqual(parent["target"]["dataset"], "boyd")
        self.assertEqual(parent["target"]["value"], "str_m1_o10_o10_pcu_sym.11")
        fragment = next(
            x for x in out["labels"] if x["property"] == "chemical_fragment"
        )
        self.assertFalse(fragment["context"]["rdkit_required"])

    def test_ws24_template_does_not_inherit_parent_refcode(self):
        """Metal substitution produces a template edge, not chemical identity."""
        out = interpret(
            "ws24",
            {
                "Filename": "Co-DMOF",
                "Source": "We changed the metal in Zn-DMOF-option2.cif",
            },
        )
        self.assertEqual(out["relationships"][0]["relation"], "metal_substituted_from")
        self.assertFalse(any(i["scheme"] == "csd_refcode" for i in out["identifiers"]))
        out = interpret(
            "ws24",
            {
                "Source": (
                    "Constructed with pormake, using SBU node "
                    "from UiO-66.cif and fcu topology"
                )
            },
        )
        self.assertEqual(
            out["relationships"][0]["relation"], "constructed_using_template"
        )

    def test_ws24_explicit_deposit_and_no_bare_number_guess(self):
        """Only marked deposition identifiers count as deposit claims."""
        out = interpret("ws24", {"Source": "CCDC 659025; sample 123456; COD 1234567"})
        self.assertEqual(
            {i["value"] for i in out["identifiers"]}, {"659025", "1234567"}
        )

    def test_mofxdb_core2014_is_not_core2019(self):
        """An unavailable source version must not be silently replaced by another."""
        out = interpret("mofxdb", {"database": "CoREMOF 2014", "name": "ABCDEF_clean"})
        self.assertEqual(out["relationships"][0]["target"]["dataset"], "core2014")

    def test_nist_measurement_context_and_unknown_units(self):
        """Keep species, pressure, adsorbent and unresolved sample identity together."""
        fields = {
            "adsorbent": {"hashkey": "NIST-1", "name": "HKUST-1"},
            "DOI": "10.1234/test",
            "adsorptionUnits": "mmol/g",
            "pressureUnits": "bar",
            "temperature": 298,
            "isotherm_data": [
                {"pressure": 2, "species_data": [{"InChIKey": "gas", "adsorption": 3}]}
            ],
        }
        out = interpret("nist", fields)
        obs = out["observations"][0]
        self.assertEqual(obs["context"]["pressure_Pa"], 200000)
        self.assertEqual(obs["context"]["sample_identity"], "unresolved")
        fields["adsorptionUnits"] = "cm3(STP)/g"
        self.assertIsNone(interpret("nist", fields)["observations"][0]["value"])
        self.assertFalse(any(i["scheme"] == "csd_refcode" for i in out["identifiers"]))

    def test_park_operation_temperature_is_not_global(self):
        """Keep operation conditions and precursor formulae scoped."""
        out = interpret(
            "park",
            {
                "M_precursor": [{"formula": "ZnCl2"}],
                "operation": [
                    {
                        "name": "dry",
                        "condition": [
                            {"Property": "Temperature", "Value": 80, "Unit": "°C"}
                        ],
                    }
                ],
            },
        )
        self.assertEqual(out["observations"][0]["context"]["operation_name"], "dry")
        self.assertFalse(
            any(i["scheme"] == "formula_literal" for i in out["identifiers"])
        )

    def test_component_toxicity_is_not_a_mof_property(self):
        """A toxicity training row has no implicit framework subject."""
        out = interpret("bio", {"Canonical SMILES": "CC", "Toxicity Value": 5})
        self.assertEqual(out["record_type"], "component_property_record")
        self.assertFalse(out["labels"][0]["context"]["transferable_to_framework"])

    def test_directed_linking_does_not_make_target_a_self_alias(self):
        """Resolve templates separately from identity candidates."""
        with tempfile.TemporaryDirectory() as directory:
            p = Path(directory)
            with (p / "index").open("w") as stream:
                key = candidate_key(
                    {"scheme": "source_name", "value": "parent"}, "ws24"
                )
                source_relations.declaration(
                    stream, key, "ws24", "structure-1", "structure", {}
                )
                row = {
                    "dataset": "ws24",
                    "record_id": "record-2",
                    "source": {"content_sha256": "abc"},
                }
                claim = {
                    "relation": "metal_substituted_from",
                    "target": {"scheme": "source_name", "value": "parent"},
                }
                source_relations.proposal(stream, io.StringIO(), row, claim, key)
            source_relations.resolve(p / "index", p / "out.gz")
            with gzip.open(p / "out.gz", "rt") as f:
                pair = json.loads(next(f))
            self.assertEqual(pair["targets"][0]["id"], "structure-1")
            self.assertFalse(pair["automatic_merge"])
            self.assertFalse(pair["property_transfer"])

    def test_qmof_nested_archive_roles(self):
        """Nested ZIP separators must not hide relaxed/unrelaxed structure roles."""
        for folder, name, scheme in (
            ("relaxed", "qmof-123abc", "qmof_id"),
            ("unrelaxed", "ABCDEF_FSR", "source_name"),
        ):
            event = {
                "locator": (
                    f"qmof.zip!db/{folder}_structures.zip!"
                    f"{folder}_structures/{name}.cif"
                )
            }
            claims = resolve("qmof")[1].structure_claims(event)
            self.assertEqual(claims[0]["scheme"], scheme)
            self.assertEqual(claims[0]["representation_role"], folder)

    def test_core_topology_cif_extension_matches_structure_stem(self):
        """Preserve preparation and accession suffixes when stripping CIF extensions."""
        out = interpret(
            "core2019",
            {"filename": "ABCDEF01_clean.cif", "topology": "pcu"},
            "topologies_individual_with_domains.tsv",
        )
        self.assertEqual(out["relationships"][0]["target"]["value"], "ABCDEF01_clean")
        name = next(i for i in out["identifiers"] if i["scheme"] == "source_name")
        self.assertEqual(name["value"], "ABCDEF01_clean")
        self.assertEqual(name["raw_value"], "ABCDEF01_clean.cif")

    def test_target_dataset_is_respected_for_shared_refcodes(self):
        """An explicit CSD parent must not resolve to a QMOF alias of that refcode."""
        with tempfile.TemporaryDirectory() as directory:
            p = Path(directory)
            key = ("csd_refcode", "ABCDEF")
            with (p / "index").open("w") as stream:
                for dataset in ("csd", "qmof"):
                    source_relations.declaration(
                        stream, key, dataset, dataset + "-1", "record", {}
                    )
                row = dict(dataset="core2019", record_id="core-1", source={})
                claim = dict(
                    relation="provider_csd_mapping",
                    target=dict(dataset="csd", scheme="csd_refcode", value="ABCDEF"),
                )
                source_relations.proposal(stream, io.StringIO(), row, claim, key)
            source_relations.resolve(p / "index", p / "out.gz")
            with gzip.open(p / "out.gz", "rt") as stream:
                row = json.loads(next(stream))
            self.assertEqual([x["dataset"] for x in row["targets"]], ["csd"])

    def test_publication_evidence_requires_exact_record(self):
        """Publication candidates carry citations and cannot attach to changed rows."""
        with tempfile.TemporaryDirectory() as directory:
            p = Path(directory) / "evidence.jsonl"
            row = dict(
                dataset="park",
                version="v1",
                record_id="r1",
                content_sha256="abc",
                scope="publication",
                citation="10.1234/x Table S1",
                excerpt="CCDC 1480085",
                product_label=None,
                target={"scheme": "ccdc_deposition", "value": "1480085"},
            )
            p.write_text(json.dumps(row) + "\n")
            evidence = Evidence(p, {"dataset": "park", "version": "v1"})
            out = result()
            evidence.apply(out, {"record_id": "r1", "content_sha256": "abc"})
            self.assertEqual(
                out["relationships"][0]["relation"], "publication_reports_deposition"
            )
            self.assertFalse(out["identifiers"])
            self.assertEqual(evidence.finish()["records"], 1)
            with self.assertRaisesRegex(ValueError, "content mismatch"):
                evidence.apply(
                    result(), {"record_id": "r1", "content_sha256": "changed"}
                )


if __name__ == "__main__":
    unittest.main()
