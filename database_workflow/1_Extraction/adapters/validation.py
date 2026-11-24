"""Check source files and reusable extraction records without database access."""

import gzip
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .config import sha256, verify_file


def check_sources(datasets, workers=1):
    """Verify selected files; record-mode inputs receive hashes, not certification."""
    if not 1 <= workers <= 24:
        raise ValueError("--workers must be between 1 and 24")
    jobs = [(dataset, path) for dataset in datasets for path in dataset["paths"]]
    with ThreadPoolExecutor(max_workers=workers) as pool:
        return list(pool.map(_check_file, jobs))


def _check_file(job):
    """Verify one configured file and retain its dataset and verification mode."""
    dataset, path = job
    return dict(
        dataset=dataset["id"],
        verification=dataset["verify"],
        **verify_file(dataset, path),
    )


def read_manifest(folder):
    """Require a completed, non-audit extraction with unchanged event bytes."""
    folder = Path(folder)
    info = json.loads((folder / "manifest.json").read_text())
    if info.get("status") != "complete" or info.get("audit_only"):
        raise ValueError("A complete extraction with row events is required")
    expected = info.get("event_file_sha256")
    if not expected or sha256(folder / "records.jsonl.gz") != expected:
        raise ValueError("Changed extracted events: " + str(folder))
    return info


def verified_sources(root):
    """Return verified event files and manifests, rejecting duplicate dataset IDs.

    This validates saved extraction bytes, not current source files or a fixed
    release's membership. Callers enforce their own configuration/release policy.
    """
    result, seen = [], set()
    for folder in sorted(Path(root).iterdir()):
        if not (folder / "manifest.json").is_file():
            continue
        info = read_manifest(folder)
        key = info["dataset"]
        if key in seen:
            raise ValueError("Duplicate extraction dataset: " + key)
        seen.add(key)
        result.append((folder / "records.jsonl.gz", info))
    if not result:
        raise ValueError("No completed dataset extractions found")
    return result


def events(path):
    """Stream source records in original order without loading the whole file."""
    with gzip.open(path, "rt", encoding="utf-8") as handle:
        for line in handle:
            yield json.loads(line)


def verify_extractions(inputs, frozen):
    """Verify event hashes and caller-supplied extraction signatures for reuse."""
    manifests = {}
    for folder in inputs:
        info = read_manifest(folder)
        key = info["dataset"]
        if key in manifests:
            raise ValueError("Duplicate extraction dataset: " + key)
        if frozen["extraction_signatures"].get(key) != signature(info):
            raise ValueError(
                "Saved scientific decisions do not cover these inputs: " + key
            )
        manifests[key] = info
    if set(manifests) != set(frozen["extraction_signatures"]):
        raise ValueError(
            "Reconstruction requires the complete pinned dataset selection"
        )
    return manifests


def signature(manifest):
    """Describe source bytes and extraction results independently of output paths."""
    import hashlib

    content = {
        key: manifest[key]
        for key in (
            "dataset",
            "version",
            "artifacts",
            "options",
            "counts",
            "tables",
            "members",
        )
    }
    raw = json.dumps(content, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(raw.encode()).hexdigest()
