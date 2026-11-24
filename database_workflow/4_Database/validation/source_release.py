"""Validate the Framework release without requiring retired Material tables."""

import json

from support.project import BASE

from validation.release import validate as retention


def validate(pg):
    """Check source retention, canonical assignments, payloads and reviewed links."""
    checks = {}

    def check(name, sql):
        checks[name] = pg.query(sql) == "t"

    for table, count in {
        "frameworks": 947632,
        "representations": 1030214,
        "observations": 19665094,
    }.items():
        check("rows:" + table, f"SELECT count(*)={count} FROM mofs.{table}")
    policy = json.loads(
        (BASE / "4_Database/reconstruction/reference/framework_policy.json").read_text()
    )
    for table in policy["retired"]:
        check("retired:" + table, "SELECT to_regclass('" + table + "') IS NULL")
    check(
        "no_material_columns",
        (
            "SELECT NOT EXISTS (SELECT 1\n        FROM "
            "information_schema.columns WHERE table_schema LIKE "
            "'mofs%'\n        AND column_name IN "
            "('mof_id','legacy_mof_id','legacy_mof_ids',\n           "
            "                 'left_mof_id','right_mof_id'))"
        ),
    )
    check(
        "coordinate_payloads",
        (
            "SELECT NOT EXISTS (SELECT 1\n        FROM "
            "mofs.representations WHERE coordinate_payload IS NULL\n "
            "       OR octet_length(coordinate_payload)=0)"
        ),
    )
    check(
        "frameworks_have_structures",
        (
            "SELECT NOT EXISTS (SELECT 1\n        FROM "
            "mofs.frameworks f WHERE NOT EXISTS (SELECT 1 FROM "
            "mofs.representations r\n        WHERE "
            "r.framework_id=f.framework_id))"
        ),
    )
    for table in ("accepted_entries", "representations", "observations"):
        check(
            table + ":framework_links",
            "SELECT NOT EXISTS (SELECT 1 "
            f"FROM mofs.{table} r LEFT JOIN mofs.frameworks f USING(framework_id) "
            "WHERE r.framework_id IS NOT NULL AND f.framework_id IS NULL)",
        )
    check(
        "observation_context_links",
        (
            "SELECT NOT EXISTS (SELECT 1\n        FROM "
            "mofs.observations o LEFT JOIN mofs.accepted_entries a "
            "USING(entity_id)\n        LEFT JOIN "
            "mofs.representations r ON "
            "r.representation_id=o.representation_id\n        WHERE "
            "a.entity_id IS NULL OR a.framework_id IS DISTINCT FROM "
            "o.framework_id\n        OR (o.representation_id IS NOT "
            "NULL AND\n            r.framework_id IS DISTINCT FROM "
            "o.framework_id))"
        ),
    )
    check(
        "reviewed_links",
        (
            "SELECT count(*)=8 AND bool_and(\n        "
            "a.framework_id=r.framework_id) FROM "
            "mofs_links.reviewed_framework_assignments r\n        "
            "LEFT JOIN mofs.accepted_entries a USING(entity_id)"
        ),
    )
    check(
        "historical_decisions",
        (
            "SELECT count(*)=5 AND bool_and(historical_only) FROM "
            "mofs_release.decision_history"
        ),
    )
    check(
        "source_spacegroups",
        "SELECT count(*)=20126 FROM mofs_source_data.spacegroup_numbers",
    )
    check("id_reserve", "SELECT max(framework_id)<=947930 FROM mofs.frameworks")
    result = retention(pg)
    checks.update({"retention:" + k: v for k, v in result["checks"].items()})
    if not all(checks.values()):
        raise ValueError({k: v for k, v in checks.items() if not v})
    return dict(
        kind="revised",
        reconstruction_mode="sources_and_decisions",
        identity_model="Framework",
        checks=checks,
        passed=True,
        qa_status="not_run",
        scope="Focused release checks; full integrity and QA are separate",
    )
