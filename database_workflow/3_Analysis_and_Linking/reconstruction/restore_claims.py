"""Recover provider chemistry and categorical claims from saved source pointers."""

import collections
import hashlib
import itertools
import json
import re
import sys

from observation_metadata import get_sources, lookup
from replay_runtime import ROOT, cached, copy, query
from restore_curves import h
from restore_parts import columns, compare_cache, completed, done


def key(*parts):
    """Hash a stable, null-delimited assertion address."""
    return hashlib.sha256("\x00".join(map(str, parts)).encode()).hexdigest()


def run(name, repair_identifiers=False):
    """Recover the selected source component and verify its expected content."""
    if completed(name):
        return
    core_members = {
        int(r[0]): r[1]
        for line in query(
            (
                "SELECT json_build_array(id,locator) FROM mofs.records "
                "WHERE table_id IN (811,812,813,814)"
            )
        ).splitlines()
        for r in [json.loads(line)]
    }
    table = (
        "mofs.chemistry_assertions"
        if name == "chemistry_bindings"
        else "mofs.framework_labels"
    )
    cols = columns(table)
    errors = []
    n = collections.Counter()
    module = object.__new__(h.Modules)
    module.refs = {r["refcode"] for r in cached("csd_source_files")}
    module.issue = lambda *args: None

    def rows():
        stream = iter(cached(name))
        previous = None
        identified = []
        if repair_identifiers:
            stream = (
                r
                for r in stream
                if r["source_field"] == "@stage05_identifier"
                and (
                    r["entity_id"].startswith("bio:")
                    or r["namespace"] == "csd_refcode_candidate"
                )
            )
        while batch := list(itertools.islice(stream, 5000)):
            sources = get_sources(batch)
            for b in batch:
                try:
                    source = sources[b["record_id"]]
                    raw = json.loads(source["payload_json"])
                    row = (
                        h.decode(
                            json.loads(source["headers_json"]), source["payload_json"]
                        )
                        if isinstance(raw, list)
                        else raw
                    )
                    field = b["source_field"]
                    src = b["entity_id"].split(":")[0]
                    if name == "label_bindings":
                        ctx = dict(
                            source_table=source["locator"],
                            source_record=b["record_id"],
                            definition=(
                                "provider-reported; "
                                "no common probe/radius protocol asserted"
                            ),
                        )
                        if field:
                            ctx["field"] = field
                        b["value"] = str(row[field or b["property"]])
                        b["context_json"] = json.dumps(ctx)
                        if (
                            hashlib.sha256(b["context_json"].encode()).hexdigest()
                            != b["context_sha256"]
                        ):
                            raise ValueError("Label context differs")
                    else:
                        evidence = {
                            "adapter": "provider-chemistry-v1",
                            "no_cross_source_identity_asserted": True,
                        }
                        if field == "@stage05_identifier":
                            if previous != b["record_id"]:
                                previous = b["record_id"]
                                identified = []
                                module.add = (
                                    lambda t, r: identified.append(r)
                                    if t == "identifiers"
                                    else None
                                )
                                module.identify(
                                    b["record_id"], src, source["locator"], row
                                )
                                for name_key in [
                                    "Refcode",
                                    "refcode",
                                    "CCDC_refcode",
                                    "csdrefcode",
                                    "CSD_refcode",
                                ]:
                                    raw_value = row.get(name_key)
                                    if isinstance(raw_value, str) and re.fullmatch(
                                        "[A-Za-z]{6}(?:[0-9]{2})?", raw_value.strip()
                                    ):
                                        value = raw_value.strip().upper()
                                        kind = (
                                            "csd_refcode"
                                            if value in module.refs
                                            else "csd_refcode_unvalidated"
                                        )
                                        identified.append(
                                            (
                                                b["record_id"],
                                                kind,
                                                value,
                                                "explicit column " + name_key,
                                                "source_identifier",
                                            )
                                        )
                            matches = []
                            for _, kind, value, original, status in identified:
                                namespace = {
                                    "full_mofid_literal": "mofid",
                                    "csd_refcode_unvalidated": "csd_refcode_candidate",
                                }.get(kind, kind)
                                if (
                                    namespace == b["namespace"]
                                    and key(
                                        b["release_id"],
                                        b["record_id"],
                                        namespace,
                                        field,
                                        b["ordinal"],
                                        str(value).strip(),
                                    )
                                    == b["assertion_id"]
                                ):
                                    matches.append(
                                        (
                                            str(value).strip(),
                                            {"original_evidence": original},
                                        )
                                    )
                            matches = [
                                (v, e)
                                for v, e in matches
                                if hashlib.sha256(json.dumps(e).encode()).hexdigest()
                                == b["evidence_sha256"]
                            ]
                            if len(matches) != 1:
                                raise ValueError(
                                    ("Identifier recipe candidate count", len(matches))
                                )
                            value, evidence = matches[0]
                        elif src == "mofxdb" and field.startswith("mofid."):
                            m = re.search(
                                "^(.*?)\\sMOFid-v(\\d+)\\.(.*?)\\.cat([^\\s;]+)",
                                row["mofid"],
                            )
                            value = (
                                m[1].split(".")[b["ordinal"]]
                                if field == "mofid.components"
                                else m[3]
                                if field == "mofid.topology"
                                else m[4]
                            )
                        else:
                            value = lookup(row, field)
                            if isinstance(value, list):
                                value = value[b["ordinal"]]
                        if src == "core2025":
                            evidence = {"archive_member": core_members[b["record_id"]]}

                            def dump(x):
                                return json.dumps(
                                    x,
                                    sort_keys=True,
                                    separators=(",", ":"),
                                    ensure_ascii=False,
                                )
                        else:
                            dump = json.dumps
                        b["value"] = (
                            str(value) if src == "core2025" else str(value).strip()
                        )
                        b["evidence_json"] = dump(evidence)
                        if (
                            hashlib.sha256(b["evidence_json"].encode()).hexdigest()
                            != b["evidence_sha256"]
                        ):
                            raise ValueError("Chemistry evidence differs")
                    yield [b[k] for k in cols]
                    n["restored"] += 1
                except (KeyError, ValueError, TypeError, IndexError) as exc:
                    n["unresolved"] += 1
                    if len(errors) < 50:
                        errors.append(
                            dict(
                                record_id=b["record_id"],
                                source=src,
                                field=field,
                                error=str(exc),
                            )
                        )
        print(name, dict(n), errors, flush=True)

    copy(table, cols, rows(), "restore_" + name)
    result = dict(n, examples=errors)
    (ROOT / "progress" / (name + "_restore.json")).write_text(
        json.dumps(result, indent=2)
    )
    if n["unresolved"]:
        raise ValueError("Some source claims remain unresolved")
    keys = (
        ["assertion_id"]
        if name == "chemistry_bindings"
        else ["entity_id", "property", "record_id"]
    )
    done(name, compare_cache(name, table, keys))


if __name__ == "__main__":
    for name in sys.argv[1:]:
        if name == "repair_identifiers":
            run("chemistry_bindings", True)
        else:
            run(name)
