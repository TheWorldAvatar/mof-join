"""Compare replay handoffs with the prior loader on real, bounded source samples.

Requires an isolated test server. Both fixture databases are deliberately incomplete
and never constitute a replacement for a full comparison with Mofs_database_last.
"""

import argparse
import copy
import gzip
import json
import sys
import time
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from interpretation.bundles import read_rows, save
from linking.replay import frozen_rows
from loaders import reference_links, replay, reported
from reconstruction.reviewed import load_arc_corrections
from support.postgres import Postgres
from support.project import BASE
from validation.compare_snapshot import Snapshot, compare, fingerprint


def seed(pg, output):
    """Seed empty release tables with real aliases and reviewed numerical IDs."""
    pg.stream(
        [(BASE / "4_Database/schema/schema.sql").read_bytes()], output / "schema.log"
    )
    evidence = BASE / "4_Database/inputs/evidence"
    corrections = load_arc_corrections()
    ids = {r[k] for r in corrections for k in ("legacy_mof_id", "framework_id")}
    wanted = {r["evidence"]["name"] for r in corrections}
    entries = [
        r
        for r in frozen_rows(evidence / "entries.jsonl.gz")
        if r["source"] == "arc" and r["native_key"] in wanted
    ]
    entity_ids = {r["entity_id"] for r in entries}
    accepted = [
        r
        for r in frozen_rows(evidence / "accepted_entries.jsonl.gz")
        if r["entity_id"] in entity_ids
    ]
    registry = [
        r
        for r in frozen_rows(BASE / "4_Database/inputs/registry/material_ids.jsonl.gz")
        if r["mof_id"] in ids
    ]
    if {r["mof_id"] for r in registry} != ids:
        raise ValueError("Fixture registry lacks a reviewed numerical ID")

    def blocks():
        yield b"BEGIN;\n"
        yield from reported.copy_blocks(
            "mofs.mofs",
            (
                [r["mof_id"], r["material_key"], None, None, None, None, None, None]
                for r in registry
            ),
        )
        yield from reported.copy_blocks(
            "mofs.entries", (list(r.values()) for r in entries)
        )
        yield from reported.copy_blocks(
            "mofs.accepted_entries", (list(r.values()) for r in accepted)
        )
        yield from reported.copy_blocks(
            "mofs.names",
            (list(r.values()) for r in frozen_rows(evidence / "names.jsonl.gz")),
        )
        yield from reported.copy_blocks(
            "mofs.identifiers",
            (list(r.values()) for r in frozen_rows(evidence / "identifiers.jsonl.gz")),
        )
        yield b"COMMIT;\n"

    pg.stream(blocks(), output / "seed.log")


def prior_loader(pg, interpretation, network, output):
    """Run the prior PostgreSQL-dependent route on the exact same sampled records."""
    manifest = json.loads((interpretation / "manifest.json").read_text())
    pg.query((BASE / "4_Database/schema/retained_schema.sql").read_text())
    pg.query("CREATE INDEX records_source_position ON mofs.records(table_id,ordinal)")
    pg.query(
        "CREATE INDEX source_tables_source_locator "
        "ON mofs.source_tables(source,locator)"
    )
    decisions = json.loads(
        (
            BASE / "3_Analysis_and_Linking/reviewed_evidence/records/synmof.json"
        ).read_text()
    )
    for dataset, source in manifest["sources"].items():
        root = interpretation / dataset
        events = output / (dataset + ".jsonl.gz")
        with gzip.open(events, "wt") as handle:
            for row in read_rows(root, source["tables"]):
                handle.write(
                    json.dumps(
                        dict(
                            kind="table",
                            table_id=row[0],
                            artifact=row[2],
                            locator=row[3],
                            headers=row[4],
                            role=row[5],
                        )
                    )
                    + "\n"
                )
            for row in read_rows(root, source["records"]):
                handle.write(
                    json.dumps(
                        dict(
                            kind="record",
                            record_id=row[1],
                            table_id=row[2],
                            ordinal=row[3],
                            locator=row[4],
                            payload=row[5],
                            content_sha256=row[6],
                            blank=row[7],
                        )
                    )
                    + "\n"
                )
        info = dict(source["original_manifest"], rehearsal=True)
        info["counts"] = dict(info["counts"], records=source["records"]["rows"])
        reported.load_source(pg, events, info, output, decisions)
    pg.stream(
        reported.copy_blocks(
            "mofs_reported.csd_models",
            read_rows(interpretation, manifest["csd_models"]),
        ),
        output / "models.log",
    )
    reported.refresh_park(pg, output)
    reference_links.run(pg, output)
    pg.query((BASE / "4_Database/schema/retained_views.sql").read_text())
    pg.query(
        "INSERT INTO mofs_release.build_info VALUES ('release_metadata',"
        '\'{"release":"20261116-retained-records-v1",'
        '"retention_requires_structure":false,"code_sha256":{}}\'::jsonb)'
    )


