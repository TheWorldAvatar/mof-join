"""Select structural comparisons, reuse hash-bound results and run missing pairs."""

import gzip
import importlib.metadata
import itertools
import json
import os
import time
from collections import Counter, defaultdict
from pathlib import Path

from runtime.checkpoints import Journal, cache_rows
from runtime.files import digest, write_json
from runtime.storage import DiskMap, DiskSet, DiskSets, Endpoints
from runtime.workers import completed_map, ordered_map

from linking.network import canonical, identity, read_rows
from linking.pair_queue import PairQueue

GEOMETRY = Path(__file__).resolve().parents[1] / "geometry"


def policy_signature():
    """Bind cached results to code, settings and scientific package versions."""
    versions = {}
    for name in ("gemmi", "numpy", "pymatgen", "pymatgen-core", "networkx", "scipy"):
        try:
            versions[name] = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            versions[name] = "not_installed"
    return identity(
        {p.name: digest(p) for p in sorted(GEOMETRY.glob("*.py"))},
        digest(GEOMETRY / "comparison.json"),
        versions,
    )


def structure_index(inputs, output):
    """Index structure references by graph identity; keep record IDs separately."""
    structures = DiskMap(output / "scratch/structures.sqlite")
    versions = {}
    for directory in inputs:
        manifest = json.loads((Path(directory) / "manifest.json").read_text())
        versions[manifest["dataset"]] = manifest["version"]
        for row in read_rows(Path(directory) / "interpreted.jsonl.gz"):
            if row["kind"] != "structure_reference":
                continue
            node = identity(
                "structure", row["dataset"], row["version"], row["structure_id"]
            )
            structures[node] = row
    return structures, Endpoints(versions)


def parse_job(job):
    """Parse one verified source without accessing any database."""
    from geometry.fast_coordinates import fingerprint

    node, row, raw = job
    return node, row, fingerprint(raw)


def parse_structures(structures, roots, output, workers=1):
    """Parse verified CIFs once; keep unusable structures explicitly flagged."""
    from geometry.sources import check_bytes, selected_bytes, source_path

    artifacts = DiskSets(output / "scratch/artifacts.sqlite")
    identical = DiskSets(output / "scratch/identical.sqlite")
    for node, row in structures.items():
        artifacts[row["dataset"], row["artifact"]].add(node)
        identical[row["sha256"]].add(node)
    parsed = DiskMap(output / "scratch/parsed.sqlite")
    payloads = output / "coordinate_payloads"
    payloads.mkdir()

    def jobs():
        """Read each archive once and verify bytes before dispatching parsers."""
        seen = DiskSet(output / "scratch/seen_source_hashes.sqlite")
        for (dataset, artifact), members in artifacts.items():
            path = source_path(roots[dataset], artifact)
            by_locator = {structures[node]["locator"]: node for node in members}
            if len(by_locator) != len(members):
                raise ValueError("Duplicate structure locator within an artifact")
            for locator, raw in selected_bytes(path, by_locator):
                node = by_locator.pop(locator)
                row = structures[node]
                check_bytes(raw, row)
                if row["sha256"] not in seen:
                    seen.add(row["sha256"])
                    yield node, row, raw
            if by_locator:
                raise ValueError("Referenced structure members not found: " + artifact)

    counts = Counter()
    with gzip.open(
        output / "structure_inventory.jsonl.gz", "wt", compresslevel=1
    ) as stream:
        for node, row, result in ordered_map(parse_job, jobs(), workers):
            payload = result.pop("payload", None)
            if result.get("symmetry_mode") == "assumed_P1":
                result["status"] = "undeclared_symmetry"
                payload = None
            if payload is not None:
                (payloads / (node + ".bin")).write_bytes(payload)
                result["payload_sha256"] = (
                    __import__("hashlib").sha256(payload).hexdigest()
                )
            for alias in identical[row["sha256"]]:
                if payload is not None and alias != node:
                    os.link(payloads / (node + ".bin"), payloads / (alias + ".bin"))
                parsed[alias] = result
                counts[result["status"]] += 1
                stream.write(
                    canonical(dict(id=alias, source_sha256=row["sha256"], **result))
                    + "\n"
                )
            if len(parsed) % 10000 == 0:
                write_json(
                    output / "parsing_progress.json",
                    dict(
                        status="running",
                        parsed=len(parsed),
                        total=len(structures),
                        counts=dict(counts),
                    ),
                )
    write_json(
        output / "parsing_progress.json",
        dict(
            status="complete",
            parsed=len(parsed),
            total=len(structures),
            counts=dict(counts),
        ),
    )
    return parsed


