"""Regenerate provider-facing tables from fresh events, with saved review rules."""

import collections
import gzip
import json
import sys

from replay_runtime import CODE, ROOT, copy

sys.path.insert(0, str(CODE / "2_Interpretation"))
from interpretation.reported import typed_row
from restore_parts import columns, completed, done


def compare(table, where=""):
    """Check against saved fingerprints; never connect to a reference database."""
    from fingerprints import compare_table

    return compare_table(table, where)


def run():
    """Recover the selected source component and verify its expected content."""
    decisions = json.loads(
        (
            CODE / "3_Analysis_and_Linking/reviewed_evidence/records/synmof.json"
        ).read_text()
    )
    wanted = {"park", "nist", "synmof", "csd", "bio", "arc"}
    for dataset in sorted(wanted):
        key = "typed_" + dataset
        if completed(key):
            continue
        tables = {}
        seen = {}
        typed = collections.defaultdict(list)
        with gzip.open(ROOT / "extraction" / dataset / "records.jsonl.gz", "rt") as f:
            for line in f:
                r = json.loads(line)
                if r["kind"] == "table":
                    tables[r["table_id"]] = r
                elif r["kind"] == "record":
                    result = typed_row(
                        dataset, r, tables[r["table_id"]], seen, decisions
                    )
                    if result:
                        typed[result[0]].append(result[1])
        results = {}
        for table, rows in typed.items():
            target = "mofs_reported." + table
            copy(target, columns(target), rows, "restore_typed_" + table)
            results[table] = compare(target)
        done(key, results)
    if not completed("direct_record_parity"):
        done(
            "direct_record_parity",
            compare("mofs.records", "WHERE table_id NOT IN (811,812,813,814)"),
        )
    if not completed("reported_row_parity"):
        done("reported_row_parity", compare("mofs_reported.rows"))


if __name__ == "__main__":
    run()
