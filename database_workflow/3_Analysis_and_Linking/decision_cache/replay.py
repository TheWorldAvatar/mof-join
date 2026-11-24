"""Rebuild a Framework network from original source records and frozen decisions."""

import gzip
import hashlib
import json
from contextlib import ExitStack
from pathlib import Path

from linking.candidates import discover
from linking.network import Network, canonical, identity, read_rows
from linking.property_checks import geometry_index
from linking.structural import parse_structures, structure_index
from runtime.files import digest, write_json

from decision_cache.bundle import verify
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


class BoundNetwork(Network):
    """Require every regenerated source entity to match its saved fingerprint."""

    def __init__(self, output, streams, bindings):
        super().__init__(output, streams)
        self.bindings = iter(bindings)

    def entity(
        self, entity_id, kind, payload, dataset=None, version=None, source_id=None
    ):
        if kind in SOURCE_KINDS:
            expected = next(self.bindings, None)
            row = dict(
                id=entity_id,
                kind=kind,
                payload=payload,
                dataset=dataset,
                version=version,
                source_id=source_id,
            )
            actual = hashlib.sha256(canonical(row).encode()).hexdigest()
            if (
                expected is None
                or expected["id"] != entity_id
                or actual != expected["entity_sha256"]
            ):
                raise ValueError(
                    "Source entity differs from cached decision: " + entity_id
                )
        return super().entity(entity_id, kind, payload, dataset, version, source_id)


def run(inputs, cache, config, output, workers=1, selection="all"):
    """Reparse source coordinates and replay links; never execute matching engines.

    Source properties are reinterpreted upstream. Derived descriptors and Framework
    assignments come from the cache. Complete network tables must reproduce the
    original analysis before stage four is allowed to load them.
    """
    output, cache = Path(output), Path(cache)
    if output.exists():
        raise ValueError("Choose a new reconstruction output directory")
    if not 1 <= workers <= 24:
        raise ValueError("Use 1–24 parsing workers")
    manifest = verify(cache)
    cache_hash = digest(cache / "manifest.json")
    definitions, sources = datasets(config, selection)
    if sources != manifest["datasets"]:
        raise ValueError(
            "Reconstruction requires exactly the cached datasets and settings"
        )
    by_source = {}
    for p in map(Path, inputs):
        key = json.loads((p / "manifest.json").read_text())["dataset"]
        if key in by_source:
            raise ValueError("Duplicate interpretation source")
        by_source[key] = p
    if set(by_source) != set(manifest["source_order"]):
        raise ValueError("Reconstruction dataset inventory differs")
    inputs = [by_source[key] for key in manifest["source_order"]]
    if interpreted(inputs) != manifest["interpretation"]:
        raise ValueError(
            "Interpreted records differ from the saved source fingerprints"
        )
    verify_extraction_origins(inputs, sources)
    output.mkdir(parents=True)
    try:
        discovery = discover(inputs, output)
        structures, _ = structure_index(inputs, output)
        parse_structures(
            structures, {d["id"]: d["root"] for d in definitions}, output, workers
        )
        directory = output / "network"
        directory.mkdir()
        with ExitStack() as stack:
            streams = {
                name: stack.enter_context(
                    gzip.open(directory / (name + ".jsonl.gz"), "wt", compresslevel=1)
                )
                for name in ("entities", "links", "observations")
            }
            net = BoundNetwork(
                directory, streams, read_rows(cache / "source_bindings.jsonl.gz")
            )
            net.derive_coordinate_properties = True
            net.record_geometry = geometry_index(inputs, output, net.coordinates)
            for source in inputs:
                net.source(source)
            if next(net.bindings, None) is not None:
                raise ValueError("Cached source bindings were not all reconstructed")
            for row in read_rows(cache / "derived_entities.jsonl.gz"):
                if row["kind"] not in DERIVED_KINDS:
                    raise ValueError("Invalid derived entity kind")
                no_coordinates(row)
                if row["kind"] == "framework":
                    identifier = row["payload"].get("framework_id")
                    if type(identifier) is not int or not 0 < identifier < 2**63:
                        raise ValueError("Invalid numerical Framework ID")
                net.entity(
                    row["id"],
                    row["kind"],
                    row["payload"],
                    row["dataset"],
                    row["version"],
                    row["source_id"],
                )
            for row in read_rows(cache / "links.jsonl.gz"):
                no_coordinates(row)
                body = {k: v for k, v in row.items() if k != "id"}
                if row["property_transfer"] is not False or row["id"] != identity(
                    "edge", body
                ):
                    raise ValueError("Invalid cached relationship")
                net.edge(
                    row["source"],
                    row["target"],
                    row["relation"],
                    row["status"],
                    row["evidence"],
                )
        actual = {
            name: table_digest(directory / (name + ".jsonl.gz"))
            for name in ("entities", "links", "observations")
        }
        if actual != manifest["expected_tables"]:
            raise ValueError("Reconstructed network differs from the cached reference")
        if verify(cache) != manifest or digest(cache / "manifest.json") != cache_hash:
            raise ValueError("Decision package changed during reconstruction")
        network = dict(
            schema_version=1,
            status="complete",
            identity_model="Framework",
            code_sha256=code_signature(),
            inputs=discovery["datasets"],
            versions=net.versions,
            framework_grouping=manifest["framework_grouping"],
            counts=dict(net.counts),
            reconstruction_cache_sha256=cache_hash,
            property_assignment="Original source subjects; no cross-source transfer",
            tables={
                name: dict(
                    file=name + ".jsonl.gz",
                    rows=info["rows"],
                    sha256=digest(directory / (name + ".jsonl.gz")),
                )
                for name, info in actual.items()
            },
        )
        write_json(directory / "manifest.json", network)
        result = dict(
            status="complete",
            mode="source_decision_reconstruction",
            network=network,
            equality=actual,
            expensive_calculations=0,
            coordinate_origin="Supplied original datasets",
        )
        write_json(output / "manifest.json", result)
        return result
    except BaseException as error:
        write_json(output / "FAILED.json", {"error": str(error)})
        raise
