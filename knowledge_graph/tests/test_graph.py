#!/usr/bin/env python3
"""Live graph checks beyond the question benchmark, including points and provenance."""

import argparse
import json
from pathlib import Path

from database.client import Database, arguments
from questions.client import equal, sparql

B = Path(__file__).parent
P = "PREFIX m: <https://www.theworldavatar.com/kg/ontomofs/>\n"
checks = [
    (
        "qualified_coordinate_equivalences",
        "SELECT count(*) links FROM mofs_quality.coordinate_equivalences",
        'SELECT (COUNT(DISTINCT ?r) AS ?links) WHERE {?r a m:StructureRelationship;m:linkKind "exact_observed_coordinate_payload"}',
    ),
    (
        "new_mass_unit_points",
        "SELECT point_id,uptake_mmol_g uptake FROM mofs_qa.points WHERE isotherm_id=960365 AND point_index<3",
        'SELECT ?point_id ?uptake WHERE {?p a m:AdsorptionPoint;m:pointOf <https://www.theworldavatar.com/kg/ontomofs/isotherm/960365>;m:pointId ?point_id;m:uptakeMmolG ?uptake. FILTER(?point_id IN ("960365:0:0","960365:1:0","960365:2:0"))}',
    ),
    (
        "arc_repeat_parent_positive_control",
        "SELECT 1::bigint included",
        'SELECT (COUNT(DISTINCT ?o) AS ?included) WHERE {?r a m:SourceRecord;m:source "arc";m:nativeKey "DB0-m3_o12_o22_f0_pcu.sym.90_repeat". ?o a m:Observation;m:reportedBy ?r;m:scenario "arc_CO2_N2_post_comb_vsa_adsorption";m:mixture true;m:totalPressurePa ?total;m:pressurePa ?partial;m:pressureRole "component_partial". FILTER(?total=90000 && ?partial=15000)}',
    ),
    (
        "nist_co2_positive_control",
        "SELECT count(*) curves FROM mofs_qa.curves WHERE source='nist' AND gas='CO2'",
        'SELECT (COUNT(DISTINCT ?c) AS ?curves) WHERE {?c a m:Isotherm;m:source "nist";m:gas "CO2"}',
    ),
    (
        "mof5_co2_positive_control",
        "SELECT 209::bigint curves",
        'SELECT (COUNT(DISTINCT ?c) AS ?curves) WHERE {?m m:alias ?name. FILTER(?name IN ("mof-5","irmof-1")) ?c a m:Isotherm;m:associatedFramework ?m;m:source "nist";m:gas "CO2"}',
    ),
    (
        "core_diameters_recovered",
        "SELECT 25130::bigint observations",
        'SELECT (COUNT(DISTINCT ?o) AS ?observations) WHERE {?o a m:Observation;m:source "core2025";m:property ?p. FILTER(?p IN ("pore_limiting_diameter","largest_cavity_diameter"))}',
    ),
    (
        "recovered_native_units",
        "SELECT property,unit,count(*) observations FROM mofs_qa.observations WHERE evidence_kind='provider_calculated' AND source='csd' GROUP BY property,unit",
        'SELECT ?property ?unit (COUNT(DISTINCT ?o) AS ?observations) WHERE {?o a m:Observation;m:source "csd";m:evidenceKind "provider_calculated";m:property ?property;m:unitSymbol ?unit} GROUP BY ?property ?unit',
    ),
    (
        "sanitization_failures_searchable",
        "SELECT namespace,count(*) assertions FROM mofs_qa.chemistry WHERE origin='computed' AND sanitizes=false GROUP BY namespace",
        'SELECT ?namespace (COUNT(DISTINCT ?c) AS ?assertions) WHERE {?c a m:ChemicalAssertion;m:assertionOrigin "computed";m:rdkitSanitizes false;m:namespace ?namespace} GROUP BY ?namespace',
    ),
    (
        "computed_fragment_parent",
        "SELECT count(*) assertions FROM mofs_qa.chemistry WHERE origin='computed' AND representation_id IS NOT NULL",
        'SELECT (COUNT(DISTINCT ?c) AS ?assertions) WHERE {?c a m:ChemicalAssertion;m:assertionOrigin "computed";m:fragmentOfRepresentation ?r}',
    ),
    (
        "no_invented_csd_source_row",
        "SELECT count(*) assertions FROM mofs_qa.observations WHERE evidence_kind='provider_calculated' AND source='csd' AND entity_id IS NOT NULL",
        'SELECT (COUNT(DISTINCT ?o) AS ?assertions) WHERE {?o a m:Observation;m:source "csd";m:evidenceKind "provider_calculated";m:reportedBy ?r}',
    ),
    (
        "recovered_method_and_release",
        "SELECT count(*) observations FROM mofs_qa.recovered_observations WHERE method IS NOT NULL",
        "SELECT (COUNT(DISTINCT ?o) AS ?observations) WHERE {?o a m:Observation;m:fromRelease <https://www.theworldavatar.com/kg/ontomofs/release/csd-recovery-20261029>;m:usedMethod ?method}",
    ),
    (
        "arc_scope",
        "SELECT count(*) entries FROM mofs_qa.entries WHERE arc_provider_collection_member",
        "SELECT (COUNT(DISTINCT ?r) AS ?entries) WHERE {?r a m:SourceRecord;m:providerCollectionMember true}",
    ),
    (
        "mixed_provenance",
        "SELECT count(*) frameworks FROM mofs_qa.frameworks WHERE experimental_evidence AND hypothetical_evidence",
        "SELECT (COUNT(DISTINCT ?m) AS ?frameworks) WHERE {?m a m:Framework;m:experimentalEvidence true;m:hypotheticalEvidence true}",
    ),
    (
        "ambiguous_name",
        "SELECT count(DISTINCT framework_id) frameworks FROM mofs_qa.names WHERE alias='zif-8'",
        'SELECT (COUNT(DISTINCT ?m) AS ?frameworks) WHERE {?m m:alias "zif-8"}',
    ),
    (
        "points",
        "SELECT point_id,pressure_pa pressure,uptake_mmol_g uptake FROM mofs_qa.points WHERE isotherm_id=1 ORDER BY point_id",
        "SELECT ?point_id ?pressure ?uptake WHERE {?p a m:AdsorptionPoint;m:pointId ?point_id;m:pointOf <https://www.theworldavatar.com/kg/ontomofs/isotherm/1>. OPTIONAL {?p m:pressurePa ?pressure} OPTIONAL {?p m:uptakeMmolG ?uptake}}",
    ),
    (
        "source_snapshots",
        "SELECT count(*) releases FROM mofs_qa.source_releases",
        "SELECT (COUNT(DISTINCT ?r) AS ?releases) WHERE {?r a m:SourceRelease}",
    ),
    (
        "no_same_as",
        "SELECT 0::bigint links",
        "SELECT (COUNT(*) AS ?links) WHERE {?a <http://www.w3.org/2002/07/owl#sameAs> ?b}",
    ),
]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    arguments(p)
    p.add_argument("--endpoint", default="http://127.0.0.1:18080/sparql")
    p.add_argument(
        "--out", type=Path, default=B.parent / "results/current/graph_checks.json"
    )
    a = p.parse_args()
    d = Database(a)
    out = []
    excluded = d.rows(
        "SELECT observation_id FROM mofs_clean.observation_decisions WHERE action='exclude' ORDER BY observation_id LIMIT 3"
    )
    if len(excluded) != 3:
        raise RuntimeError("Missing known exclusion fixtures")
    iris = " ".join(
        "<https://www.theworldavatar.com/kg/ontomofs/observation/"
        + str(r["observation_id"])
        + ">"
        for r in excluded
    )
    current = checks + [
        (
            "excluded_observations_not_resurrected",
            "SELECT 0::bigint observations",
            "SELECT (COUNT(DISTINCT ?o) AS ?observations) WHERE {VALUES ?o {"
            + iris
            + "} ?o a m:Observation}",
        )
    ]
    samples = d.rows(
        "SELECT assertion_id FROM mofs_recovered.pore_observations ORDER BY assertion_id LIMIT 3"
    )
    if len(samples) != 3:
        raise RuntimeError("Missing recovered key fixtures")
    keys = ",".join("'" + r["assertion_id"] + "'" for r in samples)
    recovered_iris = " ".join(
        "<https://www.theworldavatar.com/kg/ontomofs/recoveredObservation/"
        + r["assertion_id"]
        + ">"
        for r in samples
    )
    current.append(
        (
            "recovered_keys_match_sql",
            "SELECT observation_id observation_key FROM mofs_qa.observations WHERE observation_id IN (SELECT 'recovered:'||assertion_id FROM mofs_recovered.pore_observations WHERE assertion_id IN ("
            + keys
            + "))",
            "SELECT ?observation_key WHERE {VALUES ?o {"
            + recovered_iris
            + "} ?o m:observationKey ?observation_key}",
        )
    )
    for name, sql, rq in current:
        left = d.rows(sql)
        right = sparql(a.endpoint, P + rq)
        ok = equal(left, right)
        out.append({"check": name, "passed": ok, "sql": left, "sparql": right})
        print(name, ok, flush=True)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(out, indent=2) + "\n")
    if not all(r["passed"] for r in out):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
