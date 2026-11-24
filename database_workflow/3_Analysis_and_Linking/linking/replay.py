"""Assemble a release connection network from interpreted rows and saved evidence.

No structure calculation or candidate expansion is allowed. The manifest exposes
saved structural/property components rather than presenting them as newly inferred.
"""

import gzip
import json
import re
from collections import defaultdict

from interpretation.bundles import digest, read_rows, save, write_rows
from interpretation.replay import COLUMNS

from linking import reference_links


def frozen_rows(path):
    """Read a saved evidence stream whose hash is verified by the caller."""
    with gzip.open(path, "rt", encoding="utf-8") as stream:
        for line in stream:
            yield json.loads(line)


def reference_names(identifiers, names):
    """Reconstruct the same material-ID join used by release reference linking."""
    families = defaultdict(set)
    for row in frozen_rows(identifiers):
        if re.fullmatch(r"CSD:[A-Z]{6}(?:[0-9]{2})?", row["key"]):
            families[row["mof_id"]].add(row["key"][4:10])
    seen = set()
    for row in frozen_rows(names):
        if len(row["label"]) > 60:
            continue
        for family in families.get(row["mof_id"], ()):
            key = (row["label"], family)
            if key not in seen:
                seen.add(key)
                yield dict(label=row["label"], family=family)


def subjects(root, manifest, dataset, table):
    """Read typed stage-2 subjects without consulting source files or a database."""
    source = manifest["sources"].get(dataset, {})
    item = source.get("typed", {}).get(table)
    if item:
        for row in read_rows(root / dataset, item):
            yield dict(zip(COLUMNS[table], row, strict=True))


def prepare(interpretation, output, frozen_base, name_rows, corrections):
    """Emit qualified links and an explicit inventory of reused scientific results."""
    path = interpretation / "manifest.json"
    manifest = json.loads(path.read_text())
    if (
        manifest.get("status") != "complete"
        or manifest.get("kind") != "release_interpretation"
    ):
        raise ValueError("Expected completed release interpretation")
    output.mkdir(parents=True, exist_ok=False)
    indexes = reference_links.reference_indexes(
        subjects(interpretation, manifest, "csd", "csd"), name_rows
    )

    def products():
        seen = set()
        for row in subjects(interpretation, manifest, "park", "park"):
            if row["duplicate_of"] is not None:
                continue
            keys = ("product_id", "product_label", "paper_doi", "metals")
            item = {k: row[k] for k in keys}
            key = json.dumps(item, sort_keys=True)
            if key not in seen:
                seen.add(key)
                yield item

    def links():
        yield from reference_links.park_links(products(), indexes)
        yield from reference_links.nist_links(
            subjects(interpretation, manifest, "nist", "nist_curves"), indexes
        )
        for row in subjects(interpretation, manifest, "synmof", "synmof"):
            if row["refcode"]:
                yield [
                    "synmof",
                    row["row_id"],
                    row["refcode"],
                    "full_refcode",
                    "source_reported_reference",
                    "high",
                    "provider_refcode",
                    {"assessment": row["assessment"]},
                ]

    result = dict(
        status="complete",
        kind="release_connection_network",
        schema_version=1,
        rehearsal=manifest["rehearsal"],
        interpretation={
            "directory": str(interpretation.resolve()),
            "manifest_sha256": digest(path),
        },
        reference_links=write_rows(output / "reference_links.jsonl.gz", links()),
        framework_corrections=write_rows(
            output / "framework_corrections.jsonl.gz", corrections
        ),
        frozen_base=frozen_base,
        calculations={"StructureMatcher": 0, "MOFid": 0, "CrystalNets": 0},
        scientific_scope=(
            "reuse accepted identities, normalized properties and structural evidence"
        ),
        source_retention="unlinked records and observations retained",
    )
    save(output / "manifest.json", result)
    return result
