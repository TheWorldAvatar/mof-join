#!/usr/bin/env python3
"""Run paired SQL/SPARQL contracts. Save full local results, compare typed multisets."""

import argparse
import csv
import hashlib
import json
import time
from pathlib import Path

from database.client import Database, arguments

ROOT = Path(__file__).resolve().parents[1]
B = ROOT / "questions/competency"
from questions.client import equal, sparql, spearman


def main():
    p = argparse.ArgumentParser(description=__doc__)
    arguments(p)
    p.add_argument("--endpoint", default="http://127.0.0.1:18080/sparql")
    p.add_argument("--only")
    p.add_argument("--out", type=Path, default=ROOT / "results/current/benchmark")
    p.add_argument("--sql-only", action="store_true")
    a = p.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    db = Database(a)
    if not a.sql_only:
        for attempt in range(30):
            try:
                if sparql(a.endpoint, "SELECT (1 AS ?ready) WHERE {}"):
                    break
            except Exception:
                if attempt == 29:
                    raise
                time.sleep(1)
    contracts = list(csv.DictReader((B / "contracts.tsv").open(), delimiter="\t"))
    results = []
    for contract in contracts:
        qid = contract["id"]
        if a.only and qid not in a.only.split(","):
            continue
        result = dict(contract)
        outputs = {}
        for route, extension in [("sql", "sql"), ("sparql", "rq")]:
            if route == "sparql" and a.sql_only:
                continue
            query = (B / "queries" / f"{qid}.{extension}").read_text()
            started = time.monotonic()
            try:
                rows = db.rows(query) if route == "sql" else sparql(a.endpoint, query)
                outputs[route] = rows
                result[route] = {
                    "status": "ok",
                    "rows": len(rows),
                    "seconds": round(time.monotonic() - started, 3),
                    "query_sha256": hashlib.sha256(query.encode()).hexdigest(),
                }
                (a.out / f"{qid}.{route}.json").write_text(
                    json.dumps(rows, indent=2) + "\n"
                )
                if qid == "G18":
                    result[route]["spearman"] = spearman(rows)
            except Exception as e:
                result[route] = {
                    "status": "error",
                    "seconds": round(time.monotonic() - started, 3),
                    "error": str(e),
                }
            print(
                qid,
                route,
                result[route]["status"],
                result[route]["seconds"],
                flush=True,
            )
        result["parity"] = (
            equal(outputs["sql"], outputs["sparql"]) if len(outputs) == 2 else None
        )
        results.append(result)
        (a.out / "summary.json").write_text(json.dumps(results, indent=2) + "\n")
    if a.sql_only:
        print(
            "SQL queries completed:",
            sum(r["sql"]["status"] == "ok" for r in results),
            "/",
            len(results),
            "(SPARQL not run)",
        )
    else:
        print("Parity:", sum(r["parity"] is True for r in results), "/", len(results))
    if any(
        r["parity"] is False
        or any(r.get(s, {}).get("status") == "error" for s in ["sql", "sparql"])
        for r in results
    ):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
