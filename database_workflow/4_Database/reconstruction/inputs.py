"""Verify the saved source rows, coordinates and evidence for a curated release."""

from support.project import BASE, artifacts, check_inputs, digest, write_json


def prepare(output):
    """Index immutable reconstruction inputs without copying their large files.

    This is checkpoint replay, not fresh parsing. The stored source rows and
    coordinate payloads were selected when this release was assembled.
    """
    check_inputs()
    result = {
        "mode": "saved_release_inputs",
        "release": "20261103-relationships-v1",
        "manifest_sha256": digest(
            BASE / "4_Database/reconstruction/reference/artifacts.json"
        ),
        "artifacts": artifacts(),
        "fresh_source_parsing": False,
    }
    write_json(output / "inputs.json", result)
    return result
