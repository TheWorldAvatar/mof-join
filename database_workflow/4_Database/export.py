#!/usr/bin/env python3
"""Validate and export a complete saved-base or revised PostgreSQL release."""

import argparse
import json
import os
import subprocess
import time
from pathlib import Path

from support.postgres import Postgres
from support.project import digest
from validation.commands import validate

BASE_SCHEMAS = (
    "mofs",
    "mofs_source_data",
    "mofs_registry",
    "mofs_clean",
    "mofs_recovered",
    "mofs_context",
    "mofs_quality",
    "mofs_links",
)
REVISED_SCHEMAS = BASE_SCHEMAS + ("mofs_reported", "mofs_release")


def export(args):
    """Refuse incomplete releases or overwrites; publish only a checked archive."""
    target = args.output.resolve()
    partial = target.with_name(target.name + ".partial")
    manifest = target.with_suffix(target.suffix + ".json")
    if any(path.exists() for path in [target, partial, manifest]):
        raise ValueError("Output already exists; no files were replaced.")
    args.service = None
    pg = Postgres(args)
    validation = validate(
        pg,
        target.with_name(target.name + ".validation"),
        kind=getattr(args, "kind", "auto"),
        database_only=True,
    )
    schemas = REVISED_SCHEMAS if validation["kind"] == "revised" else BASE_SCHEMAS
    if validation.get("reconstruction_mode") == "sources_and_decisions":
        schemas = tuple(s for s in REVISED_SCHEMAS if s != "mofs_registry")
    elif validation.get("identity_model") == "Framework":
        schemas += ("mofs_audit",)
    target.parent.mkdir(parents=True, exist_ok=True)
    command = [
        args.pg_dump,
        "--format=custom",
        "--compress=6",
        "--no-owner",
        "--no-privileges",
        "--dbname",
        args.dbname,
        "--file",
        str(partial),
    ]
    for name in ["host", "port", "username"]:
        if getattr(args, name, None):
            command += ["--" + name, str(getattr(args, name))]
    for schema in schemas:
        command += ["--schema", schema]
    started = time.monotonic()
    subprocess.run(command, env=pg.env, check=True)
    toc = subprocess.run(
        [args.pg_restore, "--list", str(partial)],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    for schema in schemas:
        if " SCHEMA - " + schema + " " not in toc:
            raise RuntimeError("Missing schema: " + schema)
    checksum = digest(partial)
    partial.rename(target)
    info = dict(
        kind=validation["kind"],
        filename=target.name,
        bytes=target.stat().st_size,
        sha256=checksum,
        schemas=list(schemas),
        qa_cache_included=False,
        validation=validation,
        seconds=round(time.monotonic() - started, 1),
        archive_contents_readable=True,
        source_database=args.dbname,
    )
    manifest.write_text(json.dumps(info, indent=2) + "\n")
    return info


def main(argv=None):
    """Export a release using the same connection for validation and pg_dump."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dbname", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument(
        "--kind", choices=["auto", "curated", "revised"], default="auto"
    )
    parser.add_argument("--host")
    parser.add_argument("--port")
    parser.add_argument("--username")
    parser.add_argument("--pg-dump", default="pg_dump")
    parser.add_argument("--pg-restore", default="pg_restore")
    parser.add_argument("--psql", default=os.environ.get("PSQL", "psql"))
    args = parser.parse_args(argv)
    print(json.dumps(export(args), indent=2))


if __name__ == "__main__":
    main()
