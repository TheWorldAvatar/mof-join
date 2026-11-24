"""Generate a transactional Framework migration from a saved schema inventory.

Run only against a separate copy of the retained-records database. The migration
uses its eight reviewed corrections; it makes no new scientific matching choices.
Original changed rows and retired registry information are kept in mofs_audit.
Used only when loading saved releases with retired Material IDs. Fresh networks
already use Framework IDs and do not need this compatibility projection.
"""

import json
import re
from pathlib import Path


def rename(sql):
    """Rename identity columns and relations without altering evidence strings."""
    for old, new in (
        ("mofs.mofs", "mofs.frameworks"),
        ("mofs_qa.materials", "mofs_qa.frameworks"),
        ("mofs_clean.materials", "mofs_clean.frameworks"),
        ("mofs.compat_material_metals", "mofs.compat_framework_metals"),
        ("mofs.material_labels", "mofs.framework_labels"),
        ("mofs.excluded_materials", "mofs.excluded_frameworks"),
    ):
        sql = sql.replace(old, new)
    for old, new in (
        ("mof_id", "framework_id"),
        ("left_mof_id", "left_framework_id"),
        ("right_mof_id", "right_framework_id"),
        ("material_key", "grouping_key"),
    ):
        sql = re.sub(r"\b" + old + r"\b", new, sql)
    return sql


def view_sql(relation):
    """Replace the old two-level identity joins with direct Framework references."""
    schema, name = relation["schema"], relation["name"]
    if (schema, name) in {("mofs_qa", "frameworks"), ("mofs_qa", "framework_members")}:
        return None
    if (schema, name) == ("mofs_release", "frameworks"):
        return "SELECT framework_id FROM mofs.frameworks"
    sql = relation["definition"].strip().rstrip(";")
    if (schema, name) == ("mofs_release", "properties"):
        # Both arms inherit the former legacy/corrected pair from release views.
        sql = re.sub(r"\b\w+\.mof_id,\s*", "", sql)
    if "mofs_release.framework_corrections" in sql:
        # A few release views exposed both IDs. Keep the single corrected ID.
        sql = re.sub(r"\b\w+\.mof_id(?: AS legacy_mof_id)?,\s*", "", sql)
        sql = re.sub(r"COALESCE\(\w+\.framework_id, (\w+\.mof_id)\)", r"\1", sql)
        sql = re.sub(
            r"\s+LEFT JOIN mofs_release\.framework_corrections \w+ ON [^\n;]+",
            "",
            sql,
        )
    return rename(sql)


