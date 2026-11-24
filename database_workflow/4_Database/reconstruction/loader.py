"""Reconstruct the curated relational database from a verified release bundle."""

from pathlib import Path

from support.project import BASE, artifacts, check_inputs, digest, load, write_json

from reconstruction.restore import assert_empty, restore


def verify_bundle(path):
    """Reject research networks, changed decisions and modified semantic rules."""
    bundle = load(path)
    if (
        bundle.get("kind") != "curated_release_replay"
        or bundle.get("status") != "complete"
        or bundle.get("schema_version") != 1
        or bundle.get("research_network_included") is not False
    ):
        raise ValueError("Expected an accepted curated-release replay bundle")
    if bundle.get("artifacts") != artifacts():
        raise ValueError("Release artifact inventory differs")
    expected_reference = {
        "artifacts.json",
        "table_counts.json",
        "query_checks.json",
        "recovery.json",
        "context.json",
        "auxiliary.json",
        "relationships.json",
    }
    if set(bundle.get("reference", {})) != expected_reference:
        raise ValueError("Incomplete reference inventory")
    if (
        bundle.get("release") != "20261103-relationships-v1"
        or bundle.get("registry") != "4_Database/inputs/registry/material_ids.jsonl.gz"
        or bundle.get("policy")
        != load(BASE / "4_Database/reconstruction/decisions/accepted_release.json")
    ):
        raise ValueError("Curated release, registry or policy differs")
    from reconstruction.release_semantics import RULE_FILES

    if set(bundle.get("semantic_rules", {})) != set(RULE_FILES):
        raise ValueError("Incomplete semantic rule inventory")
    for name, expected in bundle["semantic_rules"].items():
        if digest(BASE / name) != expected:
            raise ValueError("Semantic rule changed after analysis: " + name)
    for name, expected in bundle["reference"].items():
        if Path(name).name != name:
            raise ValueError("Invalid reference filename")
        if digest(BASE / "4_Database/reconstruction/reference" / name) != expected:
            raise ValueError("Release reference changed: " + name)
    if (
        digest(BASE / "4_Database/reconstruction/decisions/accepted_release.json")
        != bundle["policy_sha256"]
    ):
        raise ValueError("Acceptance policy changed after analysis")
    check_inputs()
    return bundle


def run(pg, bundle_path, output):
    """Load the previous relational schema and require its full validation suite.

    The SQL rules materialize the accepted replay policy. They do not discover
    candidates or change material identities. A failed build is not a release.
    """
    bundle = verify_bundle(bundle_path)
    assert_empty(pg)
    if pg.query("SELECT to_regnamespace('mofs_network') IS NOT NULL") != "f":
        raise ValueError("Research network present; choose an empty database")
    result = restore(pg, output)
    result.update(
        bundle_sha256=digest(bundle_path),
        release=bundle["release"],
        mode="curated_release_replay",
        fresh_scientific_recomputation=False,
        research_network_included=False,
    )
    write_json(output / "manifest.json", result)
    return result
