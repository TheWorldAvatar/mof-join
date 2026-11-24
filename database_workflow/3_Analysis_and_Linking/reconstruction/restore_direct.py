"""Replay complete cached decisions and links."""

import sys

from replay_runtime import CODE, cached, copy
from restore_parts import columns, completed, done
from restore_reported import compare

sys.path.insert(0, str(CODE / "4_Database/reconstruction"))
import network_contract as contract


def main():
    """Run this reconstruction component against the configured target."""
    names = {
        "excluded_frameworks",
        "excluded_representations",
        "coordinate_equivalences",
        "entry_representation_candidates",
        "withheld_observations",
    }
    tables = dict(
        excluded_frameworks="mofs.excluded_frameworks",
        excluded_representations="mofs.excluded_representations",
        observation_exclusions="mofs.observation_exclusions",
        observation_decisions="mofs_clean.observation_decisions",
        coordinate_equivalences="mofs_quality.coordinate_equivalences",
        entry_representation_candidates="mofs_quality.entry_representation_candidates",
        withheld_observations="mofs_quality.withheld_observations",
    )
    for name in sorted(names):
        if completed(name):
            continue
        table = tables[name]
        cols = columns(table)
        if set(cols) != set(contract.FIELDS[name]) - {"expected_row_sha256"}:
            print("Needs source hydration", name, flush=True)
            continue
        copy(
            table, cols, ([r[c] for c in cols] for r in cached(name)), "restore_" + name
        )
        done(name, compare(table))


if __name__ == "__main__":
    main()
