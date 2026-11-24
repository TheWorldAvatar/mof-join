#!/usr/bin/env python3
"""Compare SQL and SPARQL answers for the ontology extension questions."""

import argparse
import csv
import json
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1] / "questions/extension"
from database.client import (  # Marcello's psql wrapper (read-only transaction, 300 s limit)
    Database,
    arguments,
)
from questions.client import equal, sparql  # his SPARQL client and typed comparison


def table(rows, limit=60):
    if not rows:
        return ["(no rows)"]
    keys = list(rows[0].keys())

    def cell(v):
        if isinstance(v, float):
            return f"{v:.4g}"
        return "" if v is None else str(v)

    out = ["| " + " | ".join(keys) + " |", "|" + "---|" * len(keys)]
    for r in sorted(rows, key=lambda r: [cell(r.get(k)) for k in keys])[:limit]:
        out.append("| " + " | ".join(cell(r.get(k)) for k in keys) + " |")
    if len(rows) > limit:
        out.append(f"({len(rows) - limit} more rows in the json file)")
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__)
    arguments(p)
    p.add_argument("--endpoint", default="http://127.0.0.1:18081/sparql")
    p.add_argument("--out", type=Path, default=Path("results/current/extension"))
    p.add_argument("--only")
    a = p.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    db = Database(a)
    contracts = list(csv.DictReader((HERE / "contracts.tsv").open(), delimiter="\t"))
    results, md = [], ["# Extension questions: SQL against SPARQL", ""]
    for c in contracts:
        qid = c["id"]
        if a.only and qid not in a.only.split(","):
            continue
        res, outputs = dict(c), {}
        for route, ext in (("sql", "sql"), ("sparql", "rq")):
            q = (HERE / "queries" / f"{qid}.{ext}").read_text()
            t0 = time.monotonic()
            try:
                rows = db.rows(q) if route == "sql" else sparql(a.endpoint, q)
                outputs[route] = rows
                res[route] = {
                    "status": "ok",
                    "rows": len(rows),
                    "seconds": round(time.monotonic() - t0, 2),
                }
                (a.out / f"{qid}.{route}.json").write_text(
                    json.dumps(rows, indent=2) + "\n"
                )
            except Exception as e:
                res[route] = {
                    "status": "error",
                    "seconds": round(time.monotonic() - t0, 2),
                    "error": str(e)[:3000],
                }
            print(qid, route, res[route]["status"], res[route]["seconds"], flush=True)
        res["parity"] = (
            equal(outputs["sql"], outputs["sparql"]) if len(outputs) == 2 else None
        )
        results.append(res)
        md += [
            f"## {qid}. {c['title']} ({c['part']})",
            "",
            f"SQL {res['sql']['status']} ({res['sql'].get('rows', '-')} rows, {res['sql']['seconds']} s); "
            f"SPARQL {res['sparql']['status']} ({res['sparql'].get('rows', '-')} rows, {res['sparql']['seconds']} s); "
            f"same answer: {res['parity']}",
            "",
            f"Sensible if: {c['sensible_if']}",
            "",
        ]
        for route in ("sql", "sparql"):
            if res[route]["status"] == "error":
                md += [f"{route} error:", "```", res[route]["error"][:1500], "```", ""]
        if "sparql" in outputs or "sql" in outputs:
            md += table(outputs.get("sparql") or outputs.get("sql")) + [""]
    (a.out / "summary.json").write_text(json.dumps(results, indent=2) + "\n")
    md.insert(
        2,
        f"Same answer by SQL and SPARQL: {sum(r['parity'] is True for r in results)} / {len(results)}",
    )
    md.insert(3, "")
    (a.out / "answers.md").write_text("\n".join(md) + "\n")
    print("Parity:", sum(r["parity"] is True for r in results), "/", len(results))

    if not all(r["parity"] is True for r in results):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
