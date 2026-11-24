"""Validate dataset YAML and check input files against a checksum inventory."""

import csv
import hashlib
import re
from pathlib import Path

import yaml


class UniqueLoader(yaml.SafeLoader):
    """Read ordinary YAML values and reject duplicate mapping keys."""

    pass


def mapping(loader, node, deep=False):
    """Build a YAML mapping; reject repeated keys before they overwrite data."""
    result = {}
    for key, value in node.value:
        key = loader.construct_object(key, deep=deep)
        if key in result:
            raise ValueError(f"Duplicate YAML key: {key}")
        result[key] = loader.construct_object(value, deep=deep)
    return result


UniqueLoader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, mapping)


def inside(root, relative):
    """Resolve a path beneath root; reject traversal or symlinks leading outside it.

    This checks the resolved location, not whether the target exists. Callers may
    also use it to check a glob pattern before expanding that pattern.
    """
    p = (root / relative).resolve()
    if not p.is_relative_to(root.resolve()):
        raise ValueError(f"Path escapes configured root: {relative}")
    return p


def sha256(path):
    """Return a file's hexadecimal SHA-256, reading it in bounded memory blocks."""
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(4 * 1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def load(path, selection=None):
    """Validate the YAML and return enabled dataset definitions with resolved files.

    ``selection`` is a comma-separated list of IDs, or None/``all``. Relative
    paths start at the YAML's configured root. Returned dictionaries include
    sorted Paths, the root, lock records and verification mode for the worker.
    Unknown settings, missing inputs and duplicate assignments raise ValueError.
    This checks lock membership; verify_file() subsequently checks actual bytes.
    """
    path = Path(path).resolve()
    document = yaml.load(path.read_text(), Loader=UniqueLoader)
    allowed = {"schema_version", "root", "lock_file", "datasets"}
    if not isinstance(document, dict) or set(document) - allowed:
        raise ValueError("Invalid YAML document or unknown top-level keys")
    if document.get("schema_version") != 1 or not isinstance(
        document.get("datasets"), list
    ):
        raise ValueError("Expected schema_version: 1 and a datasets list")
    root = (path.parent / document.get("root", "..")).resolve()
    lock = {}
    if document.get("lock_file"):
        with inside(root, document["lock_file"]).open(newline="") as stream:
            for row in csv.DictReader(stream, delimiter="\t"):
                if row["file"] in lock:
                    raise ValueError("Duplicate lock path: " + row["file"])
                lock[row["file"]] = row
    wanted = set(selection.split(",")) if selection and selection != "all" else None
    seen, datasets = set(), []
    for item in document["datasets"]:
        fields = {
            "id",
            "name",
            "version",
            "provider_record",
            "components",
            "adapter",
            "files",
            "exclude",
            "enabled",
            "verify",
            "options",
            "interpretation_evidence",
            "interpretation",
        }
        if not isinstance(item, dict) or set(item) - fields:
            raise ValueError("Invalid dataset definition or unknown keys")
        key = item.get("id")
        if (
            not isinstance(key, str)
            or not re.fullmatch(r"[a-z][a-z0-9_]*", key)
            or key in seen
        ):
            raise ValueError(f"Invalid or duplicate dataset id: {key}")
        seen.add(key)
        if not isinstance(item.get("version"), str) or not item["version"].strip():
            raise ValueError(f"{key}: version must be a quoted, nonempty string")
        if type(item.get("enabled", True)) is not bool:
            raise ValueError(f"{key}: enabled must be true or false")
        if (wanted is not None and key not in wanted) or not item.get("enabled", True):
            continue
        patterns = item.get("files")
        if (
            not isinstance(patterns, list)
            or not patterns
            or not all(isinstance(p, str) for p in patterns)
        ):
            raise ValueError(f"{key}: files must be a nonempty list of paths/globs")
        excluded = set()
        for pattern in item.get("exclude", []):
            inside(root, pattern)
            excluded.update(p.resolve() for p in root.glob(pattern))
        paths = set()
        for pattern in patterns:
            inside(root, pattern)
            matches = [
                p
                for p in root.glob(pattern)
                if p.is_file() and p.resolve() not in excluded
            ]
            if not matches:
                raise ValueError(f"{key}: no files match {pattern}")
            for p in matches:
                if p.is_symlink() or not p.resolve().is_relative_to(root):
                    raise ValueError(f"{key}: expected regular input inside root: {p}")
                paths.add(p.resolve())
        verification = item.get("verify", "record")
        if verification not in ("locked", "record"):
            raise ValueError(f"{key}: verify must be locked or record")
        if verification == "locked":
            for p in paths:
                relative = p.relative_to(root).as_posix()
                if relative not in lock or lock[relative]["dataset"] != key:
                    raise ValueError(f"{key}: no matching lock entry for {relative}")
        options = item.get("options", {})
        if not isinstance(options, dict):
            raise ValueError(f"{key}: options must be a mapping")
        interpretation = item.get("interpretation", {})
        if not isinstance(interpretation, dict) or set(interpretation) - {
            "mapping",
            "enrichment",
        }:
            raise ValueError(f"{key}: invalid interpretation settings")
        if not isinstance(interpretation.get("enrichment", True), bool):
            raise ValueError(f"{key}: enrichment must be true or false")
        mapping_path = interpretation.get("mapping")
        if mapping_path is not None and (
            not isinstance(mapping_path, str)
            or not inside(root, mapping_path).is_file()
        ):
            raise ValueError(f"{key}: interpretation mapping must name a file")
        evidence = item.get("interpretation_evidence")
        if evidence is not None:
            if not isinstance(evidence, str) or not inside(root, evidence).is_file():
                raise ValueError(f"{key}: interpretation_evidence must name a file")
        if evidence and interpretation.get("enrichment") is False:
            raise ValueError(f"{key}: publication evidence requires enrichment")
        datasets.append(
            dict(item, paths=sorted(paths), root=root, lock=lock, verify=verification)
        )
    if wanted and wanted - seen:
        raise ValueError(
            "Unknown dataset selection: " + ", ".join(sorted(wanted - seen))
        )
    if not datasets:
        raise ValueError("No enabled datasets selected")
    claimed = {}
    for dataset in datasets:
        for path in dataset["paths"]:
            if path in claimed:
                raise ValueError(
                    f"Input assigned to two datasets: {path} "
                    f"({claimed[path]}, {dataset['id']})"
                )
            claimed[path] = dataset["id"]
    return datasets


def verify_file(dataset, path):
    """Return the input's relative path, byte size and current SHA-256.

    For ``locked`` datasets, reject bytes that differ from the saved inventory.
    For ``record`` datasets, report current bytes without asserting provider
    authenticity or updating the checksum inventory.
    """
    relative = path.relative_to(dataset["root"]).as_posix()
    actual = dict(file=relative, bytes=path.stat().st_size, sha256=sha256(path))
    if dataset["verify"] == "locked":
        expected = dataset["lock"][relative]
        if (
            actual["bytes"] != int(expected["bytes"])
            or actual["sha256"] != expected["sha256"]
        ):
            raise ValueError("Changed source bytes: " + relative)
    return actual
