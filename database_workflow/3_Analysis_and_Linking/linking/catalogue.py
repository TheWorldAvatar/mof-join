"""Build structure-backed Framework records and explicitly scoped record assignments."""

import json
from collections import Counter, defaultdict
from pathlib import Path

from runtime.files import digest
from runtime.storage import DiskMap, DiskSet, DiskSets, Endpoints

from linking.admission import exclusion_reason
from linking.decisions import structural_decision
from linking.network import identity, read_rows

POLICY = "research-structure-backed-curated-admission-v2"


def allocate(keys, registry=None):
    """Preserve supplied numerical IDs; allocate new IDs in sorted-key order."""
    identifiers = {}
    if registry:
        document = json.loads(Path(registry).read_text())
        if document.get("policy") != POLICY:
            raise ValueError("Framework registry uses a different grouping policy")
        identifiers = document["identifiers"]
        if any(
            type(v) is not int or not 1 <= v <= 2**63 - 1 for v in identifiers.values()
        ):
            raise ValueError("Invalid numerical Framework identifier")
        if len(set(identifiers.values())) != len(identifiers):
            raise ValueError("Duplicate numerical Framework identifier")
    next_id = max(identifiers.values(), default=0) + 1
    for key in sorted(keys):
        if key not in identifiers:
            if next_id > 2**63 - 1:
                raise ValueError("Framework identifier exceeds PostgreSQL bigint")
            identifiers[key] = next_id
            next_id += 1
    return identifiers


