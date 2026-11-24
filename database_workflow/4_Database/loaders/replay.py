"""Load a verified release connection network without interpretation or matching."""

import json
from pathlib import Path

from interpretation.bundles import digest, read_rows, save
from reconstruction.replay_contract import RULES
from reconstruction.restore import assert_empty, restore
from reconstruction.saved_identity import finalize
from support.project import BASE, artifacts, check_inputs
from validation.release import validate

from loaders.reported import copy_blocks


def verify(network, rehearsal=False):
    """Reject partial networks, missing evidence and incompatible saved bases."""
    manifest = json.loads((network / "manifest.json").read_text())
    if (
        manifest.get("kind") != "release_connection_network"
        or manifest.get("status") != "complete"
    ):
        raise ValueError("Expected a completed release connection network")
    if manifest.get("rehearsal") != rehearsal:
        raise ValueError("A rehearsal bundle cannot be loaded as a complete release")
    if manifest["frozen_base"]["artifacts"] != artifacts():
        raise ValueError("Saved base inventory differs")
    if set(manifest["frozen_base"]["rules"]) != set(RULES):
        raise ValueError("Incomplete replay rule inventory")
    if not manifest["frozen_base"]["relationship_audit"].get("passed"):
        raise ValueError("Saved relationship evidence has not passed validation")
    check_inputs()
    for file, expected in manifest["frozen_base"]["rules"].items():
        path = (BASE / file).resolve()
        if not path.is_relative_to(BASE) or digest(path) != expected:
            raise ValueError("Saved rule or reviewed evidence changed: " + file)
    interpretation = Path(manifest["interpretation"]["directory"])
    if (
        digest(interpretation / "manifest.json")
        != manifest["interpretation"]["manifest_sha256"]
    ):
        raise ValueError("Interpretation changed after network assembly")
    interpreted = json.loads((interpretation / "manifest.json").read_text())
    expected_sources = {
        "arc",
        "bio",
        "boyd",
        "core2019",
        "core2025",
        "csd",
        "mofsimplify",
        "mofxdb",
        "nist",
        "park",
        "qmof",
        "synmof",
        "ws24",
    }
    if not rehearsal and set(interpreted["sources"]) != expected_sources:
        raise ValueError("Full replay requires all thirteen sources")
    if interpreted["status"] != "complete" or interpreted["rehearsal"] != rehearsal:
        raise ValueError("Incompatible interpretation bundle")

    def check_file(root, item):
        path = (root / item["file"]).resolve()
        if not path.is_relative_to(root.resolve()) or digest(path) != item["sha256"]:
            raise ValueError("Changed or unsafe stage file: " + item["file"])

    for key in ("reference_links", "framework_corrections"):
        check_file(network, manifest[key])
    for dataset, source in interpreted["sources"].items():
        if dataset != source["dataset"] or not dataset.replace("_", "").isalnum():
            raise ValueError("Invalid source identity")
        for item in [source["records"], source["tables"], *source["typed"].values()]:
            check_file(interpretation / dataset, item)
    if "csd_models" in interpreted:
        check_file(interpretation, interpreted["csd_models"])
    return manifest, interpretation, interpreted


