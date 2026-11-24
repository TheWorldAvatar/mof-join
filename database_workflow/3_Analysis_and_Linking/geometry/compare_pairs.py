"""Compare explicit CIF pairs, optionally resolving model IDs through a caller."""

import collections
import csv
import hashlib
import json
import time
from pathlib import Path

from geometry.compare import compare_payloads, incomplete_hydrogen
from geometry.fast_coordinates import fingerprint


def read_model(value, relative_to, lookup=None):
    path = Path(value)
    if not path.is_absolute():
        path = relative_to / path
    if path.is_file():
        raw = path.read_bytes()
        parsed = fingerprint(raw)
        if parsed["status"] != "ordered_expanded":
            raise ValueError("Ineligible CIF: " + parsed["status"])
        if parsed["symmetry_mode"] != "declared_symmetry":
            raise ValueError("Symmetry is undeclared; assumed P1 is not accepted")
        return parsed["payload"], {
            "source": str(path),
            "sha256": hashlib.sha256(raw).hexdigest(),
            "hydrogen_policy": "as_provided",
        }
    if lookup is None:
        raise ValueError(f"No CIF file: {value}")
    return lookup(value)


def compare_pairs(pairs, output, timeout, lookup=None):
    output.parent.mkdir(parents=True, exist_ok=True)
    if output.exists():
        raise FileExistsError(f"Refusing to replace comparison evidence: {output}")
    counts = collections.Counter()
    with pairs.open(newline="") as stream, output.open("x") as target:
        reader = csv.DictReader(stream)
        if not {"left", "right"} <= set(reader.fieldnames or []):
            raise ValueError("Pair CSV must contain left,right headers")
        for row in reader:
            started = time.monotonic()
            result = {"left": row["left"], "right": row["right"]}
            try:
                left, lm = read_model(row["left"], pairs.resolve().parent, lookup)
                right, rm = read_model(row["right"], pairs.resolve().parent, lookup)
                partial = any(incomplete_hydrogen(m) for m in [lm, rm])
                result.update(compare_payloads(left, right, timeout, partial))
                lm["payload_sha256"] = hashlib.sha256(left).hexdigest()
                rm["payload_sha256"] = hashlib.sha256(right).hexdigest()
                result["models"] = [lm, rm]
            except Exception as error:
                result.update(
                    status="error", relation="unresolved", error=str(error)[:400]
                )
            result["seconds"] = round(time.monotonic() - started, 3)
            target.write(json.dumps(result) + "\n")
            target.flush()
            counts[result["relation"]] += 1
    return {
        "pairs": sum(counts.values()),
        "relations": dict(counts),
        "output": str(output),
        "database_modified": False,
    }
