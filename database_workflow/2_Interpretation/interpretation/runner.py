"""Apply required field meanings and optional enrichment to verified source records."""

import collections
import gzip
import hashlib
import json
from pathlib import Path

from interpretation.common import canonical, decode, file_hash
from interpretation.evidence import Evidence
from interpretation.registry import resolve
from interpretation.structures import claims


def verify_input(directory):
    """Check a complete extraction manifest and its event-file checksum."""
    manifest_path = directory / "manifest.json"
    manifest = json.loads(manifest_path.read_text())
    if manifest.get("status") != "complete" or manifest.get("schema_version") != 1:
        raise ValueError("Input must be a completed version-1 extraction")
    if manifest.get("audit_only"):
        raise ValueError("Audit-only extraction has no records to interpret")
    path = directory / "records.jsonl.gz"
    stat = path.stat()
    if file_hash(path) != manifest.get("event_file_sha256"):
        raise ValueError("Extraction event checksum mismatch")
    return manifest, path, stat, file_hash(manifest_path)


def verified_record(event, table):
    """Check the row's source position and content hash before interpreting it."""
    if event["ordinal"] != table["seen_rows"] + 1:
        raise ValueError("Extraction row ordinals are not consecutive")
    header = canonical(table["headers"]).encode()
    payload = canonical(event["payload"]).encode()
    expected = hashlib.sha256(header + b"\0" + payload).hexdigest()
    if expected != event["content_sha256"]:
        raise ValueError("Extraction record content hash mismatch")
    identity = [event["table_id"], event["ordinal"], event["locator"]]
    if hashlib.sha256(canonical(identity).encode()).hexdigest() != event["record_id"]:
        raise ValueError("Extraction record ID mismatch")
    table["seen_rows"] += 1
    fields, available, issues = decode(event["payload"], table["headers"])
    return fields, available, issues


def interpret_record(event, table, adapter, rule_id):
    """Attach source evidence and field coverage to a source adapter's assertions."""
    fields, available, issues = verified_record(event, table)
    output = adapter.interpret(fields, dict(table, record_locator=event["locator"]))
    interpreted = set(output["recognized_fields"])
    partial = set(output["partially_interpreted_fields"])
    output.update(
        schema_version=1,
        kind="interpreted_record",
        dataset=event["dataset"],
        version=event["version"],
        record_id=event["record_id"],
        rule_id=rule_id,
        source={
            "table_id": event["table_id"],
            "artifact": table["artifact"],
            "table_locator": table["locator"],
            "record_locator": event["locator"],
            "content_sha256": event["content_sha256"],
        },
        unmapped_fields=[key for key in available if key not in interpreted | partial],
        raw_source=dict(
            headers=table["headers"], payload=event["payload"], ordinal=event["ordinal"]
        ),
    )
    output["issues"].extend(issues)
    for collection in ("identifiers", "observations", "relationships", "labels"):
        for assertion in output[collection]:
            assertion["rule_id"] = rule_id
            assertion["source_record_id"] = event["record_id"]
    return output


