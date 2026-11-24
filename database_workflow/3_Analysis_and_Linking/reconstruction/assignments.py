"""Replay complete network tables into the isolated database and verify row hashes."""

import json
import time

from replay_runtime import ROOT, cached, copy, query

TABLES = [
    ("frameworks", "mofs.frameworks", ["framework_id"]),
    ("accepted_entries", "mofs.accepted_entries", ["entity_id"]),
    (
        "entry_links",
        "mofs.entry_links",
        ["entity_id", "framework_id", "route", "scope"],
    ),
    ("structure_files", "mofs.structure_files", ["structure_id"]),
    ("curve_links", "mofs.curve_links", ["isotherm_id", "framework_id", "route"]),
    (
        "procedure_links",
        "mofs.procedure_links",
        ["procedure_id", "framework_id", "scope"],
    ),
    (
        "framework_relationships",
        "trial.replayed_framework_relationships",
        ["left_framework_id", "right_framework_id", "relation", "direction"],
    ),
    (
        "source_table_releases",
        "mofs.source_table_releases",
        ["table_id", "release_id", "locator"],
    ),
    ("property_definitions", "mofs.property_definitions", ["property"]),
    ("method_definitions", "mofs.method_definitions", ["method"]),
    ("rules", "mofs.rules", ["id"]),
    ("acceptance_rules", "mofs_clean.rules", ["rule_id"]),
]


def main():
    """Run this reconstruction component against the configured target."""
    report = ROOT / "progress/network_replay_parity.json"
    report.parent.mkdir(parents=True, exist_ok=True)
    results = json.loads(report.read_text()) if report.exists() else []
    query(
        (
            "CREATE TABLE IF NOT EXISTS "
            "trial.replayed_framework_relationships AS SELECT * "
            "FROM mofs_links.material_relationships WITH NO DATA"
        )
    )
    completed = {r["table"] for r in results}
    for name, table, keys in TABLES:
        if table in completed:
            continue
        first = next(cached(name))
        cols = [k for k in first if k != "expected_row_sha256"]
        actual = query(
            ("SELECT column_name FROM information_schema.columns WHERE table_schema='")
            + table.split(".")[0]
            + "' AND table_name='"
            + table.split(".")[1]
            + "' ORDER BY ordinal_position"
        ).splitlines()
        if set(actual) != set(cols):
            raise ValueError((name, "incomplete columns", actual, cols))
        started = time.monotonic()
        copy(
            table, cols, ([r[k] for k in cols] for r in cached(name)), "replay_" + name
        )
        query(
            "CREATE UNLOGGED TABLE trial.expected_" + name + "(row_key jsonb,sha text)"
        )
        count = copy(
            "trial.expected_" + name,
            ["row_key", "sha"],
            (([r[k] for k in keys], r["expected_row_sha256"]) for r in cached(name)),
            "expected_" + name,
        )
        key = "jsonb_build_array(" + ",".join(("t." + k for k in keys)) + ")"
        result = query(
            (
                "SET work_mem='128MB'; SET "
                "max_parallel_workers_per_gather=2; SELECT "
                "row_to_json(r) FROM (SELECT count(*) checked, count(*) "
                "FILTER(WHERE t."
            )
            + keys[0]
            + (
                " IS NULL) missing, count(*) FILTER(WHERE e.sha IS "
                "DISTINCT FROM "
                "encode(sha256(convert_to(row_to_json(t)::text,'UTF8')),"
                "'hex')) different FROM trial.expected_"
            )
            + name
            + " e LEFT JOIN "
            + table
            + " t ON "
            + key
            + "=e.row_key)r"
        )
        data = json.loads([x for x in result.splitlines() if x.startswith("{")][-1])
        data.update(
            table=table,
            seconds=round(time.monotonic() - started, 1),
            expected_rows=count,
        )
        if data["missing"] or data["different"]:
            raise ValueError((table, data))
        results.append(data)
        report.write_text(json.dumps(results, indent=2))
        print("Parity", data, flush=True)
    print("Network replay test complete", flush=True)


if __name__ == "__main__":
    main()
