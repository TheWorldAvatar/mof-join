"""Run bounded feature calculations and reuse results bound to inputs and methods."""

import gzip
import importlib.metadata
import math
import tempfile
import time
from collections import Counter
from contextlib import ExitStack
from pathlib import Path

import yaml
from linking.network import canonical, identity, read_rows
from runtime.checkpoints import Journal, cache_rows
from runtime.files import digest
from runtime.storage import DiskMap
from runtime.workers import ordered_map

from structure_descriptors import fragments
from structure_descriptors.crystalnets import Worker

HERE = Path(__file__).resolve().parent
RECIPE = "explicit-P1-full-cell-v1; as-provided atoms; no guest removal or added H"


def settings(path):
    """Resolve tool paths and reject unknown settings before doing any work."""
    path = Path(path).resolve()
    document = yaml.safe_load(path.read_text())
    if set(document) - {"schema_version", "workers", "fragments", "crystalnets"}:
        raise ValueError("Unknown feature configuration keys")
    if document.get("schema_version") != 1:
        raise ValueError("Feature configuration requires schema_version: 1")
    limit = document.get("workers", 24)
    if type(limit) is not int or not 1 <= limit <= 24:
        raise ValueError("Feature workers must be an integer from 1 to 24")
    result = {}
    common = {
        "mode",
        "executable",
        "cache",
        "dependency_files",
        "revision",
        "max_structures",
        "max_sites",
        "timeout_seconds",
    }
    for name in ("fragments", "crystalnets"):
        config = dict(document.get(name, {}))
        allowed = common | (
            {"project", "depot", "startup_seconds"} if name == "crystalnets" else set()
        )
        if set(config) - allowed:
            raise ValueError("Unknown settings for " + name)
        mode = config.setdefault("mode", "off")
        if mode not in {"off", "compute", "reuse"}:
            raise ValueError("Unknown feature mode: " + mode)
        if mode == "off":
            continue
        if config.get("max_structures") == "all":
            config["max_structures"] = 2**63 - 1
        for key, default in (
            ("max_structures", 1000),
            ("max_sites", 1500),
            ("timeout_seconds", 60),
            ("startup_seconds", 300),
        ):
            value = config.setdefault(key, default)
            if (
                not isinstance(value, (int, float))
                or isinstance(value, bool)
                or not math.isfinite(value)
                or value <= 0
            ):
                raise ValueError("Positive finite feature limit required: " + key)
            if key in {"max_structures", "max_sites"} and not isinstance(value, int):
                raise ValueError("Integer feature limit required: " + key)
        for key in ("executable", "project", "depot", "cache"):
            if config.get(key):
                config[key] = str((path.parent / config[key]).resolve())
        executable = Path(config.get("executable", ""))
        if not executable.is_file():
            raise ValueError("Configure an installed executable for " + name)
        dependencies = []
        for value in config.get("dependency_files", []):
            dependencies.append(str((path.parent / value).resolve()))
        config["dependency_files"] = dependencies
        if name == "crystalnets":
            for file in ("Project.toml", "Manifest.toml"):
                if not (Path(config.get("project", "")) / file).is_file():
                    raise ValueError("CrystalNets requires a pinned Julia project")
        if mode == "reuse" and not config.get("cache"):
            raise ValueError("Reuse mode requires a feature cache")
        result[name] = config
    return result


def method_signature(name, config):
    """Bind cache entries to engine, declared dependencies, code and input recipe."""
    versions = {}
    for package in ("pymatgen", "pymatgen-core", "gemmi", "numpy"):
        try:
            versions[package] = importlib.metadata.version(package)
        except importlib.metadata.PackageNotFoundError:
            versions[package] = "not_installed"
    files = [Path(config["executable"])]
    files.extend(Path(p) for p in config["dependency_files"])
    if name == "crystalnets":
        files.extend(
            Path(config["project"]) / p for p in ("Project.toml", "Manifest.toml")
        )
    provenance = dict(
        engine=name,
        recipe=RECIPE,
        revision=config.get("revision"),
        tool_files=[dict(name=p.name, sha256=digest(p)) for p in files],
        code={
            p.name: digest(p)
            for p in sorted(HERE.iterdir())
            if p.suffix in {".py", ".jl"}
        },
        coordinate_code={
            p.name: digest(p) for p in sorted((HERE.parent / "geometry").glob("*.py"))
        },
        packages=versions,
    )
    return identity(provenance), provenance


