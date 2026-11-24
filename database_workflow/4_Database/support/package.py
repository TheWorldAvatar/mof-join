#!/usr/bin/env python3
"""Build a portable code archive and a separate, checksummed frozen-data archive."""

import argparse
import gzip
import io
import json
import sys
import tarfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from support.project import (
    BASE,
    artifacts,
    check_inputs,
    digest,
    local_path,
    write_json,
)

ROOT_FILES = [
    "README.md",
    "workflow.py",
    ".gitignore",
    "pyproject.toml",
    "requirements.txt",
    "4_Database/inputs/README.md",
    "starting_datasets/README.md",
]
CODE_DIRS = ["1_Extraction", "2_Interpretation", "3_Analysis_and_Linking", "4_Database"]
MANIFEST = "4_Database/support/code_manifest.json"
PREFIX = "mofs_workflow"


def code_files(base=BASE):
    """An allowlist: never include data, server files, outputs, caches or secrets."""
    names = set(ROOT_FILES)
    for directory in CODE_DIRS:
        for path in (base / directory).rglob("*"):
            relative = path.relative_to(base)
            if relative.parts[:2] == ("4_Database", "inputs"):
                continue
            if any(p.startswith(".") or p == "__pycache__" for p in relative.parts):
                continue
            if path.is_symlink():
                raise ValueError(
                    "Code bundle cannot contain a symlink: " + str(relative)
                )
            if path.is_file() and path.suffix in {
                ".py",
                ".json",
                ".md",
                ".txt",
                ".sql",
                ".sh",
                ".obda",
                ".csv",
                ".tsv",
                ".yaml",
                ".yml",
                ".jl",
            }:
                names.add(relative.as_posix())
    names.discard(MANIFEST)
    for name in names:
        path = local_path(name, base)
        if not path.is_file() or (base / name).is_symlink():
            raise ValueError("Missing regular package file: " + name)
    return sorted(names)


def refresh_manifest(base=BASE):
    result = {
        name: dict(bytes=(base / name).stat().st_size, sha256=digest(base / name))
        for name in code_files(base)
    }
    write_json(base / MANIFEST, result)
    return result


def verify_code(base=BASE):
    expected = json.loads((base / MANIFEST).read_text())
    if set(expected) != set(code_files(base)):
        raise ValueError("Code inventory differs from the saved package manifest")
    for name, info in expected.items():
        path = local_path(name, base)
        if path.stat().st_size != info["bytes"] or digest(path) != info["sha256"]:
            raise ValueError("Code checksum mismatch: " + name)
    return dict(passed=True, files=len(expected))


def add_files(archive, names, base=BASE):
    for name in names:
        path = local_path(name, base)
        if (base / name).is_symlink():
            raise ValueError("Archive inputs must be regular files: " + name)
        info = tarfile.TarInfo(PREFIX + "/" + name)
        info.size = path.stat().st_size
        info.mode = 0o755 if name.endswith(".sh") else 0o644
        info.mtime = 0
        info.uid = info.gid = 0
        info.uname = info.gname = ""
        with path.open("rb") as stream:
            archive.addfile(info, stream)


def add_license(archive, base=BASE):
    """Include the repository notice in standalone code distributions."""
    paths = (base / "LICENSE", base.parent / "LICENSE")
    source = next((path for path in paths if path.is_file()), None)
    if source is None:
        raise FileNotFoundError("Code packaging requires the repository LICENSE")
    content = source.read_bytes()
    info = tarfile.TarInfo(PREFIX + "/LICENSE")
    info.size = len(content)
    info.mode = 0o644
    info.mtime = 0
    archive.addfile(info, io.BytesIO(content))


def build(output):
    output = output.resolve()
    if output.exists() and any(output.iterdir()):
        raise ValueError(
            "Output directory is not empty; choose a new delivery directory"
        )
    # Complete source checks before creating deliverables.
    check_inputs()
    manifest = refresh_manifest()
    output.mkdir(parents=True, exist_ok=True)
    code = output / "mofs_workflow_code.tar.gz"
    data = output / "mofs_workflow_data_20261103.tar"
    partial = code.with_suffix(code.suffix + ".partial")
    with partial.open("wb") as stream:
        with gzip.GzipFile(fileobj=stream, mode="wb", mtime=0, filename="") as gz:
            with tarfile.open(fileobj=gz, mode="w|") as archive:
                add_files(archive, sorted([*manifest, MANIFEST]))
                add_license(archive)
    partial.replace(code)
    partial = data.with_suffix(".tar.partial")
    # Inputs are already gzip compressed; a plain TAR avoids recompressing them.
    with tarfile.open(partial, "w") as archive:
        add_files(archive, sorted(x["path"] for x in artifacts()))
    partial.replace(data)
    result = dict(
        release="20261021",
        revision="20261103",
        root=PREFIX,
        code_files=len(manifest) + 2,
        data_files=len(artifacts()),
        data_payload_bytes=sum(x["bytes"] for x in artifacts()),
        archives={
            p.name: dict(bytes=p.stat().st_size, sha256=digest(p)) for p in [code, data]
        },
        data_manifest="mofs_workflow/4_Database/reconstruction/reference/artifacts.json",
        code_manifest="mofs_workflow/" + MANIFEST,
        scope=(
            "Frozen-release data bundle; code also supports YAML-selected "
            "extraction and optional source interpretation. Raw sources are not "
            "bundled; fresh scientific reassembly is not implemented."
        ),
        redistribution=(
            "Data remain subject to source terms; do not add this bundle to Git."
        ),
    )
    write_json(output / "delivery.json", result)
    files = [code, data, output / "delivery.json"]
    (output / "checksums.sha256").write_text(
        "".join(digest(p) + "  " + p.name + "\n" for p in files)
    )
    (output / "START_HERE.txt").write_text(
        "MOF workflow — aggregation revision 20261103 (base 20261021)\n"
        "\n"
        "Keep both archives, delivery.json and checksums.sha256 together.\n"
        "On Linux/WSL, from this delivery directory:\n"
        "\n"
        "  sha256sum -c checksums.sha256\n"
        "  tar -xzf mofs_workflow_code.tar.gz\n"
        "  tar -xf mofs_workflow_data_20261103.tar\n"
        "  cd mofs_workflow\n"
        "  python3 4_Database/support/package.py verify-code\n"
        "  python3 4_Database/build.py check\n"
        "\n"
        "Then follow README.md to create an empty PostgreSQL database and restore it.\n"
        "PostgreSQL must already be running. No provider login, SQLite or earlier\n"
        "project folders are required. Data redistribution remains source-restricted.\n"
    )
    print(json.dumps(result, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser(
        "build", help="Verify and freeze code plus data into two delivery archives"
    )
    p.add_argument(
        "--output", type=Path, default=BASE / "output/packages/release_20261103"
    )
    sub.add_parser("verify-code", help="Check code against its delivery manifest")
    args = parser.parse_args()
    try:
        if args.command == "build":
            build(args.output)
        else:
            print(json.dumps(verify_code(), indent=2))
        return 0
    except Exception as error:
        print("Error: " + str(error), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
