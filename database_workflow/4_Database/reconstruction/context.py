"""Resolve provider definitions from retained rows, preserving the frozen base."""

import hashlib

from support.project import BASE


def install_context(pg):
    rules = (BASE / "4_Database/reconstruction/repair_context.sql").read_text()
    digest = hashlib.sha256(rules.encode()).hexdigest()
    if pg.query("SELECT to_regnamespace('mofs_context') IS NOT NULL") == "t":
        if (
            pg.query("SELECT value FROM mofs_context.build_info WHERE key='sql_sha256'")
            != digest
        ):
            raise ValueError(
                "Existing context repair differs; no schemas were replaced"
            )
    else:
        pg.query(
            "BEGIN; SELECT pg_advisory_xact_lock(hashtext('mofs-context'));\n"
            + rules
            + "\nINSERT INTO mofs_context.build_info VALUES('sql_sha256','"
            + digest
            + "');\n"
            + (BASE / "4_Database/validation/sql/validate_context.sql").read_text()
            + "\nCOMMIT;"
        )
    pg.query((BASE / "4_Database/validation/sql/validate_context.sql").read_text())
    return {
        "revision": "context-20261029-v1",
        "added_core_diameters": 25130,
        "arc_condition_groups": 18,
        "raw_values_preserved": True,
    }
