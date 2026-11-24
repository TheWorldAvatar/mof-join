"""Validate accepted-base counts, assignments, properties and reference queries."""

import gzip
import json
import sys

from reconstruction.artifacts import REQUIRED
from support.project import BASE, check_inputs, load, local_path, write_json


def validate(pg, reports, database_only=False):
    checks = []

    def check(name, actual, expected):
        checks.append(
            {
                "check": name,
                "actual": actual,
                "expected": expected,
                "passed": actual == expected,
            }
        )
        write_json(reports / "validation.json", checks)
        display = actual
        if isinstance(actual, (list, dict)):
            display = f"{len(actual)} items (details in validation.json)"
        print(
            name,
            display,
            "OK" if actual == expected else "FAILED",
            file=sys.stderr,
            flush=True,
        )

    manifest = load(BASE / "4_Database/reconstruction/reference/table_counts.json")[
        "tables"
    ]
    actual_tables = pg.query(
        "SELECT tablename FROM pg_tables WHERE schemaname='mofs' ORDER BY tablename"
    ).splitlines()
    check("Release table inventory", actual_tables, sorted(manifest))
    for table, row in manifest.items():
        if not table.replace("_", "").isalnum():
            raise ValueError("Unexpected table name in manifest")
        check(
            "Rows: " + table,
            int(pg.query('SELECT count(*) FROM mofs."' + table + '"')),
            row["rows"],
        )
    source_config = load(
        BASE / "4_Database/reconstruction/reference/table_counts.json"
    )["source_data"]
    check(
        "Supplemental source tables",
        pg.query(
            (
                "SELECT tablename FROM pg_tables WHERE "
                "schemaname='mofs_source_data' ORDER BY tablename"
            )
        ).splitlines(),
        ["core2019_topology", "imports"],
    )
    check(
        "CoRE topology input rows",
        int(pg.query("SELECT count(*) FROM mofs_source_data.core2019_topology")),
        source_config["rows"],
    )
    check(
        "CoRE topology input file hash",
        pg.query(
            (
                "SELECT sha256 FROM mofs_source_data.imports WHERE "
                "source='core2019_topology'"
            )
        ),
        source_config["input_sha256"],
    )
    check(
        "CoRE topology complete content",
        pg.query(source_config["content_digest_sql"]),
        source_config["content_sha256"],
    )
    expected_registry = next(
        x["rows"]
        for x in load(BASE / "4_Database/reconstruction/reference/artifacts.json")[
            "artifacts"
        ]
        if x["path"] == REQUIRED[1]
    )
    check(
        "Registry rows including reserved IDs",
        int(pg.query("SELECT count(*) FROM mofs_registry.material_ids")),
        expected_registry,
    )
    invariants = {
        ("Every material has coordinates"): (
            "SELECT count(*) FROM mofs.mofs m WHERE NOT EXISTS "
            "(SELECT 1 FROM mofs.representations r WHERE "
            "r.mof_id=m.mof_id)"
        ),
        ("Every representation has a material"): (
            "SELECT count(*) FROM mofs.representations r LEFT JOIN "
            "mofs.mofs m USING(mof_id) WHERE m.mof_id IS NULL"
        ),
        ("Accepted assignments support every observation"): (
            "SELECT count(*) FROM mofs.observations o LEFT JOIN "
            "mofs.accepted_entries a USING(entity_id) WHERE "
            "a.entity_id IS NULL OR a.mof_id<>o.mof_id"
        ),
        ("Explicit representation assignments are consistent"): (
            "SELECT count(*) FROM mofs.observations o LEFT JOIN "
            "mofs.representations r USING(representation_id) WHERE "
            "o.representation_id IS NOT NULL AND "
            "(r.representation_id IS NULL OR r.mof_id<>o.mof_id)"
        ),
        ("Density methods repaired"): (
            "SELECT count(*) FROM mofs.observations WHERE method LIKE '[[%'"
        ),
        ("Units and methods retained"): (
            "SELECT count(*) FROM mofs.observations WHERE unit IS "
            "NULL OR method IS NULL"
        ),
        ("Coordinate payloads retained"): (
            "SELECT count(*) FROM mofs.representations WHERE "
            "coordinate_payload IS NULL OR "
            "octet_length(coordinate_payload)=0"
        ),
        ("Persistent material IDs retained"): (
            "SELECT count(*) FROM mofs.mofs m LEFT JOIN "
            "mofs_registry.material_ids i USING(material_key) WHERE "
            "i.mof_id IS NULL OR i.mof_id<>m.mof_id"
        ),
        ("Primary assignments unambiguous before filtering"): (
            "SELECT count(*) FROM mofs.accepted_entries a JOIN "
            "mofs.entry_links l USING(entity_id) WHERE "
            "l.original_candidate_materials<>1"
        ),
    }
    for name, sql in invariants.items():
        check(name, int(pg.query(sql)), 0)
    if not database_only:
        check_inputs([REQUIRED[2]])
        with gzip.open(local_path(REQUIRED[2]), "rt", encoding="utf-8") as stream:
            expected_answers = json.load(stream)
        # Normalize the MOFSimplify method label for the fixture comparison.
        for row in expected_answers.get("FIQCEN_densities", []):
            if row.get("source") == "mofsimplify" and str(
                row.get("method", "")
            ).startswith("[["):
                row["method"] = "within_row_density_ratios_v1"
        for item in load(
            BASE / "4_Database/reconstruction/reference/query_checks.json"
        ):
            actual = pg.rows(item["sql"])
            check("Query: " + item["name"], actual, expected_answers[item["name"]])
    recovery = load(BASE / "4_Database/reconstruction/reference/recovery.json")
    check(
        "Recovery manifest",
        pg.query(
            (
                "SELECT manifest_sha256 FROM mofs_recovered.imports "
                "WHERE run_id='property-recovery-v1'"
            )
        ),
        recovery["manifest_sha256"],
    )
    pg.query((BASE / "4_Database/validation/sql/validate_acceptance.sql").read_text())
    pg.query((BASE / "4_Database/validation/sql/validate_recovery.sql").read_text())
    check(
        "Accepted scalar observations including recovery",
        int(pg.query("SELECT count(*) FROM mofs_recovered.all_observations")),
        recovery["counts"]["previous_accepted_scalar_observations"]
        + recovery["counts"]["added_scalar_observations"],
    )
    check(
        "Retained sanitization failures",
        int(
            pg.query(
                (
                    "SELECT count(*) FROM mofs_recovered.fragment_outputs "
                    "WHERE accepted AND NOT sanitizes"
                )
            )
        ),
        recovery["counts"]["retained_sanitization_failures"],
    )
    check("Frozen source rules and recovered-property invariants", True, True)
    pg.query((BASE / "4_Database/validation/sql/validate_context.sql").read_text())
    check(
        "Context interpretation SQL",
        pg.query("SELECT value FROM mofs_context.build_info WHERE key='sql_sha256'"),
        __import__("hashlib")
        .sha256((BASE / "4_Database/reconstruction/repair_context.sql").read_bytes())
        .hexdigest(),
    )
    check(
        "Accepted observations including context repair",
        int(pg.query("SELECT count(*) FROM mofs_context.all_observations")),
        19946144,
    )
    pg.query((BASE / "4_Database/validation/sql/validate_quality.sql").read_text())
    check(
        "Quality interpretation SQL",
        pg.query("SELECT value FROM mofs_quality.build_info WHERE key='sql_sha256'"),
        __import__("hashlib")
        .sha256((BASE / "4_Database/reconstruction/repair_quality.sql").read_bytes())
        .hexdigest(),
    )
    check("Quality and query-contract invariants", True, True)
    from reconstruction.relationships import validate_relationships

    check(
        "Saved relationship evidence and endpoint integrity",
        validate_relationships(pg)["passed"],
        True,
    )
    if not all(x["passed"] for x in checks):
        raise RuntimeError(
            "Validation failed; inspect " + str(reports / "validation.json")
        )
    return {
        "passed": True,
        "checks": len(checks),
        "scope": "Database invariants; five frozen reference-query checks omitted"
        if database_only
        else "Database invariants and frozen reference queries",
    }
