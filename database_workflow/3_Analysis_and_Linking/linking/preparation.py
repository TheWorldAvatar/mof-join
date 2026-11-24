"""Reuse completed coordinate and feature preparation with verified provenance."""

import ast
import importlib.metadata
import json
import shutil
import tarfile
from collections import Counter
from pathlib import Path

from runtime.files import digest, write_json
from runtime.storage import DiskMap, DiskSet

from linking.network import identity, read_rows

HERE = Path(__file__).resolve().parents[1]
FILES = ("structure_inventory.jsonl.gz", "features.jsonl.gz")


def parser_recipe(read=None):
    """Bind parsing to its actual code dependencies and library versions."""
    read = read or (lambda name: (HERE / name).read_bytes())
    tree = ast.parse(read("linking/structural.py"))
    functions = {
        node.name: ast.dump(node, include_attributes=False)
        for node in tree.body
        if isinstance(node, ast.FunctionDef)
        and node.name in {"parse_job", "parse_structures"}
    }
    return dict(
        functions=identity(functions),
        dependencies={
            name: __import__("hashlib").sha256(read(name)).hexdigest()
            for name in ("geometry/fast_coordinates.py", "geometry/sources.py")
        },
        packages={
            name: importlib.metadata.version(name) for name in ("gemmi", "numpy")
        },
    )


def feature_recipe(method):
    """Exclude comparison-only code from a native feature's dependencies.

    CIF generation calls periodic_graph.structure; matching and pair selection
    are not involved. Original method signatures remain on every reused row.
    """
    return dict(
        method,
        coordinate_code={
            name: method["coordinate_code"][name]
            for name in ("periodic_graph.py", "fast_coordinates.py")
        },
    )


def configured_features(path):
    """Describe feature tools and scientific limits without execution paths."""
    if not path:
        return {}
    from structure_descriptors.runner import method_signature, settings

    return {
        name: dict(
            method=feature_recipe(method_signature(name, cfg)[1]),
            limits={
                k: cfg[k] for k in ("max_sites", "timeout_seconds", "max_structures")
            },
        )
        for name, cfg in settings(path).items()
    }


def seal(output, features_config=None, code_snapshot=None):
    """Freeze completed preparation; an old run must supply its code snapshot."""
    output = Path(output)
    progress = json.loads((output / "parsing_progress.json").read_text())
    if progress.get("status") != "complete":
        raise ValueError("Coordinate preparation is not complete")
    recipe = parser_recipe()
    if code_snapshot:
        with tarfile.open(code_snapshot) as archive:
            old = parser_recipe(
                lambda name: archive.extractfile(
                    "3_Analysis_and_Linking/" + name
                ).read()
            )
        if old != recipe:
            raise ValueError("Saved parser code differs from the current parser")
    features = configured_features(features_config)
    if (output / "features.jsonl.gz").exists() != bool(features):
        raise ValueError("Feature configuration must describe the saved feature file")
    if features:
        seen = set()
        for row in read_rows(output / "features.jsonl.gz"):
            name = row["engine"]
            if (
                name not in features
                or feature_recipe(row["method"]) != features[name]["method"]
            ):
                raise ValueError("Saved feature dependencies differ from configuration")
            if any(
                row["method"]["packages"][k] != v for k, v in recipe["packages"].items()
            ):
                raise ValueError("Saved parser package versions differ")
            seen.add(name)
            if seen == set(features):
                break
    result = dict(
        schema_version=1,
        parser=recipe,
        structures=progress["parsed"],
        features=features,
        files={
            name: digest(output / name) for name in FILES if (output / name).exists()
        },
    )
    write_json(output / "preparation.json", result)
    return result