def candidate_pairs(output, structures, endpoints, parsed, limit):
    """Prioritize identifier candidates, then composition; record coverage limits.

    Record identifiers nominate structures through same-source file identifiers.
    This mapping proposes tests only and cannot attach properties to structures.
    Large groups are bounded and reported rather than expanded without limit.
    """
    limit = float("inf") if limit == 0 else limit
    representative = {}
    for node in sorted(structures):
        representative.setdefault(structures[node]["sha256"], node)
    aliases = DiskSets(output / "scratch/aliases.sqlite")
    groups_path = output / "candidate_groups.jsonl.gz"
    for group in read_rows(groups_path):
        if not (
            group["strategy"].endswith(":source_name")
            or group["strategy"] in {"qmof_id", "mofxdb_id"}
        ):
            continue
        nodes = [
            endpoints[m["dataset"], m["kind"], m["record_id"]]
            for m in group["members"]
            if m["kind"] == "structure"
        ]
        for member in group["members"]:
            if member["kind"] == "record":
                key = endpoints[member["dataset"], "record", member["record_id"]]
                aliases[key].update(nodes)
    pairs = PairQueue(output / "scratch/pairs.sqlite")
    counts = Counter()

    def add(nodes, reason):
        """Bound work explicitly while retaining candidates for later runs."""
        by_hash = {}
        for node in sorted(set(nodes)):
            by_hash.setdefault(
                structures[node]["sha256"], representative[structures[node]["sha256"]]
            )
        buckets = defaultdict(list)
        for node in by_hash.values():
            if parsed:
                if parsed[node].get("status") != "ordered_expanded":
                    counts["ineligible_group_members"] += 1
                    continue
                buckets[parsed[node]["composition_key"]].append(node)
            else:
                buckets["unparsed"].append(node)
        if len(buckets) > 1:
            counts["groups_partitioned_by_composition"] += 1
        for key in sorted(buckets):
            nodes = sorted(buckets[key])
            if len(nodes) < 2:
                continue
            if len(pairs) >= limit:
                counts["groups_deferred_by_budget"] += 1
                continue
            for left, right in itertools.combinations(nodes, 2):
                if len(pairs) >= limit:
                    counts["groups_deferred_by_budget"] += 1
                    break
                if pairs.add((left, right), reason):
                    counts["selected:" + reason] += 1

    for group in read_rows(groups_path):
        if group["strategy"] in {"doi", "identical_cif_bytes"}:
            continue
        nodes = []
        for member in group["members"]:
            key = endpoints[member["dataset"], member["kind"], member["record_id"]]
            nodes.extend([key] if member["kind"] == "structure" else aliases[key])
        add(nodes, "identifier")
    for row in read_rows(output / "relationship_candidates.jsonl.gz"):
        source = endpoints[row["source_dataset"], "record", row["source_record_id"]]
        targets = [
            endpoints[t["dataset"], t["kind"], t["id"]]
            for t in row["targets"]
            if t["kind"] == "structure"
        ]
        # Each source representation is compared with its proposed target;
        # unrelated targets are not paired with each other.
        for left in sorted(aliases[source]):
            for right in targets:
                add([left, right], "provider_relationship")
    features = output / "features.jsonl.gz"
    if features.exists():
        from structure_descriptors.runner import groups

        for (_, engine, method, _), nodes in sorted(groups(features).items()):
            add(nodes, engine + ":" + method)
    compositions = defaultdict(list)
    for node, result in parsed.items():
        if result.get("status") == "ordered_expanded":
            compositions[result["composition_key"]].append(node)
    for key in sorted(compositions):
        add(compositions[key], "coordinate_composition")
    return pairs, dict(counts)


