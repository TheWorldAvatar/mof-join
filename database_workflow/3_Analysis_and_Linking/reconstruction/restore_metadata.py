"""Recover provider provenance from source rows and replay local build metadata."""

import hashlib
import json

from replay_runtime import ROOT, cached, copy, query
from restore_parts import columns, compare_cache, done, supplement
from restore_reported import compare


def provenance():
    """Recreate provenance text using link recipes plus fresh processing labels."""
    links = {
        (r["representation_id"], r["source_key"]): r
        for r in supplement("core_provenance_links")
    }
    meta = {
        r["entity_id"]: json.loads(r["payload_json"])
        for line in query(
            (
                "SELECT row_to_json(q) FROM(SELECT "
                "l.entity_id,r.payload_json FROM mofs.record_links l "
                "JOIN mofs.records r ON r.id=l.record_id WHERE "
                "l.entity_id LIKE 'core2025:%')q"
            )
        ).splitlines()
        if (r := json.loads(line))
    }
    cols = columns("mofs.representation_provenance")

    def rows():
        for r in cached("representation_provenance"):
            if r["source"] == "core2025":
                link = links[r["representation_id"], r["source_key"]]
                key = link["qualified_source_key"]
                provider = meta["core2025:" + key]
                processing = (
                    provider.get("Extension")
                    if key.startswith("csd:")
                    else provider.get("structure_info", {}).get("extension")
                )
                evidence = json.dumps(
                    dict(
                        source_key=key,
                        processing=processing,
                        identity_evidence=link["link_evidence"],
                    ),
                    sort_keys=True,
                    separators=(",", ":"),
                    ensure_ascii=False,
                )
            else:
                evidence = next(
                    (
                        v
                        for v in ["source_file", "SHA256_verified_CCDC_API_deposit"]
                        if hashlib.sha256(v.encode()).hexdigest()
                        == r["evidence_sha256"]
                    ),
                    None,
                )
            if (
                evidence is None
                or hashlib.sha256(evidence.encode()).hexdigest() != r["evidence_sha256"]
            ):
                raise ValueError("Provenance replay mismatch")
            r["evidence"] = evidence
            yield [r[k] for k in cols]

    copy("mofs.representation_provenance", cols, rows(), "restore_provenance")
    done(
        "representation_provenance",
        compare_cache(
            "representation_provenance",
            "mofs.representation_provenance",
            ["representation_id", "source", "source_key"],
        ),
    )


def manifests():
    """Retain historical build provenance; new execution metadata stays separate."""

    def rows():
        for row in supplement("source_extraction_build_metadata"):
            fresh = json.loads(
                (ROOT / "extraction" / row["dataset"] / "manifest.json").read_text()
            )
            fresh.update(row["build"])
            yield (row["dataset"], fresh)

    copy(
        "mofs_reported.sources",
        ["dataset", "manifest"],
        rows(),
        "restore_source_manifests",
    )
    done("reported_source_manifests", {"source_inputs_checked": True})
    for row in supplement("source_import_build_metadata"):
        stamp = row["imported_at"].replace("'", "''")
        query(
            "UPDATE mofs_source_data.imports SET imported_at='"
            + stamp
            + "'::timestamptz WHERE source='core2019_topology'"
        )
    done(
        "source_imports",
        compare_cache("source_imports", "mofs_source_data.imports", ["source"]),
    )
    for table in [
        "mofs_recovered.imports",
        "mofs_release.build_info",
        "mofs_clean.build_info",
        "mofs_context.build_info",
        "mofs_quality.build_info",
        "mofs_links.build_info",
    ]:
        name = "build_metadata_" + table.replace(".", "_")
        cols = columns(table)
        copy(table, cols, ([r[k] for k in cols] for r in supplement(name)), name)
        done(name, compare(table))


if __name__ == "__main__":
    import sys

    for step in sys.argv[1:]:
        if step not in {"provenance", "manifests"}:
            raise ValueError("Unknown metadata step")
        globals()[step]()
