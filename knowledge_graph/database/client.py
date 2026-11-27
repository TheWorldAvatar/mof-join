"""Small PostgreSQL client wrapper. Credentials use normal libpq settings."""

import json
import os
import subprocess

# time limit of one SQL answer (a PostgreSQL interval); raise it on a slow machine
TIMEOUT = os.environ.get("MOFS_SQL_TIMEOUT", "300s").replace("'", "")


class Database:
    def __init__(self, args):
        self.cmd = [
            args.psql,
            "-X",
            "-w",
            "-v",
            "ON_ERROR_STOP=1",
            "--dbname",
            args.dbname,
        ]
        for key in ("host", "port", "username"):
            if getattr(args, key, None):
                self.cmd += ["--" + key, str(getattr(args, key))]

    def execute(self, sql):
        p = subprocess.run(
            self.cmd + ["-Atq", "-f", "-"], input=sql, text=True, capture_output=True
        )
        if p.returncode:
            raise RuntimeError(p.stderr[-6000:])
        return p.stdout.strip()

    def rows(self, sql):
        return [
            json.loads(x)
            for x in self.execute(
                "BEGIN READ ONLY; SET LOCAL statement_timeout='"
                + TIMEOUT
                + "'; SELECT row_to_json(q) FROM ("
                + sql.rstrip("; \n")
                + ") q; COMMIT;"
            ).splitlines()
            if x
        ]


def arguments(p):
    p.add_argument("--psql", default=os.environ.get("PSQL", "psql"))
    p.add_argument("--dbname", default=os.environ.get("PGDATABASE", "mofs_frameworks"))
    p.add_argument("--host", default=os.environ.get("PGHOST"))
    p.add_argument("--port", default=os.environ.get("PGPORT"))
    p.add_argument("--username", default=os.environ.get("PGUSER"))
