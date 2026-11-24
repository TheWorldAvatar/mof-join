#!/usr/bin/env python3
"""Create a read-only Ontop role and private JDBC settings. Run as a database administrator."""

import argparse
import os
import secrets
from pathlib import Path

from database.client import Database, arguments
from database.reader_access import grants_sql

p = argparse.ArgumentParser(description=__doc__)
arguments(p)
p.add_argument("--jdbc-url", required=True)
p.add_argument(
    "--properties",
    type=Path,
    default=Path(__file__).parent.parent / "results/ontop.properties",
)
a = p.parse_args()
db = Database(a)
if a.properties.exists():
    raise SystemExit(
        "Properties file already exists; choose a new path. Existing credentials were not changed."
    )
pw = secrets.token_hex(24)
sql = (
    "BEGIN; DO $$ BEGIN IF NOT EXISTS(SELECT 1 FROM pg_roles WHERE rolname='mofs_qa_reader') THEN CREATE ROLE mofs_qa_reader LOGIN; ELSE RAISE EXCEPTION 'mofs_qa_reader already exists; reuse its settings'; END IF; END $$; ALTER ROLE mofs_qa_reader PASSWORD '"
    + pw
    + "';"
)
sql += grants_sql() + "COMMIT;"
db.execute(sql)
a.properties.parent.mkdir(parents=True, exist_ok=True)
fd = os.open(a.properties, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
with os.fdopen(fd, "w") as f:
    f.write(
        f"jdbc.url={a.jdbc_url}\njdbc.driver=org.postgresql.Driver\njdbc.user=mofs_qa_reader\njdbc.password={pw}\nontop.query.defaultTimeout=300\n"
    )
print("Read-only role created. Private JDBC settings:", a.properties)
