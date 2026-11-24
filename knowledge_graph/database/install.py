#!/usr/bin/env python3
"""Build a derived query interface without changing the release tables."""

import argparse
import time
from pathlib import Path

from database.client import Database, arguments
from database.reader_access import grants_sql


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    arguments(parser)
    parser.add_argument("--replace", action="store_true")
    args = parser.parse_args()
    db = Database(args)
    required = (
        "mofs_clean.observations",
        "mofs_recovered.pore_observations",
        "mofs_context.core_observations",
        "mofs_quality.observation_overrides",
        "mofs_release.park_procedures",
        "mofs_release.nist_curves",
        "mofs_release.frameworks",
    )
    for relation in required:
        if db.execute(f"SELECT to_regclass('{relation}') IS NOT NULL") != "t":
            raise SystemExit(f"Required release relation missing: {relation}")
    exists = (
        db.execute("SELECT count(*) FROM pg_namespace WHERE nspname='mofs_qa'") == "1"
    )
    if exists:
        owner = db.execute("SELECT value FROM mofs_qa.build_info WHERE key='owner'")
        if not args.replace or owner != "local-stack-curated-v1":
            raise SystemExit(
                "Existing query interface: use --replace for this interface only."
            )
    sql = "BEGIN; SELECT pg_advisory_xact_lock(hashtext('local-stack-curated'));\n"
    if exists:
        sql += "DROP SCHEMA mofs_qa CASCADE;\n"
    sql += "CREATE SCHEMA mofs_qa;\n"
    folder = Path(__file__).parent / "sql"
    for name in ("interface.sql", "retained.sql", "validate.sql"):
        sql += (folder / name).read_text() + "\n"
    sql += grants_sql() + "COMMIT;"
    started = time.monotonic()
    db.execute(sql)
    print(f"Query interface installed in {time.monotonic() - started:.1f} seconds.")


if __name__ == "__main__":
    main()
