"""Find candidate groups using explicitly typed identifier claims.

A shared label does not establish physical identity. Groups are written instead
of expanding every pair, so common names cannot cause quadratic output growth.
"""

import gzip
import hashlib
import itertools
import json
import os
import re
import subprocess
from collections import Counter
from pathlib import Path

from linking import source_relations


def candidate_key(claim, dataset):
    """Return a typed comparison key, or None for unsuitable identifier claims."""
    scheme, value = claim["scheme"], str(claim["value"]).strip()
    if not value or claim.get("scope") == "component":
        return None
    if scheme == "csd_refcode":
        if not re.fullmatch(r"[A-Z]{6}(?:\d{2})?", value):
            return None
    elif scheme in {"material_name", "reported_product_name"}:
        scheme, value = "reported_name", " ".join(value.casefold().split())
        if len(value) < 3:
            return None
    elif scheme in {"ccdc_deposition", "cod_deposition"}:
        if not re.fullmatch(r"\d{5,8}", value):
            return None
    elif scheme == "doi":
        value = re.sub(r"^https?://(?:dx\.)?doi.org/", "", value, flags=re.I)
        value = value.casefold()
        if not re.fullmatch(r"10\.\d{4,9}/\S+", value):
            return None
    elif scheme == "source_name":
        scheme = dataset + ":source_name"
    elif scheme == "mofid":
        if re.search(r"ERROR|UNKNOWN|TIMEOUT|no_mof", value, re.I):
            return None
    elif scheme not in {"formula_literal", "qmof_id", "nist_adsorbent", "mofxdb_id"}:
        return None
    return scheme, value


def add_claim(stream, scheme, value, dataset, record_id, kind="record"):
    """Write a sortable, unambiguous candidate-index row using JSON escaping."""
    values = (scheme, value, dataset, record_id, kind)
    stream.write("\t".join(json.dumps(x, ensure_ascii=True) for x in values) + "\n")


def collect(directory, stream, relationship_index=None, relationship_archive=None):
    """Index one interpretation output after verifying its saved checksum."""
    manifest_bytes = (directory / "manifest.json").read_bytes()
    manifest = json.loads(manifest_bytes)
    if manifest.get("status") != "complete" or manifest.get("schema_version") != 1:
        raise ValueError("Input must be a completed version-1 interpretation")
    source = directory / "interpreted.jsonl.gz"
    before = source.stat()
    h = hashlib.sha256()
    with source.open("rb") as inp:
        for block in iter(lambda: inp.read(4 * 1024**2), b""):
            h.update(block)
    if h.hexdigest() != manifest["output_sha256"]:
        raise ValueError("Changed interpretation output: " + str(directory))
    counts = Counter()
    with gzip.open(source, "rt") as inp:
        for line in inp:
            row = json.loads(line)
            if (
                row.get("dataset") != manifest["dataset"]
                or row.get("version") != manifest["version"]
                or row.get("schema_version") != 1
            ):
                raise ValueError("Interpretation dataset/version/schema mismatch")
            if row["kind"] == "structure_reference":
                add_claim(
                    stream,
                    "identical_cif_bytes",
                    row["sha256"],
                    row["dataset"],
                    row["structure_id"],
                    "structure",
                )
                counts["structures"] += 1
                for claim in row.get("identifiers", []):
                    key = candidate_key(claim, row["dataset"])
                    if key:
                        add_claim(
                            stream,
                            *key,
                            row["dataset"],
                            row["structure_id"],
                            "structure",
                        )
                        counts["structure_identifier_claims"] += 1
                        if relationship_index is not None:
                            source_relations.declaration(
                                relationship_index,
                                key,
                                row["dataset"],
                                row["structure_id"],
                                "structure",
                                claim,
                            )
            elif row["kind"] == "interpreted_record":
                counts["records"] += 1
                for claim in row["identifiers"]:
                    key = candidate_key(claim, row["dataset"])
                    if key:
                        add_claim(stream, *key, row["dataset"], row["record_id"])
                        counts["claims"] += 1
                        if relationship_index is not None:
                            source_relations.declaration(
                                relationship_index,
                                key,
                                row["dataset"],
                                row["record_id"],
                                "record",
                                claim,
                            )
                if relationship_index is not None:
                    for claim in row.get("relationships", []):
                        target = claim["target"]
                        target_dataset = target.get("dataset")
                        key = (
                            candidate_key(target, target_dataset)
                            if (target.get("scheme") != "source_name" or target_dataset)
                            else None
                        )
                        source_relations.proposal(
                            relationship_index, relationship_archive, row, claim, key
                        )
                        counts["relationship_claims"] += 1
            elif row["kind"] == "source_issue":
                counts["source_issues"] += 1
            else:
                raise ValueError("Unknown interpretation event: " + str(row["kind"]))
    after = source.stat()
    if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
        raise ValueError("Interpretation changed during indexing")
    if (directory / "manifest.json").read_bytes() != manifest_bytes:
        raise ValueError("Interpretation manifest changed during indexing")
    expected = manifest["counts"]
    if (
        counts["records"] != expected.get("records", 0)
        or counts["structures"] != expected.get("structure_references", 0)
        or counts["source_issues"] != expected.get("source_issues", 0)
    ):
        raise ValueError("Interpretation counts differ from manifest")
    return dict(
        counts,
        dataset=manifest["dataset"],
        version=manifest["version"],
        rule_id=manifest["rule_id"],
        interpretation_sha256=manifest["output_sha256"],
        input_manifest_sha256=hashlib.sha256(manifest_bytes).hexdigest(),
    )


