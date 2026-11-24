"""Freeze completed relationship evidence, then install it without recomputation.

The freezer adapts the saved source-relationship and ARC/Boyd campaigns. It does
not discover new candidates. PostgreSQL reconstruction only needs its JSONL.gz
output, not the diagnostic SQLite checkpoints or scientific Python packages.
"""

import argparse
import gzip
import hashlib
import json
import sqlite3
import sys
import zlib
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from support.project import BASE, check_inputs, digest, load, local_path, write_json

sys.path.insert(0, str(BASE / "3_Analysis_and_Linking"))
from linking.decisions import SUPPORTED, classify, maximum_pass  # noqa: F401
from linking.evidence import bundle_rows, canonical

ARTIFACT = "4_Database/inputs/evidence/source_relationships.jsonl.gz"
CONFIG = "4_Database/reconstruction/reference/relationships.json"
REVISION = "20261103-relationships-v1"


def ro(path):
    return sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True)


def freeze(checks_path, arc_path, pg, output):
    """Read completed checkpoints and bind every endpoint to this exact release."""
    if output.exists():
        raise ValueError("Evidence output exists; choose a new path")
    c, arc = ro(checks_path), ro(arc_path)
    if c.execute(
        (
            "SELECT count(*) FROM proposal_pairs p LEFT JOIN results r "
            "USING(left_id,right_id) WHERE r.left_id IS NULL"
        )
    ).fetchone()[0]:
        raise ValueError("Source comparison campaign is incomplete")
    if arc.execute(
        (
            "SELECT count(*) FROM tasks WHERE status NOT IN "
            "('done','no_full_composition_candidate')"
        )
    ).fetchone()[0]:
        raise ValueError("ARC comparison campaign is incomplete")
    meta = dict(c.execute("SELECT key,value FROM meta"))
    previous = {
        tuple(sorted((a, b)))
        for a, b, _ in json.loads(
            zlib.decompress(meta["prior_material_relationships_zlib"])
        )
    }
    model_map = {rid: mid for rid, mid in c.execute("SELECT id,mof_id FROM models")}
    proposals = {
        pid: json.loads(ev)
        for pid, ev in c.execute("SELECT id,evidence FROM proposals")
    }
    assertions = []

    def add(
        campaign,
        key,
        left,
        right,
        relation,
        qualification,
        evidence,
        source,
        arc_result=False,
        direction="symmetric",
    ):
        relation, status = classify(relation, evidence, arc_result)
        row = dict(
            campaign_id=campaign,
            proposal_key=str(key),
            left_representation=left,
            right_representation=right,
            relation=relation,
            status=status,
            direction=direction,
            qualification=qualification,
            evidence={"source": source, "comparison": evidence},
        )
        row["assertion_id"] = hashlib.sha256(canonical(row).encode()).hexdigest()
        assertions.append(row)

    for pid, left, right, relation, qualification, raw in c.execute(
        (
            "SELECT * FROM relationship_ledger ORDER BY "
            "proposal_id,left_id,right_id,relation"
        )
    ):
        add(
            "source-relationships-20261102",
            pid,
            left,
            right,
            relation,
            qualification,
            json.loads(raw),
            proposals[pid],
        )
    for pid, relation, qualification, raw in c.execute(
        "SELECT * FROM provider_relationships ORDER BY proposal_id"
    ):
        p = json.loads(raw)
        if relation == "provider_calculation_input_output":
            if len(p["exact_left"]) != 1 or len(p["exact_right"]) != 1:
                raise ValueError("Ambiguous provider input/output endpoints")
            add(
                "source-relationships-20261102",
                pid,
                p["exact_left"][0],
                p["exact_right"][0],
                relation,
                qualification,
                {},
                p,
                direction="left_to_right",
            )
        else:
            add(
                "source-relationships-20261102",
                pid,
                None,
                None,
                relation,
                qualification,
                {},
                p,
                direction="unspecified",
            )
    # Only additional ARC candidates were selected for this release; the full run
    # Summary and archive hash remain in metadata. Do not claim all-pairs coverage.
    for left, right, lmid, rmid, relation, _, _ in c.execute(
        "SELECT * FROM arc_new_relationship_evidence ORDER BY left_id,right_id"
    ):
        r = arc.execute(
            "SELECT relation,evidence FROM results WHERE arc_gid=? AND boyd_gid=?",
            (left, right),
        ).fetchone()
        if r is None or r[0] != relation:
            raise ValueError("ARC checkpoint and selected evidence disagree")
        for rid, mid in [(left, lmid), (right, rmid)]:
            if rid in model_map and model_map[rid] != mid:
                raise ValueError("Conflicting material endpoint")
            model_map[rid] = mid
        add(
            "arc-boyd-20261102",
            left + "|" + right,
            left,
            right,
            relation,
            "relationship_not_automatic_identity",
            json.loads(zlib.decompress(r[1])),
            {"candidate_strategy": "ARC DB0 versus Boyd full-composition candidates"},
            True,
        )
    ids = sorted(
        {
            r[k]
            for r in assertions
            for k in ("left_representation", "right_representation")
            if r[k]
        }
    )
    bindings = {}
    for start in range(0, len(ids), 500):
        values = ",".join(
            "'" + s.replace("'", "''") + "'" for s in ids[start : start + 500]
        )
        for r in pg.rows(
            (
                "SELECT r.representation_id,r.mof_id,m.material_key,encod"
                "e(sha256(r.coordinate_payload),'hex') "
                "coordinate_sha256,r.source_sha256,r.quality,r.hydrogen_p"
                "olicy FROM mofs.representations r JOIN mofs.mofs m "
                "USING(mof_id) WHERE r.representation_id IN ("
            )
            + values
            + ")"
        ):
            if r["mof_id"] != model_map[r["representation_id"]]:
                raise ValueError("Campaign endpoints do not match this release")
            saved = c.execute(
                "SELECT payload FROM models WHERE id=?", (r["representation_id"],)
            ).fetchone()
            if saved and hashlib.sha256(saved[0]).hexdigest() != r["coordinate_sha256"]:
                raise ValueError("Coordinates changed since the campaign")
            arc_saved = arc.execute(
                "SELECT sha FROM structures WHERE gid=?", (r["representation_id"],)
            ).fetchone()
            if arc_saved and arc_saved[0] != r["source_sha256"]:
                raise ValueError(
                    "ARC/Boyd source structure bytes changed since comparison"
                )
            bindings[r["representation_id"]] = r
    if set(bindings) != set(ids):
        raise ValueError("Some campaign structures are absent from this release")
    new_pairs = {}
    for r in assertions:
        ends = [
            bindings[x]["mof_id"]
            for x in (r["left_representation"], r["right_representation"])
            if x
        ]
        pair = tuple(sorted(ends))
        r["previously_related"] = len(ends) == 2 and (
            ends[0] == ends[1] or pair in previous
        )
        if r["status"] == "supported" and not r["previously_related"]:
            new_pairs.setdefault(pair, set()).add(r["relation"])
    expected = {
        tuple((a, b)): set(json.loads(rel))
        for a, b, rel in c.execute("SELECT * FROM proposed_material_relationships")
    }
    if new_pairs != expected:
        raise ValueError(
            "Reclassified evidence differs from the reviewed campaign: "
            f"{len(new_pairs)} versus {len(expected)} pairs"
        )
    campaigns = [
        dict(
            campaign_id="source-relationships-20261102",
            metadata={
                "checkpoint_sha256": digest(checks_path),
                "policy": json.loads(meta["decision_policy"]),
                "runtime_packages": json.loads(meta["runtime_packages"]),
                "verification": json.loads(meta["verification"]),
                "scope": (
                    "All finalized source proposals, including conflicts, candidates "
                    "and unresolved cases"
                ),
                "candidate_generation": (
                    "Provider filenames, release mapping tables, refcodes and explicit "
                    "QMOF input/output associations"
                ),
            },
        ),
        dict(
            campaign_id="arc-boyd-20261102",
            metadata={
                "checkpoint_sha256": digest(arc_path),
                "prepared": json.loads(
                    arc.execute(
                        "SELECT value FROM meta WHERE key='prepared'"
                    ).fetchone()[0]
                ),
                "outcomes": dict(
                    arc.execute(
                        "SELECT relation,count(*) FROM results GROUP BY relation"
                    )
                ),
                "scope": (
                    "Additional retained-endpoint candidates only; previously linked "
                    "and negative results remain in the archived checkpoint"
                ),
            },
        ),
    ]
    header = dict(
        kind="manifest",
        format_version=1,
        revision=REVISION,
        campaigns=len(campaigns),
        structures=len(bindings),
        assertions=len(assertions),
        statuses=dict(Counter(r["status"] for r in assertions)),
        new_material_pairs=len(new_pairs),
        new_pairs_by_type=dict(
            Counter(rel for rels in new_pairs.values() for rel in rels)
        ),
        base_quality_revision=pg.query(
            "SELECT value FROM mofs_quality.build_info WHERE key='revision'"
        ),
        automatic_merge=False,
        property_transfer=False,
    )
    output.parent.mkdir(parents=True, exist_ok=True)
    with (
        output.open("xb") as f,
        gzip.GzipFile(fileobj=f, mode="wb", filename="", mtime=0) as stream,
    ):
        for row in (
            [header]
            + [dict(kind="campaign", **r) for r in campaigns]
            + [dict(kind="structure", **bindings[r]) for r in ids]
            + [
                dict(kind="assertion", **r)
                for r in sorted(assertions, key=lambda r: r["assertion_id"])
            ]
        ):
            stream.write((canonical(row) + "\n").encode())
    return dict(header, sha256=digest(output), bytes=output.stat().st_size)


