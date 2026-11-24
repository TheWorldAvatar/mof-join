#!/usr/bin/env python3
"""Inspect or extract YAML-selected sources without changing a database."""

import argparse
import importlib.metadata
import json
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
STAGE = Path(__file__).resolve().parent
sys.path.insert(0, str(STAGE))
from adapters.adapters import resolve
from adapters.config import load, sha256, verify_file
from adapters.output import Sink
from adapters.readers import Reader
from adapters.validation import check_sources


def worker(dataset, output, audit_only, config_sha):
    """Extract one resolved dataset into a new subdirectory and return its run summary.

    Verify each input before reading; record file and implementation hashes in
    manifest.json. ``audit_only`` retains fingerprints without writing row events.
    ``config_sha`` identifies the YAML saved by main(). Changes during reading
    fail the run. Errors inside the extraction block produce FAILED.json and are
    re-raised for the parent process; existing output directories are refused.
    """
    started = time.monotonic()
    adapter = resolve(dataset)
    target = output / dataset["id"]
    target.mkdir()  # Never mix or overwrite extraction runs.
    partial = target / "records.jsonl.gz.partial"
    sink = Sink(dataset, None if audit_only else partial)
    artifacts = []
    code_files = sorted((STAGE / "adapters").glob("*.py")) + [Path(__file__)]
    if ":" in dataset.get("adapter", ""):
        code_files.append(dataset["root"] / dataset["adapter"].rsplit(":", 1)[0])
    code_sha = {
        str(p.relative_to(BASE)) if p.is_relative_to(BASE) else str(p): sha256(p)
        for p in code_files
    }
    try:
        reader = Reader(adapter, sink, dataset.get("options"))
        for path in dataset["paths"]:
            before = path.stat()
            info = verify_file(dataset, path)
            artifacts.append(info)
            sink.start(info)
            if adapter.name == "generic" and len(artifacts) == 1:
                sink.issue(
                    path.name,
                    "generic_semantics_unreviewed",
                    (
                        "Fields preserved as reported; identifiers, units, sample "
                        "context and admission need an adapter or explicit review."
                    ),
                )
            reader.read(path)
            after = path.stat()
            if (before.st_size, before.st_mtime_ns, before.st_ino) != (
                after.st_size,
                after.st_mtime_ns,
                after.st_ino,
            ):
                raise ValueError("Input changed during reading: " + str(path))
        sink.close()
        if code_sha != {
            str(p.relative_to(BASE)) if p.is_relative_to(BASE) else str(p): sha256(p)
            for p in code_files
        }:
            raise ValueError(
                "Reader code changed during extraction; rerun against a fixed revision"
            )
        result = dict(
            status="complete",
            schema_version=1,
            dataset=dataset["id"],
            version=dataset["version"],
            adapter=adapter.name,
            adapter_version=adapter.version,
            source={
                k: dataset[k]
                for k in ("name", "provider_record", "components")
                if k in dataset
            },
            config_sha256=config_sha,
            options=dataset.get("options", {}),
            code_sha256=code_sha,
            runtime=dict(
                python=sys.version,
                packages={
                    p: importlib.metadata.version(p)
                    for p in ("PyYAML", "ijson", "openpyxl")
                },
            ),
            verification=dataset["verify"],
            audit_only=audit_only,
            artifacts=artifacts,
            elapsed_seconds=round(time.monotonic() - started, 3),
            **sink.summary(),
        )
        if not audit_only:
            partial.rename(target / "records.jsonl.gz")
            result["event_file_sha256"] = sha256(target / "records.jsonl.gz")
        (target / "manifest.json").write_text(
            json.dumps(result, indent=2, ensure_ascii=False) + "\n"
        )
        return {
            k: result[k]
            for k in (
                "dataset",
                "status",
                "adapter",
                "counts",
                "issues",
                "elapsed_seconds",
            )
        }
    except Exception as error:
        sink.close()
        (target / "FAILED.json").write_text(
            json.dumps(dict(error=str(error), artifacts=artifacts), indent=2) + "\n"
        )
        raise


def main(argv=None):
    """Run the plan/extraction CLI and return zero on success, one on failure.

    Plan resolves configuration without reading dataset contents. Check verifies
    selected source files without extracting rows or writing output. Run starts
    one worker per dataset, bounded by --workers, and writes
    a combined run.json. A failed dataset makes the overall run fail even when
    other workers succeed. No PostgreSQL data or material IDs are changed.
    """
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=["plan", "check", "run"])
    p.add_argument("--config", type=Path, default=BASE / "1_Extraction/datasets.yaml")
    p.add_argument(
        "--datasets", default="all", help="Comma-separated dataset IDs, or all"
    )
    p.add_argument("--output", type=Path)
    p.add_argument("--workers", type=int, default=1)
    p.add_argument(
        "--audit-only",
        action="store_true",
        help=(
            "Read every row and CIF byte, keep fingerprints instead of raw event files"
        ),
    )
    args = p.parse_args(argv)
    try:
        datasets = load(args.config, args.datasets)
        plan = []
        for d in datasets:
            adapter = resolve(d)
            Reader(adapter, None, d.get("options"))  # Check options before writing.
            plan.append(
                dict(
                    dataset=d["id"],
                    version=d["version"],
                    adapter=adapter.name,
                    files=len(d["paths"]),
                    bytes=sum(f.stat().st_size for f in d["paths"]),
                    verification=d["verify"],
                    interpretation="source records only; no material merges",
                )
            )
        if args.action == "plan":
            print(json.dumps(plan, indent=2))
            return 0
        if args.action == "check":
            files = check_sources(datasets, args.workers)
            result = dict(
                passed=True,
                datasets=len(datasets),
                file_count=len(files),
                bytes=sum(item["bytes"] for item in files),
                files=files,
            )
            print(json.dumps(result, indent=2))
            return 0
        if args.output is None:
            p.error("run requires --output (a new directory)")
        if not 1 <= args.workers <= 24:
            p.error("--workers must be between 1 and 24")
        output = args.output.resolve()
        if output.exists():
            raise ValueError(
                "Choose a new output directory; existing runs are never overwritten"
            )
        output.mkdir(parents=True)
        config_sha = sha256(args.config)
        (output / "configuration.yaml").write_bytes(args.config.read_bytes())
        results, failures = [], []
        with ProcessPoolExecutor(max_workers=args.workers) as pool:
            tasks = {
                pool.submit(worker, d, output, args.audit_only, config_sha): d["id"]
                for d in datasets
            }
            for future in as_completed(tasks):
                key = tasks[future]
                try:
                    result = future.result()
                    results.append(result)
                    print(json.dumps(result), flush=True)
                except Exception as error:
                    failures.append(dict(dataset=key, error=str(error)))
                    print(key + ": " + str(error), file=sys.stderr, flush=True)
        (output / "run.json").write_text(
            json.dumps(
                dict(passed=not failures, results=results, failures=failures), indent=2
            )
            + "\n"
        )
        return int(bool(failures))
    except Exception as error:
        print("Error: " + str(error), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