def load_source(pg, root, source, output):
    """Store already interpreted rows; reuse base payloads only on exact matches."""
    dataset = source["dataset"]
    if not dataset.replace("_", "").isalnum():
        raise ValueError("Unsafe dataset identifier")
    manifest = dict(source["original_manifest"])
    if source["rehearsal"]:
        manifest["rehearsal"] = True
        manifest["counts"] = dict(manifest["counts"], records=source["records"]["rows"])

    def blocks():
        yield b"BEGIN; SET LOCAL synchronous_commit=off;\n"
        yield (
            f"CREATE TABLE mofs_reported.rows_{dataset} PARTITION OF "
            f"mofs_reported.rows FOR VALUES IN ('{dataset}');\n"
        ).encode()
        yield b"""CREATE TEMP TABLE source_stage (
            dataset text,row_id text,table_id text,ordinal bigint,locator text,
            payload jsonb,content_sha256 text,blank boolean) ON COMMIT DROP;\n"""
        yield from copy_blocks("source_stage", read_rows(root, source["records"]))
        yield from copy_blocks(
            "mofs_reported.tables", read_rows(root, source["tables"])
        )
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
        ) old ON true;\n"""
        for table, item in source["typed"].items():
            if table not in {
                "park",
                "synmof",
                "nist_curves",
                "csd",
                "bio_labels",
                "arc_membership",
            }:
                raise ValueError("Unexpected typed table")
            yield from copy_blocks("mofs_reported." + table, read_rows(root, item))
        yield from copy_blocks("mofs_reported.sources", [(dataset, manifest)])
        yield b"COMMIT;\n"

    return pg.stream(blocks(), output / (dataset + ".log"))


def load_additions(pg, network, manifest, interpretation, interpreted, output):
    """Load prepared source data and links, then expose the release views."""
    if pg.query("SELECT to_regnamespace('mofs_reported') IS NULL") != "t":
        raise ValueError("Target already has reported data; no data were replaced")
    pg.query((BASE / "4_Database/schema/retained_schema.sql").read_text())
    pg.query(
        "CREATE INDEX IF NOT EXISTS records_source_position "
        "ON mofs.records(table_id,ordinal)"
    )
    pg.query(
        "CREATE INDEX IF NOT EXISTS source_tables_source_locator "
        "ON mofs.source_tables(source,locator)"
    )
    for dataset, source in interpreted["sources"].items():
        load_source(pg, interpretation / dataset, source, output)
    corrections = list(read_rows(network, manifest["framework_corrections"]))
    for row in corrections:
        name = row["evidence"]["name"].replace("'", "''")
        actual = pg.rows(f"""SELECT a.mof_id FROM mofs.entries e
            JOIN mofs.accepted_entries a USING(entity_id)
            WHERE e.source='arc' AND e.native_key='{name}'""")
        if {r["mof_id"] for r in actual} != {row["legacy_mof_id"]}:
            raise ValueError("Reviewed ARC numerical binding changed: " + name)

    def blocks():
        yield b"BEGIN;\n"
        if "csd_models" in interpreted:
            yield from copy_blocks(
                "mofs_reported.csd_models",
                read_rows(interpretation, interpreted["csd_models"]),
            )
        yield from copy_blocks(
            "mofs_reported.links", read_rows(network, manifest["reference_links"])
        )
        yield from copy_blocks(
            "mofs_release.framework_corrections",
            (
                [r["legacy_mof_id"], r["framework_id"], r["relation"], r["evidence"]]
                for r in corrections
            ),
        )
        yield b"COMMIT;\n"

    pg.stream(blocks(), output / "connections.log")
    pg.query((BASE / "4_Database/schema/retained_views.sql").read_text())
    metadata = dict(
        release="20261116-retained-records-v1",
        retention_requires_structure=False,
        code_sha256={"4_Database/loaders/replay.py": digest(Path(__file__))},
    )
    pg.stream(
        copy_blocks("mofs_release.build_info", [("release_metadata", metadata)]),
        output / "metadata.log",
    )


def run(pg, network, output, rehearsal=False):
    """Restore the frozen base, then load only the network's prepared additions.

    Rehearsal requires a separately prepared, explicitly incomplete fixture base.
    It never claims full-release validation or full-database equivalence.
    """
    manifest, interpretation, interpreted = verify(network, rehearsal)
    output.mkdir(parents=True, exist_ok=False)
    try:
        if not rehearsal:
            assert_empty(pg)
            restore(pg, output / "accepted_base")
        load_additions(pg, network, manifest, interpretation, interpreted, output)
        result = dict(
            status="complete",
            rehearsal=rehearsal,
            calculations=manifest["calculations"],
            network_sha256=digest(network / "manifest.json"),
        )
        if not rehearsal:
            result["framework_projection"] = finalize(
                pg, output / "framework_projection"
            )
            result["validation"] = validate(pg)
            if not all(result["validation"]["checks"].values()):
                raise ValueError("Replayed release validation failed")
        save(output / "manifest.json", result)
        return result
    except BaseException as error:
        save(output / "FAILED.json", {"error": str(error)})
        raise


def main(argv=None):
    """Load a completed full replay bundle into an empty PostgreSQL target."""
    import argparse

    from support.connection import connection_options
    from support.postgres import Postgres

    parser = argparse.ArgumentParser(description=__doc__)
    connection_options(parser)
    parser.add_argument("--input", type=Path, required=True)
    args = parser.parse_args(argv)
    print(json.dumps(run(Postgres(args), args.input, args.reports), indent=2))
    return 0
