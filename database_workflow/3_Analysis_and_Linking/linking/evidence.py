"""Read relationship evidence and check identities, endpoints and decisions."""

import gzip
import hashlib
import json
from collections import Counter

from linking.decisions import classify


def canonical(value):
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    )


def bundle_rows(path):
    with gzip.open(path, "rt", encoding="utf-8") as f:
        for line in f:
            yield json.loads(line)


def audit(rows, config):
    """Check a supplied evidence stream against its declared counts and rules."""
    structures, ids = set(), set()
    statuses, relations = Counter(), Counter()
    for row in rows:
        kind = row["kind"]
        if kind == "structure":
            rid = row["representation_id"]
            if rid in structures:
                raise ValueError("Duplicate structure evidence binding")
            structures.add(rid)
        elif kind == "assertion":
            aid = row["assertion_id"]
            if aid in ids:
                raise ValueError("Duplicate relationship assertion")
            ids.add(aid)
            body = {
                k: v
                for k, v in row.items()
                if k not in {"kind", "assertion_id", "previously_related"}
            }
            if hashlib.sha256(canonical(body).encode()).hexdigest() != aid:
                raise ValueError("Relationship assertion checksum mismatch")
            for key in ("left_representation", "right_representation"):
                if row[key] is not None and row[key] not in structures:
                    raise ValueError("Relationship endpoint has no structure binding")
            relation, status = classify(
                row["relation"],
                row["evidence"]["comparison"],
                arc=row["campaign_id"].startswith("arc-boyd"),
            )
            if (relation, status) != (row["relation"], row["status"]):
                raise ValueError("Saved decision disagrees with current evidence rules")
            statuses[status] += 1
            relations[relation] += 1
    if dict(statuses) != config["statuses"] or len(structures) != config["structures"]:
        raise ValueError("Incomplete relationship evidence")
    return dict(
        passed=True,
        assertions=len(ids),
        structures=len(structures),
        statuses=dict(statuses),
        relations=dict(relations),
        geometry_calculations_repeated=0,
        automatic_merge=False,
        pending_check="Coordinate and source hashes against reconstructed database",
    )
