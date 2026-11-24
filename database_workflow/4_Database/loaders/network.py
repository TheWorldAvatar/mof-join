#!/usr/bin/env python3
"""Load a verified connection-network bundle into PostgreSQL without changing links."""

import argparse
import gzip
import json
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(BASE / "4_Database"))
from support.connection import connection_options
from support.postgres import Postgres, text_value
from support.project import digest, write_json

TABLES = {
    "entities": ("id", "kind", "dataset", "version", "source_id", "payload"),
    "links": (
        "id",
        "source",
        "target",
        "relation",
        "status",
        "evidence",
        "property_transfer",
    ),
    "observations": ("id", "subject", "payload", "assignment_scope", "status"),
}


def resolve_input(path):
    """Accept a completed analysis directory or a standalone network bundle."""
    path = Path(path)
    if (path / "FAILED.json").exists():
        raise ValueError("Input belongs to a failed run")
    if (path / "network").is_dir():
        manifest = json.loads((path / "manifest.json").read_text())
        if manifest.get("status") != "complete" or not manifest.get("network"):
            raise ValueError("Analysis-and-linking output is incomplete")
        network = path / "network"
        if verify_bundle(network) != manifest["network"]:
            raise ValueError("Network differs from the completed analysis manifest")
        return network
    verify_bundle(path)
    return path


def verify_bundle(directory):
    """Require a complete analysis product and exactly the supported table files."""
    if (directory / "FAILED.json").exists():
        raise ValueError("Network bundle belongs to a failed run")
    manifest = json.loads((directory / "manifest.json").read_text())
    if manifest.get("status") != "complete" or manifest.get("schema_version") != 1:
        raise ValueError("Expected a completed version-1 network bundle")
    if isinstance(manifest.get("material_grouping"), dict):
        raise ValueError(
            "Legacy Material network: regenerate stage 3 using the Framework schema"
        )
    if set(manifest.get("tables", {})) != set(TABLES):
        raise ValueError("Network bundle table inventory differs")
    for table, entry in manifest["tables"].items():
        name = table + ".jsonl.gz"
        if entry["file"] != name or digest(directory / name) != entry["sha256"]:
            raise ValueError("Changed network table: " + table)
    return manifest


def blocks(directory, manifest, copy_batch_rows=100_000):
    """Load bounded COPY batches in one checked, atomic transaction.

    Ending each COPY statement lets PostgreSQL execute its foreign-key
    triggers without retaining a table-sized queue of pending row events.
    """
    if copy_batch_rows < 1:
        raise ValueError("COPY batch size must be positive")
    yield b"BEGIN;\n"
    yield (BASE / "4_Database/schema/network.sql").read_bytes()
    for table, columns in TABLES.items():
        header = f"COPY mofs_network.{table}({','.join(columns)}) FROM STDIN;\n"
        yield header.encode()
        copy_open = True
        count = 0
        buffer = bytearray()
        with gzip.open(directory / (table + ".jsonl.gz"), "rt") as stream:
            for line in stream:
                if not copy_open:
                    yield header.encode()
                    copy_open = True
                row = json.loads(line)
                if set(row) != set(columns):
                    raise ValueError("Unexpected network row columns: " + table)
                values = []
                for column in columns:
                    value = row[column]
                    if column in {"payload", "evidence"}:
                        value = json.dumps(value, ensure_ascii=False, allow_nan=False)
                    values.append(text_value(value))
                buffer.extend(("\t".join(values) + "\n").encode())
                count += 1
                if len(buffer) >= 4 * 1024**2:
                    yield bytes(buffer)
                    buffer.clear()
                if count % copy_batch_rows == 0:
                    if buffer:
                        yield bytes(buffer)
                        buffer.clear()
                    yield b"\\.\n"
                    copy_open = False
                    if count % 1_000_000 == 0:
                        print(
                            f"{table}: streamed {count:,} rows",
                            file=sys.stderr,
                            flush=True,
                        )
        if copy_open:
            if buffer:
                yield bytes(buffer)
            yield b"\\.\n"
        print(f"{table}: streamed all {count:,} rows", file=sys.stderr, flush=True)
        if count != manifest["tables"][table]["rows"]:
            raise ValueError("Network table row count differs: " + table)
        yield (
            f"DO $$ BEGIN IF (SELECT count(*) FROM mofs_network.{table}) "
            f"<> {count} THEN RAISE EXCEPTION 'Network row count mismatch'; "
            "END IF; END $$;\n"
        ).encode()
    # Recheck after streaming, before committing anything.
    if verify_bundle(directory) != manifest:
        raise ValueError("Network bundle changed during loading")
    yield (BASE / "4_Database/schema/indexes.sql").read_bytes()
    if isinstance(manifest.get("framework_grouping"), dict):
        yield (BASE / "4_Database/schema/catalogue.sql").read_bytes()
        yield (BASE / "4_Database/schema/network_release.sql").read_bytes()
    yield b"COPY mofs_network.build_info(manifest) FROM STDIN;\n"
    yield (text_value(json.dumps(manifest, allow_nan=False)) + "\n").encode()
    yield b"\\.\nCOMMIT;\nANALYZE mofs_network.entities;\n"


def run(pg, network, reports):
    """Persist a prepared graph; fail if the target already has a network schema."""
    network, reports = resolve_input(network), Path(reports)
    manifest = verify_bundle(network)
    if pg.query("SELECT to_regnamespace('mofs_network') IS NOT NULL") != "f":
        raise ValueError("Target already contains mofs_network; choose a fresh target")
    reports.mkdir(parents=True, exist_ok=False)
    try:
        loaded = pg.stream(blocks(network, manifest), reports / "load.log")
        result = dict(
            status="complete",
            schema="mofs_network",
            load=loaded,
            tables=manifest["tables"],
            scientific_decisions_made=0,
            input_bundle=str(network.resolve()),
            input_manifest_sha256=digest(network / "manifest.json"),
        )
        if isinstance(manifest.get("framework_grouping"), dict):
            from validation.network import validate

            result["validation"] = validate(pg)
            result["identity_model"] = "Framework"
            result["database_schema_version"] = 2
        write_json(reports / "manifest.json", result)
        return result
    except BaseException as error:
        write_json(reports / "FAILED.json", dict(error=str(error)))
        raise


def main(argv=None):
    """Load completed analysis output into an existing PostgreSQL database."""
    parser = argparse.ArgumentParser(description=__doc__)
    connection_options(parser)
    parser.add_argument(
        "--input",
        "--network",
        dest="input",
        type=Path,
        required=True,
        help="Completed analysis directory or its standalone network/ bundle",
    )
    args = parser.parse_args(argv)
    print(json.dumps(run(Postgres(args), args.input, args.reports), indent=2))


if __name__ == "__main__":
    main()
