#!/usr/bin/env python3
"""Run the example graph queries and fail if any cannot execute."""

import argparse
import json
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1] / "questions/examples"
from questions.client import sparql


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--endpoint", required=True)
    parser.add_argument("--out", type=Path, default=Path("results/current/examples"))
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    results = []
    for path in sorted(HERE.glob("Q*.rq")):
        start = time.monotonic()
        result = {"query": path.stem}
        try:
            rows = sparql(args.endpoint, path.read_text())
            (args.out / (path.stem + ".json")).write_text(
                json.dumps(rows, indent=2) + "\n"
            )
            result.update(status="ok", rows=len(rows))
        except Exception as error:
            result.update(status="error", error=str(error))
        result["seconds"] = round(time.monotonic() - start, 3)
        results.append(result)
        print(result["query"], result["status"], result["seconds"], flush=True)
        (args.out / "summary.json").write_text(json.dumps(results, indent=2) + "\n")
    if not results or any(r["status"] != "ok" for r in results):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
