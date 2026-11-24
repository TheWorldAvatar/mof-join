"""Check that cache cleanup preserves assignments and link endpoints."""

import argparse
import gzip
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from support.project import write_json

LINK_COLUMNS = {
    "frameworks": "framework_id,grouping_key",
    "accepted_entries": "entity_id,framework_id,assignment_scope",
    "entry_links": "entity_id,framework_id,route,scope,original_candidate_materials",
    "record_links": "record_id,entity_id,source_table_id",
    "representations": (
        "representation_id,framework_id,grouping_key,chemical_group,"
        "coordinate_payload_sha256"
    ),
    "representation_provenance": (
        "representation_id,source,source_key,material_origin,representation_origin"
    ),
    "curve_links": "isotherm_id,framework_id,route",
    "procedure_links": "procedure_id,framework_id,scope",
    "structural_relationships": "left_representation,right_representation,relation",
    "structural_assertions": (
        "assertion_id,campaign_id,proposal_key,left_representation,"
        "right_representation,relation,status,direction,qualification"
    ),
    "framework_relationships": (
        "left_framework_id,right_framework_id,relation,direction,evidence_count"
    ),
    "reference_claims": (
        "source,subject_id,target_refcode,target_scope,relation,confidence,method"
    ),
    "reference_framework_links": (
        "source,subject_id,target_refcode,target_scope,relation,confidence,method,"
        "framework_id,matched_identifier"
    ),
    "coordinate_equivalences": (
        "left_representation,right_representation,left_framework_id,"
        "right_framework_id,payload_sha256,relation,hydrogen_incomplete,"
        "automatic_material_merge"
    ),
}


def fingerprint(path, columns):
    """Compute order-independent count, sum and XOR of canonical row hashes."""
    count = total = xor = 0
    keys = columns.split(",")
    with gzip.open(path, "rt") as stream:
        for line in stream:
            row = json.loads(line)
            payload = json.dumps([row[k] for k in keys], separators=(",", ":"))
            value = int.from_bytes(hashlib.sha256(payload.encode()).digest(), "big")
            total = (total + value) % (1 << 256)
            xor ^= value
            count += 1
    return dict(rows=count, sum_sha256=f"{total:064x}", xor_sha256=f"{xor:064x}")


def compare(before, after, output):
    """Compare complete link tables while ignoring removed source-value payloads."""
    result = {}
    for name, columns in LINK_COLUMNS.items():
        old = fingerprint(before / (name + ".jsonl.gz"), columns)
        new = fingerprint(after / (name + ".jsonl.gz"), columns)
        result[name] = dict(before=old, after=new, identical=old == new)
        print(f"Preserved {name}: {old == new}", flush=True)
    report = dict(
        all_links_preserved=all(v["identical"] for v in result.values()), tables=result
    )
    write_json(output, report)
    if not report["all_links_preserved"]:
        raise ValueError("Cleanup changed link assignments")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    compare(args.before, args.after, args.output)
