"""Recover isotherms and adsorption points from saved source addresses."""

import collections
import gzip
import json
import subprocess
import sys
import time
from contextlib import ExitStack

from replay_runtime import CODE, ENV, PSQL, ROOT, cached, copy, query
from restore_parts import columns, compare_cache, completed, done

HERE = ROOT / "progress"
sys.path.insert(0, str(CODE / "2_Interpretation"))
from interpretation.reconstruction import source_values as h


def main():
    """Run this reconstruction component against the configured target."""
    if not completed("curve_source_generation"):
        query(
            (
                "CREATE UNLOGGED TABLE IF NOT EXISTS "
                "trial.curve_recipe(id bigint PRIMARY KEY,record_id "
                "bigint,ordinal bigint); TRUNCATE trial.curve_recipe"
            )
        )
        copy(
            "trial.curve_recipe",
            ["id", "record_id", "ordinal"],
            (
                (r["id"], r["record_id"], r["ordinal"])
                for r in cached("isotherm_bindings")
            ),
            "curve_recipes",
        )
        expected = collections.defaultdict(set)
        for r in cached("point_bindings"):
            expected[r["isotherm_id"]].add((r["point_index"], r["component_index"]))
        counts = collections.Counter()
        started = time.monotonic()
        sql = (
            "BEGIN READ ONLY; SET LOCAL work_mem='128MB'; SET LOCAL "
            "max_parallel_workers_per_gather=0;\n  SELECT "
            "row_to_json(q) FROM(SELECT "
            "r.id,t.source,r.payload_json,b.items FROM\n  (SELECT "
            "record_id,json_agg(json_build_array(id,ordinal) ORDER "
            "BY ordinal)items FROM trial.curve_recipe GROUP BY "
            "record_id)b\n  JOIN mofs.records r ON r.id=b.record_id "
            "JOIN mofs.source_tables t ON t.id=r.table_id ORDER BY "
            "r.id)q; COMMIT;"
        )
        paths = {
            name: HERE / (name + "_regenerated.jsonl.gz")
            for name in ["isotherms", "adsorption_points"]
        }
        module = object.__new__(h.Modules)
        module.issue = lambda *args: None
        with ExitStack() as stack:
            outs = {
                name: stack.enter_context(gzip.open(path, "wt", compresslevel=1))
                for name, path in paths.items()
            }
            err = stack.enter_context((HERE / "curve_source_query.log").open("w"))
            process = subprocess.Popen(
                PSQL + ["-Atq", "-v", "FETCH_COUNT=100", "-f", "-"],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=err,
                env=ENV,
                text=True,
            )
            process.stdin.write(sql)
            process.stdin.close()

            def add(table, row):
                if table not in outs:
                    return
                if table == "adsorption_points":
                    key = (row[1], row[2])
                    allowed = expected.get(row[0], set())
                    if key not in allowed:
                        return
                    allowed.remove(key)
                outs[table].write(
                    json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n"
                )
                counts[table] += 1

            module.add = add
            try:
                for line in process.stdout:
                    r = json.loads(line)
                    source = json.loads(r["payload_json"])
                    for iid, ordinal in r["items"]:
                        iso = (
                            source
                            if r["source"] == "nist"
                            else source["isotherms"][ordinal]
                        )
                        module.iid = iid - 1
                        module.isotherm(r["id"], ordinal, iso, r["source"])
                    counts["source_records"] += 1
                    if counts["source_records"] % 10000 == 0:
                        print(
                            dict(counts),
                            "seconds",
                            round(time.monotonic() - started),
                            flush=True,
                        )
                if process.wait():
                    raise RuntimeError("Source query failed; inspect log")
            finally:
                if process.poll() is None:
                    process.terminate()
                    process.wait()
        remaining = sum((len(v) for v in expected.values()))
        if remaining:
            raise ValueError(("Missing original point addresses", remaining))
        done("curve_source_generation", dict(counts))
    for name, cache, key in [
        ("isotherms", "isotherm_bindings", ["id"]),
        (
            "adsorption_points",
            "point_bindings",
            ["isotherm_id", "point_index", "component_index"],
        ),
    ]:
        if completed(name):
            continue
        path = HERE / (name + "_regenerated.jsonl.gz")
        with gzip.open(path, "rt") as stream:
            copy(
                "mofs." + name,
                columns("mofs." + name),
                (json.loads(s) for s in stream),
                "restore_" + name,
            )
        done(name, compare_cache(cache, "mofs." + name, key))


if __name__ == "__main__":
    main()
