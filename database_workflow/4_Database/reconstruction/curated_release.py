"""Prepare an immutable curated-release bundle from accepted saved decisions."""

from support.project import BASE, digest, load, write_json


def prepare(inputs, semantics, output):
    """Keep the existing material registry and evaluate saved relationship evidence.

    No candidate network, new material grouping or geometry calculation is
    generated. The database stage receives references to verified release files,
    not the unfiltered research network.
    """
    from reconstruction.release_evidence import audit

    evidence = audit()
    result = {
        "schema_version": 1,
        "kind": "curated_release_replay",
        "status": "complete",
        "release": inputs["release"],
        "artifacts": inputs["artifacts"],
        "semantic_rules": semantics["rules"],
        "registry": "4_Database/inputs/registry/material_ids.jsonl.gz",
        "evidence": evidence,
        "policy": load(
            BASE / "4_Database/reconstruction/decisions/accepted_release.json"
        ),
        "policy_sha256": digest(
            BASE / "4_Database/reconstruction/decisions/accepted_release.json"
        ),
        "reference": {
            name: digest(BASE / "4_Database/reconstruction/reference" / name)
            for name in (
                "artifacts.json",
                "table_counts.json",
                "query_checks.json",
                "recovery.json",
                "context.json",
                "auxiliary.json",
                "relationships.json",
            )
        },
        "geometry_calculations_repeated": 0,
        "research_network_included": False,
    }
    write_json(output / "curated_bundle.json", result)
    return result
