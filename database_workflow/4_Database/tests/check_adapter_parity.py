#!/usr/bin/env python3
"""Compare extraction manifests against a reference raw-import database.

Read the SQLite reference without modifying it. Compare table schemas, ordered
row fingerprints and indexed CIF checksums. SQLite is a test input, not an
extraction output.
"""

import argparse
import hashlib
import json
import sqlite3
import sys
import time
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
from adapters.output import row_fingerprint


def check(run, baseline, sources=None):
    start = time.monotonic()
    c = sqlite3.connect(baseline.resolve().as_uri() + "?mode=ro", uri=True)
    c.execute("PRAGMA query_only=ON")
    available = {r[0] for r in c.execute("SELECT DISTINCT source FROM source_tables")}
    selected = sources or sorted(available)
    results = []
    for source in selected:
        manifest = json.loads((run / source / "manifest.json").read_text())
        if manifest["status"] != "complete":
            raise ValueError("Incomplete new extraction: " + source)
        tables = {
            (Path(t["artifact"]).name, t["locator"]): t for t in manifest["tables"]
        }
        members = {
            (Path(m["artifact"]).name, m["locator"]): m["sha256"]
            for m in manifest["members"]
            if m["sha256"]
        }
        artifacts = {Path(a["file"]).name: a["sha256"] for a in manifest["artifacts"]}
        if len(artifacts) != len(manifest["artifacts"]):
            raise ValueError("Ambiguous artifact basenames")
        errors, expected_keys, expected_members = [], set(), set()
        rows = structures = 0
        for aid, path, sha in c.execute(
            "SELECT id,path,sha256 FROM artifacts WHERE source=?", (source,)
        ):
            filename = Path(path).name
            if artifacts.get(filename) != sha:
                errors.append("artifact: " + filename)
            for tid, locator, fmt, headers, role, count, blanks in c.execute(
                (
                    "SELECT id,locator,format,headers_json,role,row_count,bla"
                    "nk_count FROM source_tables WHERE artifact_id=?"
                ),
                (aid,),
            ):
                key = (filename, locator)
                expected_keys.add(key)
                actual = tables.get(key)
                if actual is None:
                    errors.append("missing table: " + locator)
                    continue
                h = hashlib.sha256()
                for row in c.execute(
                    (
                        "SELECT ordinal,locator,content_sha256,blank FROM "
                        "records WHERE table_id=? ORDER BY ordinal"
                    ),
                    (tid,),
                ):
                    row_fingerprint(h, *row)
                expected = dict(
                    format=fmt,
                    headers=json.loads(headers),
                    role=role,
                    row_count=count,
                    blank_count=blanks,
                    rows_sha256=h.hexdigest(),
                )
                for field, value in expected.items():
                    if actual[field] != value:
                        errors.append(locator + ": " + field)
                rows += count
            for locator, sha in c.execute(
                (
                    "SELECT locator,sha256 FROM members WHERE artifact_id=? "
                    "AND kind='.cif' AND sha256 IS NOT NULL"
                ),
                (aid,),
            ):
                key = (filename, locator)
                expected_members.add(key)
                if members.get(key) != sha:
                    errors.append("structure: " + locator)
                structures += 1
        additions = dict(
            tables=sorted(tables.keys() - expected_keys),
            structures=sorted(members.keys() - expected_members),
        )
        result = dict(
            dataset=source,
            passed=not errors,
            exact=not errors and not any(additions.values()),
            original_records=rows,
            original_tables=len(expected_keys),
            original_cif_members=structures,
            differences=errors,
            additions=additions,
        )
        results.append(result)
        print(
            json.dumps(
                {
                    k: v
                    for k, v in result.items()
                    if k not in ("differences", "additions")
                }
            ),
            flush=True,
        )
    c.close()
    return dict(
        passed=all(r["passed"] for r in results),
        exact=all(r["exact"] for r in results),
        scope=(
            "All original raw rows, headers, roles, row locators and "
            "CIF bytes; not final material/property equivalence"
        ),
        elapsed_seconds=time.monotonic() - start,
        results=results,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--run", type=Path, required=True)
    p.add_argument("--baseline", type=Path, required=True)
    p.add_argument("--datasets", help="Optional comma-separated subset")
    p.add_argument("--output", type=Path, required=True)
    a = p.parse_args()
    result = check(a.run, a.baseline, a.datasets.split(",") if a.datasets else None)
    a.output.write_text(json.dumps(result, indent=2) + "\n")
    sys.exit(0 if result["passed"] else 1)