def run(
    inputs,
    output,
    mode="off",
    roots=None,
    cache=None,
    max_pairs=10000,
    timeout=30,
    features_config=None,
    workers=1,
    parse_only=False,
    comparison_sites=2000,
    preparation_cache=None,
    comparison_compatibility=None,
):
    """Write comparison results with endpoint hashes and unresolved outcomes."""
    if (
        mode not in {"off", "reuse", "compare", "inventory"}
        or comparison_sites < 0
        or max_pairs < 0
        or timeout <= 0
    ):
        raise ValueError("Invalid structural analysis settings")
    if mode == "off":
        if cache:
            raise ValueError(
                "Choose reuse or compare when supplying a comparison cache"
            )
        if not features_config and not parse_only and not preparation_cache:
            return None, dict(mode="off", fresh_comparisons=0)
    structures, endpoints = structure_index(inputs, output)
    policy = policy_signature()
    from linking.comparison_cache import allowed_policies, reusable_result

    allowed = allowed_policies(cache, policy, comparison_compatibility)
    cached = DiskMap(output / "scratch/cached_comparisons.sqlite")
    if cache:
        for row in cache_rows(cache, read_rows):
            if row["policy_signature"] not in allowed:
                raise ValueError(
                    "Comparison cache uses different code/settings/packages"
                )
            key = tuple(sorted((row["left_sha256"], row["right_sha256"])))
            body = {k: v for k, v in row.items() if k != "content_sha256"}
            if row.get("content_sha256") != identity(body):
                raise ValueError("Comparison cache content checksum mismatch")
            if key in cached and cached[key]["result"] != row["result"]:
                raise ValueError("Conflicting cached results for the same source bytes")
            cached[key] = row
    from linking.preparation import restore, seal

    features = None
    if preparation_cache:
        parsed, features = restore(
            preparation_cache, output, structures, features_config
        )
    else:
        parsed = (
            parse_structures(structures, roots or {}, output, workers)
            if mode in {"compare", "inventory"} or features_config or parse_only
            else {}
        )
    by_composition = defaultdict(set)
    for node, meta in parsed.items():
        if meta.get("status") == "ordered_expanded":
            by_composition[meta["composition_key"]].add(structures[node]["sha256"])
    census = dict(
        eligible_source_hashes=sum(len(v) for v in by_composition.values()),
        composition_candidate_pairs=sum(
            len(v) * (len(v) - 1) // 2 for v in by_composition.values()
        ),
        largest_composition_group=max(map(len, by_composition.values()), default=0),
    )
    write_json(output / "comparison_workload.json", census)
    del by_composition
    if features_config and not preparation_cache:
        from structure_descriptors.runner import run as compute_features

        features = compute_features(
            structures, parsed, output, features_config, workers
        )
    if parsed and not preparation_cache:
        seal(output, features_config)
    if mode == "off":
        return None, dict(mode="off", fresh_comparisons=0, features=features)
    if mode == "inventory":
        return None, dict(
            mode=mode,
            workers=workers,
            census=census,
            features=features,
            fresh_comparisons=0,
        )
    pairs, selection = candidate_pairs(output, structures, endpoints, parsed, max_pairs)
    # Also consider cached pairs lacking a fresh identifier nomination.
    if cached:
        by_sha = defaultdict(list)
        for node, row in structures.items():
            by_sha[row["sha256"]].append(node)
        selected = pairs
        for left_hash, right_hash in sorted(cached):
            if (
                not by_sha[left_hash]
                or not by_sha[right_hash]
                or left_hash == right_hash
            ):
                continue
            left, right = min(by_sha[left_hash]), min(by_sha[right_hash])
            if max_pairs == 0 or len(selected) < max_pairs:
                selected.add(tuple(sorted((left, right))))
        pairs = selected
    selection["dispatch_classes"] = pairs.summary()
    write_json(
        output / "comparison_selection.json", dict(pairs=len(pairs), **selection)
    )
    path = output / "comparisons.jsonl.gz"
    counts = Counter()
    # Reuse calculations for identical normalized inputs while retaining a
    # separate evidence row for every nominated pair of source records.
    payload_counts = Counter(
        meta["payload_sha256"]
        for _, meta in parsed.items()
        if meta.get("payload_sha256")
    )
    repeated_payloads = {key for key, count in payload_counts.items() if count > 1}
    del payload_counts
    memo = DiskMap(output / "scratch/comparison_memo.sqlite")

    def memo_key(row):
        """Keep orientation: graph proofs and directional distances are not swapped."""
        if not parsed:
            return None
        hashes = tuple(parsed[row[k]].get("payload_sha256") for k in ("left", "right"))
        if all(hashes) and any(h in repeated_payloads for h in hashes):
            return hashes
        return None

    def jobs():
        """Reuse valid pairs before sending only missing calculations to workers."""
        for left, right in pairs:
            hashes = [structures[node]["sha256"] for node in (left, right)]
            old = cached.get(tuple(sorted(hashes)))
            reusable = old and (mode == "reuse" or reusable_result(old["result"]))
            if reusable and hashes != [old["left_sha256"], old["right_sha256"]]:
                # Cached graph mappings and directional distances retain their
                # original endpoint orientation, even if new node IDs sort differently.
                left, right = right, left
                hashes.reverse()
            result = old["result"] if reusable else None
            action = (
                "reused"
                if reusable
                else ("fresh_comparisons" if mode == "compare" else "not_computed")
            )
            row = dict(
                left=left,
                right=right,
                left_sha256=hashes[0],
                right_sha256=hashes[1],
                policy_signature=old["policy_signature"] if reusable else policy,
            )
            if reusable and old["policy_signature"] != policy:
                row["reuse_validation_sha256"] = digest(Path(comparison_compatibility))
                row["reused_from_content_sha256"] = old["content_sha256"]
            key = memo_key(row)
            if action == "fresh_comparisons" and key is not None:
                saved = memo.get(key)
                if saved is not None:
                    result = saved["result"]
                    row["policy_signature"] = saved["policy_signature"]
                    if row["policy_signature"] != policy:
                        row["reuse_validation_sha256"] = digest(
                            Path(comparison_compatibility)
                        )
                        row["reused_from_content_sha256"] = saved["content_sha256"]
                    action = "reused_coordinate_result"
            counts[action] += 1
            yield (
                row,
                result,
                (
                    str(output / "coordinate_payloads"),
                    timeout,
                    action,
                    comparison_sites,
                ),
            )

    with (
        gzip.open(path, "wt", compresslevel=1) as stream,
        Journal(output / "comparisons.checkpoint.jsonl") as checkpoint,
    ):
        started = time.monotonic()
        completed = 0
        for row in completed_map(compare_job, jobs(), workers):
            checkpoint.append(row)
            stream.write(canonical(row) + "\n")
            completed += 1
            key = memo_key(row)
            if key is not None and reusable_result(row["result"]):
                memo[key] = {
                    key: row[key]
                    for key in ("result", "policy_signature", "content_sha256")
                }
            if completed % 1000 == 0:
                write_json(
                    output / "comparison_progress.json",
                    dict(
                        status="running",
                        written_results=completed,
                        selected_pairs=len(pairs),
                        scheduled_by_action=dict(counts),
                        elapsed_seconds=time.monotonic() - started,
                        workers=workers,
                    ),
                )
    write_json(
        output / "comparison_progress.json",
        dict(
            status="complete",
            written_results=completed,
            selected_pairs=len(pairs),
            scheduled_by_action=dict(counts),
            elapsed_seconds=time.monotonic() - started,
            workers=workers,
        ),
    )
    memo.close()
    return path, dict(
        mode=mode,
        policy_signature=policy,
        workers=workers,
        selected_pairs=len(pairs),
        max_comparison_sites=comparison_sites,
        census=census,
        selection=selection,
        counts=dict(counts),
        features=features,
        coverage="Selected pairs only; deferred pairs are not mismatches",
    )


def compare_job(job):
    """Compare one pair in a process where per-phase signal deadlines are safe."""
    row, result, (directory, timeout, action, comparison_sites) = job
    if result is None:
        if action == "fresh_comparisons":
            from geometry.compare import compare_payloads

            try:
                payloads = [
                    Path(directory) / (row[k] + ".bin") for k in ("left", "right")
                ]
                result = compare_payloads(
                    *(p.read_bytes() for p in payloads),
                    timeout,
                    max_sites=comparison_sites,
                )
            except Exception as error:
                result = dict(status="error", relation="unresolved", error=str(error))
        else:
            result = dict(status="not_computed", relation="unresolved")
    row["result"] = result
    row["content_sha256"] = identity(row)
    return row