def install_relationships(pg, reports):
    from support.postgres import text_value

    check_inputs([ARTIFACT])
    config = load(BASE / CONFIG)
    if digest(local_path(ARTIFACT)) != config["sha256"]:
        raise ValueError("Relationship manifest and artifact inventory disagree")
    rules = (BASE / "4_Database/reconstruction/relationships.sql").read_text()
    rules_hash = hashlib.sha256(rules.encode()).hexdigest()
    if pg.query("SELECT to_regnamespace('mofs_links') IS NOT NULL") == "t":
        validate_relationships(pg)
        return dict(passed=True, already_installed=True)
    if (
        pg.query("SELECT value FROM mofs_quality.build_info WHERE key='revision'")
        != config["base_quality_revision"]
    ):
        raise ValueError(
            "Relationship bundle requires its matching base quality revision"
        )
    fields = {
        "campaign": ("campaigns", ["campaign_id", "metadata"]),
        "structure": (
            "structure_bindings",
            [
                "representation_id",
                "mof_id",
                "material_key",
                "coordinate_sha256",
                "source_sha256",
                "quality",
                "hydrogen_policy",
            ],
        ),
        "assertion": (
            "assertions",
            [
                "assertion_id",
                "campaign_id",
                "proposal_key",
                "left_representation",
                "right_representation",
                "relation",
                "status",
                "direction",
                "previously_related",
                "qualification",
                "evidence",
            ],
        ),
    }

    def blocks():
        yield (
            "BEGIN; SELECT pg_advisory_xact_lock(hashtext('mofs-links'));\n"
            + rules
            + "\n"
        ).encode()
        current = None
        for row in bundle_rows(local_path(ARTIFACT)):
            kind = row.pop("kind")
            if kind == "manifest":
                if row["revision"] != REVISION:
                    raise ValueError("Unexpected relationship bundle revision")
                continue
            table, columns = fields[kind]
            if kind != current:
                if current:
                    yield b"\\.\n"
                yield (
                    "COPY mofs_links."
                    + table
                    + "("
                    + ",".join(columns)
                    + ") FROM STDIN;\n"
                ).encode()
                current = kind
            vals = [
                canonical(row[k])
                if isinstance(row[k], (dict, list))
                else ("t" if row[k] else "f")
                if isinstance(row[k], bool)
                else row[k]
                for k in columns
            ]
            yield ("\t".join(text_value(v) for v in vals) + "\n").encode()
        if current:
            yield b"\\.\n"
        for k, v in {
            "revision": REVISION,
            "artifact_sha256": config["sha256"],
            "sql_sha256": rules_hash,
        }.items():
            yield (
                "INSERT INTO mofs_links.build_info VALUES('" + k + "','" + v + "');\n"
            ).encode()
        yield validation_sql(config).encode()
        yield (
            b"COMMIT; ANALYZE mofs_links.assertions; ANALYZE "
            b"mofs_links.structure_bindings;\n"
        )

    result = pg.stream(blocks(), reports / "relationships.log")
    validate_relationships(pg)
    return dict(
        result,
        passed=True,
        new_material_pairs=config["new_material_pairs"],
        material_ids_changed=False,
        property_assignments_changed=False,
    )