def load_cache(config, method, source_hashes=None):
    """Reject corrupt, conflicting or method-incompatible cache rows."""
    cached = {}
    if config.get("cache"):
        for row in cache_rows(config["cache"], read_rows):
            if row["engine"] != method["engine"]:
                continue
            body = {k: v for k, v in row.items() if k != "content_sha256"}
            if row.get("content_sha256") != identity(body):
                raise ValueError("Feature cache content checksum mismatch")
            if row["method_signature"] != identity(method):
                raise ValueError("Feature cache uses different tools/settings/code")
            if source_hashes is not None and row["source_sha256"] not in source_hashes:
                continue
            key = (row["source_sha256"], row.get("derived_cif_sha256"))
            if key in cached and cached[key]["result"] != row["result"]:
                raise ValueError("Conflicting cached feature results")
            cached[key] = row
    return cached


def explicit_cif(payload):
    """Write the expanded cell, retaining provided atoms and adding no hydrogen."""
    from geometry.periodic_graph import structure
    from pymatgen.io.cif import CifWriter

    return str(CifWriter(structure(payload), symprec=None)).encode()


def run_serial(
    structures, parsed, output, config_path, configs=None, payload_root=None
):
    """Calculate both tools independently; record skipped inputs and work limits."""
    configs = settings(config_path) if configs is None else configs
    payload_root = output if payload_root is None else payload_root
    methods = {name: method_signature(name, cfg) for name, cfg in configs.items()}
    source_hashes = {row["sha256"] for row in structures.values()}
    caches = {}
    for name, cfg in configs.items():
        caches[name] = DiskMap(output / ("scratch_" + name + ".sqlite"))
        caches[name].update(load_cache(cfg, methods[name][1], source_hashes))
    counts, spent = Counter(), Counter()
    attempted = set()
    path = output / "features.jsonl.gz"
    worker = Worker(configs["crystalnets"]) if "crystalnets" in configs else None
    try:
        with (
            gzip.open(path, "wt", compresslevel=1) as stream,
            Journal(output / "features.checkpoint.jsonl") as checkpoint,
        ):
            for node, source in structures.items():
                meta = parsed[node]
                cif_bytes = None
                if meta.get("status") == "ordered_expanded" and any(
                    meta["sites"] <= c["max_sites"] for c in configs.values()
                ):
                    payload = payload_root / "coordinate_payloads" / (node + ".bin")
                    if digest(payload) != meta["payload_sha256"]:
                        raise ValueError("Changed coordinate payload")
                    cif_bytes = explicit_cif(payload.read_bytes())
                for name, cfg in configs.items():
                    signature, method = methods[name]
                    row = dict(
                        structure=node,
                        source_sha256=source["sha256"],
                        coordinate_payload_sha256=meta.get("payload_sha256"),
                        engine=name,
                        method_signature=signature,
                        method=method,
                        derived_cif_sha256=(
                            __import__("hashlib").sha256(cif_bytes).hexdigest()
                            if cif_bytes
                            else None
                        ),
                    )
                    key = (source["sha256"], row["derived_cif_sha256"])
                    cached = caches[name].get(key)
                    reuse = cached and (
                        cached["result"].get("status") == "completed"
                        or (name, key) in attempted
                    )
                    if reuse:
                        result = cached["result"]
                        counts[name + ":reused"] += 1
                    elif meta.get("status") != "ordered_expanded":
                        result = dict(
                            status="ineligible_coordinates", reason=meta.get("status")
                        )
                    elif meta["sites"] > cfg["max_sites"]:
                        result = dict(status="site_limit")
                    elif cfg["mode"] == "reuse":
                        result = dict(status="cache_miss")
                    elif spent[name] >= cfg["max_structures"]:
                        result = dict(status="budget_deferred")
                    else:
                        with tempfile.TemporaryDirectory(prefix="mof-features-") as tmp:
                            directory = Path(tmp)
                            cif = directory / "input.cif"
                            cif.write_bytes(cif_bytes)
                            started = time.monotonic()
                            if name == "fragments":
                                result = fragments.compute(cfg, cif, directory)
                            else:
                                result = worker.compute(cif, node)
                            result["elapsed_seconds"] = time.monotonic() - started
                        spent[name] += 1
                        attempted.add((name, key))
                        counts[name + ":computed"] += 1
                    row["result"] = result
                    row["content_sha256"] = identity(row)
                    if (name, key) in attempted or result.get("status") == "completed":
                        caches[name][key] = row
                    counts[name + ":" + result["status"]] += 1
                    if result.get("both_roles_returned"):
                        counts["fragments:both_roles_returned"] += 1
                    checkpoint.append(row)
                    stream.write(canonical(row) + "\n")
    finally:
        if worker:
            worker.close()
    return dict(
        file=path.name,
        sha256=digest(path),
        counts=dict(counts),
        methods={name: value[1] for name, value in methods.items()},
        settings={
            name: {
                k: v
                for k, v in cfg.items()
                if k
                not in {"executable", "project", "depot", "cache", "dependency_files"}
            }
            for name, cfg in configs.items()
        },
        scope="Candidate evidence only; no atom-coverage or chemical-validity proof",
    )