def check_value_detection(target, reference):
    """Prove a same-count value change is detected, then restore the fixture."""
    row = target.rows("SELECT row_id,product_label FROM mofs_reported.park LIMIT 1")[0]
    key = row["row_id"].replace("'", "''")
    original = (
        "NULL"
        if row["product_label"] is None
        else "'" + row["product_label"].replace("'", "''") + "'"
    )

    def hashes():
        snapshots = [Snapshot(target), Snapshot(reference)]
        try:
            return [
                fingerprint(s, "mofs_reported", "park", revised=True) for s in snapshots
            ]
        finally:
            for snapshot in snapshots:
                snapshot.close()

    try:
        target.query(
            "UPDATE mofs_reported.park SET product_label="
            "coalesce(product_label,'')||'__rehearsal_mutation__' "
            f"WHERE row_id='{key}'"
        )
        a, b = hashes()
        detected = a["rows"] == b["rows"] and a["sha256"] != b["sha256"]
    finally:
        target.query(
            f"UPDATE mofs_reported.park SET product_label={original} "
            f"WHERE row_id='{key}'"
        )
    a, b = hashes()
    restored = (a["rows"], a["sha256"]) == (b["rows"], b["sha256"])
    if not detected or not restored:
        raise AssertionError("Row fingerprint regression failed")
    return dict(same_count_value_change_detected=detected, restored_equal=restored)


def main():
    """Build two small fixture databases, compare all rows, and test failure gates."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--host", required=True)
    parser.add_argument("--port", required=True)
    parser.add_argument("--psql", required=True)
    args = parser.parse_args()
    if not str(args.host).startswith("/tmp/mofs_replay_"):
        parser.error("Use an isolated /tmp/mofs_replay_ socket")
    args.dbname = "postgres"
    args.service = None
    admin = Postgres(args)
    names = ["Mofs_replay_rehearsal", "Mofs_replay_baseline"]
    if (
        admin.query(
            "SELECT count(*) FROM pg_database "
            "WHERE datname IN ('Mofs_replay_rehearsal','Mofs_replay_baseline')"
        )
        != "0"
    ):
        raise ValueError("Fixture databases already exist; never overwritten")
    report = {
        "scope": "bounded real-source rehearsal; not full release equality",
        "started": time.time(),
        "databases": names,
    }
    pgs = []
    for name in names:
        admin.query('CREATE DATABASE "' + name + '"')
        options = copy.copy(args)
        options.dbname = name
        pg = Postgres(options)
        pgs.append(pg)
        seed(pg, args.output / ("seed_" + name))
    network = args.output / "3_Analysis_and_Linking"
    # Guard against accidental fallback to interpretation or scientific calculations.
    with patch(
        "interpretation.reported.typed_row",
        side_effect=AssertionError("Stage 4 interpreted a source"),
    ):
        result = replay.run(pgs[0], network, args.output / "4_Database", rehearsal=True)
    baseline = args.output / "baseline"
    baseline.mkdir()
    prior_loader(pgs[1], args.output / "2_Interpretation", network, baseline)
    report["load"] = result
    report["comparison"] = compare(
        pgs[0], pgs[1], args.output / "comparison.json", workers=2, revised=True
    )
    report["negative_test"] = check_value_detection(pgs[0], pgs[1])
    report["sample_records"] = int(
        pgs[0].query("SELECT count(*) FROM mofs_reported.rows")
    )
    report["reference_links"] = int(
        pgs[0].query("SELECT count(*) FROM mofs_reported.links")
    )
    report["database_bytes"] = int(
        pgs[0].query("SELECT pg_database_size(current_database())")
    )
    report["seconds"] = time.time() - report.pop("started")
    report["passed"] = True
    save(args.output / "rehearsal.json", report)
    print(json.dumps({k: v for k, v in report.items() if k != "comparison"}, indent=2))


if __name__ == "__main__":
    main()
