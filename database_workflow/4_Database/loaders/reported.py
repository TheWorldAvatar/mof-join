"""Load reported source rows and interpreted subjects without filtering by links."""

import hashlib
import sys
import zipfile
from collections import defaultdict
from pathlib import Path

BASE = Path(__file__).resolve().parents[2]
sys.path[:0] = [
    str(BASE / "4_Database"),
    str(BASE / "1_Extraction"),
    str(BASE / "2_Interpretation"),
]
from adapters.validation import events
from interpretation.datasets.park.rules import procedure as park
from interpretation.normalization import compact
from interpretation.reported import as_object, typed_row  # noqa: F401
from support.postgres import text_value


def copy_blocks(table, rows):
    """Stream PostgreSQL COPY text in bounded batches, preserving nulls and JSON."""
    yield f"COPY {table} FROM STDIN;\n".encode()
    buffer = bytearray()
    for row in rows:
        cells = [compact(x) if isinstance(x, (dict, list)) else x for x in row]
        buffer.extend(("\t".join(text_value(x) for x in cells) + "\n").encode())
        if len(buffer) >= 1024 * 1024:
            yield bytes(buffer)
            buffer.clear()
    if buffer:
        yield bytes(buffer)
    yield b"\\.\n"


def load_source(pg, path, manifest, output, decisions):
    """Load every extracted row and check its count before committing a source."""
    dataset = manifest["dataset"]
    if not dataset.replace("_", "").isalnum():
        raise ValueError("Invalid dataset ID")
    tables, typed, seen = {}, defaultdict(list), {}
    count = 0

    def records():
        nonlocal count
        for event in events(path):
            if event["kind"] == "table":
                tables[event["table_id"]] = event
            if event["kind"] != "record":
                continue
            count += 1
            found = typed_row(
                dataset, event, tables[event["table_id"]], seen, decisions
            )
            if found:
                typed[found[0]].append(found[1])
            yield (
                dataset,
                event["record_id"],
                event["table_id"],
                event["ordinal"],
                event["locator"],
                event["payload"],
                event["content_sha256"],
                event["blank"],
            )

    def blocks():
        yield b"BEGIN; SET LOCAL synchronous_commit=off;\n"
        yield (
            f"CREATE TABLE mofs_reported.rows_{dataset} PARTITION OF "
            f"mofs_reported.rows FOR VALUES IN ('{dataset}');\n"
        ).encode()
        yield b"""CREATE TEMP TABLE source_stage (
            dataset text,row_id text,table_id text,ordinal bigint,locator text,
            payload jsonb,content_sha256 text,blank boolean) ON COMMIT DROP;
        """
        yield from copy_blocks("source_stage", records())
        if count != manifest["counts"]["records"]:
            raise ValueError(f"Source row count mismatch: {dataset}")
        yield from copy_blocks(
            "mofs_reported.tables",
            (
                (
                    tid,
                    dataset,
                    t["artifact"],
                    t["locator"],
                    t.get("headers"),
                    t.get("role"),
                )
                for tid, t in tables.items()
            ),
        )
        # Reuse a legacy payload only when its source position and content hash
        # agree. The new row still has its own source-version identity.
        yield b"""ANALYZE source_stage;
        INSERT INTO mofs_reported.rows
        SELECT s.dataset,s.row_id,s.table_id,s.ordinal,s.locator,
               CASE WHEN old.id IS NULL THEN s.payload END,
               s.content_sha256,s.blank,old.id
        FROM source_stage s JOIN mofs_reported.tables t USING(table_id)
        LEFT JOIN LATERAL (
            SELECT r.id FROM mofs.records r JOIN mofs.source_tables b ON b.id=r.table_id
            WHERE b.source=s.dataset AND b.locator=t.locator
              AND r.ordinal=s.ordinal AND r.content_sha256=s.content_sha256
            ORDER BY r.id LIMIT 1
        ) old ON true;
        """
        for table, rows in typed.items():
            yield from copy_blocks("mofs_reported." + table, rows)
        yield from copy_blocks("mofs_reported.sources", [(dataset, manifest)])
        yield b"COMMIT;\n"

    pg.stream(blocks(), output / (dataset + ".log"))
    return {"rows": count, "typed": {key: len(value) for key, value in typed.items()}}


def load_csd_models(pg, source_root, output):
    """Retain deposited CIFs, including disorder; do not manufacture ordered models."""
    from adapters.config import sha256

    source_manifest = pg.rows(
        "SELECT manifest FROM mofs_reported.sources WHERE dataset='csd'"
    )[0]["manifest"]
    expected = {Path(a["file"]).name: a["sha256"] for a in source_manifest["artifacts"]}

    def records():
        for archive in sorted((source_root / "csd").glob("entries-*.zip")):
            if sha256(archive) != expected.get(archive.name):
                raise ValueError("CSD archive changed: " + str(archive))
            with zipfile.ZipFile(archive) as handle:
                for member in handle.namelist():
                    if member.endswith(".cif"):
                        data = handle.read(member)
                        yield (
                            Path(member).stem,
                            str(archive.relative_to(source_root)),
                            member,
                            hashlib.sha256(data).hexdigest(),
                            data.decode("utf-8"),
                        )

    def blocks():
        yield b"BEGIN; TRUNCATE mofs_reported.csd_models;\n"
        yield from copy_blocks("mofs_reported.csd_models", records())
        yield b"COMMIT;\n"

    pg.stream(blocks(), output / "csd_models.log")


def refresh_park(pg, output):
    """Reapply procedure interpretation to retained rows, including on resume.

    Source rows and identities stay unchanged. A recognized temperature spelling
    must affect the typed query interface even when extraction is reused.
    """
    rows = pg.rows(
        "SELECT row_id,payload FROM mofs_reported.record_values "
        "WHERE dataset='park' ORDER BY ordinal"
    )
    seen = {}

    def blocks():
        yield b"BEGIN; TRUNCATE mofs_reported.park;\n"
        yield from copy_blocks(
            "mofs_reported.park",
            (park(row["payload"], row["row_id"], seen) for row in rows),
        )
        yield b"COMMIT;\n"

    pg.stream(blocks(), output / "park_interpretation.log")
