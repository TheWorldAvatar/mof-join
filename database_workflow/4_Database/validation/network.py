"""Check Framework projections and compare complete source-based database builds."""

from concurrent.futures import ThreadPoolExecutor

from support.project import write_json

from validation.compare_snapshot import Snapshot, fingerprint, inventory

SCHEMAS = ("mofs_network", "mofs", "mofs_release")


def validate(pg):
    """Verify identity and cardinality without discarding ambiguous or unlinked data."""
    checks = {
        "one_row_per_observation": """SELECT
            (SELECT count(*) FROM mofs.observations) =
            (SELECT count(*) FROM mofs_network.observations)""",
        "all_structure_references_retained": """SELECT
            (SELECT count(*) FROM mofs.representations) =
            (SELECT count(*) FROM mofs_network.entities WHERE kind='structure')""",
        "no_material_layer": """SELECT NOT EXISTS
            (SELECT 1 FROM mofs_network.entities WHERE kind='material')""",
        "no_automatic_property_transfer": """SELECT NOT EXISTS
            (SELECT 1 FROM mofs_network.links WHERE property_transfer)""",
        "multiple_links_not_single_identity": """SELECT NOT EXISTS
            (SELECT 1 FROM mofs.observations
             WHERE framework_count > 1 AND framework_id IS NOT NULL)""",
        "source_coverage_not_multiplied": """SELECT
            coalesce((SELECT sum(records) FROM mofs.coverage),0) =
            (SELECT count(*) FROM mofs_network.entities WHERE kind='record')""",
    }
    results = {key: pg.query(sql) == "t" for key, sql in checks.items()}
    if not all(results.values()):
        raise ValueError("Framework validation failed: " + str(results))
    return dict(
        passed=True, checks=results, schema_version=2, identity_model="Framework"
    )


def compare(target, reference, output, workers=2):
    """Compare all stored scientific rows and SQL definitions, not physical files.

    Only the execution manifest in mofs_network.build_info is excluded: paths and
    cache metadata differ by construction. All source values and coordinates are
    included. Snapshots keep each comparison internally consistent.
    """
    if not 1 <= workers <= 4:
        raise ValueError("Use 1–4 comparison workers")
    report = dict(
        status="running",
        schemas=SCHEMAS,
        tables=[],
        excluded_tables={"mofs_network.build_info": "Run provenance"},
    )
    snapshots = []
    try:
        snapshots = [Snapshot(target)]
        snapshots.append(Snapshot(reference))
        left, right = (inventory(s, SCHEMAS) for s in snapshots)
        report["schema_checks"] = {key: left[key] == right[key] for key in left}
        if not all(report["schema_checks"].values()):
            report["schema_differences"] = {
                key: dict(target=left[key], reference=right[key])
                for key in left
                if left[key] != right[key]
            }
            raise ValueError("Source-based database schemas differ")

        def check(table):
            schema, name = table["schemaname"], table["tablename"]
            a, b = (fingerprint(s, schema, name) for s in snapshots)
            return dict(
                table=schema + "." + name,
                target=a,
                reference=b,
                equal=(a["rows"], a["sha256"]) == (b["rows"], b["sha256"]),
            )

        tables = [
            t
            for t in left["tables"]
            if (t["schemaname"], t["tablename"]) != ("mofs_network", "build_info")
        ]
        with ThreadPoolExecutor(max_workers=workers) as pool:
            for result in pool.map(check, tables):
                report["tables"].append(result)
                write_json(output, report)
        if not all(t["equal"] for t in report["tables"]):
            raise ValueError("Reconstructed database contents differ")
        report["validation"] = validate(target)
        report.update(status="complete", identical=True)
        return report
    except BaseException as error:
        report.update(status="failed", identical=False, error=str(error))
        raise
    finally:
        for s in snapshots:
            s.close()
        write_json(output, report)
