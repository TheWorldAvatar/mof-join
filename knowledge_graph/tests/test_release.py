#!/usr/bin/env python3
"""Check retained-record coverage and graph visibility independently of query parity."""

import argparse
import json
from pathlib import Path

from database.client import Database, arguments
from questions.client import equal, sparql

PREFIX = "PREFIX m: <https://www.theworldavatar.com/kg/ontomofs/>\n"
CHECKS = [
    (
        "synmof_variants",
        "SELECT variant,count(*) n FROM mofs_release.synmof_conditions GROUP BY variant",
        "SELECT variant,count(*) n FROM mofs_qa.procedure_variants GROUP BY variant",
        'SELECT ?variant (COUNT(DISTINCT ?p) AS ?n) WHERE {?p a m:SynthesisProcedure;m:source "synmof";m:sourceVariant ?variant} GROUP BY ?variant',
    ),
    (
        "park_retention",
        "SELECT count(*) n FROM mofs_release.park_procedures",
        "SELECT count(*) n FROM mofs_qa.procedures WHERE source='park'",
        'SELECT (COUNT(DISTINCT ?p) AS ?n) WHERE {?p a m:SynthesisProcedure;m:source "park"}',
    ),
    (
        "synmof_retention",
        "SELECT count(*) n FROM mofs_release.synmof_conditions",
        "SELECT count(*) n FROM mofs_qa.procedures WHERE source='synmof'",
        'SELECT (COUNT(DISTINCT ?p) AS ?n) WHERE {?p a m:SynthesisProcedure;m:source "synmof"}',
    ),
    (
        "nist_retention",
        "SELECT count(*) n FROM mofs_release.nist_curves",
        "SELECT count(*) n FROM mofs_qa.curves WHERE source='nist'",
        'SELECT (COUNT(DISTINCT ?c) AS ?n) WHERE {?c a m:Isotherm;m:source "nist"}',
    ),
    (
        "corrected_framework_groups",
        "SELECT count(*) n FROM mofs_release.frameworks",
        "SELECT count(*) n FROM mofs_qa.framework_summary",
        "SELECT (COUNT(DISTINCT ?m) AS ?n) WHERE {?m a m:Framework}",
    ),
    (
        "park_unlinked_visible",
        None,
        "SELECT count(*) n FROM mofs_qa.procedures p WHERE source='park' AND NOT EXISTS (SELECT 1 FROM mofs_qa.procedure_links l WHERE l.procedure_id=p.record_id)",
        'SELECT (COUNT(DISTINCT ?p) AS ?n) WHERE {?p a m:SynthesisProcedure;m:source "park". FILTER NOT EXISTS {?p m:associatedFramework ?m}}',
    ),
    (
        "nist_unlinked_visible",
        None,
        "SELECT count(*) n FROM mofs_qa.curves c WHERE source='nist' AND NOT EXISTS (SELECT 1 FROM mofs_qa.curve_links l WHERE l.isotherm_id=c.id)",
        'SELECT (COUNT(DISTINCT ?c) AS ?n) WHERE {?c a m:Isotherm;m:source "nist". FILTER NOT EXISTS {?c m:associatedFramework ?m}}',
    ),
    (
        "plain_uio66",
        "SELECT count(*) n FROM mofs_release.nist_curves WHERE lower(adsorbent_name)='uio-66'",
        "SELECT count(*) n FROM mofs_qa.curves WHERE source='nist' AND lower(adsorbent_name)='uio-66'",
        'SELECT (COUNT(DISTINCT ?c) AS ?n) WHERE {?c a m:Isotherm;m:source "nist";m:adsorbentName "UiO-66"}',
    ),
    (
        "low_confidence_preserved",
        "SELECT count(*) n FROM mofs_reported.links WHERE confidence='low'",
        "SELECT count(*) n FROM mofs_qa.reference_claims WHERE confidence='low'",
        'SELECT (COUNT(DISTINCT ?c) AS ?n) WHERE {?c a m:ReferenceClaim;m:confidence "low"}',
    ),
]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    arguments(parser)
    parser.add_argument("--endpoint")
    parser.add_argument(
        "--out", type=Path, default=Path("results/current/release_checks.json")
    )
    args = parser.parse_args()
    db = Database(args)
    results = []
    for name, expected_sql, sql, rq in CHECKS:
        actual = db.rows(sql)
        expected = db.rows(expected_sql) if expected_sql else actual
        graph = sparql(args.endpoint, PREFIX + rq) if args.endpoint else None
        passed = equal(expected, actual) and (graph is None or equal(actual, graph))
        results.append(
            dict(check=name, passed=passed, release=expected, sql=actual, sparql=graph)
        )
        print(name, passed, actual, flush=True)
    for source, subject, qa_table, link_table, key in (
        ("nist", "nist_curves", "curves", "curve_links", "isotherm_id"),
        ("park", "park_procedures", "procedures", "procedure_links", "procedure_id"),
    ):
        id_column = "id" if source == "nist" else "record_id"
        subject_column = "row_id" if source == "nist" else "product_id"
        missing = db.rows(f"""SELECT count(*) n FROM (
            SELECT c.row_id,f.framework_id FROM mofs_release.{subject} c
            JOIN mofs_release.reference_frameworks f
              ON f.source='{source}' AND f.subject_id=c.{subject_column}
            EXCEPT
            SELECT c.row_id,l.framework_id FROM mofs_qa.{qa_table} c
            JOIN mofs_qa.{link_table} l ON l.{key}=c.{id_column}
            WHERE c.source='{source}'
        ) missing""")
        results.append(
            dict(
                check=source + "_accepted_links_complete",
                passed=missing == [{"n": 0}],
                missing=missing,
            )
        )
        print(source + "_accepted_links_complete", missing, flush=True)
    points = db.rows("""SELECT
        (SELECT count(*) FROM mofs_qa.additional_points WHERE component_index=0) actual,
        (SELECT sum(n.point_count) FROM mofs_release.nist_curves n
          JOIN mofs_qa.curves c ON c.source='nist' AND c.row_id=n.row_id WHERE c.id<0) expected""")
    results.append(
        dict(
            check="new_curve_total_points",
            passed=points[0]["actual"] == points[0]["expected"],
            counts=points,
        )
    )

    # Negative IDs are a deterministic namespace, not probabilistic unchecked keys.
    bad = db.rows("""SELECT count(*) n FROM mofs_qa.procedures
        WHERE record_id<0 AND record_id<>mofs_qa.reported_id(source||':'||row_id)""")
    results.append(dict(check="stable_procedure_ids", passed=bad == [{"n": 0}]))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(results, indent=2) + "\n")
    if not all(r["passed"] for r in results):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
