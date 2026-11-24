"""Bind reviewed structural evidence to the saved release's numerical IDs."""

import hashlib
import json

from support.project import BASE, load


def evidence_id(body):
    """Identify the complete relation and evidence without release-specific IDs."""
    raw = json.dumps(
        body, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    )
    return hashlib.sha256(raw.encode()).hexdigest()


def load_arc_corrections(base=BASE):
    """Reconstruct correction rows, rejecting changed or ambiguous evidence."""
    records = load(
        base / "3_Analysis_and_Linking/reviewed_evidence/records/arc_frameworks.json"
    )
    bindings = load(base / "4_Database/reconstruction/decisions/arc_frameworks.json")
    evidence = {}
    for row in records:
        body = {key: row[key] for key in ("relation", "evidence")}
        key = row["evidence_id"]
        if key != evidence_id(body) or key in evidence:
            raise ValueError("Changed or duplicate ARC evidence")
        evidence[key] = body
    result, seen = [], set()
    for binding in bindings:
        original, target = binding["legacy_mof_id"], binding["framework_id"]
        if any(type(value) is not int or value <= 0 for value in (original, target)):
            raise ValueError("ARC correction requires positive numerical IDs")
        if original in seen:
            raise ValueError("Duplicate ARC correction")
        seen.add(original)
        key = binding["evidence_id"]
        if key not in evidence:
            raise ValueError("ARC correction references missing evidence")
        result.append(
            dict(legacy_mof_id=original, framework_id=target, **evidence[key])
        )
    return result
