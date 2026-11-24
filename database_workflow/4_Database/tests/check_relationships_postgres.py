"""Integration checks against a disposable reconstructed PostgreSQL database.

Run with --dbname test_copy --baseline old_release.
The corruption probes always roll back. Do not point this at a shared service.
"""

import argparse
import json
import subprocess
import sys
import tempfile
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

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "4_Database"))
from reconstruction.relationships import (
    content_digests,
    install_relationships,
    validate_relationships,
    validation_sql,
)
from support.connection import connection_options
from support.postgres import Postgres
from support.project import BASE, load, write_json


def snapshot(pg):
    # Full scans, not samples. Two independent 64-bit hashes plus row counts.
    result = {}
    for name, sql in {
        "materials": "SELECT mof_id,material_key FROM mofs.mofs",
        ("scalar_observations"): (
            "SELECT observation_id,entity_id,record_id,mof_id,represe"
            "ntation_id,property,value,unit,method,assignment_scope "
            "FROM mofs.observations"
        ),
        "accepted_entries": "SELECT * FROM mofs.accepted_entries",
        "curve_assignments": "SELECT * FROM mofs.curve_links",
        "procedure_assignments": "SELECT * FROM mofs.procedure_links",
    }.items():
        result[name] = pg.rows(
            (
                "SELECT count(*) rows,sum(hashtextextended(row_to_json(t)"
                "::text,0)::numeric)::text hash_a,sum(hashtextextended(ro"
                "w_to_json(t)::text,1)::numeric)::text hash_b FROM ("
            )
            + sql
            + ") t"
        )[0]
    result["accepted_scalar_count"] = pg.query(
        "SELECT count(*) FROM mofs_context.all_observations"
    )
    return result


def run(args):
    if args.baseline and args.baseline == args.dbname:
        raise ValueError("Use a separate test database, not the baseline")
    pg = Postgres(args)
    results = {"validation": validate_relationships(pg)}
    before = content_digests(pg)
    results["repeat_install"] = install_relationships(pg, args.reports)
    assert content_digests(pg) == before, "Repeated installation changed evidence"
    checks = {
        ("provider_direction_preserved"): (
            "SELECT count(*) FROM mofs_links.assertions WHERE "
            "relation='provider_calculation_input_output' AND "
            "(direction<>'left_to_right' OR left_representation IS "
            "DISTINCT FROM evidence->'source'->'exact_left'->>0 OR "
            "right_representation IS DISTINCT FROM "
            "evidence->'source'->'exact_right'->>0)"
        ),
        ("conflicts_not_in_supported_view"): (
            "SELECT count(*) FROM mofs_links.supported_links WHERE "
            "status='conflict' OR relation='provider_refcode_chemical"
            "_conflict'"
        ),
        ("excluded_source_candidates_not_accepted"): (
            "SELECT count(*) FROM mofs_links.supported_links WHERE "
            "relation='provider_filename_to_retained_structure'"
        ),
    }
    results["checks"] = {k: int(pg.query(sql)) for k, sql in checks.items()}
    assert all(n == 0 for n in results["checks"].values()), results["checks"]
    assert (
        int(
            pg.query(
                "SELECT count(*) FROM mofs_links.assertions WHERE status='conflict'"
            )
        )
        == 3
    )
    assert (
        int(
            pg.query(
                (
                    "SELECT count(*) FROM mofs_links.assertions WHERE "
                    "relation='provider_filename_to_retained_structure'"
                )
            )
        )
        == 8
    )
    # The psql connection closes on the expected error, rolling its transaction back.
    config = load(BASE / "4_Database/reconstruction/reference/relationships.json")
    assert len(config["content_digests"]) == 3, (
        "Content fingerprints must be pinned before final verification"
    )
    probes = {
        ("altered_evidence"): (
            "UPDATE mofs_links.assertions SET "
            "qualification=qualification||' altered' WHERE "
            "assertion_id=(SELECT min(assertion_id) FROM "
            "mofs_links.assertions)"
        ),
        ("wrong_structure_binding"): (
            "UPDATE mofs_links.structure_bindings SET "
            "coordinate_sha256=repeat('0',64) WHERE "
            "representation_id=(SELECT min(representation_id) FROM "
            "mofs_links.structure_bindings)"
        ),
        ("missing_evidence"): (
            "DELETE FROM mofs_links.assertions WHERE "
            "assertion_id=(SELECT min(assertion_id) FROM "
            "mofs_links.assertions)"
        ),
    }
    results["corruption_rejected"] = {}
    for name, sql in probes.items():
        try:
            pg.query("BEGIN; " + sql + "; " + validation_sql(config) + " ROLLBACK;")
        except RuntimeError as error:
            if "Relationship" not in str(error):
                raise
            results["corruption_rejected"][name] = True
        else:
            raise AssertionError("Corruption was not detected: " + name)
    assert content_digests(pg) == before, "A corruption probe failed to roll back"
    if args.roundtrip:
        # Only the added layer in the disposable test DB is replaced, atomically.
        with tempfile.TemporaryDirectory(prefix="mofs-links-roundtrip-") as directory:
            dump = Path(directory) / "relationships.sql"
            cmd = [
                args.pg_dump,
                "--no-owner",
                "--no-privileges",
                "--schema=mofs_links",
                "--file",
                str(dump),
            ]
            if args.dbname:
                cmd += ["--dbname", args.dbname]
            for flag in ("host", "port", "username"):
                if getattr(args, flag, None):
                    cmd += ["--" + flag, str(getattr(args, flag))]
            subprocess.run(cmd, env=pg.env, check=True)

            def blocks():
                yield b"BEGIN; DROP SCHEMA mofs_links CASCADE;\n"
                with dump.open("rb") as f:
                    for block in iter(lambda: f.read(1024 * 1024), b""):
                        yield block
                yield validation_sql(config).encode()
                yield b"COMMIT;\n"

            pg.stream(blocks(), args.reports / "relationship_roundtrip.log")
        assert content_digests(pg) == before, (
            "Dump/restore changed relationship content"
        )
        results["layer_dump_restore"] = True
    if args.baseline:
        baseline = argparse.Namespace(**vars(args))
        baseline.dbname = args.baseline
        baseline.service = None
        previous = snapshot(Postgres(baseline))
        current = snapshot(pg)
        results["baseline_fingerprints"] = previous
        results["new_fingerprints"] = current
        assert previous == current, "Material IDs or property assignments changed"
        results["baseline_unchanged"] = True
    results["passed"] = True
    write_json(args.reports / "relationship_integration.json", results)
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    connection_options(parser)
    parser.add_argument(
        "--baseline", help="Optional old release on the same PostgreSQL server"
    )
    parser.add_argument(
        "--roundtrip",
        action="store_true",
        help="Atomically dump/restore the new layer in this test database",
    )
    parser.add_argument("--pg-dump", default="pg_dump")
    args = parser.parse_args()
    print(json.dumps(run(args), indent=2))
