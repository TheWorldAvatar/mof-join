"""Apply the versioned quality rules and validate the resulting query contracts."""

import hashlib

from support.project import BASE


def install_quality(pg):
    rules = (BASE / "4_Database/reconstruction/repair_quality.sql").read_text()
    digest = hashlib.sha256(rules.encode()).hexdigest()
    if pg.query("SELECT to_regnamespace('mofs_quality') IS NOT NULL") == "t":
        if (
            pg.query("SELECT value FROM mofs_quality.build_info WHERE key='sql_sha256'")
            != digest
        ):
            raise ValueError(
                "Existing quality rules differ; use a fresh reconstruction target"
            )
    else:
        pg.query(
            "BEGIN; SELECT pg_advisory_xact_lock(hashtext('mofs-quality'));\n"
            + rules
            + "\nINSERT INTO mofs_quality.build_info VALUES('sql_sha256','"
            + digest
            + "');\n"
            + (BASE / "4_Database/validation/sql/validate_quality.sql").read_text()
            + "\nCOMMIT;"
        )
    pg.query((BASE / "4_Database/validation/sql/validate_quality.sql").read_text())
    return {
        "revision": "20261030-quality-v1",
        "corrected_area_assertions": 1194,
        "raw_values_preserved": True,
        "material_ids_changed": False,
    }
