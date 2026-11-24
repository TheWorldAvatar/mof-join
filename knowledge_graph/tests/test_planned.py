#!/usr/bin/env python3
"""Run the SQL answers to the planned questions and fail if any cannot execute."""

import argparse
import json
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1] / "questions/planned"
from database.client import Database, arguments


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    arguments(parser)
    parser.add_argument("--out", type=Path, default=Path("results/current/planned"))
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    db = Database(args)
    results = []
    for path in sorted((HERE / "queries").glob("*.sql")):
        start = time.monotonic()
        result = {"query": path.stem}
        try:
            rows = db.rows(path.read_text())
            (args.out / (path.stem + ".json")).write_text(
                json.dumps(rows, indent=2) + "\n"
            )
            result.update(status="ok", rows=len(rows))
        except Exception as error:
            result.update(status="error", error=str(error)[:3000])
        result["seconds"] = round(time.monotonic() - start, 3)
        results.append(result)
        print(result["query"], result["status"], result["seconds"], flush=True)
        (args.out / "summary.json").write_text(json.dumps(results, indent=2) + "\n")
    if not results or any(r["status"] != "ok" for r in results):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
