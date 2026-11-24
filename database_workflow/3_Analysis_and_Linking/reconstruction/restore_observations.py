"""Restore native scalar observations with source values and hash-verified context."""

import collections
import hashlib
import itertools
import json
import time

from observation_metadata import Recipes, get_sources
from replay_runtime import ROOT, cached, copy, query
from restore_parts import columns, completed, done


def main():
    """Run this reconstruction component against the configured target."""
    if completed("scalar_observations"):
        return
    recipes = Recipes()
    cols = columns("mofs.observations")
    start = time.monotonic()
    issues = []
    counts = collections.Counter()

    def rows():
        stream = iter(cached("observation_bindings"))
        while batch := list(itertools.islice(stream, 10000)):
            sources = get_sources(batch)
            values = {
                r[0]: r[1]
                for line in query(
                    (
                        "SELECT json_build_array(id,value) FROM "
                        "trial.scalar_values WHERE id IN ("
                    )
                    + ",".join((str(b["observation_id"]) for b in batch))
                    + ")"
                ).splitlines()
                for r in [json.loads(line)]
            }
            for b in batch:
                try:
                    raw, unit, ctx = recipes.context(b, sources.get(b["record_id"]))
                    if hashlib.sha256(ctx.encode()).hexdigest() != b["context_sha256"]:
                        raise ValueError("Context checksum differs")
                    r = dict(
                        b,
                        raw_json=raw,
                        raw_unit=unit,
                        context_json=ctx,
                        value=values[b["observation_id"]],
                    )
                    yield [r[k] for k in cols]
                    counts["restored"] += 1
                except (KeyError, ValueError, TypeError) as exc:
                    counts["unresolved"] += 1
                    if len(issues) < 100:
                        issues.append(
                            dict(
                                observation_id=b["observation_id"],
                                source=b["entity_id"].split(":")[0],
                                method=b["method"],
                                field=b["effective_field"],
                                error=str(exc),
                            )
                        )
            if sum(counts.values()) % 1000000 < 10000:
                print(
                    dict(counts), "seconds", round(time.monotonic() - start), flush=True
                )

    copy("mofs.observations", cols, rows(), "restore_observations")
    report = dict(counts, examples=issues, seconds=time.monotonic() - start)
    (ROOT / "progress/observation_restore_result.json").write_text(
        json.dumps(report, indent=2)
    )
    print(report, flush=True)
    if counts["unresolved"]:
        raise ValueError(
            (
                "Observation replay incomplete; inspect explicit "
                "missing IDs before parity claims"
            )
        )
    done("scalar_observations", report)


if __name__ == "__main__":
    main()