def build(network, inputs, output, comparisons=None, registry=None):
    """Group coordinates conservatively; names assign references, never merge them.

    Every Framework needs parsed coordinates. Full refcodes group representations
    at framework-reference level. Otherwise a deterministic coordinate anchor is
    used. Topology, fragments and relaxed geometry alone remain relationships.
    Framework matching requires the chemical periodic graph and geometry together.
    """
    scratch = output / "scratch"
    eligible = DiskMap(scratch / "eligible.sqlite")
    exclusions = Counter()
    for node, row in network.coordinates.items():
        reason = exclusion_reason(row)
        if reason is None:
            eligible[node] = row
        else:
            exclusions[reason] += 1
    endpoints = Endpoints(network.versions)
    refs = DiskSets(scratch / "refcodes.sqlite")
    records = DiskSet(scratch / "record_ids.sqlite")
    component_records = DiskSet(scratch / "component_ids.sqlite")
    for directory in inputs:
        for row in read_rows(Path(directory) / "interpreted.jsonl.gz"):
            if row["kind"] not in {"structure_reference", "interpreted_record"}:
                continue
            kind = "structure" if row["kind"] == "structure_reference" else "record"
            local = row["structure_id"] if kind == "structure" else row["record_id"]
            node = network.endpoint(row["dataset"], kind, local)
            if kind == "record":
                records.add(node)
                if row.get("record_type") == "component_property_record":
                    component_records.add(node)
            for claim in row.get("identifiers", []):
                from linking.candidates import candidate_key

                key = candidate_key(claim, row["dataset"])
                if key and key[0] == "csd_refcode":
                    refs[node].add(key[1])

    record_structures = DiskSets(scratch / "record_structures.sqlite")
    group_path = output / "candidate_groups.jsonl.gz"
    for group in read_rows(group_path):
        if not (
            group["strategy"].endswith(":source_name")
            or group["strategy"] in {"qmof_id", "mofxdb_id"}
        ):
            continue
        members = [
            (m, endpoints[m["dataset"], m["kind"], m["record_id"]])
            for m in group["members"]
        ]
        for member, record in members:
            if member["kind"] == "record":
                record_structures[record].update(
                    n
                    for m, n in members
                    if m["kind"] == "structure"
                    and m["dataset"] == member["dataset"]
                    and n in eligible
                )
    for claim in read_rows(output / "relationship_candidates.jsonl.gz"):
        if claim["relation"] not in {
            "has_structure_file",
            "calculation_output_reference",
        }:
            continue
        node = endpoints[claim["source_dataset"], "record", claim["source_record_id"]]
        for target in claim["targets"]:
            if (
                target["kind"] == "structure"
                and target["dataset"] == claim["source_dataset"]
            ):
                other = endpoints[target["dataset"], "structure", target["id"]]
                if other in eligible:
                    record_structures[node].add(other)
    for record, structures in record_structures.items():
        if record not in component_records:
            for node in structures:
                refs[node].update(refs[record])

    # Exact payloads are interchangeable. Tolerance matches are anchor-centred:
    # A~B and B~C alone cannot merge A and C.
    by_payload = defaultdict(list)
    for node, metadata in eligible.items():
        by_payload[metadata["payload_sha256"]].append(node)
    equivalent = defaultdict(set)
    if comparisons:
        for row in read_rows(comparisons):
            if structural_decision(row["result"]) not in {
                ("coordinate_equivalent", "supported"),
                ("compatible_framework_and_geometry", "supported"),
            }:
                continue
            if row["left"] in eligible and row["right"] in eligible:
                a, b = (eligible[row[k]]["payload_sha256"] for k in ("left", "right"))
                equivalent[a].add(b)
                equivalent[b].add(a)
    anchor = {}
    for key in sorted(by_payload):
        if key in anchor:
            continue
        anchor[key] = key
        for other in sorted(equivalent[key]):
            if other not in anchor:
                anchor[other] = key
    anchor_refs = defaultdict(set)
    for node, metadata in eligible.items():
        anchor_refs[anchor[metadata["payload_sha256"]]].update(refs[node])
    framework_for, members = {}, defaultdict(list)
    for node, metadata in eligible.items():
        coordinate = anchor[metadata["payload_sha256"]]
        labels = anchor_refs[coordinate]
        key = (
            "csd:" + next(iter(labels))
            if len(labels) == 1
            else "structural:" + coordinate
        )
        framework_for[node] = key
        members[key].append(node)
    identifiers = allocate(members, registry)
    (output / "framework_registry.json").write_text(
        json.dumps(
            dict(policy=POLICY, identifiers=identifiers), sort_keys=True, indent=2
        )
        + "\n"
    )
    framework_nodes = {}
    for key, structures in sorted(members.items()):
        node = identity("framework", POLICY, key)
        framework_nodes[key] = network.entity(
            node,
            "framework",
            dict(
                framework_id=identifiers[key],
                grouping_key=key,
                policy=POLICY,
                grouping_scope="material_reference"
                if key.startswith("csd:")
                else "structural_anchor",
                representations=len(structures),
            ),
        )
        for structure in sorted(structures):
            network.edge(
                structure,
                node,
                "representation_of",
                "accepted",
                dict(
                    scope="source_structure",
                    policy=POLICY,
                    coordinate_anchor=anchor[eligible[structure]["payload_sha256"]],
                ),
            )

    reference_keys = defaultdict(set)
    for node, key in framework_for.items():
        for ref in refs[node]:
            reference_keys[ref].add(key)
    assignments = DiskMap(scratch / "assignments.sqlite")
    reasons = DiskMap(scratch / "assignment_reasons.sqlite")
    for record in records:
        if record in component_records:
            continue
        direct = {framework_for[n] for n in record_structures[record]}
        referenced = set().union(*(reference_keys[r] for r in refs[record]))
        candidates = direct or referenced
        if len(candidates) == 1:
            assignments[record] = next(iter(candidates))
            reasons[record] = "source_structure" if direct else "material_reference"

    # Names and deposition numbers can attach a record to one already established
    # material. Ambiguous names never combine material groups.
    for iteration, strategies in enumerate(
        (
            {"reported_name", "ccdc_deposition", "cod_deposition"},
            {"nist_adsorbent"},
        )
    ):
        proposals = DiskSets(scratch / f"assignment_proposals_{iteration}.sqlite")
        strong = DiskSets(scratch / f"primary_proposals_{iteration}.sqlite")
        for group in read_rows(group_path):
            if group["strategy"] not in strategies:
                continue
            nodes = [
                endpoints[m["dataset"], m["kind"], m["record_id"]]
                for m in group["members"]
            ]
            keys = {framework_for.get(n, assignments.get(n)) for n in nodes} - {None}
            primary_keys = {
                framework_for.get(n, assignments.get(n))
                for n in nodes
                if n in framework_for
                or reasons.get(n) in {"source_structure", "material_reference"}
            } - {None}
            for node in nodes:
                if node in records and node not in component_records:
                    proposals[node].update(keys)
                    if group["strategy"] != "reported_name":
                        strong[node].update(primary_keys)
        for node, keys in proposals.items():
            if len(keys) == 1 and node not in assignments:
                assignments[node] = next(iter(keys))
                reasons[node] = (
                    "material_reference"
                    if set(strong[node]) == set(keys)
                    else "name_reference"
                )
    # Store source subjects and reference scope; never rewrite observation values.
    for record, key in assignments.items():
        network.edge(
            record,
            framework_nodes[key],
            "assigned_to_framework",
            "qualified" if reasons[record] == "name_reference" else "accepted",
            dict(scope=reasons[record], policy=POLICY),
        )
    qualified = sum(r == "name_reference" for r in reasons.values())
    return dict(
        policy=POLICY,
        registry_sha256=digest(output / "framework_registry.json"),
        input_registry_sha256=digest(Path(registry)) if registry else None,
        frameworks=len(members),
        representations=len(eligible),
        records=len(records),
        assigned_records=len(assignments) - qualified,
        assignment_scopes=dict(Counter(reasons.values())),
        unassigned_records=len(records) - len(assignments) + qualified,
        excluded_structure_files=len(network.coordinates) - len(eligible),
        structure_exclusion_reasons=dict(exclusions),
        qualified_name_records=qualified,
    )
