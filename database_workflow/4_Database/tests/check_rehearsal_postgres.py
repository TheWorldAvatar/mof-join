"""Validate that a loaded rehearsal retains its interpreted records and observations."""

import argparse
import gzip
import json
import sys
from pathlib import Path

sys.path[:0] = [
    str(Path(__file__).resolve().parents[2] / stage)
    for stage in (
        "1_Extraction",
        "2_Interpretation",
        "3_Analysis_and_Linking",
        "4_Database",
    )
]

BASE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(BASE / "4_Database"))
from support.connection import connection_options
from support.postgres import Postgres
from support.project import write_json


def check(pg, interpretation):
    """Read only: verify source preservation and structure-backed assignments."""
    manifests = {
        p.parent.name: json.loads(p.read_text())
        for p in Path(interpretation).glob("*/manifest.json")
    }
    actual = pg.rows("SELECT * FROM mofs.coverage ORDER BY source")
    if set(manifests) != {r["source"] for r in actual}:
        raise ValueError("Database source inventory differs from interpretation")
    for row in actual:
        if row["records"] != manifests[row["source"]]["counts"]["records"]:
            raise ValueError("Source record count differs: " + row["source"])
    observed = pg.rows("""SELECT e.source,count(*) AS observations
        FROM mofs.observations o JOIN mofs.entries e USING(entity_id)
        GROUP BY e.source""")
    counts = {r["source"]: r["observations"] for r in observed}
    for source, manifest in manifests.items():
        expected = manifest["counts"].get("observations", 0)
        if counts.get(source, 0) != expected:
            raise ValueError("Source observation count differs: " + source)
    # Rehearsals are bounded: compare decoded values, including unmapped fields,
    # rather than treating unchanged row counts as evidence of value preservation.
    for source in manifests:
        expected = {}
        with gzip.open(
            Path(interpretation) / source / "interpreted.jsonl.gz", "rt"
        ) as stream:
            for line in stream:
                row = json.loads(line)
                if row["kind"] == "interpreted_record":
                    expected[row["record_id"]] = row["raw_source"]
        quoted = "'" + source.replace("'", "''") + "'"
        saved = pg.rows(
            "SELECT native_key,source_information->'raw_source' AS raw_source "
            "FROM mofs.entries WHERE source=" + quoted
        )
        if {r["native_key"]: r["raw_source"] for r in saved} != expected:
            raise ValueError("Raw source values differ: " + source)
    checks = {
        "source_values_preserved": """SELECT count(*) FROM mofs.entries
            WHERE source_information->'raw_source' IS NULL""",
        "structure_backed_materials": """SELECT count(*) FROM mofs.mofs m
            WHERE m.representations < 1 OR m.representations <>
            (SELECT count(*) FROM mofs.representations r WHERE r.mof_id=m.mof_id)""",
        "unambiguous_assignments": """SELECT count(*) FROM
            (SELECT entity_id FROM mofs.accepted_entries GROUP BY entity_id
             HAVING count(*) > 1) conflicts""",
        "no_property_transfer": """SELECT count(*) FROM mofs_network.links
            WHERE property_transfer IS TRUE""",
    }
    for name, query in checks.items():
        if pg.query(query) != "0":
            raise ValueError("Rehearsal validation failed: " + name)
    return dict(
        passed=True,
        sources=actual,
        source_observations=counts,
        checks=["raw_source_values_equal", *checks],
        scope="Source preservation and grouping invariants; not full-release parity",
    )


def main():
    """Check an existing rehearsal database without creating or modifying objects."""
    parser = argparse.ArgumentParser(description=__doc__)
    connection_options(parser)
    parser.add_argument("--interpretation", type=Path, required=True)
    args = parser.parse_args()
    pg = Postgres(args)
    pg.env["PGOPTIONS"] = "-c default_transaction_read_only=on"
    result = check(pg, args.interpretation)
    args.reports.mkdir(parents=True, exist_ok=False)
    write_json(args.reports / "checks.json", result)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