def validation_sql(config):
    tests = [
        ("SELECT count(*) FROM mofs_links.assertions", config["assertions"]),
        ("SELECT count(*) FROM mofs_links.structure_bindings", config["structures"]),
        ("SELECT count(*) FROM mofs_links.campaigns", config["campaigns"]),
        (
            "SELECT count(*) FROM mofs_links.new_material_pairs",
            config["new_material_pairs"],
        ),
        (
            (
                "SELECT count(*) FROM mofs_links.structure_bindings b JOIN "
                "mofs.representations r USING(representation_id) LEFT JOIN mofs.mofs m "
                "ON m.mof_id=r.mof_id WHERE b.mof_id IS DISTINCT FROM r.mof_id OR "
                "b.material_key IS DISTINCT FROM m.material_key OR b.coordinate_sha256 "
                "IS DISTINCT FROM encode(sha256(r.coordinate_payload),'hex') OR "
                "b.source_sha256 IS DISTINCT FROM r.source_sha256 OR b.quality IS "
                "DISTINCT FROM r.quality OR b.hydrogen_policy IS DISTINCT FROM "
                "r.hydrogen_policy"
            ),
            0,
        ),
    ]
    tests += [
        ("SELECT count(*) FROM mofs_links.assertions WHERE status='" + s + "'", n)
        for s, n in config["statuses"].items()
    ]
    tests += [
        (
            "SELECT count(*) FROM mofs_links.new_material_pairs WHERE '"
            + r
            + "'=ANY(relations)",
            n,
        )
        for r, n in config["new_pairs_by_type"].items()
    ]
    sql = (
        "\n".join(
            "DO $$ BEGIN IF ("
            + sql
            + ") <> "
            + str(expected)
            + " THEN RAISE EXCEPTION 'Relationship validation failed: check "
            + str(i)
            + "'; END IF; END $$;"
            for i, (sql, expected) in enumerate(tests)
        )
        + "\n"
    )
    for table, expected in config.get("content_digests", {}).items():
        if (
            table not in CONTENT_TABLES
            or len(expected) != 64
            or any(c not in "0123456789abcdef" for c in expected)
        ):
            raise ValueError("Invalid relationship content manifest")
        sql += (
            "DO $$ BEGIN IF ("
            + content_sql(table)
            + ") <> '"
            + expected
            + "' THEN RAISE EXCEPTION 'Relationship content changed: "
            + table
            + "'; END IF; END $$;\n"
        )
    return sql