def generate(catalogue):
    """Build SQL with preconditions, row-preservation checks and atomic commit."""
    relations = catalogue["relations"]
    views = {r["oid"]: r for r in relations if r["kind"] in {"v", "m"}}
    parents = {
        oid: {
            d["parent"]
            for d in catalogue["dependencies"]
            if d["child"] == oid and d["parent"] in views
        }
        for oid in views
    }
    ordered = []
    while parents:
        ready = [oid for oid, dependencies in parents.items() if not dependencies]
        if not ready:
            raise ValueError("Cyclic view dependencies")
        for oid in ready:
            ordered.append(views[oid])
            parents.pop(oid)
        for dependencies in parents.values():
            dependencies.difference_update(ready)

    sql = [
        "\\set ON_ERROR_STOP on",
        "BEGIN;",
        "SET statement_timeout=0;",
        "SET lock_timeout='10s';",
        "CREATE SCHEMA mofs_audit;",
        "CREATE TABLE mofs_audit.changed_rows(relation text, row_data jsonb);",
        (
            "CREATE TABLE mofs_audit.table_counts(relation text PRIMARY "
            "KEY, before_count bigint, after_count bigint);"
        ),
        (
            "CREATE TABLE mofs_audit.identity_map AS SELECT m.mof_id "
            "legacy_id, coalesce(c.framework_id,m.mof_id) framework_id "
            "FROM mofs.mofs m LEFT JOIN mofs_release.framework_corrections "
            "c ON c.legacy_mof_id=m.mof_id;"
        ),
        "ALTER TABLE mofs_audit.identity_map ADD PRIMARY KEY(legacy_id);",
        (
            "CREATE TEMP TABLE corrections AS SELECT * FROM "
            "mofs_release.framework_corrections;"
        ),
        (
            "DO $$ BEGIN IF (SELECT count(*) FROM corrections)<>8 THEN "
            "RAISE EXCEPTION 'Expected eight reviewed corrections'; END "
            "IF; END $$;"
        ),
    ]
    for r in reversed(ordered):
        kind = "MATERIALIZED VIEW" if r["kind"] == "m" else "VIEW"
        sql.append(f"DROP {kind} {r['schema']}.{r['name']};")

    for c in catalogue["constraints"]:
        if c["type"] == "f" and c["relation"] == next(
            r["oid"]
            for r in relations
            if r["schema"] == "mofs_release" and r["name"] == "framework_corrections"
        ):
            sql.append(
                (
                    f"ALTER TABLE mofs_release.framework_corrections DROP "
                    f'CONSTRAINT "{c["name"]}";'
                )
            )
    sql.extend(
        [
            "ALTER TABLE mofs_release.framework_corrections SET SCHEMA mofs_audit;",
            "ALTER TABLE mofs_registry.material_ids SET SCHEMA mofs_audit;",
            "ALTER TABLE mofs_audit.material_ids RENAME TO legacy_registry;",
            (
                "CREATE TABLE mofs_audit.previous_identity_rows AS SELECT * "
                "FROM mofs.mofs;"
            ),
        ]
    )

    for r in relations:
        if r["kind"] not in {"r", "p"}:
            continue
        table = f"{r['schema']}.{r['name']}"
        if table in {
            "mofs.mofs",
            "mofs_registry.material_ids",
            "mofs_release.framework_corrections",
        }:
            continue
        columns = [
            c["col"]
            for c in catalogue["columns"]
            if c["schema"] == r["schema"] and c["name"] == r["name"]
        ]
        ids = [c for c in columns if c in {"mof_id", "left_mof_id", "right_mof_id"}]
        if not ids:
            continue
        predicate = " OR ".join(
            f"t.{c} IN (SELECT legacy_mof_id FROM corrections)" for c in ids
        )
        sql.extend(
            [
                f"\\echo Migrating {table}",
                (
                    f"INSERT INTO mofs_audit.table_counts SELECT "
                    f"'{table}',count(*),NULL FROM {table};"
                ),
                (
                    f"INSERT INTO mofs_audit.changed_rows SELECT "
                    f"'{table}',to_jsonb(t) FROM {table} t WHERE {predicate};"
                ),
            ]
        )
        key_uses_id = any(
            c["relation"] == r["oid"]
            and c["type"] in {"p", "u"}
            and any(re.search(r"\b" + i + r"\b", c["definition"]) for i in ids)
            for c in catalogue["constraints"]
        )
        expressions = []
        for col in columns:
            expressions.append(
                (
                    f"coalesce((SELECT framework_id FROM corrections WHERE "
                    f"legacy_mof_id=t.{col}),t.{col})"
                )
                if col in ids
                else f' t."{col}"'
            )
        if key_uses_id:
            # Only exact projected duplicates may collapse; the check below rejects
            # a unique-key collision that would discard different source evidence.
            sql.extend(
                [
                    (
                        f"CREATE TEMP TABLE changed AS SELECT "
                        f"{','.join(expressions)} FROM {table} t WHERE "
                        f"{predicate};"
                    ),
                    f"DELETE FROM {table} t WHERE {predicate};",
                    (
                        f"INSERT INTO {table} SELECT * FROM changed ON CONFLICT "
                        f"DO NOTHING;"
                    ),
                    "DROP TABLE changed;",
                ]
            )
        else:
            sets = ",".join(
                (
                    f"{col}=coalesce((SELECT framework_id FROM corrections "
                    f"WHERE legacy_mof_id=t.{col}),t.{col})"
                )
                for col in ids
            )
            sql.append(f"UPDATE {table} t SET {sets} WHERE {predicate};")
        projected = "a.row_data"
        for col in ids:
            projected += (
                f" || jsonb_build_object('{col}',coalesce((SELECT "
                f"framework_id FROM corrections WHERE "
                f"legacy_mof_id=(a.row_data->>'{col}')::bigint),(a.row_data->>'{col}')::bigint))"
            )
        target_filter = " OR ".join(
            f"t.{col} IN (SELECT framework_id FROM corrections)" for col in ids
        )
        check = f"""DO $$ BEGIN IF EXISTS (
          SELECT {projected} FROM mofs_audit.changed_rows a WHERE relation='{table}'
          EXCEPT SELECT to_jsonb(t) FROM {table} t WHERE {target_filter}
        ) THEN RAISE EXCEPTION 'Changed row data lost: {table}'; END IF; END $$;"""
        sql.append(check)
        sql.append(
            (
                f"UPDATE mofs_audit.table_counts SET after_count=(SELECT "
                f"count(*) FROM {table}) WHERE relation='{table}';"
            )
        )

    # Aggregate only registry summaries; individual observations are never averaged.
    summary_cols = [
        "representations",
        "experimental_coordinates",
        "computed_coordinates",
        "experimental_ancestry",
        "hypothetical_ancestry",
        "modified_model_ancestry",
    ]
    sums = ",".join(f"sum(m.{c}) AS {c}" for c in summary_cols)
    sql.append(
        (
            f"CREATE TEMP TABLE merged AS SELECT "
            f"i.framework_id,{sums} FROM mofs.mofs m JOIN "
            f"mofs_audit.identity_map i ON i.legacy_id=m.mof_id "
            f"GROUP BY i.framework_id HAVING count(*)>1;"
        )
    )
    sql.append(
        "UPDATE mofs.mofs m SET "
        + ",".join(f"{c}=x.{c}" for c in summary_cols)
        + " FROM merged x WHERE m.mof_id=x.framework_id;"
    )
    sql.append(
        "DELETE FROM mofs.mofs WHERE mof_id IN (SELECT legacy_mof_id FROM corrections);"
    )

    # Rename base columns, then reconstruct the dependent views in dependency order.
    for r in relations:
        if r["kind"] not in {"r", "p"}:
            continue
        table = f"{r['schema']}.{r['name']}"
        if table in {
            "mofs_registry.material_ids",
            "mofs_release.framework_corrections",
        }:
            continue
        for c in catalogue["columns"]:
            if (
                c["schema"] == r["schema"]
                and c["name"] == r["name"]
                and rename(c["col"]) != c["col"]
            ):
                sql.append(
                    (
                        f'ALTER TABLE {table} RENAME COLUMN "{c["col"]}" TO '
                        f'"{rename(c["col"])}";'
                    )
                )
        if rename(table) != table:
            sql.append(f"ALTER TABLE {table} RENAME TO {rename(table).split('.')[1]};")

    for r in ordered:
        definition = view_sql(r)
        if definition is None:
            continue
        kind = "MATERIALIZED VIEW" if r["kind"] == "m" else "VIEW"
        sql.append(
            f"CREATE {kind} {rename(r['schema'] + '.' + r['name'])} AS {definition};"
        )
        if r["kind"] == "m":
            sql.extend(
                rename(i["definition"]) + ";"
                for i in catalogue["indexes"]
                if i["schema"] == r["schema"] and i["name"] == r["name"]
            )

    sql.extend(
        [
            (
                "DO $$ BEGIN IF (SELECT count(*) FROM "
                "mofs.frameworks)<>(SELECT count(DISTINCT framework_id) FROM "
                "mofs_audit.identity_map) THEN RAISE EXCEPTION 'Framework "
                "count mismatch'; END IF; END $$;"
            ),
            (
                "CREATE TABLE mofs_audit.migration_info AS SELECT "
                "'20261117-framework-v1'::text migration,current_timestamp "
                "completed_at;"
            ),
            (
                "UPDATE mofs_release.build_info SET value=value || "
                "jsonb_build_object('previous_release',value->>'release',"
                "'release','20261117-framework-v1','identity_model',"
                "'single Framework with framework_id') "
                "WHERE key='release_metadata';"
            ),
            (
                "DO $$ BEGIN IF to_regclass('mofs_qa.build_info') IS NOT NULL "
                "THEN UPDATE mofs_qa.build_info SET "
                "value='20261117-framework-v1' WHERE key='retained_release'; "
                "END IF; END $$;"
            ),
            (
                "COMMENT ON SCHEMA mofs_audit IS 'Retired identity registry "
                "and migration evidence only; not an active Material layer.';"
            ),
            (
                "DO $$ DECLARE s text; BEGIN IF EXISTS(SELECT 1 FROM pg_roles "
                "WHERE rolname='mofs_qa_reader') THEN FOR s IN SELECT nspname "
                "FROM pg_namespace WHERE nspname LIKE 'mofs%' AND "
                "nspname<>'mofs_audit' LOOP EXECUTE format('GRANT USAGE ON "
                "SCHEMA %I TO mofs_qa_reader',s); EXECUTE format('GRANT SELECT "
                "ON ALL TABLES IN SCHEMA %I TO mofs_qa_reader',s); END LOOP; "
                "END IF; END $$;"
            ),
            "COMMIT;",
        ]
    )
    return "\n".join(sql) + "\n"


