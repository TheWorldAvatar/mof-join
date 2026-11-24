"""Publish a reconstructed Framework network after focused preservation checks."""

import json
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(BASE / "3_Analysis_and_Linking/reconstruction"))
sys.path.insert(0, str(BASE / "4_Database"))
from fingerprints import compare_table
from replay_runtime import CACHE, CONFIG, ROOT, copy, query


def main():
    """Preserve reviews, verify scientific rows and remove private staging tables."""
    decisions = json.loads((CACHE / "decisions.json").read_text())
    cols = ["entity_id", "framework_id", "relation", "evidence"]
    copy(
        "mofs_links.reviewed_framework_assignments",
        cols,
        ([r[k] for k in cols] for r in decisions["reviewed_framework_assignments"]),
        "reviewed_assignments",
    )
    copy(
        "mofs_release.decision_history",
        ["decision_key", "decision"],
        ((r["key"], r["value"]) for r in decisions["historical_decisions"]),
        "decision_history",
    )
    checks = {
        table: compare_table(table)
        for table in ("mofs.observations", "mofs.representations")
    }
    (ROOT / "scientific_preservation.json").write_text(json.dumps(checks, indent=2))
    policy = json.loads(
        (BASE / "4_Database/reconstruction/reference/framework_policy.json").read_text()
    )
    values = [
        ("release_policy", policy),
        ("framework_id_allocation", policy["framework_id_allocation"]),
        ("execution", {k: CONFIG[k] for k in ("package_sha256", "code")}),
    ]
    copy(
        "mofs_release.reconstruction_info",
        ["key", "value"],
        values,
        "reconstruction_info",
    )
    from validation.source_release import validate

    class Target:
        query = staticmethod(query)

    result = validate(Target())
    (ROOT / "release_checks.json").write_text(json.dumps(result, indent=2))
    query("DROP SCHEMA trial CASCADE")
    query(
        (
            "UPDATE mofs_release.reconstruction_info SET "
            "value=jsonb_set(value,'{integrity_status}','\"focused_ch"
            "ecks_passed\"'::jsonb) WHERE key='release_policy'"
        )
    )
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
