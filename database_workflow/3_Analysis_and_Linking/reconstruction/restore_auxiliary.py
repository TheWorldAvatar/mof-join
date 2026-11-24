"""Restore remaining source-backed records without copying accepted provider values."""

import collections
import gzip
import hashlib
import json
import re
import sys
import zipfile

from observation_metadata import get_sources
from replay_runtime import ROOT, cached, copy, query, source_path
from restore_curves import h
from restore_parts import columns, compare_cache, completed, done, supplement
from restore_reported import compare


def procedures():
    """Recover synthesis conditions and procedure context from source records."""
    if completed("procedures"):
        return
    bindings = list(cached("procedure_bindings"))
    sources = get_sources(bindings)
    cols = columns("mofs.procedures")

    def rows():
        for b in bindings:
            s = sources[b["record_id"]]
            payload = json.loads(s["payload_json"])
            row = (
                h.decode(json.loads(s["headers_json"]), s["payload_json"])
                if isinstance(payload, list)
                else payload
            )
            source = "park" if "temperature" in row or "operations" in row else "synmof"
            module = object.__new__(h.Modules)
            module.oid = 0
            module.issue = lambda *args: None
            result = []
            module.add = lambda t, r: result.append(r) if t == "procedures" else None
            module.scalar_module(b["record_id"], source, s["locator"], row)
            if len(result) != 1:
                raise ValueError("No unique procedure recipe")
            if (
                hashlib.sha256(result[0][-1].encode()).hexdigest()
                != b["context_sha256"]
            ):
                raise ValueError("Procedure context differs")
            yield result[0]

    copy("mofs.procedures", cols, rows(), "restore_procedures")
    done(
        "procedures",
        compare_cache("procedure_bindings", "mofs.procedures", ["record_id"]),
    )


def csd_models():
    """Read original CSD CIF bytes and verify their pinned checksums."""
    if completed("csd_models"):
        return
    pointers = collections.defaultdict(list)
    for r in cached("csd_source_files"):
        pointers[r["artifact"]].append(r)

    def rows():
        for artifact, items in pointers.items():
            with zipfile.ZipFile(source_path("starting_datasets/" + artifact)) as z:
                for r in items:
                    raw = z.read(r["member"])
                    if hashlib.sha256(raw).hexdigest() != r["sha256"]:
                        raise ValueError("CSD source file changed")
                    yield (
                        r["refcode"],
                        r["artifact"],
                        r["member"],
                        r["sha256"],
                        raw.decode("utf-8"),
                    )

    copy(
        "mofs_reported.csd_models",
        columns("mofs_reported.csd_models"),
        rows(),
        "restore_csd_models",
    )
    done("csd_models", compare("mofs_reported.csd_models"))


