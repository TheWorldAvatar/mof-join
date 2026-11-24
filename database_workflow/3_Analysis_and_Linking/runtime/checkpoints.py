"""Persist completed calculations independently of a run's final compressed outputs."""

import json
import os
from pathlib import Path


def rows(path):
    """Read complete journal lines; only an unfinished final line may be ignored.

    Callers verify each row's checksum, inputs and method signature. A newline-
    terminated corrupt record fails; it is never treated as a recoverable tail.
    """
    with Path(path).open("rb") as stream:
        for line in stream:
            if not line.endswith(b"\n"):
                break
            yield json.loads(line)


def cache_rows(path, compressed_reader):
    """Accept a completed cache or journals from an interrupted feature run."""
    path = Path(path)
    if path.is_dir():
        files = sorted(path.rglob("features.checkpoint.jsonl"))
        if not files:
            raise ValueError("No feature checkpoints in cache directory")
        for item in files:
            yield from rows(item)
    elif path.name.endswith(".checkpoint.jsonl"):
        yield from rows(path)
    else:
        yield from compressed_reader(path)


class Journal:
    """One writer per journal; synchronize each completed result before continuing."""

    def __init__(self, path):
        self.stream = Path(path).open("xb")

    def append(self, row):
        """Commit a complete JSON line; previously synchronized lines survive kills."""
        data = json.dumps(row, sort_keys=True, separators=(",", ":"), allow_nan=False)
        self.stream.write(data.encode("utf-8") + b"\n")
        self.stream.flush()
        os.fsync(self.stream.fileno())

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.stream.close()
