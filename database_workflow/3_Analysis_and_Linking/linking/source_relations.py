"""Resolve typed source relationship targets without making identity assertions."""

import gzip
import hashlib
import itertools
import json
import os
import subprocess
from collections import Counter


def write_row(stream, key, role, payload):
    """Write escaped sort keys so provider names cannot introduce columns."""
    stream.write(
        "\t".join(json.dumps(v, ensure_ascii=True) for v in (*key, role, payload))
        + "\n"
    )


def declaration(stream, key, dataset, record_id, kind, claim):
    """Expose an identifier on a source record or structure as a possible target."""
    write_row(
        stream,
        key,
        "endpoint",
        dict(
            dataset=dataset,
            id=record_id,
            kind=kind,
            endpoint_role="identifier_evidence"
            if kind == "record"
            else "structure_reference",
            representation_role=claim.get("representation_role"),
        ),
    )


def proposal(stream, archive, row, claim, key):
    """Preserve the full source claim and index only resolvable target schemes."""
    body = dict(
        dataset=row["dataset"],
        record_id=row["record_id"],
        source=row["source"],
        claim=claim,
    )
    claim_id = hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()
    archive.write(json.dumps(dict(claim_id=claim_id, **body)) + "\n")
    payload = dict(
        claim_id=claim_id,
        source_dataset=row["dataset"],
        source_record_id=row["record_id"],
        relation=claim["relation"],
        target=claim["target"],
        context=claim.get("context", {}),
    )
    write_row(stream, key or ("unresolved_claim", claim_id), "request", payload)


def resolve(index, output):
    """Write one directed proposal per claim, including missing and multiple targets.

    A matching target identifier does not validate the scientific relationship.
    Endpoints are grouped rather than expanding ambiguous names into pairwise merges.
    """
    counts = Counter()
    command = ["sort", "-u", "-S", "256M", "-T", str(index.parent), str(index)]
    with subprocess.Popen(
        command, stdout=subprocess.PIPE, text=True, env=dict(os.environ, LC_ALL="C")
    ) as process:
        try:
            with gzip.open(output, "wt", compresslevel=1) as out:
                for _, group in itertools.groupby(
                    process.stdout, key=lambda line: tuple(line.split("\t")[:2])
                ):
                    endpoints, requests = [], []
                    for line in group:
                        _, _, role, payload = (json.loads(v) for v in line.split("\t"))
                        (endpoints if role == "endpoint" else requests).append(payload)
                    for request in requests:
                        targets = [
                            e
                            for e in endpoints
                            if not (
                                e["dataset"] == request["source_dataset"]
                                and e["id"] == request["source_record_id"]
                                and e["kind"] == "record"
                            )
                        ]
                        target_dataset = request["target"].get("dataset")
                        if target_dataset:
                            targets = [
                                e for e in targets if e["dataset"] == target_dataset
                            ]
                        wanted = request["context"].get("input_scope")
                        if wanted:
                            targets = [
                                e
                                for e in targets
                                if e.get("representation_role") == wanted
                            ]
                        status = (
                            "target_absent"
                            if not targets
                            else "candidate_targets_found"
                        )
                        result = dict(
                            **request,
                            targets=targets,
                            status=status,
                            target_count=len(targets),
                            target_cardinality=(
                                "none"
                                if not targets
                                else "single"
                                if len(targets) == 1
                                else "multiple"
                            ),
                            automatic_merge=False,
                            property_transfer=False,
                        )
                        out.write(json.dumps(result, separators=(",", ":")) + "\n")
                        counts[request["relation"] + ":" + status] += 1
            if process.wait():
                raise RuntimeError("Relationship sorting failed")
        except BaseException:
            process.terminate()
            raise
    return dict(counts)
