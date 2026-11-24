"""Audit Framework decisions without coordinate or source-record payloads."""

import argparse
import gzip
import hashlib
import json
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

BASE = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(BASE / "4_Database"), str(BASE / "1_Extraction")]
from adapters.adapters import resolve
from adapters.config import load, verify_file
from support.connection import connection_options
from support.postgres import Postgres
from support.project import digest, write_json
from validation.compare_snapshot import Snapshot
from validation.network_package import verify
from validation.reconstruction_links import (
    OBSERVATION_AUDIT,
    PROVENANCE,
    RELATIONS,
    missing_query,
)

from reconstruction.network_contract import (
    EXPORTS,
    POLICY,
    POLICY_VERSION,
    RECOVERY_SUMMARY,
)

SETTINGS = (
    "SET LOCAL max_parallel_workers_per_gather=0; "
    "SET LOCAL work_mem='128MB'; SET LOCAL statement_timeout='30min'; "
)


def read(snapshot, query):
    """Run a bounded read-only query within the common exported snapshot."""
    text = snapshot.pg.query(
        snapshot.prefix()
        + SETTINGS
        + "SELECT row_to_json(t)::text FROM ("
        + query
        + ") t; ROLLBACK;"
    )
    return [json.loads(line) for line in text.splitlines() if line]


def export_table(snapshot, query, destination):
    """Stream JSON lines to deterministic gzip with bounded memory and row counts."""
    partial = destination.with_suffix(destination.suffix + ".partial")
    statement = (
        snapshot.prefix()
        + SETTINGS
        + "SET LOCAL extra_float_digits=3; SET LOCAL timezone='UTC'; "
        "SELECT row_to_json(t)::text FROM (" + query + ") t; ROLLBACK;"
    )
    started, count, plain_bytes = time.monotonic(), 0, 0
    content = hashlib.sha256()
    with tempfile.TemporaryFile() as errors, partial.open("wb") as raw:
        with gzip.GzipFile(
            filename="", fileobj=raw, mode="wb", compresslevel=1, mtime=0
        ) as output:
            with subprocess.Popen(
                snapshot.pg.command + ["-Atq", "-v", "FETCH_COUNT=1000", "-f", "-"],
                env=snapshot.pg.env,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=errors,
            ) as process:
                try:
                    # psql must receive separate statements through a script:
                    # -c with a multi-statement string buffers the complete result.
                    process.stdin.write(statement.encode())
                    process.stdin.close()
                    for block in iter(lambda: process.stdout.read(4 * 1024**2), b""):
                        count += block.count(b"\n")
                        plain_bytes += len(block)
                        content.update(block)
                        output.write(block)
                    if process.wait():
                        errors.seek(0)
                        raise RuntimeError(errors.read().decode(errors="replace"))
                except BaseException:
                    process.terminate()
                    process.wait()
                    raise
    partial.replace(destination)
    return dict(
        file=destination.name,
        rows=count,
        bytes=destination.stat().st_size,
        sha256=digest(destination),
        decoded_sha256=content.hexdigest(),
        decoded_bytes=plain_bytes,
        seconds=round(time.monotonic() - started, 3),
    )


def source_contract(config, snapshot, workers):
    """Verify all supplied source bytes against the accepted release's manifests."""
    definitions = load(config)
    reported = {
        r["dataset"]: r["manifest"]
        for r in read(snapshot, "SELECT dataset,manifest FROM mofs_reported.sources")
    }
    if set(reported) != {d["id"] for d in definitions}:
        raise ValueError("Configured datasets differ from the accepted release")
    result = {}
    for d in definitions:
        adapter = resolve(d)
        with ThreadPoolExecutor(max_workers=workers) as pool:
            artifacts = list(pool.map(lambda p: verify_file(d, p), d["paths"]))
        old = reported[d["id"]]

        def signature(items):
            return sorted((r["file"], r["bytes"], r["sha256"]) for r in items)

        if signature(artifacts) != signature(old["artifacts"]):
            raise ValueError("Accepted source artifact hashes differ: " + d["id"])
        if d["version"] != old["version"]:
            raise ValueError("Accepted source version differs: " + d["id"])
        result[d["id"]] = dict(
            version=d["version"],
            adapter=adapter.name,
            artifacts=artifacts,
            verified_against_accepted=True,
        )
    return result


