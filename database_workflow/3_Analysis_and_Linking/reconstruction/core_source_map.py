"""Recover CoRE legacy structure-to-metadata addresses from original source keys."""

import collections
import gzip
import json
from pathlib import PurePosixPath

from replay_runtime import ROOT, copy, query


def main():
    """Run this reconstruction component against the configured target."""
    lookup = collections.defaultdict(list)
    tables = {}
    fresh = {}
    with gzip.open(ROOT / "extraction/core2025/records.jsonl.gz", "rt") as stream:
        for line in stream:
            r = json.loads(line)
            if r["kind"] == "table":
                tables[r["table_id"]] = r
                continue
            if r["kind"] != "record":
                continue
            t = tables[r["table_id"]]
            loc = t["locator"]
            p = r["payload"]
            if isinstance(p, list):
                p = dict(zip(t["headers"], p))
            if loc.endswith("CR_data_CSD_modified_20250227.csv"):
                scope, key = ("csd/CR", p.get("coreid"))
            elif "NCR_data_CSD_modified" in loc:
                scope, key = ("csd/NCR", p.get("refcode"))
            elif loc == "CR_meta_data_SI.json":
                scope, key = ("si/CR", r["locator"])
            elif loc == "NCR_meta_data_SI.json":
                scope, key = ("si/NCR", r["locator"])
            else:
                continue
            lookup[scope, str(key)].append(r["record_id"])
            fresh[r["record_id"]] = {
                "payload_json": json.dumps(p),
                "headers": None,
                "dataset": "core2025",
            }
    rows = [
        json.loads(line)
        for line in query(
            (
                "SELECT row_to_json(t) FROM(SELECT "
                "b.id,b.locator,l.locator scope FROM "
                "trial.base_bindings b JOIN trial.legacy_tables l ON "
                "l.id=b.table_id WHERE l.source='core2025')t"
            )
        ).splitlines()
    ]
    summary = collections.defaultdict(collections.Counter)
    links = []
    examples = {}
    for r in rows:
        key = PurePosixPath(r["locator"]).stem
        matches = lookup.get((r["scope"], key), [])
        summary[r["scope"]]["total"] += 1
        summary[r["scope"]]["matched" if matches else "unmatched"] += 1
        if len(matches) > 1:
            summary[r["scope"]]["multiple_metadata_rows"] += 1
        for m in matches:
            links.append(
                (r["id"], m, r["scope"], "structure_filename_stem_matches_provider_key")
            )
        if len(matches) == 1:
            examples[r["id"]] = fresh[matches[0]]
    query(
        (
            "CREATE UNLOGGED TABLE trial.core_source_map(record_id "
            "bigint,row_id text,scope text,rule text)"
        )
    )
    copy(
        "trial.core_source_map",
        ["record_id", "row_id", "scope", "rule"],
        links,
        "core_source_map",
    )
    (ROOT / "core_source_map_summary.json").write_text(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
