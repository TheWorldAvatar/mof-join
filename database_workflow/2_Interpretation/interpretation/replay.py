"""Materialize reported records and typed subjects for calculation-free replay."""

import gzip
import hashlib
import json
import zipfile
from collections import Counter, defaultdict
from pathlib import Path

from interpretation.bundles import digest, read_rows, save, write_rows
from interpretation.reported import typed_row

COLUMNS = {
    "park": [
        "row_id",
        "product_id",
        "paper_doi",
        "product_label",
        "temperature_k",
        "metals",
        "flags",
        "duplicate_of",
    ],
    "synmof": [
        "row_id",
        "filename",
        "variant",
        "refcode",
        "temperature_c",
        "time_h",
        "yield_percent",
        "assessment",
    ],
    "nist_curves": [
        "row_id",
        "isotherm_id",
        "adsorbent_key",
        "adsorbent_name",
        "paper_doi",
        "category",
        "temperature_k",
        "pressure_unit",
        "adsorption_unit",
        "gases",
        "point_count",
    ],
    "csd": [
        "refcode",
        "row_id",
        "formula",
        "has_disorder",
        "has_3d_structure",
        "paper_doi",
        "synonyms",
        "metals",
    ],
    "bio_labels": ["row_id", "refcode", "label", "interpretation"],
    "arc_membership": [
        "row_id",
        "structure_key",
        "provider_selected",
        "provider_subdatabase",
    ],
}


def prepare_source(path, manifest, output, decisions, limit=0):
    """Interpret verified events; an optional subject limit marks a sample."""
    output.mkdir(parents=True, exist_ok=False)
    dataset = manifest["dataset"]
    tables, selected, typed, seen = {}, Counter(), defaultdict(list), {}
    scanned = 0
    if digest(path) != manifest["event_file_sha256"]:
        raise ValueError("Extraction changed: " + dataset)

    def records():
        nonlocal scanned
        with gzip.open(path, "rt", encoding="utf-8") as stream:
            for line in stream:
                event = json.loads(line)
                if event["kind"] == "table":
                    tables[event["table_id"]] = event
                if event["kind"] != "record":
                    continue
                scanned += 1
                tid = event["table_id"]
                found = typed_row(dataset, event, tables[tid], seen, decisions)
                keep_typed = found and len(typed[found[0]]) < limit
                if limit and sum(selected.values()) >= limit and not keep_typed:
                    continue
                selected[tid] += 1
                if found:
                    typed[found[0]].append(found[1])
                yield [
                    dataset,
                    event["record_id"],
                    tid,
                    event["ordinal"],
                    event["locator"],
                    event["payload"],
                    event["content_sha256"],
                    event["blank"],
                ]

    record_file = write_rows(output / "records.jsonl.gz", records())
    if (
        scanned != manifest["counts"]["records"]
        or digest(path) != manifest["event_file_sha256"]
    ):
        raise ValueError("Extraction count/hash changed: " + dataset)
    table_file = write_rows(
        output / "tables.jsonl.gz",
        (
            [tid, dataset, t["artifact"], t["locator"], t.get("headers"), t.get("role")]
            for tid, t in tables.items()
        ),
    )
    typed_files = {
        key: write_rows(output / (key + ".jsonl.gz"), rows)
        for key, rows in typed.items()
    }
    result = dict(
        status="complete",
        dataset=dataset,
        original_manifest=manifest,
        records=record_file,
        tables=table_file,
        typed=typed_files,
        rehearsal=bool(limit),
        scanned_records=scanned,
    )
    save(output / "manifest.json", result)
    return result


def models(source_root, expected, references=None):
    """Retain deposited CIF bytes; no parsing, repair or geometry calculation."""
    for archive in sorted((source_root / "csd").glob("entries-*.zip")):
        if digest(archive) != expected.get(archive.name):
            raise ValueError("CSD archive changed: " + str(archive))
        with zipfile.ZipFile(archive) as handle:
            for name in handle.namelist():
                ref = Path(name).stem
                if not name.endswith(".cif") or (
                    references is not None and ref not in references
                ):
                    continue
                data = handle.read(name)
                yield [
                    ref,
                    str(archive.relative_to(source_root)),
                    name,
                    hashlib.sha256(data).hexdigest(),
                    data.decode("utf-8"),
                ]


def prepare(sources, output, decisions, source_root, limit=0):
    """Create a stage-2 bundle retaining all unlinked reported data by default."""
    output.mkdir(parents=True, exist_ok=False)
    result = dict(
        status="running",
        kind="release_interpretation",
        sources={},
        rehearsal=bool(limit),
        limit_per_subject=limit,
        normalized_properties="reused from separately verified accepted base",
    )
    for path, manifest in sources:
        dataset = manifest["dataset"]
        result["sources"][dataset] = prepare_source(
            path, manifest, output / dataset, decisions, limit
        )
    if "csd" in result["sources"]:
        csd = result["sources"]["csd"]
        refs = {r[0] for r in read_rows(output / "csd", csd["typed"]["csd"])}
        expected = {
            Path(a["file"]).name: a["sha256"]
            for a in csd["original_manifest"]["artifacts"]
        }
        result["csd_models"] = write_rows(
            output / "csd_models.jsonl.gz", models(source_root, expected, refs)
        )
        if result["csd_models"]["rows"] != len(refs):
            raise ValueError("CSD model/reference coverage differs")
    result["status"] = "complete"
    save(output / "manifest.json", result)
    return result
