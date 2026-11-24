"""Check the exact-source reconstruction package and resolve portable input paths."""

import json
from pathlib import Path

from support.project import BASE, digest

DEFAULT_CACHE = BASE / "output/reconstruction_cache"
LOCK = Path(__file__).parent / "reference/reconstruction_cache.json"


def inside(root, name):
    """Reject absolute paths, traversal and links outside the package directory."""
    candidate = (root / name).resolve()
    if Path(name).is_absolute() or not candidate.is_relative_to(root.resolve()):
        raise ValueError("Path leaves input directory: " + name)
    return candidate


def verify_cache(root, checksums=True):
    """Check the supported manifest and exact file inventory before replay."""
    root = Path(root).resolve()
    expected = json.loads(LOCK.read_text())
    manifest = json.loads((root / "package.json").read_text())
    if manifest != expected:
        raise ValueError("Unsupported or modified reconstruction package")
    actual = {str(p.relative_to(root)) for p in root.rglob("*") if p.is_file()}
    if actual != set(manifest["files"]) | {"package.json"}:
        raise ValueError("Missing or undeclared cache files")
    for name, info in manifest["files"].items():
        path = inside(root, name)
        if path.stat().st_size != info["bytes"]:
            raise ValueError("Cache size changed: " + name)
        if checksums and digest(path) != info["sha256"]:
            raise ValueError("Cache checksum changed: " + name)
    return manifest


def sources(config, cache, source_exports, checksums=True):
    """Require all pinned source versions, options and files; resolve their roots."""
    import sys

    sys.path.insert(0, str(BASE / "1_Extraction"))
    from adapters.adapters import resolve
    from adapters.config import load, verify_file

    datasets = load(config, "all")
    expected = json.loads((cache / "network/datasets.json").read_text())
    if {d["id"] for d in datasets} != set(expected):
        raise ValueError("Exact-release reconstruction requires all 13 datasets")
    readers = json.loads((LOCK.parent / "source_readers.json").read_text())
    paths = {}
    for d in datasets:
        target = dict(expected[d["id"]], **readers[d["id"]])
        adapter = resolve(d)
        for key, value in (
            ("version", d["version"]),
            ("options", d.get("options", {})),
            ("adapter", adapter.name),
            ("adapter_version", adapter.version),
        ):
            if key in target and target[key] != value:
                raise ValueError(d["id"] + ": changed " + key)
        files = {str(p.relative_to(d["root"])): p for p in d["paths"]}
        if set(files) != {a["file"] for a in target["artifacts"]}:
            raise ValueError(d["id"] + ": changed source inventory")
        for a in target["artifacts"]:
            path = files[a["file"]]
            if checksums and verify_file(d, path) != a:
                raise ValueError("Source bytes differ: " + a["file"])
            paths[a["file"]] = str(path)
    manifest = source_exports / "manifest.json"
    lock = json.loads(LOCK.read_text())
    if digest(manifest) != lock["source_exports_manifest_sha256"]:
        raise ValueError("CSD source export manifest changed")
    export_files = json.loads(manifest.read_text())["files"]
    declared = {item["file"] for item in export_files} | {"manifest.json"}
    actual = {
        str(p.relative_to(source_exports))
        for p in source_exports.rglob("*")
        if p.is_file()
    }
    if actual != declared:
        raise ValueError("Missing or undeclared CSD source exports")
    for info in export_files:
        path = inside(source_exports, info["file"])
        if path.stat().st_size != info["bytes"] or (
            checksums and digest(path) != info["sha256"]
        ):
            raise ValueError("CSD source export changed: " + info["file"])
    return paths
