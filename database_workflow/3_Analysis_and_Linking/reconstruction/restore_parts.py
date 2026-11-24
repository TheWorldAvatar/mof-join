"""Resume source-only and analysis-cache restoration into the isolated database."""

import gzip
import json
import sys

from replay_runtime import CACHE, ROOT, cached, copy, js, query

HERE = ROOT / "progress"
STATE = HERE / "restored_parts.json"


def supplement(name):
    """Read one independently calculated or reviewed cache component."""
    with gzip.open(CACHE / "analysis" / (name + ".jsonl.gz"), "rt") as f:
        for line in f:
            yield json.loads(line)


def done(name, info):
    """Record a completed component atomically after its checks pass."""
    import fcntl
    import os

    with STATE.with_suffix(".lock").open("w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        s = json.loads(STATE.read_text()) if STATE.exists() else {}
        s[name] = info
        tmp = STATE.with_suffix(".writing")
        tmp.write_text(json.dumps(s, indent=2))
        os.replace(tmp, STATE)
    print(name, info, flush=True)


def completed(name):
    """Return whether this output already records a completed component."""
    return STATE.exists() and name in json.loads(STATE.read_text())


def columns(table):
    """Read target columns in PostgreSQL storage order."""
    schema, name = table.split(".")
    return query(
        "SELECT column_name FROM information_schema.columns "
        f"WHERE table_schema='{schema}' AND table_name='{name}' "
        "ORDER BY ordinal_position"
    ).splitlines()


def compare_cache(name, table, keys):
    """Check saved row keys, full-row hashes and row counts."""
    expected = "trial.restore_expected_" + name
    query(
        "CREATE UNLOGGED TABLE IF NOT EXISTS "
        + expected
        + "(row_key jsonb,sha text); TRUNCATE "
        + expected
    )
    copy(
        expected,
        ["row_key", "sha"],
        (([r[k] for k in keys], r["expected_row_sha256"]) for r in cached(name)),
        "restore_expected_" + name,
    )
    key = "jsonb_build_array(" + ",".join(("t." + k for k in keys)) + ")"
    sql = (
        (
            "SET work_mem='128MB'; SET "
            "max_parallel_workers_per_gather=2; SELECT "
            "row_to_json(r) FROM(SELECT count(*) checked,count(*) "
            "FILTER(WHERE t."
        )
        + keys[0]
        + (
            " IS NULL) missing,count(*) FILTER(WHERE e.sha IS "
            "DISTINCT FROM "
            "encode(sha256(convert_to(row_to_json(t)::text,'UTF8')),"
            "'hex')) different FROM "
        )
        + expected
        + " e LEFT JOIN "
        + table
        + " t ON "
        + key
        + "=e.row_key)r"
    )
    result = json.loads(
        [line for line in query(sql).splitlines() if line.startswith("{")][-1]
    )
    result["actual_rows"] = int(query("SELECT count(*) FROM " + table))
    if (
        result["different"]
        or result["missing"]
        or result["checked"] != result["actual_rows"]
    ):
        raise ValueError((table, result))
    return result


def network():
    """Replay representation addresses and typed structural relationships."""
    if not completed("representation_addresses"):
        cols = [
            k
            for k in next(cached("representations"))
            if k != "coordinate_payload_sha256"
        ]
        n = copy(
            "mofs.representations",
            cols,
            ([r[k] for k in cols] for r in cached("representations")),
            "representation_addresses",
        )
        done("representation_addresses", {"rows": n, "coordinates_hydrated": False})
    if not completed("structural_bindings"):
        cols = columns("mofs_links.structure_bindings")
        copy(
            "mofs_links.structure_bindings",
            cols,
            ([r[k] for k in cols] for r in cached("structural_bindings")),
            "restore_structural_bindings",
        )
        done(
            "structural_bindings",
            compare_cache(
                "structural_bindings",
                "mofs_links.structure_bindings",
                ["representation_id"],
            ),
        )
    if not completed("campaigns"):
        n = copy(
            "mofs_links.campaigns",
            ["campaign_id", "metadata"],
            ((r["campaign_id"], r["metadata"]) for r in supplement("campaigns")),
            "restore_campaigns",
        )
        done(
            "campaigns",
            compare_cache(
                "structural_campaigns", "mofs_links.campaigns", ["campaign_id"]
            ),
        )
    if not completed("structural_assertions"):
        comp = {r["assertion_id"]: r["comparison"] for r in supplement("comparisons")}
        links = {r["assertion_id"]: r for r in supplement("link_recipes")}
        for r in links.values():
            if r["recover_selected_from_record"]:
                record = int(r["link_recipe"]["record"])
                sql = (
                    "SELECT row_to_json(q) FROM(SELECT f.payload_json,t.headers "
                    "FROM trial.reported_bindings b JOIN trial.raw_records f "
                    "ON f.dataset=b.dataset AND f.row_id=b.row_id "
                    "JOIN trial.tables t ON t.dataset=f.dataset "
                    "AND t.table_id=f.table_id "
                    f"WHERE b.base_record_id={record})q"
                )
                rows = [json.loads(s) for s in query(sql).splitlines()]
                if len(rows) != 1:
                    raise ValueError("Ambiguous membership source")
                fields = json.loads(rows[0]["payload_json"])
                fields = (
                    dict(zip(rows[0]["headers"], fields))
                    if isinstance(fields, list)
                    else fields
                )
                r["link_recipe"]["selected"] = str(fields["ARC-MOF"])
        cols = columns("mofs_links.assertions")

        def rows():
            for r in cached("structural_assertions"):
                r["evidence"] = {
                    "comparison": comp[r["assertion_id"]],
                    "source": links[r["assertion_id"]]["link_recipe"],
                }
                yield [r[k] for k in cols]

        copy("mofs_links.assertions", cols, rows(), "restore_structural_assertions")
        done(
            "structural_assertions",
            compare_cache(
                "structural_assertions", "mofs_links.assertions", ["assertion_id"]
            ),
        )
        done(
            "framework_relationships",
            compare_cache(
                "framework_relationships",
                "mofs_links.material_relationships",
                ["left_framework_id", "right_framework_id", "relation", "direction"],
            ),
        )
    if not completed("structural_relationships"):
        n = copy(
            "mofs.structural_relationships",
            [
                "left_representation",
                "right_representation",
                "relation",
                "evidence_json",
            ],
            (
                (
                    r["left_representation"],
                    r["right_representation"],
                    r["relation"],
                    r["calculated_evidence_json"],
                )
                for r in supplement("structural_relationship_evidence")
            ),
            "restore_structural_relationships",
        )
        done(
            "structural_relationships",
            compare_cache(
                "structural_relationships",
                "mofs.structural_relationships",
                ["left_representation", "right_representation", "relation"],
            ),
        )


def fragments():
    """Replay computed fragment results and their diagnostic metadata."""
    if not completed("fragment_runs"):
        metadata = {r["group_id"]: r for r in supplement("fragment_metadata")}
        cols = columns("mofs_recovered.fragment_runs")

        def rows():
            for r in cached("fragment_runs"):
                meta = metadata.pop(r["group_id"])
                ident = {
                    k: r["calculated_identifiers"].get(k) for k in meta["output_keys"]
                }
                if "cifname" in meta["output_keys"]:
                    ident["cifname"] = meta["cifname"]
                r.update(
                    identifiers_json=None if meta["identifiers_is_null"] else ident,
                    error=meta["error"],
                )
                yield [r[k] for k in cols]
            if metadata:
                raise ValueError("Unused fragment metadata")

        copy("mofs_recovered.fragment_runs", cols, rows(), "restore_fragment_runs")
        done(
            "fragment_runs",
            compare_cache(
                "fragment_runs", "mofs_recovered.fragment_runs", ["group_id"]
            ),
        )
    if not completed("fragment_outputs"):
        cols = columns("mofs_recovered.fragment_outputs")
        diagnostics = {
            (r["group_id"], r["role"], r["ordinal"]): r["sanitization_error"]
            for r in supplement("fragment_output_diagnostics")
        }

        def rows():
            for r in cached("fragment_outputs"):
                r["sanitization_error"] = diagnostics.get(
                    (r["group_id"], r["role"], r["ordinal"])
                )
                yield [r[k] for k in cols]

        copy(
            "mofs_recovered.fragment_outputs", cols, rows(), "restore_fragment_outputs"
        )
        done(
            "fragment_outputs",
            compare_cache(
                "fragment_outputs",
                "mofs_recovered.fragment_outputs",
                ["group_id", "role", "ordinal"],
            ),
        )


def source_rows():
    """Recover provider rows and table headers from extracted events."""
    if not completed("source_tables"):
        fresh = {
            (r[0], r[3]): r
            for r in json.loads((ROOT / "fresh_tables.json").read_text())
        }
        extra = {r["id"]: r for r in supplement("source_table_metadata")}
        cols = columns("mofs.source_tables")

        def tables():
            for r in cached("source_tables"):
                headers = (
                    fresh[r["source"], r["locator"]][4]
                    if (r["source"], r["locator"]) in fresh
                    else []
                    if r["source"] == "core2025"
                    else None
                )
                if headers is None and r["format"] == "row_array":
                    raise ValueError("Missing source headers")
                r.update(
                    headers_json=js(None if r["format"] == "object" else headers or []),
                    **{k: v for k, v in extra[r["id"]].items() if k != "id"},
                )
                yield [r[k] for k in cols]

        copy("mofs.source_tables", cols, tables(), "restore_source_tables")
        done(
            "source_tables",
            compare_cache("source_tables", "mofs.source_tables", ["id"]),
        )
    if not completed("direct_source_records"):
        sql = (
            "SET work_mem='128MB'; SET "
            "max_parallel_workers_per_gather=2;\n  INSERT INTO "
            "mofs.records(id,table_id,ordinal,locator,payload_json,c"
            "ontent_sha256,blank)\n  SELECT "
            "b.id,b.table_id,b.ordinal,b.locator,r.payload_json,b.co"
            "ntent_sha256,b.blank\n  FROM trial.base_bindings b JOIN "
            "trial.reported_bindings p ON p.base_record_id=b.id\n  "
            "JOIN trial.raw_records r ON r.dataset=p.dataset AND "
            "r.row_id=p.row_id\n  WHERE "
            "b.content_sha256=r.content_sha256;"
        )
        query(sql)
        n = int(query("SELECT count(*) FROM mofs.records"))
        done(
            "direct_source_records",
            {"rows": n, "remaining_compound_core_records": 29532},
        )
    if not completed("reported_tables"):
        cols = columns("mofs_reported.tables")
        fresh = {
            r[1]: r[4] for r in json.loads((ROOT / "fresh_tables.json").read_text())
        }

        def rows():
            for r in cached("reported_tables"):
                r["headers"] = fresh[r["table_id"]]
                yield [r[k] for k in cols]

        copy("mofs_reported.tables", cols, rows(), "restore_reported_tables")
        done(
            "reported_tables",
            compare_cache("reported_tables", "mofs_reported.tables", ["table_id"]),
        )
    if not completed("reported_rows"):
        query(
            (
                "SET work_mem='128MB'; SET "
                "max_parallel_workers_per_gather=2; INSERT INTO "
                "mofs_reported.rows SELECT "
                "p.dataset,p.row_id,p.table_id,p.ordinal,p.locator,CASE "
                "WHEN p.base_record_id IS NULL THEN "
                "r.payload_json::jsonb "
                "END,p.content_sha256,p.blank,p.base_record_id FROM "
                "trial.reported_bindings p JOIN trial.raw_records r ON "
                "r.dataset=p.dataset AND r.row_id=p.row_id"
            )
        )
        done(
            "reported_rows",
            {"rows": int(query("SELECT count(*) FROM mofs_reported.rows"))},
        )


if __name__ == "__main__":
    for step in sys.argv[1:]:
        if step not in {"network", "fragments", "source_rows"}:
            raise SystemExit("Unknown step")
        globals()[step]()
