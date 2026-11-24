"""Package-relative inputs and integrity checks; no database engine dependency."""

import hashlib
import importlib.util
import json
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parents[2]
STAGES = ("1_Extraction", "2_Interpretation", "3_Analysis_and_Linking", "4_Database")
for stage in STAGES:
    location = str(BASE / stage)
    if location not in sys.path:
        sys.path.append(location)


def module(name, path):
    """Load a named stage entry point from an explicit file path."""
    spec = importlib.util.spec_from_file_location(name, path)
    result = importlib.util.module_from_spec(spec)
    sys.modules[name] = result
    spec.loader.exec_module(result)
    return result


def load(path):
    return json.loads(Path(path).read_text())


def write_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".partial")
    tmp.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n")
    tmp.replace(path)


def local_path(relative, base=None):
    base = (base or BASE).resolve()
    path = (base / relative).resolve()
    if not path.is_relative_to(base):
        raise ValueError("Input path escapes this package: " + str(relative))
    return path


def digest(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(8 * 1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def artifacts():
    return load(BASE / "4_Database/reconstruction/reference/artifacts.json")[
        "artifacts"
    ]


def check_inputs(paths=None):
    selected = set(paths) if paths is not None else None
    checked = []
    for item in artifacts():
        if selected is not None and item["path"] not in selected:
            continue
        path = local_path(item["path"])
        if not path.is_file():
            raise FileNotFoundError("Missing local artifact: " + item["path"])
        if path.stat().st_size != item["bytes"] or digest(path) != item["sha256"]:
            raise ValueError(
                "Content does not match the frozen manifest: " + item["path"]
            )
        checked.append(item["path"])
    if selected is not None and set(checked) != selected:
        raise ValueError(
            "Required artifacts are missing from "
            "4_Database/reconstruction/reference/artifacts.json"
        )
    return {"passed": True, "files": checked}
