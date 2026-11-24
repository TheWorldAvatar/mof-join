"""Exercise Framework schema cardinality and rejection rules on isolated databases."""

import argparse
import copy
import gzip
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from loaders.network import run
from support.postgres import Postgres
from support.project import digest, write_json
from validation.network import compare


def bundle(output, invalid=None):
    """Include multiply linked, unlinked and structure-specific observations."""
    output.mkdir(parents=True)
    entities = []
    for key, kind, payload in [
        (
            "f1",
            "framework",
            dict(framework_id=1, grouping_key="first", representations=1),
        ),
        (
            "f2",
            "framework",
            dict(framework_id=2, grouping_key="second", representations=1),
        ),
        ("s1", "structure", {}),
        ("s2", "structure", {}),
        ("unassigned", "structure", {}),
        ("r1", "record", dict(record_type="procedure", raw_source={"value": 4})),
        ("r2", "record", dict(record_type="adsorption_curve", raw_source={"value": 7})),
    ]:
        entities.append(
            dict(
                id=key,
                kind=kind,
                payload=payload,
                dataset="test",
                version="1",
                source_id=key,
            )
        )
    links = []
    for key, source, target, relation in [
        ("l1", "s1", "f1", "representation_of"),
        ("l2", "s2", "f2", "representation_of"),
        ("l3", "r1", "f1", "assigned_to_framework"),
        ("l4", "r1", "f1", "assigned_to_framework"),
        ("l5", "r1", "f2", "assigned_to_framework"),
    ]:
        links.append(
            dict(
                id=key,
                source=source,
                target=target,
                relation=relation,
                status="accepted",
                evidence={"scope": "test", "reason": key},
                property_transfer=False,
            )
        )
    if invalid == "duplicate_framework_id":
        entities[1]["payload"]["framework_id"] = 1
    elif invalid == "two_groups_for_representation":
        row = dict(links[0])
        row.update(id="l6", target="f2")
        links.append(row)
    elif invalid == "wrong_endpoint_type":
        links[0]["source"] = "r1"
    elif invalid == "dangling_subject":
        links[0]["source"] = "absent"
    observations = [
        dict(
            id=f"o{i}",
            subject=subject,
            payload=dict(
                property="test_property",
                value=value,
                unit="test",
                context={"method": "test", "temperature_K": 300},
            ),
            assignment_scope="source_record",
            status="interpreted",
        )
        for i, (subject, value) in enumerate([("r1", 4), ("r2", 7), ("s1", 9)])
    ]
    tables = {}
    for name, rows in dict(
        entities=entities, links=links, observations=observations
    ).items():
        path = output / (name + ".jsonl.gz")
        with gzip.open(path, "wt") as stream:
            for row in rows:
                stream.write(json.dumps(row) + "\n")
        tables[name] = dict(file=path.name, rows=len(rows), sha256=digest(path))
    write_json(
        output / "manifest.json",
        dict(schema_version=1, status="complete", framework_grouping={}, tables=tables),
    )
    return output


def main():
    """Use two explicitly named test databases; never alter an existing network."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dbname", required=True)
    parser.add_argument("--rejection-db", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--psql", default="psql")
    args = parser.parse_args()
    args.service = args.host = args.port = args.username = None
    pg = Postgres(args)
    other = copy.copy(args)
    other.dbname = args.rejection_db
    rejection = Postgres(other)
    for db in (pg, rejection):
        if db.query("SELECT to_regnamespace('mofs_network') IS NULL") != "t":
            raise ValueError("Only empty test databases may be used")
    run(pg, bundle(args.output / "valid"), args.output / "loaded")
    checks = {
        "three_observations": pg.query("SELECT count(*) FROM mofs.observations") == "3",
        "three_associations": pg.query(
            "SELECT count(*) FROM mofs.observation_framework_links"
        )
        == "3",
        "ambiguous_preserved": pg.query(
            "SELECT framework_id IS NULL AND framework_count=2 "
            "FROM mofs.observations WHERE observation_id='o0'"
        )
        == "t",
        "unlinked_preserved": pg.query(
            "SELECT framework_count=0 AND value=7 FROM mofs.observations "
            "WHERE observation_id='o1'"
        )
        == "t",
        "structure_assignment": pg.query(
            "SELECT framework_id=1 FROM mofs.observations WHERE observation_id='o2'"
        )
        == "t",
        "all_structures": pg.query("SELECT count(*) FROM mofs.representations") == "3",
        "one_procedure": pg.query("SELECT count(*) FROM mofs.procedures") == "1",
        "one_curve": pg.query("SELECT count(*) FROM mofs.isotherms") == "1",
        "coverage": pg.query(
            "SELECT records=2 AND assigned_records=1 AND frameworks=2 "
            "FROM mofs.coverage"
        )
        == "t",
        "both_evidence_edges": pg.query(
            "SELECT cardinality(evidence_link_ids)=2 FROM mofs.subject_framework_links "
            "WHERE subject_id='r1' AND framework_id=1"
        )
        == "t",
    }
    for kind in (
        "duplicate_framework_id",
        "two_groups_for_representation",
        "wrong_endpoint_type",
        "dangling_subject",
    ):
        try:
            run(
                rejection,
                bundle(args.output / kind, kind),
                args.output / (kind + "_load"),
            )
        except RuntimeError:
            checks[kind] = (
                rejection.query("SELECT to_regnamespace('mofs_network') IS NULL") == "t"
            )
        else:
            checks[kind] = False
    run(rejection, args.output / "valid", args.output / "comparison_reference")
    checks["identical_database"] = compare(
        pg, rejection, args.output / "comparison_equal.json"
    )["identical"]
    rejection.query(
        "UPDATE mofs_network.observations "
        "SET payload=jsonb_set(payload,'{context,temperature_K}','301') "
        "WHERE id='o0'"
    )
    try:
        compare(pg, rejection, args.output / "comparison_changed_context.json")
    except ValueError:
        checks["changed_context_detected"] = True
    else:
        checks["changed_context_detected"] = False
    report = dict(passed=all(checks.values()), checks=checks)
    write_json(args.output / "validation.json", report)
    print(json.dumps(report, indent=2))
    if not report["passed"]:
        raise ValueError("Schema test failed")


if __name__ == "__main__":
    main()
