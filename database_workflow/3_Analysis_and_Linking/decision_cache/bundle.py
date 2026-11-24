"""Save Framework assignments and derived results without source records or atoms."""

import gzip
import hashlib
import json
from pathlib import Path

from linking.network import canonical, read_rows
from runtime.files import digest, write_json

from decision_cache.contract import (
    DERIVED_KINDS,
    SOURCE_KINDS,
    code_signature,
    datasets,
    interpreted,
    no_coordinates,
    table_digest,
    verify_extraction_origins,
)

FILES = ("source_bindings", "derived_entities", "links")


def verify(path):
    """Refuse incomplete, modified or incompatible decision packages."""
    path = Path(path)
    if (path / "FAILED.json").exists():
        raise ValueError("Failed decision package")
    m = json.loads((path / "manifest.json").read_text())
    if (m.get("kind"), m.get("schema_version"), m.get("status")) != (
        "framework_decisions",
        1,
        "complete",
    ):
        raise ValueError("Expected a complete Framework decision package")
    if m.get("identity_model") != "Framework":
        raise ValueError("Decision package must use Framework identity")
    if m["code_sha256"] != code_signature():
        raise ValueError("Reconstruction implementation differs from the cached rules")
    if set(m["files"]) != set(FILES):
        raise ValueError("Decision package inventory differs")
    for name in FILES:
        item = m["files"][name]
        if (
            item["file"] != name + ".jsonl.gz"
            or digest(path / item["file"]) != item["sha256"]
        ):
            raise ValueError("Changed decision file: " + name)
    return m


def freeze(analysis, inputs, config, output, selection="all"):
    """Extract decisions from a completed analysis; never read a database dump."""
    analysis, output = Path(analysis), Path(output)
    if output.exists():
        raise ValueError("Choose a new decision-cache directory")
    top = json.loads((analysis / "manifest.json").read_text())
    if top.get("kind") == "release_connection_network" or "frozen_base" in top:
        raise ValueError(
            "This saved-release network depends on a database snapshot. "
            "Convert its source bindings, Framework decisions and derived results "
            "before creating a source-only reconstruction cache."
        )
    network = analysis / "network"
    m = json.loads((network / "manifest.json").read_text())
    if (
        top.get("status") != "complete"
        or top.get("network") != m
        or (analysis / "FAILED.json").exists()
    ):
        raise ValueError("Analysis is incomplete or network manifest differs")
    if not isinstance(m.get("framework_grouping"), dict):
        raise ValueError("A Framework catalogue is required")
    # Imports here avoid a dependency from source interpretation to database tools.
    from analyze import code_inventory

    if m["code_sha256"] != code_inventory():
        raise ValueError("Analysis must use the current pinned implementation")
    before = code_signature()
    _, sources = datasets(config, selection)
    inputs = [Path(p) for p in inputs]
    decoded = interpreted(inputs)
    verify_extraction_origins(inputs, sources)
    if set(sources) != set(decoded) or m["versions"] != {
        k: v["version"] for k, v in decoded.items()
    }:
        raise ValueError("Dataset selection or versions differ")
    by_source = {
        json.loads((p / "manifest.json").read_text())["dataset"]: p for p in inputs
    }
    inputs = [by_source[key] for key in m["versions"]]
    if set(m["tables"]) != {"entities", "links", "observations"}:
        raise ValueError("Unexpected network table inventory")
    for p in inputs:
        info = json.loads((p / "manifest.json").read_text())
        expected = m["inputs"][info["dataset"]]
        if (
            digest(p / "manifest.json") != expected["input_manifest_sha256"]
            or digest(p / "interpreted.jsonl.gz") != expected["interpretation_sha256"]
        ):
            raise ValueError("Analysis did not use these interpreted inputs")
    for name, item in m["tables"].items():
        if (
            item["file"] != name + ".jsonl.gz"
            or digest(network / item["file"]) != item["sha256"]
        ):
            raise ValueError("Network was modified after analysis")
    output.mkdir()
    try:
        counts = dict.fromkeys(FILES, 0)
        with (
            gzip.open(output / "source_bindings.jsonl.gz", "wt") as src,
            gzip.open(output / "derived_entities.jsonl.gz", "wt") as derived,
        ):
            for row in read_rows(network / "entities.jsonl.gz"):
                if row["kind"] in SOURCE_KINDS:
                    # Only identity and a one-way fingerprint; no coordinates/values.
                    binding = {
                        k: row[k]
                        for k in ("id", "kind", "dataset", "version", "source_id")
                    }
                    binding["entity_sha256"] = hashlib.sha256(
                        canonical(row).encode()
                    ).hexdigest()
                    src.write(canonical(binding) + "\n")
                    counts["source_bindings"] += 1
                elif row["kind"] in DERIVED_KINDS:
                    no_coordinates(row)
                    derived.write(canonical(row) + "\n")
                    counts["derived_entities"] += 1
                else:
                    raise ValueError("Unsupported cached entity: " + row["kind"])
        with gzip.open(output / "links.jsonl.gz", "wt") as stream:
            for row in read_rows(network / "links.jsonl.gz"):
                no_coordinates(row)
                if row["property_transfer"] is not False:
                    raise ValueError("Links must not transfer source property values")
                stream.write(canonical(row) + "\n")
                counts["links"] += 1
        manifest = dict(
            kind="framework_decisions",
            schema_version=1,
            status="complete",
            identity_model="Framework",
            code_sha256=before,
            datasets=sources,
            interpretation=decoded,
            source_order=[
                json.loads((p / "manifest.json").read_text())["dataset"] for p in inputs
            ],
            framework_grouping=m["framework_grouping"],
            expected_tables={
                name: table_digest(network / (name + ".jsonl.gz"))
                for name in ("entities", "links", "observations")
            },
            files={
                name: dict(
                    file=name + ".jsonl.gz",
                    rows=counts[name],
                    sha256=digest(output / (name + ".jsonl.gz")),
                )
                for name in FILES
            },
            distribution="Derived data; redistribution permission is source-dependent",
            source_analysis_sha256=digest(analysis / "manifest.json"),
        )
        if code_signature() != before:
            raise ValueError("Implementation changed while freezing decisions")
        write_json(output / "manifest.json", manifest)
        return manifest
    except BaseException as error:
        write_json(output / "FAILED.json", {"error": str(error)})
        raise