def audit(snapshot, output, workers):
    """Check explicit endpoints and separately profile replay provenance."""
    result = dict(status="running", identity_model="Framework", links={})
    queries = {name: missing_query(a, b, c, d) for name, a, b, c, d in RELATIONS}
    queries.update(
        observations=OBSERVATION_AUDIT, provenance=PROVENANCE, recovery=RECOVERY_SUMMARY
    )
    with ThreadPoolExecutor(max_workers=workers) as pool:
        pending = {
            pool.submit(read, snapshot, sql): name for name, sql in queries.items()
        }
        for future in as_completed(pending):
            name = pending[future]
            rows = future.result()
            if name in ("observations", "provenance", "recovery"):
                result[name] = rows[0] if name == "observations" else rows
            else:
                result["links"][name] = rows[0]["missing"]
            print("Audited " + name, flush=True)
            write_json(output / "audit.json", result)
    broken = {k: v for k, v in result["links"].items() if v}
    broken.update(
        {
            k: v
            for k, v in result["observations"].items()
            if k.startswith("missing_") and v
        }
    )
    result.update(
        status="complete",
        dangling_links=broken,
        explicit_targets_valid=not broken,
        property_values_replayed=False,
    )
    write_json(output / "audit.json", result)
    return result


def run(args):
    """Export all recorded decisions; unresolved recipes remain explicit blockers."""
    output = args.reports.resolve()
    if output.exists():
        raise ValueError("Choose a new export directory")
    output.mkdir(parents=True)
    pg = Postgres(args)
    snapshot = Snapshot(pg)
    started = time.monotonic()
    try:
        if pg.query("SELECT to_regclass('mofs.frameworks') IS NOT NULL") != "t":
            raise ValueError("Expected the accepted Framework database")
        sources = source_contract(args.config, snapshot, args.workers)
        write_json(output / "datasets.json", sources)
        report = audit(snapshot, output, args.workers)
        manifest = dict(
            kind="accepted_framework_network",
            schema_version=POLICY_VERSION,
            content_policy=POLICY,
            status="exporting",
            identity_model="Framework",
            reference_database=args.dbname,
            dataset_contract_sha256=digest(output / "datasets.json"),
            scientific_decisions_recomputed=0,
            contains_coordinate_payloads=False,
            contains_source_record_payloads=False,
            contains_provider_property_values=False,
            files={},
            explicit_targets_valid=report["explicit_targets_valid"],
            reconstruction_ready=False,
            remaining="Property recipes and derived caches need replay validation",
            distribution="Local package; redistribution permissions not assessed",
        )
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            pending = {
                pool.submit(
                    export_table, snapshot, query, output / (name + ".jsonl.gz")
                ): name
                for name, query in EXPORTS.items()
            }
            for future in as_completed(pending):
                name = pending[future]
                manifest["files"][name] = future.result()
                print(
                    "Exported " + name + ": " + str(manifest["files"][name]["rows"]),
                    flush=True,
                )
                write_json(output / "manifest.json", manifest)
        manifest.update(status="verifying")
        write_json(output / "manifest.json", manifest)
        verify(output, allow_pending=True)
        manifest.update(status="complete", seconds=round(time.monotonic() - started, 3))
        write_json(output / "manifest.json", manifest)
        return manifest
    except BaseException as error:
        write_json(output / "FAILED.json", dict(error=str(error)))
        if (output / "manifest.json").exists():
            manifest["status"] = "failed"
            write_json(output / "manifest.json", manifest)
        raise
    finally:
        snapshot.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    connection_options(parser)
    parser.add_argument(
        "--config", type=Path, default=BASE / "1_Extraction/datasets.yaml"
    )
    parser.add_argument("--workers", type=int, choices=(1, 2), default=2)
    args = parser.parse_args()
    run(args)


if __name__ == "__main__":
    main()
