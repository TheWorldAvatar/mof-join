"""Count original primary records independently of auxiliary links."""

import collections
import gzip
import json

from replay_runtime import ROOT, cached, copy, query
from restore_parts import compare_cache, done


def main():
    """Run this reconstruction component against the configured target."""
    wanted = {"nist", "park", "synmof", "ws24"}
    entries = {r["entity_id"]: r for r in cached("entries") if r["source"] in wanted}
    keys = {(r["source"], r["native_key"]): eid for eid, r in entries.items()}
    primary = {
        (r["source"], r["locator"]): r["id"]
        for r in cached("source_tables")
        if r["source"] in wanted and r["role"] == "primary"
    }
    rows = [
        json.loads(line)
        for line in query(
            (
                "SELECT row_to_json(q) FROM(SELECT "
                "b.table_id,min(b.id-b.ordinal) lo,max(b.id-b.ordinal) "
                "hi FROM trial.base_bindings b JOIN mofs.source_tables "
                "t ON t.id=b.table_id WHERE t.source IN "
                "('nist','park','synmof','ws24') GROUP BY b.table_id)q"
            )
        ).splitlines()
    ]
    if any((r["lo"] != r["hi"] for r in rows)):
        raise ValueError("Nonuniform record address; no inferred offsets allowed")
    offsets = {r["table_id"]: r["lo"] for r in rows}
    counts = collections.Counter()
    names = {}

    def normalize(v):
        """Normalize name spelling without asserting chemical identity."""
        if v is None:
            return None
        v = str(v).strip()
        if v.lower().endswith(".cif"):
            v = v[:-4]
        return v or None

    for dataset in sorted(wanted):
        tables = {}
        with gzip.open(ROOT / "extraction" / dataset / "records.jsonl.gz", "rt") as f:
            for line in f:
                r = json.loads(line)
                if r["kind"] == "table":
                    tables[r["table_id"]] = r
                    continue
                if r["kind"] != "record" or r["blank"]:
                    continue
                t = tables[r["table_id"]]
                tid = primary.get((dataset, t["locator"]))
                if tid is None:
                    continue
                row = (
                    dict(zip(t["headers"], r["payload"]))
                    if isinstance(r["payload"], list)
                    else r["payload"]
                )
                fallback = (
                    "record:" + str(offsets[tid] + r["ordinal"])
                    if tid in offsets
                    else None
                )
                if dataset == "nist":
                    key = (row.get("adsorbent") or {}).get("hashkey")
                    name = (row.get("adsorbent") or {}).get("name")
                elif dataset == "park":
                    key = fallback
                    name = next(
                        (row[k] for k in ["name", "symbol"] if row.get(k) is not None),
                        fallback,
                    )
                elif dataset == "synmof":
                    key = row.get("filename")
                    name = key
                else:
                    key = next(
                        (
                            row[k]
                            for k in [
                                "filename",
                                "file_name",
                                "refcode",
                                "CCDC_refcode",
                            ]
                            if row.get(k) is not None
                        ),
                        fallback,
                    )
                    name = key
                eid = keys.get((dataset, normalize(key) or fallback))
                if eid is None:
                    continue
                counts[eid] += 1
                label = normalize(name) or fallback
                if label is None:
                    raise ValueError("Unrecoverable display label")
                names[eid] = min(names.get(eid, label), label)
    missing = set(entries) - set(counts)
    if missing:
        raise ValueError(
            (
                "Unrecovered registry entries",
                len(missing),
                [entries[e] for e in list(missing)[:10]],
            )
        )
    query(
        (
            "CREATE UNLOGGED TABLE "
            "trial.recovered_entry_metadata(entity_id "
            "text,display_name text,record_count bigint)"
        )
    )
    copy(
        "trial.recovered_entry_metadata",
        ["entity_id", "display_name", "record_count"],
        ((eid, names[eid], counts[eid]) for eid in entries),
        "entry_source_metadata",
    )
    query(
        (
            "UPDATE mofs.entries e SET record_count=x.n FROM(SELECT "
            "entity_id,count(*) n FROM mofs.record_links WHERE "
            "entity_id LIKE 'arc:%' AND "
            "evidence<>'exact_provider_filename_optional_cif_suffix_"
            "v1' GROUP BY entity_id)x WHERE "
            "e.entity_id=x.entity_id;\nINSERT INTO mofs.entries "
            "SELECT b.entity_id,b.source,b.native_key,x.display_name"
            ",b.entity_type,b.scope,x.record_count FROM "
            "trial.entry_bindings b JOIN "
            "trial.recovered_entry_metadata x USING(entity_id) ON "
            "CONFLICT(entity_id) DO UPDATE SET "
            "display_name=excluded.display_name,record_count=exclude"
            "d.record_count;"
        )
    )
    done("entries", compare_cache("entries", "mofs.entries", ["entity_id"]))


if __name__ == "__main__":
    main()
