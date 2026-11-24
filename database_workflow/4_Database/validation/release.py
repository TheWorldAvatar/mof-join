"""Validate retained source coverage and release linking safeguards."""


def validate(pg):
    """Check retention, linkage safeguards and independently known source counts."""
    queries = {
        "park_rows": "SELECT count(*) FROM mofs_reported.park",
        "park_unique_procedures": "SELECT count(*) FROM mofs_release.park_procedures",
        "synmof_A": "SELECT count(*) FROM mofs_reported.synmof WHERE variant='A'",
        "synmof_M": "SELECT count(*) FROM mofs_reported.synmof WHERE variant='M'",
        "synmof_Me": "SELECT count(*) FROM mofs_reported.synmof WHERE variant='Me'",
        "nist_curves": "SELECT count(*) FROM mofs_reported.nist_curves",
        "csd_references": "SELECT count(*) FROM mofs_reported.csd",
        "csd_original_models": "SELECT count(*) FROM mofs_reported.csd_models",
        "bio_labels": "SELECT count(*) FROM mofs_reported.bio_labels",
        "arc_corrections": "SELECT count(*) FROM mofs_release.framework_corrections",
        "plain_uio66_co2": "SELECT count(*) FROM mofs_release.nist_co2_curves "
        "WHERE lower(adsorbent_name)='uio-66'",
        "synmof_no_carbon": "SELECT count(*) FROM mofs_reported.synmof "
        "WHERE variant='A' AND assessment='excluded_from_mof_count_no_carbon'",
    }
    from reconstruction.saved_identity import is_framework_database

    if (
        pg.query(
            "SELECT to_regclass('mofs_links.reviewed_framework_assignments') "
            "IS NOT NULL"
        )
        == "t"
    ):
        queries["arc_corrections"] = (
            "SELECT count(*) FROM mofs_links.reviewed_framework_assignments"
        )
    elif is_framework_database(pg):
        queries["arc_corrections"] = (
            "SELECT count(*) FROM mofs_audit.framework_corrections"
        )
    expected = dict(
        park_rows=46701,
        park_unique_procedures=46679,
        synmof_A=983,
        synmof_M=840,
        synmof_Me=840,
        nist_curves=39988,
        csd_references=139931,
        csd_original_models=139931,
        bio_labels=2576,
        arc_corrections=8,
        plain_uio66_co2=58,
        synmof_no_carbon=68,
    )
    counts = {key: int(pg.query(sql)) for key, sql in queries.items()}
    checks = {key: value == expected[key] for key, value in counts.items()}
    checks["no_low_confidence_accepted"] = (
        pg.query(
            "SELECT count(*)=0 FROM mofs_release.accepted_reference_links "
            "WHERE confidence='low'"
        )
        == "t"
    )
    checks["source_counts_match"] = (
        pg.query("""
        SELECT bool_and(actual=expected) FROM (
            SELECT s.dataset,(s.manifest->'counts'->>'records')::bigint expected,
                   (SELECT count(*) FROM mofs_reported.rows r
                    WHERE r.dataset=s.dataset) actual FROM mofs_reported.sources s
        ) q
    """)
        == "t"
    )
    checks["no_orphan_nist_curve"] = (
        pg.query("""
        SELECT count(*)=0 FROM mofs_reported.nist_curves c LEFT JOIN
        mofs_reported.rows r ON r.dataset='nist' AND r.row_id=c.row_id
        WHERE r.row_id IS NULL
    """)
        == "t"
    )
    checks["all_13_sources"] = (
        pg.query("SELECT count(*)=13 FROM mofs_reported.sources") == "t"
    )
    checks["nist_co2_counts"] = (
        pg.query(
            "SELECT count(*)=9289 AND count(*) FILTER(WHERE NOT mixture)=8399 "
            "FROM mofs_release.nist_co2_curves"
        )
        == "t"
    )
    checks["no_composite_equality"] = (
        pg.query("""
        SELECT count(*)=0 FROM mofs_release.accepted_reference_links l
        JOIN mofs_reported.nist_curves c ON l.source='nist' AND c.row_id=l.subject_id
        WHERE c.adsorbent_name LIKE '%/%' OR c.adsorbent_name LIKE '%@%'
    """)
        == "t"
    )
    checks["no_flagged_synmof_assignment"] = (
        pg.query("""
        SELECT count(*)=0 FROM mofs_release.accepted_reference_links l
        JOIN mofs_reported.synmof s ON l.source='synmof' AND s.row_id=l.subject_id
        WHERE s.assessment<>'source_reported'
    """)
        == "t"
    )
    checks["boyd_mapping_coverage"] = (
        pg.query("SELECT count(*)=324288 FROM mofs_release.boyd_pore_properties") == "t"
    )
    checks["original_structure_count"] = (
        pg.query("SELECT count(*)=1030214 FROM mofs_release.structures") == "t"
    )
    checks["park_water_reference_query"] = (
        pg.query("""
        SELECT count(*)=1556 AND count(DISTINCT paper_doi)=954
        FROM mofs_release.park_procedures
        WHERE temperature_k BETWEEN 293.15 AND 373.15
        AND EXISTS (
            SELECT 1 FROM jsonb_array_elements(reported_data->'S_precursor') s
            WHERE lower(s->>'name') ~ '(^|[^a-z0-9])(water|h2o)([^a-z0-9]|$)'
        ) AND NOT EXISTS (
            SELECT 1 FROM jsonb_array_elements(reported_data->'S_precursor') s
            WHERE lower(s->>'name') ~
              '(^|[^a-z])(dmf|def|dma|dmac|nmp)([^a-z]|$)|formamide|acetamide|pyrrolidone'
        )
    """)
        == "t"
    )
    return {
        "counts": counts,
        "checks": checks,
        "database_bytes": int(pg.query("SELECT pg_database_size(current_database())")),
    }
