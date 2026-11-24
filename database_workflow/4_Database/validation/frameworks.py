"""Validate the single-Framework release and the retained identity audit."""

import json

from reconstruction.saved_identity import rename
from support.project import BASE


def validate(pg):
    """Check complete source counts, redirected assignments and property safeguards.

    Frozen Material-based query answers are not asserted to be unchanged: eight
    reviewed merges deliberately change identity counts. Scientific row equality
    against another Framework release is checked by compare_snapshot separately.
    """
    checks = {}

    def check(name, sql):
        checks[name] = pg.query(sql) == "t"

    check("framework_population", "SELECT count(*)=947632 FROM mofs.frameworks")
    check("legacy_map_complete", "SELECT count(*)=947640 FROM mofs_audit.identity_map")
    check(
        "eight_reviewed_merges",
        """SELECT count(*)=8 AND bool_and(
        i.framework_id=c.framework_id) FROM mofs_audit.framework_corrections c
        JOIN mofs_audit.identity_map i ON i.legacy_id=c.legacy_mof_id""",
    )
    check(
        "canonical_ids_complete",
        """SELECT NOT EXISTS (
        SELECT 1 FROM mofs_audit.identity_map i LEFT JOIN mofs.frameworks f
        USING(framework_id) WHERE f.framework_id IS NULL)""",
    )
    check(
        "no_active_material_layer",
        """SELECT NOT EXISTS (
        SELECT 1 FROM information_schema.columns
        WHERE table_schema LIKE 'mofs%' AND table_schema<>'mofs_audit'
        AND column_name IN ('mof_id','left_mof_id','right_mof_id','legacy_mof_id'))
        AND to_regclass('mofs.mofs') IS NULL
        AND to_regclass('mofs_registry.material_ids') IS NULL""",
    )
    manifest = json.loads(
        (BASE / "4_Database/reconstruction/reference/table_counts.json").read_text()
    )["tables"]
    expected_tables = sorted(rename("mofs." + t).split(".")[1] for t in manifest)
    checks["base_table_inventory"] = (
        pg.query(
            "SELECT tablename FROM pg_tables WHERE schemaname='mofs' ORDER BY tablename"
        ).splitlines()
        == expected_tables
    )
    for table, info in manifest.items():
        expected = 947632 if table == "mofs" else info["rows"]
        check(
            "rows:" + table,
            f"SELECT count(*)={expected} FROM {rename('mofs.' + table)}",
        )
    check(
        "redirected_row_counts",
        """SELECT bool_and(before_count=after_count)
        FROM mofs_audit.table_counts""",
    )
    check(
        "coordinate_assignments",
        """SELECT NOT EXISTS (
        SELECT 1 FROM mofs.representations r LEFT JOIN mofs.frameworks f
        USING(framework_id) WHERE f.framework_id IS NULL)""",
    )
    check(
        "frameworks_have_coordinates",
        """SELECT NOT EXISTS (
        SELECT 1 FROM mofs.frameworks f WHERE NOT EXISTS (
        SELECT 1 FROM mofs.representations r WHERE r.framework_id=f.framework_id))""",
    )
    check(
        "observation_assignments",
        """SELECT NOT EXISTS (
        SELECT 1 FROM mofs.observations o LEFT JOIN mofs.accepted_entries a
        USING(entity_id) WHERE a.entity_id IS NULL OR a.framework_id<>o.framework_id)
        AND NOT EXISTS (SELECT 1 FROM mofs.observations o
        LEFT JOIN mofs.representations r USING(representation_id)
        WHERE o.representation_id IS NOT NULL AND
        (r.representation_id IS NULL OR r.framework_id<>o.framework_id))""",
    )
    check(
        "coordinate_payloads",
        """SELECT NOT EXISTS (
        SELECT 1 FROM mofs.representations WHERE coordinate_payload IS NULL
        OR octet_length(coordinate_payload)=0)""",
    )
    for name in ("acceptance", "recovery", "context", "quality"):
        sql = (BASE / f"4_Database/validation/sql/validate_{name}.sql").read_text()
        sql = rename(sql)
        if name == "acceptance":
            sql = sql.replace(
                "count(*)=947640 FROM mofs.frameworks",
                "count(*)=947632 FROM mofs.frameworks",
            )
        pg.query(sql)
        checks[name + "_invariants"] = True
    from reconstruction.relationships import CONFIG, content_sql
    from reconstruction.reviewed import load_arc_corrections
    from support.project import load

    checks["reviewed_evidence_unchanged"] = pg.rows(
        "SELECT legacy_mof_id,framework_id,relation,evidence "
        "FROM mofs_audit.framework_corrections ORDER BY legacy_mof_id"
    ) == sorted(load_arc_corrections(), key=lambda row: row["legacy_mof_id"])
    relationship = load(BASE / CONFIG)
    for table in ("campaigns", "assertions"):
        checks["relationship_content:" + table] = (
            pg.query(content_sql(table)) == relationship["content_digests"][table]
        )
    check(
        "relationship_coordinate_binding",
        """SELECT NOT EXISTS (
        SELECT 1 FROM mofs_links.structure_bindings b
        LEFT JOIN mofs.representations r USING(representation_id)
        WHERE r.representation_id IS NULL
        OR b.framework_id IS DISTINCT FROM r.framework_id
        OR b.coordinate_sha256 IS DISTINCT FROM
            encode(sha256(r.coordinate_payload),'hex')
        OR b.source_sha256 IS DISTINCT FROM r.source_sha256
        OR b.quality IS DISTINCT FROM r.quality
        OR b.hydrogen_policy IS DISTINCT FROM r.hydrogen_policy)""",
    )
    check(
        "identity_map_matches_review",
        """SELECT NOT EXISTS (
        SELECT 1 FROM mofs_audit.identity_map i
        LEFT JOIN mofs_audit.framework_corrections c ON c.legacy_mof_id=i.legacy_id
        WHERE i.framework_id<>coalesce(c.framework_id,i.legacy_id))""",
    )
    from support.project import digest

    for name in ("context", "quality"):
        checks[name + "_rule_hash"] = pg.query(
            f"SELECT value FROM mofs_{name}.build_info WHERE key='sql_sha256'"
        ) == digest(BASE / f"4_Database/reconstruction/repair_{name}.sql")
    source = load(BASE / "4_Database/reconstruction/reference/table_counts.json")[
        "source_data"
    ]
    checks["core_topology_content"] = (
        pg.query(source["content_digest_sql"]) == source["content_sha256"]
    )
    recovery = load(BASE / "4_Database/reconstruction/reference/recovery.json")
    counts = recovery["counts"]
    check(
        "recovered_observation_count",
        "SELECT count(*)="
        + str(
            counts["previous_accepted_scalar_observations"]
            + counts["added_scalar_observations"]
        )
        + " FROM mofs_recovered.all_observations",
    )
    check(
        "context_observation_count",
        "SELECT count(*)=19946144 FROM mofs_context.all_observations",
    )
    if not all(checks.values()):
        raise ValueError(
            "Framework validation failed: "
            + ", ".join(key for key, value in checks.items() if not value)
        )
    return dict(passed=True, checks=checks, identity_model="single Framework")
