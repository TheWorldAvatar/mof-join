"""Generate a transactional Framework migration from a saved schema inventory.

Run only against a separate copy of the retained-records database. The migration
uses its eight reviewed corrections; it makes no new scientific matching choices.
Original changed rows and retired registry information are kept in mofs_audit.
This is a release migration, not the source-dataset reconstruction workflow.
"""

import argparse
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
        "CREATE TABLE mofs_audit.table_counts(relation text PRIMARY KEY, before_count bigint, after_count bigint);",
        "CREATE TABLE mofs_audit.identity_map AS SELECT m.mof_id legacy_id, coalesce(c.framework_id,m.mof_id) framework_id FROM mofs.mofs m LEFT JOIN mofs_release.framework_corrections c ON c.legacy_mof_id=m.mof_id;",
        "ALTER TABLE mofs_audit.identity_map ADD PRIMARY KEY(legacy_id);",
        "CREATE TEMP TABLE corrections AS SELECT * FROM mofs_release.framework_corrections;",
        "DO $$ BEGIN IF (SELECT count(*) FROM corrections)<>8 THEN RAISE EXCEPTION 'Expected eight reviewed corrections'; END IF; END $$;",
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
                f'ALTER TABLE mofs_release.framework_corrections DROP CONSTRAINT "{c["name"]}";'
            )
    sql.extend(
        [
            "ALTER TABLE mofs_release.framework_corrections SET SCHEMA mofs_audit;",
            "ALTER TABLE mofs_registry.material_ids SET SCHEMA mofs_audit;",
            "ALTER TABLE mofs_audit.material_ids RENAME TO legacy_registry;",
            "CREATE TABLE mofs_audit.previous_identity_rows AS SELECT * FROM mofs.mofs;",
        ]
    )

    checks = []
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
                f"INSERT INTO mofs_audit.table_counts SELECT '{table}',count(*),NULL FROM {table};",
                f"INSERT INTO mofs_audit.changed_rows SELECT '{table}',to_jsonb(t) FROM {table} t WHERE {predicate};",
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
                f"coalesce((SELECT framework_id FROM corrections WHERE legacy_mof_id=t.{col}),t.{col})"
                if col in ids
                else f' t."{col}"'
            )
        if key_uses_id:
            # Only exact projected duplicates may collapse; the check below rejects
            # a unique-key collision that would discard different source evidence.
            sql.extend(
                [
                    f"CREATE TEMP TABLE changed AS SELECT {','.join(expressions)} FROM {table} t WHERE {predicate};",
                    f"DELETE FROM {table} t WHERE {predicate};",
                    f"INSERT INTO {table} SELECT * FROM changed ON CONFLICT DO NOTHING;",
                    "DROP TABLE changed;",
                ]
            )
        else:
            sets = ",".join(
                f"{col}=coalesce((SELECT framework_id FROM corrections WHERE legacy_mof_id=t.{col}),t.{col})"
                for col in ids
            )
            sql.append(f"UPDATE {table} t SET {sets} WHERE {predicate};")
        projected = "a.row_data"
        for col in ids:
            projected += f" || jsonb_build_object('{col}',coalesce((SELECT framework_id FROM corrections WHERE legacy_mof_id=(a.row_data->>'{col}')::bigint),(a.row_data->>'{col}')::bigint))"
        target_filter = " OR ".join(
            f"t.{col} IN (SELECT framework_id FROM corrections)" for col in ids
        )
        check = f"""DO $$ BEGIN IF EXISTS (
          SELECT {projected} FROM mofs_audit.changed_rows a WHERE relation='{table}'
          EXCEPT SELECT to_jsonb(t) FROM {table} t WHERE {target_filter}
        ) THEN RAISE EXCEPTION 'Changed row data lost: {table}'; END IF; END $$;"""
        sql.append(check)
        sql.append(
            f"UPDATE mofs_audit.table_counts SET after_count=(SELECT count(*) FROM {table}) WHERE relation='{table}';"
        )
        checks.append((table, ids))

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
        f"CREATE TEMP TABLE merged AS SELECT i.framework_id,{sums} FROM mofs.mofs m JOIN mofs_audit.identity_map i ON i.legacy_id=m.mof_id GROUP BY i.framework_id HAVING count(*)>1;"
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
                    f'ALTER TABLE {table} RENAME COLUMN "{c["col"]}" TO "{rename(c["col"])}";'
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
            "DO $$ BEGIN IF (SELECT count(*) FROM mofs.frameworks)<>(SELECT count(DISTINCT framework_id) FROM mofs_audit.identity_map) THEN RAISE EXCEPTION 'Framework count mismatch'; END IF; END $$;",
            "CREATE TABLE mofs_audit.migration_info AS SELECT '20261117-framework-v1'::text migration,current_timestamp completed_at;",
            "UPDATE mofs_release.build_info SET value=value || jsonb_build_object('previous_release',value->>'release','release','20261117-framework-v1','identity_model','single Framework with framework_id') WHERE key='release_metadata';",
            "UPDATE mofs_qa.build_info SET value='20261117-framework-v1' WHERE key='retained_release';",
            "COMMENT ON SCHEMA mofs_audit IS 'Retired identity registry and migration evidence only; not an active Material layer.';",
            "DO $$ DECLARE s text; BEGIN IF EXISTS(SELECT 1 FROM pg_roles WHERE rolname='mofs_qa_reader') THEN FOR s IN SELECT nspname FROM pg_namespace WHERE nspname LIKE 'mofs%' AND nspname<>'mofs_audit' LOOP EXECUTE format('GRANT USAGE ON SCHEMA %I TO mofs_qa_reader',s); EXECUTE format('GRANT SELECT ON ALL TABLES IN SCHEMA %I TO mofs_qa_reader',s); END LOOP; END IF; END $$;",
            "COMMIT;",
        ]
    )
    return "\n".join(sql) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("catalogue", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.write_text(generate(json.loads(args.catalogue.read_text())))
    print(f"Wrote {args.output}")


if __name__ == "__main__":
    main()
