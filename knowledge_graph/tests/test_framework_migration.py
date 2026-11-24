"""Check the single Framework identity and preserved migration evidence."""

import argparse
import json
from pathlib import Path

from database.client import Database, arguments
from questions.client import sparql


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    arguments(parser)
    parser.add_argument("--endpoint", required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    db = Database(args)
    checks = []

    def check(name, actual, expected):
        passed = actual == expected
        checks.append(dict(check=name, passed=passed, actual=actual, expected=expected))
        print(name, passed, actual, flush=True)

    def scalar(sql):
        return int(db.execute(sql))

    current = (
        db.execute(
            "SELECT to_regclass('mofs_release.reconstruction_info') IS NOT NULL"
        ).strip()
        == "t"
    )
    if current:
        check(
            "canonical_framework_count",
            scalar("SELECT count(*) FROM mofs.frameworks"),
            947632,
        )
        check(
            "reviewed_assignments",
            scalar("SELECT count(*) FROM mofs_links.reviewed_framework_assignments"),
            8,
        )
        check(
            "review_assignments_agree",
            scalar("""SELECT count(*)
            FROM mofs_links.reviewed_framework_assignments r
            LEFT JOIN mofs.accepted_entries a USING(entity_id)
            WHERE r.framework_id IS DISTINCT FROM a.framework_id"""),
            0,
        )
    else:
        check(
            "canonical_framework_count",
            scalar("SELECT count(*) FROM mofs.frameworks"),
            scalar("SELECT count(DISTINCT framework_id) FROM mofs_audit.identity_map"),
        )
        check(
            "reviewed_merges",
            scalar(
                "SELECT count(*) FROM mofs_audit.identity_map "
                "WHERE legacy_id<>framework_id"
            ),
            8,
        )
        check(
            "no_redirected_table_row_loss",
            scalar(
                "SELECT count(*) FROM mofs_audit.table_counts "
                "WHERE before_count<>after_count"
            ),
            0,
        )
    check(
        "no_active_legacy_id_columns",
        scalar("""SELECT count(*) FROM information_schema.columns
        WHERE table_schema LIKE 'mofs%' AND table_schema<>'mofs_audit'
        AND column_name IN ('mof_id','legacy_mof_id','legacy_mof_ids','left_mof_id','right_mof_id')"""),
        0,
    )
    check(
        "no_active_material_layer",
        scalar("""SELECT count(*) FROM information_schema.tables
        WHERE table_schema LIKE 'mofs%' AND table_schema<>'mofs_audit'
        AND table_name IN ('mofs','materials','material_ids','framework_members')"""),
        0,
    )
    for table in ("accepted_entries", "representations", "observations"):
        check(
            table + "_no_orphan_frameworks",
            scalar(f"""SELECT count(*) FROM mofs.{table} r
            LEFT JOIN mofs.frameworks f USING(framework_id)
            WHERE r.framework_id IS NOT NULL AND f.framework_id IS NULL"""),
            0,
        )
    check(
        "widqeg_jumcol_records_preserved",
        scalar("""SELECT count(*)
        FROM mofs.accepted_entries a JOIN mofs.entries e USING(entity_id)
        WHERE e.source='csd' AND e.native_key IN ('WIDQEG','JUMCOL') AND a.framework_id=409209"""),
        2,
    )
    prefix = "PREFIX m: <https://www.theworldavatar.com/kg/ontomofs/>\n"
    for name, query, expected in (
        (
            "graph_frameworks_with_id",
            "SELECT (COUNT(DISTINCT ?f) AS ?n) WHERE {?f a m:Framework; m:ID ?id}",
            947632,
        ),
        (
            "graph_no_old_material",
            "SELECT (COUNT(DISTINCT ?f) AS ?n) WHERE {?f a m:Material}",
            0,
        ),
        (
            "graph_no_old_framework_group",
            "SELECT (COUNT(DISTINCT ?f) AS ?n) WHERE {?f a m:FrameworkGroup}",
            0,
        ),
        (
            "graph_no_old_identity_bridge",
            "SELECT (COUNT(*) AS ?n) WHERE {?x m:inFrameworkGroup ?y}",
            0,
        ),
    ):
        check(name, sparql(args.endpoint, prefix + query)[0]["n"], expected)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(checks, indent=2) + "\n")
    if not all(c["passed"] for c in checks):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
