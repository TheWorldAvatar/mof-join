"""Restore provider records and entry labels from source inputs and link addresses."""

import csv
import hashlib
import io
import json
import sys
import zipfile
from pathlib import Path

from replay_runtime import CACHE, CODE, cached, copy, query, source_path
from restore_parts import columns, compare_cache, completed, done


def core_records():
    """Join CoRE source metadata to the cached archive-member addresses."""
    if completed("compound_core_records"):
        return
    artifacts = json.loads((CACHE / "network/datasets.json").read_text())["core2025"][
        "artifacts"
    ]
    archive = next(
        (
            source_path(a["file"])
            for a in artifacts
            if "CSD-modified" in a["file"] and a["file"].endswith(".zip")
        )
    )
    sys.path.insert(0, str(CODE / "2_Interpretation"))
    from interpretation.reconstruction.workbooks import xlsx_rows

    lookup = {}
    with zipfile.ZipFile(archive) as z:
        lookup["csd/CR"] = {
            r["coreid"]: r
            for r in csv.DictReader(
                io.StringIO(
                    z.read(
                        next((n for n in z.namelist() if n.endswith(".csv")))
                    ).decode("utf-8-sig")
                )
            )
        }
        lookup["csd/NCR"] = {
            r["refcode"]: r
            for r in xlsx_rows(
                z.read(next((n for n in z.namelist() if n.endswith(".xlsx"))))
            )
        }
    for scope, filename in [
        ("si/CR", "CR_meta_data_SI.json"),
        ("si/NCR", "NCR_meta_data_SI.json"),
    ]:
        path = next(
            (
                source_path(a["file"])
                for a in artifacts
                if Path(a["file"]).name == filename
            )
        )
        lookup[scope] = json.loads(path.read_text())
    binds = [
        json.loads(s)
        for s in query(
            (
                "SELECT row_to_json(q) FROM(SELECT b.*,l.locator scope "
                "FROM trial.base_bindings b JOIN trial.legacy_tables l "
                "ON l.id=b.table_id WHERE l.source='core2025')q"
            )
        ).splitlines()
    ]
    cols = columns("mofs.records")

    def rows():
        for r in binds:
            raw = json.dumps(
                lookup[r["scope"]].get(Path(r["locator"]).stem),
                sort_keys=True,
                separators=(",", ":"),
                ensure_ascii=False,
            )
            if hashlib.sha256(raw.encode()).hexdigest() != r["content_sha256"]:
                raise ValueError(("Compound source mismatch", r["id"]))
            r["payload_json"] = raw
            yield [r[k] for k in cols]

    copy("mofs.records", cols, rows(), "restore_core_records")
    done("compound_core_records", {"rows": len(binds), "all_source_hashes_match": True})


def links():
    """Rebuild source-record attachments using their recorded linking rules."""
    if completed("record_links"):
        return
    evidence = dict(
        arc="table_specific_ARC_name_mapping",
        park="individual_extraction_record",
        ws24="source_name_candidate",
        core2025="exact_archive_member_to_provider_metadata_key",
    )

    def rows():
        for r in cached("record_links"):
            candidates = set(evidence.values()) | {
                "provider_native_identifier",
                "exact_provider_filename_optional_cif_suffix_v1",
            }
            e = next(
                (
                    value
                    for value in candidates
                    if hashlib.sha256(value.encode()).hexdigest()
                    == r["evidence_sha256"]
                ),
                None,
            )
            if e is None:
                raise ValueError(("Unknown linking recipe", r["record_id"]))
            if hashlib.sha256(e.encode()).hexdigest() != r["evidence_sha256"]:
                raise ValueError(("Unknown linking recipe", r["record_id"]))
            yield (r["record_id"], r["entity_id"], r["source_table_id"], e)

    copy(
        "mofs.record_links",
        columns("mofs.record_links"),
        rows(),
        "restore_record_links",
    )
    done(
        "record_links",
        compare_cache("record_links", "mofs.record_links", ["record_id"]),
    )


def entries():
    """Recover source entry labels and primary-record identities."""
    if completed("entries"):
        return
    query(
        (
            "CREATE OR REPLACE FUNCTION trial.name(x text) RETURNS "
            "text LANGUAGE SQL IMMUTABLE AS $$ SELECT "
            "NULLIF(regexp_replace(btrim(x),'\\.cif$','','i'),'') $$"
        )
    )
    query(
        (
            "CREATE UNLOGGED TABLE IF NOT EXISTS "
            "trial.entry_bindings(entity_id text,source "
            "text,native_key text,entity_type text,scope text)"
        )
    )
    cols = ["entity_id", "source", "native_key", "entity_type", "scope"]
    copy(
        "trial.entry_bindings",
        cols,
        ([r[k] for k in cols] for r in cached("entries")),
        "entry_bindings",
    )
    query(
        (
            "SET work_mem='128MB'; SET "
            "max_parallel_workers_per_gather=2;\n CREATE UNLOGGED "
            "TABLE trial.entry_counts AS SELECT entity_id,count(*) "
            "record_count FROM mofs.record_links GROUP BY "
            "entity_id;\n CREATE UNLOGGED TABLE trial.entry_names "
            "AS\n SELECT e.entity_id,min(CASE e.source\n WHEN 'qmof' "
            "THEN coalesce(trial.name(coalesce(p->>'name',p->>'qmof_"
            "id','record:'||r.id)),'record:'||r.id)\n WHEN 'mofxdb' "
            "THEN coalesce(trial.name(p->>'name'),'record:'||r.id)\n "
            "WHEN 'nist' THEN "
            "coalesce(trial.name(p#>>'{adsorbent,name}'),'record:'||"
            "r.id)\n WHEN 'park' THEN "
            "coalesce(trial.name(coalesce(p->>'name',p->>'symbol','r"
            "ecord:'||r.id)),'record:'||r.id)\n WHEN 'core2025' THEN "
            "CASE WHEN lower(btrim(coalesce(p->>'name',p#>>'{id,comm"
            "on_name}','None'))) IN "
            "('none','nan','-','n/a','','unknown') THEN "
            "e.native_key ELSE "
            "coalesce(p->>'name',p#>>'{id,common_name}') END\n END) "
            "display_name\n FROM trial.entry_bindings e JOIN "
            "mofs.record_links l USING(entity_id) JOIN mofs.records "
            "r ON r.id=l.record_id\n CROSS JOIN LATERAL (SELECT "
            "r.payload_json::jsonb p)parsed\n WHERE e.source IN "
            "('qmof','mofxdb','nist','park','core2025') GROUP BY "
            "e.entity_id;\n INSERT INTO mofs.entries SELECT "
            "e.entity_id,e.source,e.native_key,coalesce(n.display_na"
            "me,e.native_key),e.entity_type,e.scope,c.record_count\n "
            "FROM trial.entry_bindings e JOIN trial.entry_counts c "
            "USING(entity_id) LEFT JOIN trial.entry_names n "
            "USING(entity_id);"
        )
    )
    done("entry_labels", {"status": "loaded"})


if __name__ == "__main__":
    for step in sys.argv[1:]:
        if step not in {"core_records", "links", "entries"}:
            raise SystemExit("Unknown step")
        globals()[step]()
