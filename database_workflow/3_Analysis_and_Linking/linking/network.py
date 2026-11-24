"""Build a portable connection graph from interpreted source records and evidence.

Source records, structures, shared identifiers and relationship claims remain
separate entities. Observations retain their original subjects and conditions.
No connected component is silently promoted to a unique physical material.
"""

import base64
import gzip
import hashlib
import json
from collections import Counter
from contextlib import ExitStack
from pathlib import Path

from runtime.storage import DiskMap, DiskSet


def canonical(value):
    """Serialize reproducibly; reject non-finite JSON values."""
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    )


def identity(*parts):
    """Create a stable identifier from typed, unambiguous components."""
    return hashlib.sha256(canonical(parts).encode()).hexdigest()


def read_rows(path):
    """Stream compressed JSON records without collecting the whole file."""
    with gzip.open(path, "rt", encoding="utf-8") as stream:
        for line in stream:
            yield json.loads(line)


class Network:
    """Write graph tables and reject dangling or duplicate entity identities."""

    def __init__(self, output, streams):
        """Use caller-owned streams; retain only endpoint identities in memory."""
        self.output, self.streams = output, streams
        self.counts = Counter()
        self.ids = DiskSet(output / "scratch/entity_ids.sqlite")
        self.endpoints = DiskMap(output / "scratch/structure_endpoints.sqlite")
        self.reference_groups = DiskMap(output / "scratch/reference_groups.sqlite")
        self.versions = {}
        self.record_geometry = {}
        self.derive_coordinate_properties = False
        inventory = output.parent / "structure_inventory.jsonl.gz"
        self.coordinates = DiskMap(output / "scratch/coordinates.sqlite")
        if inventory.exists():
            for row in read_rows(inventory):
                self.coordinates[row["id"]] = row

    def write(self, table, row):
        """Append one canonical table row and count it."""
        self.streams[table].write(canonical(row) + "\n")
        self.counts[table] += 1

    def entity(
        self, entity_id, kind, payload, dataset=None, version=None, source_id=None
    ):
        """Declare an entity once; duplicate identities indicate an input error."""
        if entity_id in self.ids:
            raise ValueError("Duplicate network entity: " + entity_id)
        self.ids.add(entity_id)
        self.write(
            "entities",
            dict(
                id=entity_id,
                kind=kind,
                dataset=dataset,
                version=version,
                source_id=source_id,
                payload=payload,
            ),
        )
        return entity_id

    def endpoint(self, dataset, kind, source_id):
        """Resolve a source endpoint using dataset, version and entity type."""
        value = identity(kind, dataset, self.versions[dataset], source_id)
        if value not in self.ids:
            raise ValueError(
                "Network endpoint absent: " + str((dataset, kind, source_id))
            )
        return value

    def edge(self, source, target, relation, status, evidence):
        """Write a typed edge; provenance belongs to the edge, not its target."""
        if source not in self.ids or target not in self.ids:
            raise ValueError("Dangling network edge")
        row = dict(
            source=source,
            target=target,
            relation=relation,
            status=status,
            evidence=evidence,
            property_transfer=False,
        )
        row["id"] = identity("edge", row)
        self.write("links", row)
        self.counts["links:" + status] += 1

    def source(self, directory):
        """Preserve all interpreted records, labels, issues and observations."""
        manifest = json.loads((directory / "manifest.json").read_text())
        dataset, version = manifest["dataset"], manifest["version"]
        self.versions[dataset] = version
        for ordinal, row in enumerate(read_rows(directory / "interpreted.jsonl.gz")):
            kind = {
                "interpreted_record": "record",
                "structure_reference": "structure",
                "source_issue": "source_issue",
            }[row["kind"]]
            local_id = row.get("record_id", row.get("structure_id", str(ordinal)))
            entity_id = identity(kind, dataset, version, local_id)
            observations = row.get("observations", [])
            if self.derive_coordinate_properties and entity_id in self.coordinates:
                coordinates = self.coordinates[entity_id]
                if coordinates.get("status") == "ordered_expanded":
                    observations = list(observations)
                    for field, prop, unit in (
                        ("volume", "unit_cell_volume", "angstrom^3"),
                        ("density", "crystal_density", "g/cm^3"),
                    ):
                        partial = coordinates.get("quality") != "ordered_as_provided"
                        observations.append(
                            dict(
                                property=prop,
                                value=(
                                    None
                                    if partial and field == "density"
                                    else coordinates[field]
                                ),
                                unit=unit,
                                raw_value=coordinates[field],
                                raw_unit=unit,
                                field="@coordinates." + field,
                                status=(
                                    "incomplete_hydrogen_mass"
                                    if partial and field == "density"
                                    else "interpreted"
                                ),
                                context=dict(
                                    method="expanded_coordinate_model",
                                    hydrogen_policy=coordinates.get("hydrogen_policy"),
                                    source_sha256=row["sha256"],
                                    payload_sha256=coordinates["payload_sha256"],
                                ),
                            )
                        )
            if entity_id in self.record_geometry:
                from interpretation.geometry_checks import resolve

                observations = resolve(row, self.record_geometry[entity_id])
            payload = {k: v for k, v in row.items() if k != "observations"}
            if entity_id in self.coordinates:
                coordinates = self.coordinates[entity_id]
                if coordinates["source_sha256"] != row["sha256"]:
                    raise ValueError("Coordinate inventory source hash mismatch")
                payload["coordinate_analysis"] = coordinates
                if coordinates.get("payload_sha256"):
                    path = (
                        self.output.parent
                        / "coordinate_payloads"
                        / (entity_id + ".bin")
                    )
                    raw = path.read_bytes()
                    if hashlib.sha256(raw).hexdigest() != coordinates["payload_sha256"]:
                        raise ValueError("Changed parsed coordinate payload")
                    payload["coordinate_payload_base64"] = base64.b64encode(raw).decode(
                        "ascii"
                    )
                    payload["coordinate_payload_format"] = "zlib-json-full-cell-v1"
            self.entity(entity_id, kind, payload, dataset, version, local_id)
            if kind == "structure":
                self.endpoints[entity_id] = row
            for index, observation in enumerate(observations):
                self.write(
                    "observations",
                    dict(
                        id=identity("observation", entity_id, index, observation),
                        subject=entity_id,
                        payload=observation,
                        assignment_scope="original_source_record",
                        status=observation.get("status", "unresolved"),
                    ),
                )

    def groups(self, output):
        """Use shared-key nodes rather than manufacturing all pairwise links."""
        for group in read_rows(output / "candidate_groups.jsonl.gz"):
            group_id = identity("shared_key", group["strategy"], group["value"])
            self.entity(
                group_id,
                "shared_key",
                {k: v for k, v in group.items() if k != "members"},
            )
            if group["strategy"] in {"doi", "nist_adsorbent"}:
                self.reference_groups[group_id] = group["members"]
            for member in group["members"]:
                endpoint = self.endpoint(
                    member["dataset"], member["kind"], member["record_id"]
                )
                self.edge(
                    endpoint,
                    group_id,
                    "shares_comparison_key",
                    "reported",
                    dict(
                        strategy=group["strategy"], evidence_type=group["evidence_type"]
                    ),
                )

    def compact_reference(self, row, node):
        """Store a large candidate reference as an exactly checked group membership.

        This changes storage only. The shared group plus source/dataset filters
        must recover exactly the original target set. Scientific acceptance is
        unchanged; these remain candidates and never transfer properties.
        """
        from linking.candidates import candidate_key

        if (
            row["relation"] not in {"reported_in_publication", "measured_for_adsorbent"}
            or len(row["targets"]) <= 64
        ):
            return False
        if any(
            t["kind"] != "record"
            or t.get("representation_role") is not None
            or t.get("endpoint_role") != "identifier_evidence"
            for t in row["targets"]
        ):
            return False
        dataset = row["target"].get("dataset")
        key = candidate_key(row["target"], dataset or row["source_dataset"])
        if key is None:
            return False
        group_id = identity("shared_key", *key)
        if group_id not in self.reference_groups:
            return False
        origin = (row["source_dataset"], "record", row["source_record_id"])
        expected = {(t["dataset"], t["kind"], t["id"]) for t in row["targets"]}
        recovered = {
            (m["dataset"], m["kind"], m["record_id"])
            for m in self.reference_groups[group_id]
            if m["kind"] == "record"
            and (not dataset or m["dataset"] == dataset)
            and (m["dataset"], m["kind"], m["record_id"]) != origin
        }
        if recovered != expected or len(expected) != len(row["targets"]):
            return False
        self.edge(
            node,
            group_id,
            "candidate_reference_group",
            "candidate",
            dict(
                claim_id=row["claim_id"],
                relation=row["relation"],
                source_record=self.endpoint(*origin),
                target_dataset=dataset,
                target_count=len(expected),
                target_cardinality=row["target_cardinality"],
                context=row["context"],
                expansion="identifier_members_except_source_v1",
            ),
        )
        self.counts["compact_reference_groups"] += 1
        self.counts["candidate_edges_not_materialized"] += len(expected) - 1
        return True

    def relationships(self, output):
        """Keep claims and candidate targets explicit, including unresolved claims."""
        from linking.decisions import reference_status

        resolutions = DiskMap(self.output / "scratch/resolutions.sqlite")
        for row in read_rows(output / "relationship_candidates.jsonl.gz"):
            resolutions[row["claim_id"]] = {
                key: row[key]
                for key in ("status", "target_count", "target_cardinality")
            }
        for row in read_rows(output / "relationship_claims.jsonl.gz"):
            node = identity("relationship_claim", row["claim_id"])
            self.entity(
                node,
                "relationship_claim",
                dict(row, resolution=resolutions.pop(row["claim_id"])),
            )
            source = self.endpoint(row["dataset"], "record", row["record_id"])
            self.edge(
                source,
                node,
                "reports_relationship",
                "reported",
                dict(claim_id=row["claim_id"]),
            )
        if resolutions:
            raise ValueError("Resolved targets have no corresponding source claim")
        for row in read_rows(output / "relationship_candidates.jsonl.gz"):
            node = identity("relationship_claim", row["claim_id"])
            if self.compact_reference(row, node):
                self.counts["relationship_targets:" + row["target_cardinality"]] += 1
                continue
            for target in row["targets"]:
                endpoint = self.endpoint(
                    target["dataset"], target["kind"], target["id"]
                )
                self.edge(
                    node,
                    endpoint,
                    row["relation"],
                    reference_status(row, target),
                    dict(
                        claim_id=row["claim_id"],
                        target_cardinality=row["target_cardinality"],
                        context=row["context"],
                        target_declaration=target,
                    ),
                )
            self.counts["relationship_targets:" + row["target_cardinality"]] += 1

    def comparisons(self, path):
        """Apply structural decisions to hash-bound endpoints supplied by the runner."""
        if path is None:
            return
        from linking.decisions import structural_decision

        for comparison in read_rows(path):
            left, right = comparison["left"], comparison["right"]
            if left not in self.endpoints or right not in self.endpoints:
                raise ValueError("Structural evidence references an unknown structure")
            for side in ("left", "right"):
                if (
                    comparison[side + "_sha256"]
                    != self.endpoints[comparison[side]]["sha256"]
                ):
                    raise ValueError("Structural evidence source hash mismatch")
            relation, status = structural_decision(comparison["result"])
            self.edge(left, right, relation, status, comparison)