def is_framework_database(pg):
    """Recognize the published identity model without relying on a database name."""
    return pg.query("SELECT to_regclass('mofs.frameworks') IS NOT NULL") == "t"


def catalogue(pg):
    """Read the live dependency graph so optional QA views can also be redirected."""
    scope = "n.nspname LIKE 'mofs%'"
    return {
        "relations": pg.rows(f"""
            SELECT c.oid::text oid,n.nspname schema,c.relname name,c.relkind kind,
            CASE WHEN c.relkind IN ('v','m') THEN pg_get_viewdef(c.oid,true) END
                definition
            FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
            WHERE {scope} AND c.relkind IN ('r','p','v','m') ORDER BY c.oid
        """),
        "columns": pg.rows(f"""
            SELECT n.nspname schema,c.relname name,a.attname col,a.attnum,
                   format_type(a.atttypid,a.atttypmod) type
            FROM pg_attribute a JOIN pg_class c ON c.oid=a.attrelid
            JOIN pg_namespace n ON n.oid=c.relnamespace
            WHERE {scope} AND a.attnum>0 AND NOT a.attisdropped ORDER BY a.attnum
        """),
        "constraints": pg.rows(f"""
            SELECT c.conrelid::text relation,c.conname name,c.contype type,
                   pg_get_constraintdef(c.oid) definition
            FROM pg_constraint c JOIN pg_namespace n ON n.oid=c.connamespace
            WHERE {scope}
        """),
        "dependencies": pg.rows(f"""
            SELECT DISTINCT r.ev_class::text child,d.refobjid::text parent
            FROM pg_depend d JOIN pg_rewrite r ON r.oid=d.objid
            JOIN pg_class c ON c.oid=r.ev_class
            JOIN pg_namespace n ON n.oid=c.relnamespace
            WHERE {scope} AND d.classid='pg_rewrite'::regclass
            AND d.refclassid='pg_class'::regclass AND r.ev_class<>d.refobjid
        """),
        "indexes": pg.rows(f"""
            SELECT n.nspname schema,c.relname name,pg_get_indexdef(i.indexrelid)
                definition
            FROM pg_index i JOIN pg_class c ON c.oid=i.indrelid
            JOIN pg_namespace n ON n.oid=c.relnamespace
            WHERE {scope} AND c.relkind='m'
        """),
    }


def finalize(pg, output):
    """Atomically publish reviewed Framework IDs; retain retired IDs for audit.

    The eight merges are supplied by the reviewed stage-three evidence. This
    function changes storage, not matching thresholds or property interpretation.
    A repeated call validates the completed model instead of migrating it twice.
    """
    from validation.frameworks import validate

    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    if not is_framework_database(pg):
        from reconstruction.reviewed import load_arc_corrections

        expected = load_arc_corrections()
        actual = pg.rows(
            "SELECT legacy_mof_id,framework_id,relation,evidence "
            "FROM mofs_release.framework_corrections ORDER BY legacy_mof_id"
        )
        if actual != sorted(expected, key=lambda row: row["legacy_mof_id"]):
            raise ValueError("Saved identity corrections differ from reviewed evidence")
        inventory = catalogue(pg)
        (output / "catalogue.json").write_text(json.dumps(inventory, indent=2))
        sql = generate(inventory)
        (output / "projection.sql").write_text(sql)
        pg.stream([sql.encode()], output / "projection.log")
    result = validate(pg)
    (output / "validation.json").write_text(json.dumps(result, indent=2) + "\n")
    return result
