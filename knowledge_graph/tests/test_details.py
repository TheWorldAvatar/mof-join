#!/usr/bin/env python3
"""Validate the paired queries used to complete the competency-question answers."""

import argparse
import json
import time
from pathlib import Path

from database.client import Database, arguments
from questions.client import equal, sparql
from questions.details import DETAILS


def main():
    p = argparse.ArgumentParser(description=__doc__)
    arguments(p)
    p.add_argument("--endpoint", default="http://127.0.0.1:18080/sparql")
    p.add_argument(
        "--out",
        type=Path,
        default=Path(__file__).resolve().parent.parent / "results/current/details",
    )
    a = p.parse_args()
    d = Database(a)
    a.out.mkdir(parents=True, exist_ok=True)
    results = []
    for qid, queries in DETAILS.items():
        for name, sql, rq in queries:
            start = time.monotonic()
            left = d.rows(sql)
            right = sparql(a.endpoint, rq)
            ok = equal(left, right)
            r = {
                "question": qid,
                "detail": name,
                "passed": ok,
                "seconds": round(time.monotonic() - start, 3),
                "sql": left,
                "sparql": right,
            }
            results.append(r)
            (a.out / (qid + "." + name + ".json")).write_text(
                json.dumps(r, indent=2) + "\n"
            )
            print(qid, name, ok, len(left), flush=True)
    (a.out / "summary.json").write_text(json.dumps(results, indent=2) + "\n")
    if not all(x["passed"] for x in results):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