def identifiers():
    """Recover identifiers selected by the saved identifier hashes."""
    if completed("identifiers"):
        return
    expected = list(cached("identifiers"))
    needed = {r["key_sha256"] for r in expected}
    values = {}

    def consider(v):
        if v is None:
            return
        digest = hashlib.sha256(v.encode()).hexdigest()
        if digest in needed:
            values[digest] = v

    for r in cached("representations"):
        for k in ["representation_id", "grouping_key", "chemical_group"]:
            consider(r[k])
    for r in cached("frameworks"):
        consider(r["grouping_key"])
    for r in supplement("calculated_identity_keys"):
        consider(r["key"])
    for r in cached("reference_claims"):
        consider("CSD:" + r["target_refcode"])
    for r in cached("entries"):
        consider(r["entity_id"])
        consider("CSD:" + r["native_key"])
        for ref in re.findall(
            "(?<![A-Z])([A-Z]{6}(?:[0-9]{2})?)(?![A-Z0-9])", r["native_key"]
        ):
            consider("CSD:" + ref)
    for r in cached("csd_source_files"):
        consider("CSD:" + r["refcode"])
    for label in query(
        (
            "SELECT DISTINCT display_name FROM mofs.entries WHERE "
            "source IN ('qmof','mofxdb','core2019')"
        )
    ).splitlines():
        for ref in re.findall("(?<![A-Z])([A-Z]{6}(?:[0-9]{2})?)(?![A-Z0-9])", label):
            consider("CSD:" + ref)
    with gzip.open(ROOT / "extraction/ws24/records.jsonl.gz", "rt") as stream:
        for line in stream:
            event = json.loads(line)
            if event["kind"] == "record":
                for ref in re.findall(
                    "(?<![A-Z])([A-Z]{6}(?:[0-9]{2})?)(?![A-Z0-9])",
                    json.dumps(event["payload"], ensure_ascii=False),
                ):
                    consider("CSD:" + ref)
    with gzip.open(ROOT / "extraction/core2025/records.jsonl.gz", "rt") as f:
        tables = {}
        for line in f:
            r = json.loads(line)
            if r["kind"] == "table":
                tables[r["table_id"]] = r
                continue
            if r["kind"] != "record":
                continue
            t = tables[r["table_id"]]
            p = (
                dict(zip(t["headers"], r["payload"]))
                if isinstance(r["payload"], list)
                else r["payload"]
            )
            ref = p.get("refcode")
            if isinstance(ref, str):
                consider("CSD:" + ref)
                match = re.match("^([A-Z]{6}(?:[0-9]{2})?)(?:_|$)", ref)
                if match:
                    consider("CSD:" + match[1])
    missing = needed - set(values)
    (ROOT / "progress/identifier_source_recovery.json").write_text(
        json.dumps(
            dict(
                total=len(expected),
                distinct_keys=len(needed),
                recovered=len(values),
                missing=len(missing),
            ),
            indent=2,
        )
    )
    if missing:
        (ROOT / "progress/missing_identifier_bindings.json").write_text(
            json.dumps([r for r in expected if r["key_sha256"] in missing], indent=2)
        )
    if missing:
        raise ValueError(
            (
                "Missing identifier values",
                len(missing),
                dict(
                    collections.Counter(
                        (r["kind"] for r in expected if r["key_sha256"] in missing)
                    )
                ),
            )
        )
    copy(
        "mofs.identifiers",
        columns("mofs.identifiers"),
        ((r["framework_id"], values[r["key_sha256"]], r["kind"]) for r in expected),
        "restore_identifiers",
    )
    done("identifiers", compare("mofs.identifiers"))


def names():
    """Recover source labels and verify their normalization hashes."""
    if completed("names"):
        return
    from interpretation.reconstruction import names as mod

    expected = list(cached("names"))
    needed = {r["label_sha256"] for r in expected}
    values = {}

    def consider(v):
        if isinstance(v, str):
            for value in [v, mod.clean(v)]:
                digest = hashlib.sha256(value.encode()).hexdigest()
                if digest in needed:
                    values[digest] = value
        elif isinstance(v, dict):
            for k, x in v.items():
                if k not in {"isotherm_data", "simin", "cif", "atoms", "RACs"}:
                    consider(x)
        elif isinstance(v, list):
            for x in v:
                consider(x)

    for label in query(
        (
            "SELECT DISTINCT display_name FROM mofs.entries WHERE "
            "source IN ('core2019','mofxdb','qmof','ws24')"
        )
    ).splitlines():
        consider(label)
    for source in ["csd", "core2025", "ws24", "synmof", "park", "mofsimplify", "nist"]:
        with gzip.open(ROOT / "extraction" / source / "records.jsonl.gz", "rt") as f:
            for line in f:
                r = json.loads(line)
                if r["kind"] == "record":
                    consider(r["payload"])
        print("Recovered name labels", source, len(values), len(needed), flush=True)
    results = []
    missing = []
    for r in expected:
        label = values.get(r["label_sha256"])
        if label is None:
            missing.append(r)
            continue
        candidates = {mod.normalize(label), re.sub("[^a-z0-9]", "", label.lower())}
        normalized = next(
            (
                v
                for v in candidates
                if hashlib.sha256(v.encode()).hexdigest() == r["normalized_sha256"]
            ),
            None,
        )
        if normalized is None:
            missing.append(r)
            continue
        results.append((r["framework_id"], r["name_id"], label, normalized))
    (ROOT / "progress/name_source_recovery.json").write_text(
        json.dumps(
            dict(total=len(expected), recovered=len(results), missing=missing), indent=2
        )
    )
    if missing:
        raise ValueError(("Missing names", len(missing)))
    copy("mofs.names", columns("mofs.names"), results, "restore_names")
    done("names", compare_cache("names", "mofs.names", ["framework_id", "name_id"]))


if __name__ == "__main__":
    for step in sys.argv[1:]:
        if step not in {"procedures", "csd_models", "identifiers", "names"}:
            raise SystemExit("Unknown step")
        globals()[step]()
