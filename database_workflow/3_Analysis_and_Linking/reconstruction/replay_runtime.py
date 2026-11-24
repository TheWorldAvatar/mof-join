"""Configured paths and bounded PostgreSQL COPY for release reconstruction."""

import gzip
import json
import os
import subprocess
import time
from pathlib import Path

CODE = Path(__file__).resolve().parents[2]
CONFIG = json.loads(Path(os.environ["MOFS_RECONSTRUCTION_CONFIG"]).read_text())
ROOT = Path(CONFIG["output"])
CACHE = Path(CONFIG["cache"])
SOURCE_EXPORTS = Path(CONFIG["source_exports"])
PSQL = CONFIG["psql"]
ENV = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
DB = CONFIG["dbname"]


def source_path(relative):
    """Resolve a verified input address using the user's dataset YAML roots."""
    if relative not in CONFIG["source_paths"]:
        raise ValueError("Unregistered source address: " + relative)
    return Path(CONFIG["source_paths"][relative])


def query(sql):
    """Execute fail-fast SQL against only the configured reconstruction target."""
    result = subprocess.run(
        PSQL + ["-Atq", "-c", sql], capture_output=True, text=True, env=ENV
    )
    if result.returncode:
        raise RuntimeError(result.stderr)
    return result.stdout.strip()


def js(value):
    """Encode source JSON using the pinned compact serialization."""
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), default=str)


def text(value):
    """Encode one PostgreSQL text COPY field, including null and nested JSON."""
    if value is None:
        return "\\N"
    if isinstance(value, (dict, list)):
        value = js(value)
    elif isinstance(value, bool):
        value = "true" if value else "false"
    else:
        value = str(value)
    return (
        value.replace("\\", "\\\\")
        .replace("\t", "\\t")
        .replace("\n", "\\n")
        .replace("\r", "\\r")
    )


def copy(table, columns, rows, label):
    """Stream a table in one transaction; roll back if the generator fails."""
    count = 0
    started = time.monotonic()
    logpath = ROOT / (label + ".log")
    with logpath.open("w") as log:
        process = subprocess.Popen(
            PSQL, stdin=subprocess.PIPE, stdout=log, stderr=subprocess.STDOUT, env=ENV
        )
        try:
            statement = (
                "BEGIN; SET LOCAL synchronous_commit=off; COPY "
                + table
                + " ("
                + ",".join(columns)
                + ") FROM STDIN;\n"
            )
            process.stdin.write(statement.encode())
            buffer = bytearray()
            for row in rows:
                count += 1
                buffer.extend(("\t".join((text(v) for v in row)) + "\n").encode())
                if len(buffer) > 1024 * 1024:
                    process.stdin.write(buffer)
                    buffer.clear()
            if buffer:
                process.stdin.write(buffer)
            process.stdin.write(b"\\.\nCOMMIT;\n\\q\n")
            process.stdin.close()
            if process.wait():
                raise RuntimeError("COPY failed: " + str(logpath))
        except BaseException:
            process.terminate()
            process.wait()
            raise
    print(label, count, round(time.monotonic() - started, 1), flush=True)
    return count


def cached(name):
    """Iterate a checked source binding or calculated-result cache component."""
    with gzip.open(CACHE / "network" / (name + ".jsonl.gz"), "rt") as stream:
        for line in stream:
            yield json.loads(line)
