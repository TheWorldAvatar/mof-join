"""Stage verified source events and their saved record addresses."""

import gzip
import json

from replay_runtime import CACHE, ROOT, cached, copy, js, query


def raw_records():
    """Read source events only after their artifact contracts match."""
    tables = []
    counts = {}
    sources = json.loads((CACHE / "network/datasets.json").read_text())
    for dataset in sorted(sources):
        d = ROOT / "extraction" / dataset
        info = json.loads((d / "manifest.json").read_text())

        def signature(a):
            return sorted(((x["file"], x["bytes"], x["sha256"]) for x in a))

        if info["status"] != "complete" or signature(info["artifacts"]) != signature(
            sources[dataset]["artifacts"]
        ):
            raise ValueError("Source differs: " + dataset)
        seen = 0
        with gzip.open(d / "records.jsonl.gz", "rt") as stream:
            for line in stream:
                e = json.loads(line)
                if e["kind"] == "table":
                    tables.append(
                        (
                            dataset,
                            e["table_id"],
                            e["artifact"],
                            e["locator"],
                            e["headers"],
                            e["role"],
                        )
                    )
                elif e["kind"] == "record":
                    seen += 1
                    yield (
                        dataset,
                        e["record_id"],
                        e["table_id"],
                        e["ordinal"],
                        e["locator"],
                        js(e["payload"]),
                        e["content_sha256"],
                        e["blank"],
                    )
        if seen != info["counts"]["records"]:
            raise ValueError("Incomplete source: " + dataset)
        counts[dataset] = seen
        print("Read fresh source", dataset, seen, flush=True)
    (ROOT / "fresh_tables.json").write_text(js(tables))
    (ROOT / "source_counts.json").write_text(js(counts))


def phase1():
    """Stage source records and verify their saved identities and content hashes."""
    query(
        (
            "CREATE SCHEMA trial; CREATE UNLOGGED TABLE "
            "trial.raw_records(dataset text,row_id text,table_id "
            "text,ordinal bigint,locator text,payload_json "
            "text,content_sha256 text,blank boolean); CREATE "
            "UNLOGGED TABLE trial.reported_bindings(dataset "
            "text,row_id text,table_id text,ordinal bigint,locator "
            "text,content_sha256 text,blank boolean,base_record_id "
            "bigint); CREATE UNLOGGED TABLE trial.base_bindings(id "
            "bigint,table_id bigint,ordinal bigint,locator "
            "text,content_sha256 text,blank bigint); CREATE "
            "UNLOGGED TABLE trial.tables(dataset text,table_id "
            "text,artifact text,locator text,headers jsonb,role "
            "text);"
        )
    )
    copy(
        "trial.raw_records",
        [
            "dataset",
            "row_id",
            "table_id",
            "ordinal",
            "locator",
            "payload_json",
            "content_sha256",
            "blank",
        ],
        raw_records(),
        "fresh_records",
    )
    for name, table, cols in [
        (
            "reported_record_bindings",
            "trial.reported_bindings",
            (
                "dataset,row_id,table_id,ordinal,locator,content_sha256,"
                "blank,base_record_id"
            ),
        ),
        (
            "source_records",
            "trial.base_bindings",
            "id,table_id,ordinal,locator,content_sha256,blank",
        ),
    ]:
        keys = cols.split(",")
        copy(table, keys, ([r[k] for k in keys] for r in cached(name)), name)
    copy(
        "trial.tables",
        ["dataset", "table_id", "artifact", "locator", "headers", "role"],
        json.loads((ROOT / "fresh_tables.json").read_text()),
        "fresh_tables",
    )
    print("Indexing source identities", flush=True)
    query(
        (
            "SET work_mem='128MB'; SET "
            "maintenance_work_mem='256MB'; SET "
            "max_parallel_maintenance_workers=2; CREATE UNIQUE "
            "INDEX trial_raw_key ON "
            "trial.raw_records(dataset,row_id); CREATE UNIQUE INDEX "
            "trial_binding_key ON "
            "trial.reported_bindings(dataset,row_id); CREATE INDEX "
            "trial_base_key ON "
            "trial.reported_bindings(base_record_id); CREATE UNIQUE "
            "INDEX trial_legacy_key ON trial.base_bindings(id); "
            "ANALYZE trial.raw_records; ANALYZE "
            "trial.reported_bindings; ANALYZE trial.base_bindings;"
        )
    )
    sql = (
        "SELECT row_to_json(t) FROM (SELECT "
        "COALESCE(b.dataset,r.dataset) dataset,count(*) "
        "total,count(*) FILTER(WHERE b.row_id IS NULL) "
        "extra_fresh,count(*) FILTER(WHERE r.row_id IS NULL) "
        "missing_fresh,count(*) FILTER(WHERE "
        "b.content_sha256<>r.content_sha256 OR "
        "b.table_id<>r.table_id OR b.ordinal<>r.ordinal OR "
        "b.locator<>r.locator OR b.blank<>r.blank) differences "
        "FROM trial.reported_bindings b FULL JOIN "
        "trial.raw_records r ON r.dataset=b.dataset AND "
        "r.row_id=b.row_id GROUP BY 1 ORDER BY 1)t"
    )
    result = [
        json.loads(x)
        for x in query(
            "SET work_mem='128MB'; SET max_parallel_workers_per_gather=2; " + sql
        ).splitlines()
        if x.startswith("{")
    ]
    (ROOT / "source_parity.json").write_text(json.dumps(result, indent=2))
    if any(
        (r[k] for r in result for k in ("extra_fresh", "missing_fresh", "differences"))
    ):
        raise ValueError("Extracted source rows differ from cached addresses")
    missing = query(
        (
            "SET work_mem='128MB'; SELECT count(*) FROM "
            "trial.base_bindings b WHERE NOT EXISTS(SELECT 1 FROM "
            "trial.reported_bindings r WHERE r.base_record_id=b.id);"
        )
    ).splitlines()[-1]
    (ROOT / "base_record_coverage.json").write_text(
        js({"missing_source_pointer": int(missing)})
    )
    query(
        (
            "CREATE UNLOGGED TABLE trial.legacy_tables(id "
            "bigint,source text,locator text)"
        )
    )
    copy(
        "trial.legacy_tables",
        ["id", "source", "locator"],
        ((r["id"], r["source"], r["locator"]) for r in cached("source_tables")),
        "source_table_addresses",
    )


if __name__ == "__main__":
    phase1()
