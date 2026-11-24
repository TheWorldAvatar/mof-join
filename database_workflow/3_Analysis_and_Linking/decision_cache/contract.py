"""Bind reusable decisions to exact datasets, interpretation and implementation."""

import hashlib
import json
from pathlib import Path

from adapters.adapters import resolve
from adapters.config import inside, load, verify_file
from linking.network import canonical, read_rows
from runtime.files import digest

BASE = Path(__file__).resolve().parents[2]
SOURCE_KINDS = {"record", "structure", "source_issue"}
DERIVED_KINDS = {
    "framework",
    "shared_key",
    "relationship_claim",
    "feature_run",
    "chemical_fragment",
    "feature_signature",
}


def code_signature():
    """Pin extraction, interpretation, linking and database projection rules."""
    files = []
    for stage in ("1_Extraction", "2_Interpretation", "3_Analysis_and_Linking"):
        files.extend((BASE / stage).rglob("*.py"))
    files.extend((BASE / "2_Interpretation").rglob("*.yaml"))
    files.extend((BASE / "4_Database/schema").glob("*.sql"))
    return {str(p.relative_to(BASE)): digest(p) for p in sorted(files)}


def datasets(config, selection="all"):
    """Verify original bytes and record portable source and interpretation settings."""
    definitions = load(config, selection)
    result = {}
    for d in definitions:
        adapter = resolve(d)
        settings = dict(d.get("interpretation", {}))
        for key in ("mapping",):
            if settings.get(key):
                settings[key] = {"sha256": digest(inside(d["root"], settings[key]))}
        evidence = d.get("interpretation_evidence")
        result[d["id"]] = dict(
            version=d["version"],
            adapter=adapter.name,
            adapter_version=adapter.version,
            options=d.get("options", {}),
            interpretation=settings,
            interpretation_evidence_sha256=(
                digest(inside(d["root"], evidence)) if evidence else None
            ),
            artifacts=[verify_file(d, p) for p in d["paths"]],
        )
    return definitions, result


def interpreted(inputs):
    """Hash decoded records, allowing equivalent gzip headers and relocated folders."""
    result = {}
    for directory in inputs:
        directory = Path(directory)
        info = json.loads((directory / "manifest.json").read_text())
        if info.get("status") != "complete" or (directory / "FAILED.json").exists():
            raise ValueError("Incomplete interpretation: " + str(directory))
        path = directory / "interpreted.jsonl.gz"
        if digest(path) != info["output_sha256"]:
            raise ValueError("Changed interpreted data: " + str(directory))
        key = info["dataset"]
        if key in result:
            raise ValueError("Duplicate interpreted dataset: " + key)
        h, count = hashlib.sha256(), 0
        for row in read_rows(path):
            h.update((canonical(row) + "\n").encode())
            count += 1
        result[key] = dict(version=info["version"], rows=count, sha256=h.hexdigest())
    return result


def table_digest(path):
    """Hash canonical table rows in their deterministic generation order."""
    h, count = hashlib.sha256(), 0
    for row in read_rows(path):
        h.update((canonical(row) + "\n").encode())
        count += 1
    return dict(rows=count, sha256=h.hexdigest())


def no_coordinates(value):
    """Reject coordinate payloads, raw records and recognizable structural text.

    This is a format boundary, not a legal clearance of derived information.
    Only typed producer outputs are accepted; arbitrary source entities are excluded.
    """
    forbidden = {
        "coordinate_payload",
        "coordinate_payload_base64",
        "fractional",
        "cartesian",
        "cart_coords",
        "frac_coords",
        "raw_source",
        "reported_data",
        "cif",
        "xyz",
        "cell",
        "lattice",
        "positions",
        "atomic_positions",
    }
    if isinstance(value, dict):
        if forbidden.intersection(value):
            raise ValueError(
                "Coordinate/source payload is not a reconstruction decision"
            )
        for child in value.values():
            no_coordinates(child)
    elif isinstance(value, list):
        for child in value:
            no_coordinates(child)
    elif isinstance(value, str):
        if "_atom_site_" in value or "_cell_length_" in value:
            raise ValueError("Structural file text is not allowed in decision caches")


def verify_extraction_origins(inputs, sources):
    """Check interpreted records against the verified source configuration."""
    for directory in inputs:
        m = json.loads((Path(directory) / "manifest.json").read_text())
        original = Path(m["input_directory"]) / "manifest.json"
        if digest(original) != m["input_manifest_sha256"]:
            raise ValueError("Interpretation's extraction manifest changed")
        source = json.loads(original.read_text())
        expected = sources[m["dataset"]]
        if source["dataset"] != m["dataset"]:
            raise ValueError("Extraction and interpretation dataset IDs differ")
        events = original.parent / "records.jsonl.gz"
        if digest(events) != source["event_file_sha256"]:
            raise ValueError("Extracted source records changed")
        if (
            source.get("status") != "complete"
            or source.get("audit_only")
            or source["event_file_sha256"] != m["input_event_sha256"]
        ):
            raise ValueError("Incomplete or mismatched extracted source")
        for key in ("version", "adapter", "adapter_version", "options", "artifacts"):
            if source[key] != expected[key]:
                raise ValueError("Interpretation source mismatch: " + key)
