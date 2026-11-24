"""Check export streaming, provenance boundaries and missing-link detection."""

import argparse
import gzip
import hashlib
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from reconstruction.network_contract import EXPORTS, select
from reconstruction.network_export import export_table, read
from support.connection import connection_options
from support.postgres import Postgres
from validation.compare_snapshot import Snapshot
from validation.reconstruction_links import missing_query


def run(pg):
    """Use read-only queries; never create or modify database objects."""
    checks = {}
    snapshot = Snapshot(pg)
    try:
        for keys, expected in [("(1),(NULL)", 0), ("(1),(NULL),(999)", 1)]:
            sql = "WITH children(id) AS (VALUES " + keys + "), parents(id) AS "
            sql += "(VALUES (1)) " + missing_query("children", "id", "parents", "id")
            result = read(snapshot, sql)[0]["missing"]
            checks[f"missing_target_{expected}"] = result == expected

        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "rows.jsonl.gz"
            result = export_table(
                snapshot,
                "SELECT i, E'line1\\nline2\\t\\\\value' AS text "
                "FROM generate_series(1,12001) AS s(i)",
                path,
            )
            decoded = gzip.decompress(path.read_bytes())
            rows = [json.loads(line) for line in decoded.splitlines()]
            checks["stream_across_cursor_batches"] = (
                result["rows"] == len(rows) == 12001 and rows[-1]["i"] == 12001
            )
            checks["preserve_text"] = rows[0]["text"] == "line1\nline2\t\\value"
            checks["decoded_digest"] = (
                result["decoded_sha256"] == hashlib.sha256(decoded).hexdigest()
            )
            bad = Path(temporary) / "bad.jsonl.gz"
            try:
                export_table(snapshot, "SELECT 1/0", bad)
            except RuntimeError:
                checks["failed_query_has_no_completed_file"] = not bad.exists()
            else:
                checks["failed_query_has_no_completed_file"] = False

        a, b = [
            read(
                snapshot, select(f"(SELECT 1 AS id,{v} AS value)", "id", expected=True)
            )
            for v in (2, 3)
        ]
        checks["omitted_value_still_changes_verification_hash"] = (
            a[0]["expected_row_sha256"] != b[0]["expected_row_sha256"]
        )
        for name, forbidden in [
            ("source_records", {"payload_json"}),
            ("reported_record_bindings", {"payload"}),
            ("representations", {"coordinate_payload", "composition"}),
            ("observation_bindings", {"value", "raw_json"}),
            ("point_bindings", {"pressure", "uptake", "raw_json"}),
        ]:
            rows = read(snapshot, EXPORTS[name] + " LIMIT 2")
            checks[name + "_excludes_payload"] = bool(rows) and all(
                forbidden.isdisjoint(row) for row in rows
            )
    finally:
        snapshot.close()
    print(json.dumps(checks, indent=2))
    if not all(checks.values()):
        raise AssertionError("Network export checks failed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    connection_options(parser)
    run(Postgres(parser.parse_args()))
