#!/usr/bin/env python3
"""Compare CoRE 2025 structures and joined metadata with a reference database."""

import argparse
import collections
import gzip
import json
import sqlite3
import sys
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


def check(events, baseline):
    tables, structures, metadata = {}, {}, collections.defaultdict(dict)
    with gzip.open(events, "rt") as stream:
        for line in stream:
            e = json.loads(line)
            if e["kind"] == "table":
                tables[e["table_id"]] = e
            elif e["kind"] == "structure":
                member = e["locator"].split("!", 1)[1]
                origin = "csd" if member.startswith("CSD-modified/") else "si"
                subset = "CR" if "/CR/" in member else "NCR"
                structures[(origin, subset, Path(member).stem)] = (member, e["sha256"])
            elif e["kind"] == "record":
                table = tables[e["table_id"]]
                name = table["locator"]
                if table["headers"] is None:
                    subset = "NCR" if name.startswith("NCR_") else "CR"
                    metadata["si", subset][e["locator"]] = e["payload"]
                else:
                    row = dict(zip(table["headers"], e["payload"]))
                    if ".csv" in name:
                        metadata["csd", "CR"][row["coreid"]] = row
                    else:
                        # Match spreadsheet values to the reference's text format.
                        row = {
                            k: str(int(v)) if isinstance(v, bool) else str(v)
                            for k, v in row.items()
                            if v is not None
                        }
                        key = row.get("refcode")
                        if key:
                            record = metadata["csd", "NCR"].setdefault(
                                key, dict(refcode=key, checks={})
                            )
                            record["checks"][name.rsplit("#", 1)[1]] = row
    c = sqlite3.connect(baseline.resolve().as_uri() + "?mode=ro", uri=True)
    c.execute("PRAGMA query_only=ON")
    differences, checked, counts = [], set(), collections.Counter()
    for origin, subset, key, member, sha, raw in c.execute(
        "SELECT origin,subset,native_key,member,sha256,metadata_json FROM models"
    ):
        identity = (origin, subset, key)
        checked.add(identity)
        counts[origin + ":" + subset] += 1
        if structures.get(identity) != (member, sha):
            differences.append(dict(key=identity, field="structure_bytes_or_locator"))
        actual = metadata[origin, subset].get(key)
        expected = json.loads(raw)
        if actual != expected:
            differences.append(
                dict(key=identity, field="metadata", expected=expected, actual=actual)
            )
    c.close()
    additions = sorted(structures.keys() - checked)
    return dict(
        passed=not differences and not additions,
        structures_checked=len(checked),
        metadata_checked=len(checked),
        groups=dict(counts),
        additions=additions,
        difference_count=len(differences),
        examples=differences[:5],
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--events", type=Path, required=True)
    p.add_argument("--baseline", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    a = p.parse_args()
    result = check(a.events, a.baseline)
    a.output.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps({k: v for k, v in result.items() if k != "examples"}, indent=2))
    sys.exit(0 if result["passed"] else 1)
