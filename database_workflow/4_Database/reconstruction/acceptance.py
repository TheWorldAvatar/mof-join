"""Automatic observation acceptance and context rules; PostgreSQL inputs only."""

import hashlib
import json

from support.project import BASE


def install_acceptance(pg):
    rules = (BASE / "4_Database/reconstruction/acceptance_rules.sql").read_text()
    validation = (
        BASE / "4_Database/validation/sql/validate_acceptance.sql"
    ).read_text()
    if pg.query("SELECT to_regnamespace('mofs_clean') IS NOT NULL") == "t":
        old = pg.query(
            (
                "SELECT value::jsonb->>'sql/clean.sql' FROM mofs_clean.build_info "
                "WHERE key='code_sha256'"
            )
        )
        if old != hashlib.sha256(rules.encode()).hexdigest():
            raise ValueError(
                "Existing acceptance rules differ; no dependent schemas were replaced"
            )
        pg.query(validation)
        return {"status": "validated_existing", "raw_values_preserved": True}
    topology = pg.query(
        "SELECT sha256 FROM mofs_source_data.imports WHERE source='core2019_topology'"
    )

    def q(v):
        return "'" + v.replace("'", "''") + "'"

    metadata = {
        "owner": "mofs-stage15-v1",
        "source_release": "20261021",
        "core2019_topology_sha256": topology,
        "code_sha256": json.dumps(
            {"sql/clean.sql": hashlib.sha256(rules.encode()).hexdigest()}
        ),
        "workflow": "aggregation_restore_20261029",
    }
    sql = (
        "BEGIN; SELECT pg_advisory_xact_lock(hashtext('mofs-stage15'));\n"
        "CREATE SCHEMA mofs_clean;\n"
    )
    sql += (
        "CREATE TABLE mofs_clean.build_info(key text PRIMARY KEY,value text NOT "
        "NULL);\n"
    )
    sql += (
        "INSERT INTO mofs_clean.build_info VALUES "
        + ",".join("(" + q(k) + "," + q(v) + ")" for k, v in metadata.items())
        + ";\n"
    )
    sql += (
        "INSERT INTO mofs_clean.build_info "
        "VALUES('created_at',current_timestamp::text);\n"
    )
    sql += (
        "CREATE VIEW mofs_clean.core2019_topology_input AS SELECT * FROM "
        "mofs_source_data.core2019_topology;\n"
    )
    pg.query(sql + rules + "\n" + validation + "\nCOMMIT;")
    return {"status": "created", "raw_values_preserved": True}