def feature_nodes(network, path):
    """Preserve calculated roles/topologies and candidate-only shared signatures."""
    from structure_descriptors.runner import groups

    if not path.exists():
        return
    for row in read_rows(path):
        body = {k: v for k, v in row.items() if k != "content_sha256"}
        if identity(body) != row["content_sha256"]:
            raise ValueError("Feature output checksum mismatch")
        coordinates = network.coordinates[row["structure"]]
        if row["source_sha256"] != coordinates["source_sha256"]:
            raise ValueError("Feature result belongs to different source bytes")
        if row["coordinate_payload_sha256"] != coordinates.get("payload_sha256"):
            raise ValueError("Feature result belongs to different coordinates")
        run_id = identity("feature_run", row["structure"], row["method_signature"])
        network.entity(run_id, "feature_run", row)
        network.edge(
            row["structure"],
            run_id,
            "has_feature_calculation",
            "reported",
            dict(status=row["result"]["status"]),
        )
        seen = set()
        for fragment in row["result"].get("fragments", []):
            fragment_id = identity(
                "fragment",
                row["method_signature"],
                fragment["role"],
                fragment["smiles"],
            )
            if fragment_id not in network.ids:
                network.entity(fragment_id, "chemical_fragment", fragment)
            if fragment_id in seen:
                continue
            seen.add(fragment_id)
            # The engine's role assignment remains an assertion, not validation.
            network.edge(
                run_id,
                fragment_id,
                "reports_" + fragment["role"],
                "reported",
                dict(method_signature=row["method_signature"]),
            )
    for key, nodes in sorted(groups(path).items()):
        method_signature, engine, method, signature = key
        node = identity("feature_signature", key)
        network.entity(
            node,
            "feature_signature",
            dict(
                engine=engine,
                method=method,
                signature=signature,
                method_signature=method_signature,
                meaning="Shared descriptor; not proof of material identity",
            ),
        )
        for source in sorted(set(nodes)):
            network.edge(
                source,
                node,
                "has_feature_signature",
                "candidate",
                dict(engine=engine, method=method),
            )