CONTENT_TABLES = {
    "campaigns": "campaign_id",
    "structure_bindings": "representation_id",
    "assertions": "assertion_id",
}


def content_sql(table):
    # PostgreSQL 16 JSON serialization is deterministic for these immutable rows.
    return (
        (
            "SELECT encode(sha256(convert_to(string_agg(md5(row_to_json(t)::text),'' "
            "ORDER BY "
        )
        + CONTENT_TABLES[table]
        + "),'UTF8')),'hex') FROM mofs_links."
        + table
        + " t"
    )


def content_digests(pg):
    return {table: pg.query(content_sql(table)) for table in CONTENT_TABLES}


def validate_relationships(pg):
    config = load(BASE / CONFIG)
    expected = {
        "revision": REVISION,
        "artifact_sha256": config["sha256"],
        "sql_sha256": digest(BASE / "4_Database/reconstruction/relationships.sql"),
    }
    actual = {
        r["key"]: r["value"]
        for r in pg.rows("SELECT key,value FROM mofs_links.build_info")
    }
    if actual != expected:
        raise ValueError("Relationship build metadata differs from the package")
    pg.query(validation_sql(config))
    return dict(passed=True, new_material_pairs=config["new_material_pairs"])


def main():
    from support.connection import connection_options
    from support.postgres import Postgres

    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    p = sub.add_parser(
        "freeze",
        help="Export saved campaign evidence, read-only against the base release",
    )
    connection_options(p)
    p.add_argument("--checks", type=Path, required=True)
    p.add_argument("--arc", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    for name in ("install", "validate", "fingerprints"):
        connection_options(sub.add_parser(name))
    args = parser.parse_args()
    pg = Postgres(args)
    if args.action == "freeze":
        pg.env["PGOPTIONS"] = "-c default_transaction_read_only=on"
        result = freeze(args.checks, args.arc, pg, args.output)
        write_json(args.output.with_suffix(".manifest.json"), result)
    elif args.action == "install":
        result = install_relationships(pg, args.reports)
    elif args.action == "fingerprints":
        result = content_digests(pg)
    else:
        result = validate_relationships(pg)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
