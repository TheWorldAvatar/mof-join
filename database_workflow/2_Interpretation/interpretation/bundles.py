"""Write and verify bounded-memory JSONL handoffs between workflow stages."""

import gzip
import hashlib
import json
from pathlib import Path


def digest(path):
    """Hash file bytes without retaining the file in memory."""
    value = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(8 * 1024**2), b""):
            value.update(block)
    return value.hexdigest()


def save(path, value):
    """Publish JSON atomically, rejecting nonfinite numeric values."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_name(path.name + ".partial")
    partial.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n")
    partial.replace(path)


def write_rows(path, rows):
    """Write an atomic gzip stream and return its count and content checksum."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        raise ValueError("Refusing to overwrite bundle file: " + str(path))
    partial = path.with_name(path.name + ".partial")
    count = 0
    with gzip.open(partial, "wt", encoding="utf-8") as stream:
        for row in rows:
            stream.write(json.dumps(row, ensure_ascii=False, allow_nan=False) + "\n")
            count += 1
    partial.replace(path)
    return {"file": path.name, "rows": count, "sha256": digest(path)}


def read_rows(root, item):
    """Reject changed bytes, unsafe paths and row-count differences."""
    root = Path(root).resolve()
    path = (root / item["file"]).resolve()
    if not path.is_relative_to(root) or digest(path) != item["sha256"]:
        raise ValueError("Changed or unsafe bundle file: " + item["file"])
    count = 0
    with gzip.open(path, "rt", encoding="utf-8") as stream:
        for line in stream:
            count += 1
            yield json.loads(line)
    if count != item["rows"] or digest(path) != item["sha256"]:
        raise ValueError("Bundle changed or row count differs: " + item["file"])
