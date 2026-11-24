-- Reported records are retained independently of structural assignments.
CREATE SCHEMA mofs_reported;
CREATE SCHEMA mofs_release;
CREATE TABLE mofs_reported.sources (
    dataset text PRIMARY KEY, manifest jsonb NOT NULL
);
CREATE TABLE mofs_reported.tables (
    table_id text PRIMARY KEY, dataset text NOT NULL,
    artifact text NOT NULL, locator text NOT NULL, headers jsonb, role text
);
CREATE TABLE mofs_reported.rows (
    dataset text NOT NULL, row_id text NOT NULL, table_id text NOT NULL,
    ordinal bigint NOT NULL, locator text NOT NULL, payload jsonb,
    content_sha256 text NOT NULL, blank boolean NOT NULL,
    base_record_id bigint REFERENCES mofs.records(id),
    CHECK (payload IS NOT NULL OR base_record_id IS NOT NULL),
    PRIMARY KEY (dataset, row_id)
) PARTITION BY LIST (dataset);
CREATE VIEW mofs_reported.record_values AS
SELECT r.dataset,r.row_id,r.table_id,r.ordinal,r.locator,
       coalesce(r.payload,b.payload_json::jsonb) AS payload,
       r.content_sha256,r.blank,r.base_record_id
FROM mofs_reported.rows r LEFT JOIN mofs.records b ON b.id=r.base_record_id;
CREATE TABLE mofs_reported.park (
    row_id text PRIMARY KEY, product_id text NOT NULL, paper_doi text,
    product_label text, temperature_k double precision, metals jsonb NOT NULL,
    flags jsonb NOT NULL, duplicate_of text REFERENCES mofs_reported.park(row_id)
);
CREATE TABLE mofs_reported.synmof (
    row_id text PRIMARY KEY, filename text NOT NULL, variant text NOT NULL,
    refcode text, temperature_c double precision, time_h double precision,
    yield_percent double precision, assessment text NOT NULL,
    UNIQUE (filename, variant)
);
CREATE TABLE mofs_reported.nist_curves (
    row_id text PRIMARY KEY, isotherm_id text NOT NULL, adsorbent_key text NOT NULL,
    adsorbent_name text, paper_doi text, category text,
    temperature_k double precision, pressure_unit text, adsorption_unit text,
    gases jsonb NOT NULL, point_count integer NOT NULL
);
CREATE TABLE mofs_reported.csd (
    refcode text PRIMARY KEY, row_id text NOT NULL, formula text,
    has_disorder boolean, has_3d_structure boolean, paper_doi text,
    synonyms jsonb NOT NULL, metals jsonb NOT NULL
);
CREATE TABLE mofs_reported.csd_models (
    refcode text PRIMARY KEY REFERENCES mofs_reported.csd(refcode),
    artifact text NOT NULL, member text NOT NULL, sha256 text NOT NULL,
    cif text NOT NULL
);
CREATE TABLE mofs_reported.bio_labels (
    row_id text PRIMARY KEY, refcode text, label text NOT NULL,
    interpretation text NOT NULL DEFAULT 'provider_screening_category'
);
CREATE TABLE mofs_reported.arc_membership (
    row_id text PRIMARY KEY, structure_key text NOT NULL,
    provider_selected boolean, provider_subdatabase text
);
CREATE TABLE mofs_reported.links (
    source text NOT NULL, subject_id text NOT NULL, target_refcode text NOT NULL,
    target_scope text NOT NULL CHECK (target_scope IN ('full_refcode','refcode_family')),
    relation text NOT NULL, confidence text NOT NULL
        CHECK (confidence IN ('high','medium','low')),
    method text NOT NULL, evidence jsonb NOT NULL,
    PRIMARY KEY (source, subject_id, target_refcode, relation, method)
);
CREATE TABLE mofs_release.framework_corrections (
    legacy_mof_id bigint PRIMARY KEY REFERENCES mofs.mofs(mof_id),
    framework_id bigint NOT NULL REFERENCES mofs.mofs(mof_id),
    relation text NOT NULL, evidence jsonb NOT NULL
);
CREATE TABLE mofs_release.build_info (key text PRIMARY KEY, value jsonb NOT NULL);