def groups(path):
    """Collect complete feature signatures without conflating engine methods."""
    from collections import defaultdict

    shared = defaultdict(list)
    for row in read_rows(path):
        if row["result"].get("status") != "completed":
            continue
        for method, signature in row["result"].get("signatures", {}).items():
            key = (row["method_signature"], row["engine"], method, signature)
            shared[key].append(row["structure"])
    return shared


def run_shard(job):
    """Keep one persistent Julia worker per process and return only small summaries."""
    source, output, payload_root, config_path, configs = job
    output.mkdir()
    structures = DiskMap(output / "structures.sqlite")
    parsed = DiskMap(output / "parsed.sqlite")
    for row in read_rows(source):
        structures[row["id"]] = row["source"]
        parsed[row["id"]] = row["parsed"]
    return run_serial(structures, parsed, output, config_path, configs, payload_root)


def run(structures, parsed, output, config_path, workers=1):
    """Distribute exact-source groups across a bounded number of worker processes."""
    configs = settings(config_path)
    workers = min(
        workers, yaml.safe_load(Path(config_path).read_text()).get("workers", workers)
    )
    if workers == 1 or len(structures) < 2:
        return run_serial(structures, parsed, output, config_path, configs=configs)
    count = min(workers, len({r["sha256"] for r in structures.values()}))
    shards = output / "feature_workers"
    shards.mkdir()
    assignments = {}
    paths = [shards / f"input_{i}.jsonl.gz" for i in range(count)]
    with ExitStack() as stack:
        streams = [
            stack.enter_context(gzip.open(p, "wt", compresslevel=1)) for p in paths
        ]
        for node, row in structures.items():
            slot = assignments.setdefault(row["sha256"], len(assignments) % count)
            streams[slot].write(
                canonical(dict(id=node, source=row, parsed=parsed[node])) + "\n"
            )
    del assignments
    jobs = []
    for i, path in enumerate(paths):
        local = {
            name: dict(
                cfg,
                max_structures=(
                    cfg["max_structures"] // count + (i < cfg["max_structures"] % count)
                ),
            )
            for name, cfg in configs.items()
        }
        jobs.append((path, shards / str(i), output, config_path, local))
    summaries = list(ordered_map(run_shard, jobs, count))
    counts = Counter()
    path = output / "features.jsonl.gz"
    with gzip.open(path, "wt", compresslevel=1) as stream:
        for i, result in enumerate(summaries):
            source = shards / str(i) / result["file"]
            if digest(source) != result["sha256"]:
                raise ValueError("Feature worker output changed")
            counts.update(result["counts"])
            for row in read_rows(source):
                stream.write(canonical(row) + "\n")
    result = dict(
        summaries[0],
        workers=count,
        counts=dict(counts),
        sha256=digest(path),
        worker_outputs=[str(p[1]) for p in jobs],
    )
    for name in configs:
        result["settings"][name]["max_structures"] = configs[name]["max_structures"]
    return result