def group_index(index, output):
    """Externally sort candidates and emit groups with at least two members.

    Temporary disk use is linear in claims. Memory holds one group at a time.
    Repeated claims about the same source record are counted once.
    """
    counts = Counter()
    env = dict(os.environ, LC_ALL="C")
    command = ["sort", "-u", "-S", "256M", "-T", str(index.parent), str(index)]
    with subprocess.Popen(command, stdout=subprocess.PIPE, text=True, env=env) as p:
        try:
            with gzip.open(output, "wt", compresslevel=1) as out:
                for _, rows in itertools.groupby(
                    p.stdout, key=lambda line: tuple(line.split("\t")[:2])
                ):
                    members = [
                        tuple(json.loads(v) for v in row.split("\t")) for row in rows
                    ]
                    if len(members) < 2:
                        continue
                    scheme, value = members[0][:2]
                    sources = sorted({r[2] for r in members})
                    result = dict(
                        strategy=scheme,
                        value=value,
                        datasets=sources,
                        members=[
                            dict(dataset=r[2], record_id=r[3], kind=r[4])
                            for r in members
                        ],
                        evidence_type=evidence_type(scheme),
                        status="candidate",
                        automatic_merge=False,
                        property_transfer=False,
                    )
                    out.write(json.dumps(result, separators=(",", ":")) + "\n")
                    counts[scheme + ":groups"] += 1
                    if len(sources) > 1:
                        counts[scheme + ":cross_source_groups"] += 1
            if p.wait():
                raise RuntimeError("Candidate sorting failed")
        except BaseException:
            p.terminate()
            raise
    return dict(counts)


def evidence_type(scheme):
    """Explain what a shared key establishes without claiming material identity."""
    if scheme == "doi":
        return "shared_publication"
    if scheme == "identical_cif_bytes":
        return "identical_file_content"
    if scheme == "reported_name":
        return "shared_reported_name"
    if scheme in {"formula_literal", "mofid"}:
        return "weak_chemical_candidate"
    return "shared_identifier"


def discover(inputs, output):
    """Index all supplied sources and write reusable candidate groups and counts."""
    output = Path(output)
    index = output / "candidate_index.tsv"
    datasets = {}
    relations = output / "relationship_index.tsv"
    try:
        inputs = [Path(directory) for directory in inputs]
        if not inputs:
            raise ValueError("No interpretation inputs supplied")
        seen = set()
        for directory in inputs:
            dataset = json.loads((directory / "manifest.json").read_text())["dataset"]
            if dataset in seen:
                raise ValueError("Duplicate dataset input: " + dataset)
            seen.add(dataset)
        with index.open("x") as stream, relations.open("x") as rel:
            with gzip.open(
                output / "relationship_claims.jsonl.gz", "wt", compresslevel=1
            ) as archive:
                for directory in inputs:
                    summary = collect(directory, stream, rel, archive)
                    datasets[summary["dataset"]] = summary
        groups = group_index(index, output / "candidate_groups.jsonl.gz")
        resolved = source_relations.resolve(
            relations, output / "relationship_candidates.jsonl.gz"
        )
        return dict(
            datasets=datasets,
            groups=groups,
            source_relationships=resolved,
            automatic_merge=False,
        )
    finally:
        index.unlink(missing_ok=True)
        relations.unlink(missing_ok=True)
