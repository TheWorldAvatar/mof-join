"""Supply exact source-local coordinate evidence to property interpretation hooks."""

import json
from collections import defaultdict
from pathlib import Path

from runtime.storage import DiskMap, DiskSets

from linking.network import identity, read_rows


def geometry_index(inputs, output, coordinates):
    """Only expose a single distinct coordinate payload for a source record."""
    versions = {}
    for directory in inputs:
        manifest = json.loads((Path(directory) / "manifest.json").read_text())
        versions[manifest["dataset"]] = manifest["version"]
    candidates = DiskSets(output / "scratch/property_candidates.sqlite")
    for group in read_rows(output / "candidate_groups.jsonl.gz"):
        if not (
            group["strategy"].endswith(":source_name")
            or group["strategy"] in {"qmof_id", "mofxdb_id"}
        ):
            continue
        structures = defaultdict(set)
        for member in group["members"]:
            if member["kind"] == "structure":
                node = identity(
                    "structure",
                    member["dataset"],
                    versions[member["dataset"]],
                    member["record_id"],
                )
                if coordinates.get(node, {}).get("payload_sha256"):
                    structures[member["dataset"]].add(node)
        for member in group["members"]:
            if member["kind"] == "record":
                record = identity(
                    "record",
                    member["dataset"],
                    versions[member["dataset"]],
                    member["record_id"],
                )
                candidates[record].update(structures[member["dataset"]])
    result = DiskMap(output / "scratch/record_geometry.sqlite")
    for record, nodes in candidates.items():
        by_payload = {coordinates[n]["payload_sha256"]: coordinates[n] for n in nodes}
        if len(by_payload) == 1:
            result[record] = next(iter(by_payload.values()))
    return result
