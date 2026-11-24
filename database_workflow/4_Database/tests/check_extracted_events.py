#!/usr/bin/env python3
"""Verify written extraction events against their manifests, including every row."""

import argparse
import gzip
import hashlib
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path[:0] = [
    str(Path(__file__).resolve().parents[2] / stage)
    for stage in (
        "1_Extraction",
        "2_Interpretation",
        "3_Analysis_and_Linking",
        "4_Database",
    )
]

BASE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(BASE / "1_Extraction"))
from adapters.config import sha256
from adapters.output import digest, row_fingerprint
from adapters.readers import js


def check(directory):
    manifest = json.loads((directory / "manifest.json").read_text())
    if manifest.get("status") != "complete":
        raise ValueError("Incomplete extraction")
    if manifest["audit_only"]:
        raise ValueError("No events in an audit-only run")
    path = directory / "records.jsonl.gz"
    if sha256(path) != manifest["event_file_sha256"]:
        raise ValueError("Changed event file: " + str(path))
    tables, results, structures = {}, {}, {}
    with gzip.open(path, "rt") as stream:
        for line in stream:
            e = json.loads(line)
            if e["kind"] == "table":
                if e["table_id"] in tables:
                    raise ValueError("Duplicate table ID")
                tables[e["table_id"]] = dict(
                    event=e, hasher=hashlib.sha256(), rows=0, blank=0
                )
            elif e["kind"] == "record":
                t = tables[e["table_id"]]
                h = hashlib.sha256(js(t["event"]["headers"]).encode() + b"\0")
                h.update(js(e["payload"]).encode())
                if h.hexdigest() != e["content_sha256"]:
                    raise ValueError("Payload changed in serialization")
                if e["ordinal"] != t["rows"] + 1:
                    raise ValueError("Nonconsecutive ordinal")
                if e["record_id"] != digest(
                    [e["table_id"], e["ordinal"], e["locator"]]
                ):
                    raise ValueError("Record ID does not describe its source position")
                row_fingerprint(
                    t["hasher"],
                    e["ordinal"],
                    e["locator"],
                    e["content_sha256"],
                    e["blank"],
                )
                t["rows"] += 1
                t["blank"] += int(e["blank"])
            elif e["kind"] == "table_end":
                t = tables.pop(e["table_id"])
                if (t["rows"], t["blank"], t["hasher"].hexdigest()) != (
                    e["row_count"],
                    e["blank_count"],
                    e["rows_sha256"],
                ):
                    raise ValueError("Table digest/count mismatch")
                results[e["artifact"], e["locator"]] = e
            elif e["kind"] == "structure":
                key = (e["artifact"], e["locator"])
                if key in structures:
                    raise ValueError("Duplicate structure event")
                structures[key] = e["sha256"]
    if tables:
        raise ValueError("Unfinished table events")
    expected_tables = {(t["artifact"], t["locator"]): t for t in manifest["tables"]}
    if set(results) != set(expected_tables):
        raise ValueError("Table inventory differs")
    for key, expected in expected_tables.items():
        for field, value in expected.items():
            if results[key][field] != value:
                raise ValueError("Table metadata changed")
    expected_structures = {
        (m["artifact"], m["locator"]): m["sha256"]
        for m in manifest["members"]
        if m["format"] == ".cif" and m["sha256"]
    }
    if structures != expected_structures:
        raise ValueError("Structure inventory differs")
    return dict(
        dataset=manifest["dataset"],
        passed=True,
        records=sum(t["row_count"] for t in results.values()),
        structures=len(structures),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--run", type=Path, required=True)
    p.add_argument("--workers", type=int, default=4)
    a = p.parse_args()
    run = json.loads((a.run / "run.json").read_text())
    if not run["passed"]:
        raise ValueError("Extraction run has failed datasets")
    directories = sorted(p.parent for p in a.run.glob("*/manifest.json"))
    if {d.name for d in directories} != {r["dataset"] for r in run["results"]}:
        raise ValueError("Dataset manifest inventory differs from run inventory")
    with ProcessPoolExecutor(max_workers=a.workers) as pool:
        results = list(pool.map(check, directories))
    if not results:
        raise ValueError("No extraction outputs found")
    (a.run / "event_roundtrip.json").write_text(
        json.dumps(dict(passed=True, results=results), indent=2) + "\n"
    )
    print(json.dumps(results, indent=2))