def assemble(
    inputs,
    output,
    comparisons=None,
    extensions=(),
    catalogue=False,
    framework_registry=None,
):
    """Write database-ready graph tables without making any database connection."""
    output = Path(output)
    directory = output / "network"
    directory.mkdir()
    with ExitStack() as stack:
        streams = {
            name: stack.enter_context(
                gzip.open(
                    directory / (name + ".jsonl.gz"),
                    "wt",
                    encoding="utf-8",
                    compresslevel=1,
                )
            )
            for name in ("entities", "links", "observations")
        }
        network = Network(directory, streams)
        network.derive_coordinate_properties = catalogue
        from linking.property_checks import geometry_index

        network.record_geometry = geometry_index(inputs, output, network.coordinates)
        for source in inputs:
            network.source(Path(source))
        network.groups(output)
        network.relationships(output)
        feature_nodes(network, output / "features.jsonl.gz")
        network.comparisons(comparisons)
        catalogue_summary = None
        if catalogue:
            from linking.catalogue import build

            catalogue_summary = build(
                network, inputs, output, comparisons, framework_registry
            )
        for extension in extensions:
            extension(network)
    return dict(
        counts=dict(network.counts),
        versions=network.versions,
        property_assignment="Original source subjects; no cross-source transfer",
        framework_grouping=catalogue_summary or "No transitive identity merges",
    )
