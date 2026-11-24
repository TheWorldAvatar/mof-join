"""Load reference inputs and store qualified links without altering source records."""

from linking import reference_links as rules
from reconstruction.reviewed import load_arc_corrections


def reference_indexes(pg):
    """Read reference metadata for the stage 3 index builder."""
    csd_rows = pg.rows("SELECT * FROM mofs_reported.csd")
    name_rows = pg.rows("""
        SELECT DISTINCT n.label,substring(i.key FROM 5 FOR 6) AS family
        FROM mofs.names n JOIN mofs.identifiers i USING(mof_id)
        WHERE i.key ~ '^CSD:[A-Z]{6}([0-9]{2})?$' AND length(n.label)<=60
    """)
    return rules.reference_indexes(csd_rows, name_rows)


def park_links(pg, indexes):
    """Fetch distinct reported products, then apply the stage 3 rules."""
    products = pg.rows("""
        SELECT DISTINCT product_id,product_label,paper_doi,metals
        FROM mofs_reported.park WHERE duplicate_of IS NULL
    """)
    return rules.park_links(products, indexes)


def nist_links(pg, indexes):
    """Fetch reported curve subjects, then apply the stage 3 rules."""
    curves = pg.rows(
        "SELECT row_id,adsorbent_key,adsorbent_name,paper_doi "
        "FROM mofs_reported.nist_curves"
    )
    return rules.nist_links(curves, indexes)


def run(pg, output):
    """Replace derived links atomically while preserving source records and IDs."""
    from loaders.reported import copy_blocks

    indexes = reference_indexes(pg)
    corrections = load_arc_corrections()
    # Verify that reviewed IDs still denote the reviewed source structures.
    for row in corrections:
        target = row["evidence"]["name"].replace("'", "''")
        actual = pg.rows(f"""
            SELECT a.mof_id FROM mofs.entries e
            JOIN mofs.accepted_entries a USING(entity_id)
            WHERE e.source='arc' AND e.native_key='{target}'
        """)
        if {x["mof_id"] for x in actual} != {row["legacy_mof_id"]}:
            raise ValueError("Reviewed ARC binding changed: " + target)

    def blocks():
        yield (
            b"BEGIN; TRUNCATE mofs_reported.links,mofs_release.framework_corrections;\n"
        )
        yield from copy_blocks("mofs_reported.links", park_links(pg, indexes))
        yield from copy_blocks("mofs_reported.links", nist_links(pg, indexes))
        yield from copy_blocks(
            "mofs_release.framework_corrections",
            (
                (r["legacy_mof_id"], r["framework_id"], r["relation"], r["evidence"])
                for r in corrections
            ),
        )
        yield b"""INSERT INTO mofs_reported.links
            SELECT 'synmof',row_id,refcode,'full_refcode','source_reported_reference',
                   'high','provider_refcode',jsonb_build_object('assessment',assessment)
            FROM mofs_reported.synmof WHERE refcode IS NOT NULL;
            COMMIT;
        """

    pg.stream(blocks(), output / "links.log")
