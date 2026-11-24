"""Recover coordinates from pinned source bytes; never perform pair comparisons."""

import argparse
import collections
import concurrent.futures
import gzip
import hashlib
import json
import multiprocessing
import sys
import time
import zipfile

from replay_runtime import CACHE, CODE, ROOT, SOURCE_EXPORTS, copy, query, source_path

sys.path.insert(0, str(CODE / "3_Analysis_and_Linking"))
from geometry.sources import selected_bytes
from pinned_cif_repair import repair
from pinned_coordinates import csd_block, fingerprint

HERE = ROOT / "progress"


def calculate(task):
    """Recover a coordinate payload and require an exact expected hash."""
    meta, raw = task
    if hashlib.sha256(raw).hexdigest() != meta["source_sha256"]:
        return (meta["representation_id"], None, "source_checksum_mismatch")
    api = meta["recipe"].startswith("csd_api") and (not meta.get("source_asu_cif"))
    if api:
        source = json.loads(raw)
        if meta["quality"] == "ordered_heavy_atoms_H_occupancy_uncertain":
            source["asymmetric_unit_sites"] = [
                s
                for s in source["asymmetric_unit_sites"]
                if s["element"] not in {"H", "D", "T"}
            ]
        elif meta["quality"] == "ordered_observed_sites_H_incomplete":
            source["asymmetric_unit_sites"] = [
                s
                for s in source["asymmetric_unit_sites"]
                if s["fractional_coordinates"] is not None
                and s["occupancy"] is not None
            ]
        raw = json.dumps(source).encode()
    result = fingerprint(raw, api=api)
    if not api and result.get("status") == "parse_error":
        fixed, changes = repair(raw)
        if fixed is not None:
            result = fingerprint(fixed)
    if "payload" not in result:
        return (meta["representation_id"], None, result)
    if hashlib.sha256(result["payload"]).hexdigest() != meta["expected_payload_sha256"]:
        return (meta["representation_id"], None, "coordinate_checksum_mismatch")
    return (meta["representation_id"], result, None)


def bounded(pool, tasks):
    """Keep the coordinate worker queue bounded while streaming results."""
    pending = collections.deque()
    for task in tasks:
        pending.append(pool.submit(calculate, task))
        if len(pending) >= 64:
            yield pending.popleft().result()
    while pending:
        yield pending.popleft().result()


def main():
    """Run this reconstruction component against the configured target."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit-per-archive", type=int)
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--api", action="store_true")
    args = parser.parse_args()
    groups = collections.defaultdict(list)
    with gzip.open(CACHE / "coordinate_plan.jsonl.gz", "rt") as f:
        for line in f:
            r = json.loads(line)
            if r["recipe"].startswith("csd_api") != args.api:
                continue
            key = "csd_api" if args.api else r["artifact"]
            if args.limit_per_archive and len(groups[key]) >= args.limit_per_archive:
                continue
            groups[key].append(r)
    stamp = "api" if args.api else "archives"
    if args.limit_per_archive:
        stamp += "_pilot"
    statepath = HERE / ("coordinates_" + stamp + ".json")
    state = json.loads(statepath.read_text()) if statepath.exists() else {}
    stage = "trial.coordinate_restore_api" if args.api else "trial.coordinate_restore"
    query(
        "CREATE UNLOGGED TABLE IF NOT EXISTS "
        + stage
        + (
            "(representation_id text PRIMARY KEY,sites "
            "bigint,composition_json text,volume_a3 double "
            "precision,density_g_cm3 double "
            "precision,coordinate_payload bytea)"
        )
    )
    with concurrent.futures.ProcessPoolExecutor(
        max_workers=args.workers, mp_context=multiprocessing.get_context("spawn")
    ) as pool:
        for artifact, plan in groups.items():
            if artifact in state:
                continue
            started = time.monotonic()
            failures = []
            seen = set()
            count = 0

            def tasks():
                if args.api:
                    requested = collections.defaultdict(list)
                    for r in plan:
                        for ref in r["refcodes"]:
                            requested[
                                ref.removeprefix("ccdc-asymmetric-unit:") + ".json"
                            ].append(r)
                    for path in sorted(
                        (SOURCE_EXPORTS / "csd_api_batches").glob("*.zip")
                    ):
                        with zipfile.ZipFile(path) as archive:
                            for name in archive.namelist():
                                if name not in requested:
                                    continue
                                raw = archive.read(name)
                                for r in requested[name]:
                                    rid = r["representation_id"]
                                    if rid in seen:
                                        continue
                                    if (
                                        hashlib.sha256(raw).hexdigest()
                                        == r["source_sha256"]
                                    ):
                                        seen.add(rid)
                                        yield (r, raw)
                                        continue
                                    import gemmi

                                    source = json.loads(raw)
                                    block, error = csd_block(source)
                                    if error:
                                        continue
                                    labels = block.find_values("_atom_site_label")
                                    for i, site in enumerate(
                                        source["asymmetric_unit_sites"]
                                    ):
                                        labels[i] = gemmi.cif.quote(
                                            site["label"] + "_" + str(i)
                                        )
                                    cif = block.as_string().encode()
                                    if (
                                        hashlib.sha256(cif).hexdigest()
                                        == r["source_sha256"]
                                    ):
                                        seen.add(rid)
                                        yield (dict(r, source_asu_cif=True), cif)
                else:
                    wanted = collections.defaultdict(list)
                    for r in plan:
                        wanted[r["locator"]].append(r)
                    for loc, raw in selected_bytes(source_path(artifact), wanted):
                        for r in wanted[loc]:
                            seen.add(r["representation_id"])
                            yield (r, raw)

            def rows():
                nonlocal count
                for rid, r, error in bounded(pool, tasks()):
                    count += 1
                    if error:
                        failures.append(dict(representation_id=rid, error=error))
                        continue
                    yield (
                        rid,
                        r["sites"],
                        r["composition"],
                        r["volume"],
                        r["density"],
                        "\\x" + r["payload"].hex(),
                    )
                    if count % 10000 == 0:
                        print(
                            stamp,
                            artifact,
                            count,
                            "seconds",
                            round(time.monotonic() - started),
                            flush=True,
                        )

            query("TRUNCATE " + stage)
            loaded = copy(
                stage,
                [
                    "representation_id",
                    "sites",
                    "composition_json",
                    "volume_a3",
                    "density_g_cm3",
                    "coordinate_payload",
                ],
                rows(),
                "coordinate_" + stamp,
            )
            query(
                (
                    "UPDATE mofs.representations r SET "
                    "sites=c.sites,composition_json=c.composition_json,volum"
                    "e_a3=c.volume_a3,density_g_cm3=c.density_g_cm3,coordina"
                    "te_payload=c.coordinate_payload FROM "
                )
                + stage
                + " c WHERE c.representation_id=r.representation_id"
            )
            missing = [
                r["representation_id"]
                for r in plan
                if r["representation_id"] not in seen
            ]
            if failures or missing:
                raise ValueError(
                    (
                        "Coordinate recovery incomplete",
                        artifact,
                        failures[:5],
                        missing[:5],
                    )
                )
            state[artifact] = dict(
                requested=len(plan),
                checked=count,
                exact_payloads=loaded,
                failures=failures,
                missing=missing,
                seconds=time.monotonic() - started,
            )
            statepath.write_text(json.dumps(state, indent=2))
            print(
                artifact,
                {
                    k: v
                    for k, v in state[artifact].items()
                    if k not in {"failures", "missing"}
                },
                "failures",
                len(failures),
                "missing",
                len(missing),
                flush=True,
            )


if __name__ == "__main__":
    main()