def restore(source, output, structures, features_config=None):
    """Verify all structures, payloads and native results before reusing them."""
    source = Path(source).resolve()
    manifest = json.loads((source / "preparation.json").read_text())
    if manifest.get("schema_version") != 1 or manifest["parser"] != parser_recipe():
        raise ValueError("Preparation uses a different coordinate parser")
    if manifest["features"] != configured_features(features_config):
        raise ValueError("Preparation uses different feature tools or limits")
    expected_files = set(FILES if manifest["features"] else FILES[:1])
    if set(manifest["files"]) != expected_files:
        raise ValueError("Preparation manifest has an incomplete file list")
    if manifest["structures"] != len(structures):
        raise ValueError("Preparation has a different structure collection")
    for name, expected in manifest["files"].items():
        if name not in FILES or digest(source / name) != expected:
            raise ValueError("Preparation file checksum mismatch: " + name)
    parsed = DiskMap(output / "scratch/parsed.sqlite")
    counts = Counter()
    for row in read_rows(source / "structure_inventory.jsonl.gz"):
        node = row["id"]
        if (
            node in parsed
            or node not in structures
            or structures[node]["sha256"] != row["source_sha256"]
        ):
            raise ValueError("Preparation structure identity/source checksum mismatch")
        meta = {k: v for k, v in row.items() if k not in {"id", "source_sha256"}}
        if meta.get("payload_sha256"):
            if (
                digest(source / "coordinate_payloads" / (node + ".bin"))
                != meta["payload_sha256"]
            ):
                raise ValueError("Preparation coordinate payload checksum mismatch")
        parsed[node] = meta
        counts[meta["status"]] += 1
        if len(parsed) % 10000 == 0:
            write_json(
                output / "preparation_progress.json",
                dict(stage="coordinates", verified=len(parsed), total=len(structures)),
            )
    if len(parsed) != len(structures):
        raise ValueError("Preparation inventory is incomplete")
    summary = None
    if manifest["features"]:
        seen = DiskSet(output / "scratch/restored_features.sqlite")
        feature_counts = Counter()
        methods = {}
        for row in read_rows(source / "features.jsonl.gz"):
            node, engine = row["structure"], row["engine"]
            if engine not in manifest["features"] or node not in parsed:
                raise ValueError("Unexpected preparation feature subject/engine")
            body = {k: v for k, v in row.items() if k != "content_sha256"}
            if row["content_sha256"] != identity(body) or row[
                "method_signature"
            ] != identity(row["method"]):
                raise ValueError("Preparation feature checksum mismatch")
            if feature_recipe(row["method"]) != manifest["features"][engine]["method"]:
                raise ValueError("Preparation feature method mismatch")
            if row["source_sha256"] != structures[node]["sha256"] or row[
                "coordinate_payload_sha256"
            ] != parsed[node].get("payload_sha256"):
                raise ValueError("Preparation feature input checksum mismatch")
            if not seen.add((node, engine)):
                raise ValueError("Duplicate preparation feature")
            methods[engine] = row["method"]
            feature_counts[engine + ":" + row["result"]["status"]] += 1
            if len(seen) % 10000 == 0:
                write_json(
                    output / "preparation_progress.json",
                    dict(
                        stage="features",
                        verified=len(seen),
                        total=len(structures) * len(manifest["features"]),
                    ),
                )
        if len(seen) != len(structures) * len(manifest["features"]):
            raise ValueError("Preparation feature coverage is incomplete")
        seen.close()
        summary = dict(
            file="features.jsonl.gz",
            sha256=manifest["files"]["features.jsonl.gz"],
            counts=dict(feature_counts),
            methods=methods,
            reused_preparation=str(source),
        )
    # A new run owns its manifests. The large immutable coordinate directory is
    # referenced explicitly; every payload was checked above before linking it.
    for name in manifest["files"]:
        shutil.copyfile(source / name, output / name)
    (output / "coordinate_payloads").symlink_to(
        source / "coordinate_payloads", target_is_directory=True
    )
    shutil.copyfile(source / "preparation.json", output / "preparation.json")
    write_json(
        output / "parsing_progress.json",
        dict(
            status="complete",
            parsed=len(parsed),
            total=len(structures),
            counts=dict(counts),
            reused_preparation=str(source),
        ),
    )
    write_json(
        output / "preparation_progress.json",
        dict(
            stage="complete",
            structures=len(parsed),
            source=str(source),
            manifest_sha256=digest(source / "preparation.json"),
        ),
    )
    return parsed, summary
