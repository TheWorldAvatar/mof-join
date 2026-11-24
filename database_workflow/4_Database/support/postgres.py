"""PostgreSQL client connections, streaming COPY and text encoding."""

import json
import os
import subprocess
import sys
import time
from pathlib import Path


class Postgres:
    def __init__(self, args):
        self.command = [args.psql, "-X", "-v", "ON_ERROR_STOP=1"]
        self.env = dict(os.environ)
        if args.service:
            self.env["PGSERVICE"] = args.service
        elif args.dbname:
            self.command += ["--dbname", args.dbname]
        else:
            raise ValueError(
                "Supply --dbname or --service for the target PostgreSQL database"
            )
        for name in ["host", "port", "username"]:
            if getattr(args, name, None):
                self.command += ["--" + name, str(getattr(args, name))]

    def query(self, sql):
        p = subprocess.run(
            self.command + ["-Atq", "-c", sql],
            env=self.env,
            text=True,
            capture_output=True,
        )
        if p.returncode:
            raise RuntimeError("PostgreSQL query failed: " + p.stderr.strip())
        return p.stdout.strip()

    def rows(self, sql):
        value = self.query("SELECT row_to_json(t)::text FROM (" + sql + ") t")
        return [json.loads(line) for line in value.splitlines() if line.strip()]

    def stream(self, blocks, log_path):
        started = last = time.monotonic()
        total = 0
        log_path = Path(log_path)
        log_path.parent.mkdir(parents=True, exist_ok=True)
        with log_path.open("w") as log:
            process = subprocess.Popen(
                self.command,
                env=self.env,
                stdin=subprocess.PIPE,
                stdout=log,
                stderr=subprocess.STDOUT,
            )
            try:
                for block in blocks:
                    process.stdin.write(block)
                    total += len(block)
                    if time.monotonic() - last > 30:
                        print(
                            f"Streamed {total / 2**30:.2f} GiB; "
                            f"{time.monotonic() - started:.0f} s",
                            file=sys.stderr,
                            flush=True,
                        )
                        last = time.monotonic()
            except BaseException:
                process.terminate()
                process.wait()
                raise
            finally:
                try:
                    process.stdin.close()
                except BrokenPipeError:
                    pass
            if process.wait():
                raise RuntimeError("PostgreSQL load failed; inspect " + str(log_path))
        return {"seconds": time.monotonic() - started, "sql_bytes": total}


def text_value(value):
    if value is None:
        return r"\N"
    value = str(value)
    if "\x00" in value:
        raise ValueError("NUL in PostgreSQL text input")
    return (
        value.replace("\\", "\\\\")
        .replace("\t", "\\t")
        .replace("\n", "\\n")
        .replace("\r", "\\r")
    )
