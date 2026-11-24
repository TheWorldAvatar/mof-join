#!/usr/bin/env python3
"""Check source interpreters on bounded samples from every extracted table."""

import argparse
import gzip
import json
import sys
from collections import Counter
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
sys.path.insert(0, str(BASE / "2_Interpretation"))
from interpretation.common import decode
from interpretation.registry import resolve
from interpretation.structures import claims


def check(task):
    """Sample each table and summarize typed assertions without changing source data."""
    directory, limit = task
    manifest = json.loads((directory / "manifest.json").read_text())
    _, adapter = resolve(manifest["dataset"])
    _, basic = resolve(manifest["dataset"], enrichment=False)
    counts, relations, statuses, tables, seen = (
        Counter(),
        Counter(),
        Counter(),
        {},
        Counter(),
    )
    errors = []
    with gzip.open(directory / "records.jsonl.gz", "rt") as stream:
        for line in stream:
            if (
                line.startswith('{"schema_version":1,"kind":"record",')
                and tables
                and all(seen[key] >= limit for key in tables)
            ):
                continue
            event = json.loads(line)
            kind = event["kind"]
            if kind == "table":
                tables[event["table_id"]] = event
            elif kind == "table_end":
                tables.pop(event["table_id"])
            elif kind == "record":
                tid = event["table_id"]
                if seen[tid] >= limit:
                    continue
                seen[tid] += 1
                table = dict(tables[tid], record_locator=event["locator"])
                fields, _, _ = decode(event["payload"], table["headers"])
                try:
                    out = adapter.interpret(fields, table)
                    base = basic.interpret(fields, table)
                    if base["observations"] != out["observations"]:
                        raise ValueError(
                            "Enrichment changed required property interpretation"
                        )
                    json.dumps(out, allow_nan=False)
                    for key in (
                        "identifiers",
                        "relationships",
                        "observations",
                        "labels",
                    ):
                        counts[key] += len(out[key])
                    relations.update(x["relation"] for x in out["relationships"])
                    statuses.update(x["status"] for x in out["observations"])
                    counts["records"] += 1
                except Exception as error:
                    if len(errors) < 20:
                        errors.append(
                            dict(
                                table=table["locator"],
                                record=event["locator"],
                                error=str(error),
                            )
                        )
                    counts["errors"] += 1
            elif kind == "structure":
                counts["structure_references"] += 1
                if counts["structure_references"] <= limit:
                    claims(event, adapter)
    return dict(
        dataset=manifest["dataset"],
        rule_version=adapter.VERSION,
        counts=dict(counts),
        relations=dict(relations),
        statuses=dict(statuses),
        tables_sampled=len(seen),
        errors=errors,
        scope=f"First {limit} records per table; no population coverage inference",
    )


def main():
    """Run the read-only sample check across available extraction directories."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--extractions", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--per-table", type=int, default=25)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--datasets", help="Optional comma-separated source IDs")
    args = parser.parse_args()
    tasks = [
        (p.parent, args.per_table)
        for p in sorted(args.extractions.glob("*/manifest.json"))
    ]
    if args.datasets:
        selected = set(args.datasets.split(","))
        tasks = [task for task in tasks if task[0].name in selected]
        if {task[0].name for task in tasks} != selected:
            parser.error("Unknown dataset selection")
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        rows = []
        for row in pool.map(check, tasks):
            print(row["dataset"], row["counts"], flush=True)
            rows.append(row)
    result = dict(passed=all(not r["counts"].get("errors") for r in rows), sources=rows)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + "\n")
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