def stream_events(source, target, manifest, adapter, rule_id, evidence=None):
    """Write interpreted records and structure references, retaining source identity.

    Table counts and row hashes are checked during streaming. Source warnings are
    carried forward. Unrecognized event formats fail explicitly; no database or
    material identity is created here.
    """
    tables, seen_tables = {}, set()
    counts = collections.Counter()
    statuses = collections.Counter()
    unmapped = collections.Counter()
    issues = collections.Counter()
    partial_fields = collections.Counter()
    with gzip.open(source, "rt", encoding="utf-8") as inp:
        with gzip.open(target, "wt", encoding="utf-8", compresslevel=1) as out:
            for line in inp:
                event = json.loads(line)
                if (
                    event.get("schema_version") != 1
                    or event.get("dataset") != manifest["dataset"]
                    or event.get("version") != manifest["version"]
                ):
                    raise ValueError("Extraction event identity/schema mismatch")
                kind = event["kind"]
                result = None
                if kind == "table":
                    if event["table_id"] in seen_tables:
                        raise ValueError("Duplicate table ID")
                    seen_tables.add(event["table_id"])
                    tables[event["table_id"]] = dict(event, seen_rows=0)
                elif kind == "record":
                    table = tables[event["table_id"]]
                    result = interpret_record(event, table, adapter, rule_id)
                    if evidence:
                        evidence.apply(result, event)
                        for item in result["relationships"]:
                            item["rule_id"] = rule_id
                    counts["records"] += 1
                    unmapped.update(result["unmapped_fields"])
                    issues.update(result["issues"])
                    partial_fields.update(result["partially_interpreted_fields"])
                    for name in (
                        "identifiers",
                        "observations",
                        "relationships",
                        "labels",
                    ):
                        counts[name] += len(result[name])
                    counts["records_with_assertions"] += bool(
                        result["identifiers"]
                        or result["observations"]
                        or result["relationships"]
                        or result["labels"]
                    )
                    counts["records_with_unmapped_fields"] += bool(
                        result["unmapped_fields"]
                    )
                    statuses.update(item["status"] for item in result["observations"])
                elif kind == "table_end":
                    table = tables.pop(event["table_id"])
                    if event["row_count"] != table["seen_rows"]:
                        raise ValueError("Extraction table row count mismatch")
                elif kind == "structure":
                    result = dict(event, kind="structure_reference")
                    result["identifiers"] = claims(event, adapter)
                    for claim in result["identifiers"]:
                        claim["rule_id"] = rule_id
                    counts["structure_references"] += 1
                elif kind == "issue":
                    result = dict(event, kind="source_issue")
                    counts["source_issues"] += 1
                elif kind not in ("artifact", "file"):
                    raise ValueError("Unsupported extraction event: " + kind)
                if result is not None:
                    out.write(canonical(result) + "\n")
    if tables:
        raise ValueError("Extraction contains unfinished tables")
    if counts["records"] != manifest["counts"].get("records", 0):
        raise ValueError("Extraction record count differs from manifest")
    if len(seen_tables) != len(manifest["tables"]):
        raise ValueError("Extraction table count differs from manifest")
    expected_structures = manifest["counts"].get("structure_bytes_indexed", 0)
    if counts["structure_references"] != expected_structures:
        raise ValueError("Extraction structure count differs from manifest")
    return dict(
        counts=dict(counts),
        observation_statuses=dict(statuses),
        unmapped_fields=dict(unmapped),
        partially_interpreted_fields=dict(partial_fields),
        interpretation_issues=dict(issues),
    )


def run(
    input_directory,
    output_directory,
    requested="auto",
    evidence_path=None,
    mapping_path=None,
    enrichment=True,
):
    """Interpret one dataset into a new directory with versioned rule provenance.

    Input hashes are verified before output creation. Later failures leave a
    FAILED.json file and partial output. The extraction inputs remain unchanged.
    """
    source_directory = Path(input_directory).resolve()
    destination = Path(output_directory).resolve()
    if destination.exists():
        raise ValueError("Choose a new interpretation output directory")
    manifest, source, before, input_sha = verify_input(source_directory)
    key, adapter = resolve(manifest["dataset"], requested, mapping_path, enrichment)
    if evidence_path and not adapter.enrichment:
        raise ValueError("Publication evidence requires enrichment to be enabled")
    mapping = adapter.mapping
    mapping_info = (
        dict(path=str(mapping.path), sha256=mapping.sha256, version=mapping.version)
        if mapping
        else None
    )
    evidence = Evidence(Path(evidence_path) if evidence_path else None, manifest)
    rule_id = f"{key}:{adapter.VERSION}"
    stage = Path(__file__).resolve().parents[1]
    code = {
        str(path.relative_to(stage)): file_hash(path)
        for path in sorted(stage.rglob("*.py"))
    }
    destination.mkdir(parents=True)
    partial = destination / "interpreted.jsonl.gz.partial"
    try:
        summary = stream_events(source, partial, manifest, adapter, rule_id, evidence)
        summary["publication_evidence"] = evidence.finish()
        if evidence_path and file_hash(Path(evidence_path)) != evidence.sha256:
            raise ValueError("Publication evidence changed during interpretation")
        if mapping and file_hash(mapping.path) != mapping.sha256:
            raise ValueError("Field mapping changed during interpretation")
        after = source.stat()
        if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
            raise ValueError("Input changed during interpretation")
        if any(file_hash(stage / path) != sha for path, sha in code.items()):
            raise ValueError("Interpretation code changed during the run")
        final = destination / "interpreted.jsonl.gz"
        partial.rename(final)
        result = dict(
            schema_version=1,
            status="complete",
            dataset=manifest["dataset"],
            version=manifest["version"],
            adapter=key,
            rule_id=rule_id,
            field_mapping=mapping_info,
            enrichment_enabled=adapter.enrichment,
            field_definitions_available=mapping is not None,
            input_directory=str(source_directory),
            input_manifest_sha256=input_sha,
            input_event_sha256=manifest["event_file_sha256"],
            code_sha256=code,
            output_sha256=file_hash(final),
            scope="Source interpretation only; no matches, merges or admissions",
            **summary,
        )
        (destination / "manifest.json").write_text(json.dumps(result, indent=2) + "\n")
        return result
    except Exception as error:
        (destination / "FAILED.json").write_text(json.dumps({"error": str(error)}))
        raise
