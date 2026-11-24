-- Small tables that the extension mapping (curated-ext.obda) reads, in their own schema mofs_ext.
-- Draft 9 Nov 2026. Needs the curated interface (mofs_qa) built first by python3 -m database.install.
-- Rerunnable: it drops and rebuilds mofs_ext and touches nothing else.
-- With a psql on the PC, run it from the local-stack folder (the \copy line reads ontology/reference/units_om.csv):
--   psql -X -v ON_ERROR_STOP=1 -d mofs_shared -f database/sql/extensions.sql
-- stack.py installs this through standard input with the unit lookup inlined.
DROP SCHEMA IF EXISTS mofs_ext CASCADE;
CREATE SCHEMA mofs_ext;

-- B. Stored unit symbol -> standard OM unit. Empty om_unit = no OM unit (on purpose or not yet).
CREATE TABLE mofs_ext.units_om(symbol text PRIMARY KEY, om_unit text, status text, note text);
\copy mofs_ext.units_om FROM 'ontology/reference/units_om.csv' WITH (FORMAT csv, HEADER true)

-- D. Building units. One row per node or linker SMILES in a chemistry claim.
-- Linker strings are split on '.', node strings are kept whole (a node SMILES can have several parts).
-- unit_key compares the SMILES text exactly, with no canonical form, so the same linker written two ways
-- counts as two units. MOFid fragments come from one program and are the most comparable set.
CREATE TABLE mofs_ext.building_unit_claims AS
SELECT c.claim_id, c.framework_id, c.source, c.method, c.decomposition_id, 'linker'::text AS role,
       trim(x.smiles) AS smiles, md5('linker:' || trim(x.smiles)) AS unit_key
FROM mofs_qa.chemistry c, regexp_split_to_table(c.value, '\.') AS x(smiles)
WHERE c.namespace = 'smiles:linkers' AND trim(x.smiles) <> ''
UNION ALL
SELECT c.claim_id, c.framework_id, c.source, c.method, c.decomposition_id, 'node',
       trim(c.value), md5('node:' || trim(c.value))
FROM mofs_qa.chemistry c
WHERE c.namespace = 'smiles:nodes' AND trim(c.value) <> '';
CREATE INDEX ON mofs_ext.building_unit_claims(unit_key);
CREATE INDEX ON mofs_ext.building_unit_claims(claim_id);

CREATE TABLE mofs_ext.building_units AS
SELECT DISTINCT ON (unit_key) unit_key, role, smiles FROM mofs_ext.building_unit_claims ORDER BY unit_key;
ALTER TABLE mofs_ext.building_units ADD PRIMARY KEY (unit_key);

-- D. Designs: the building blocks a generator says it used, read from the structure name.
-- Boyd-Woo names look like str_m2_o30_o30_tbo_sym.2 (metal node m2, organic linkers o30 and o30, net tbo);
-- ARC-MOF's copy of them looks like DB0-m2_o30_o30_f0_tbo (f0 = functional group code).
-- [check with Marcello: that ARC DB0 uses the Boyd-Woo codes unchanged]
-- The functional groups of a Boyd-Woo structure are not in its name: they are the column functional_groups of the
-- Boyd-Woo file with all structures, found by its header and kept as the text the file gives (NO2, H-NO2).
CREATE TABLE mofs_ext.designs AS
SELECT b.entity_id, b.source, b.native_key, r[1] AS metal_code, r[2] AS organic_code_1, r[3] AS organic_code_2,
       NULL::text AS functional_code, r[4] AS net, g.functional_groups
FROM (SELECT e.entity_id, e.source, e.native_key,
             regexp_match(e.native_key, '^str_(m[0-9]+)_(o[0-9]+)_(o[0-9]+)_([a-z0-9]+)') AS r
      FROM mofs_qa.entries e WHERE e.source = 'boyd') b
LEFT JOIN (SELECT r.payload->>0 AS native_key, min(nullif(trim(r.payload->>(h.n::int - 1)), '')) AS functional_groups
           FROM mofs_reported.record_values r JOIN mofs_reported.tables t USING (table_id)
           CROSS JOIN LATERAL jsonb_array_elements_text(t.headers) WITH ORDINALITY h(name, n)
           WHERE r.dataset = 'boyd' AND t.locator LIKE '%!all_MOFs_screening_data.csv' AND h.name = 'functional_groups'
           GROUP BY 1) g USING (native_key)
WHERE r IS NOT NULL
UNION ALL
SELECT entity_id, source, native_key, r[1], r[2], r[3], r[4], r[5], NULL
FROM (SELECT e.entity_id, e.source, e.native_key,
             regexp_match(e.native_key, '^DB0-(m[0-9]+)_(o[0-9]+)_(o[0-9]+)_(f[0-9]+)_([a-z0-9]+)') AS r
      FROM mofs_qa.entries e WHERE e.source = 'arc') a
WHERE r IS NOT NULL;
ALTER TABLE mofs_ext.designs ADD PRIMARY KEY (entity_id);

CREATE VIEW mofs_ext.design_units AS
SELECT entity_id, metal_code AS code, 'node'::text AS role FROM mofs_ext.designs
UNION SELECT entity_id, organic_code_1, 'linker' FROM mofs_ext.designs
UNION SELECT entity_id, organic_code_2, 'linker' FROM mofs_ext.designs;

ANALYZE mofs_ext.building_unit_claims; ANALYZE mofs_ext.building_units; ANALYZE mofs_ext.designs;

-- B. Source units (13 Nov): the unit each source gave (raw_unit), before the release converted or respelled it.
-- Read by the sourceUnit link; units_om.csv gives the OM unit of each spelling.
CREATE TABLE mofs_ext.source_units AS
SELECT DISTINCT md5(raw_unit) AS unit_id, raw_unit AS symbol
FROM mofs_qa.base_observations WHERE coalesce(raw_unit, '') <> '';
ALTER TABLE mofs_ext.source_units ADD PRIMARY KEY (unit_id);

-- J. Topology claims with no usable net (13 Nov). curated-1 maps only the claims Marcello's acceptance rules call
-- answerable (status without "failure", net not a placeholder); these are the rest, for FailedTopologyAssignment.
-- 20 Nov: with them the nets MOFid looked for on retained structures and did not name (the named ones are in
-- mofs_qa.topologies): the single-node net of every run, and the all-node net where MOFid's text has a second part.
CREATE TABLE mofs_ext.failed_topologies AS
SELECT md5(assertion_id) AS claim_id, framework_id, entity_id, source, method_key, status, topology AS reported_topology
FROM mofs_clean.topology_assertions WHERE is_answerable IS NOT TRUE
UNION ALL
SELECT md5('mofid-run:' || r.group_id || ':' || p.clustering), r.framework_id, NULL, r.source,
       'MOFid:' || coalesce(r.method_commit, 'unspecified') || ':' || p.clustering, r.mofid_status, p.net
FROM mofs_recovered.fragment_runs r
CROSS JOIN LATERAL (SELECT r.identifiers_json->>'topology' AS t) x
CROSS JOIN LATERAL (VALUES ('single-node', trim(split_part(x.t, ',', 1))),
                           ('all-node', trim(substr(x.t, strpos(x.t, ',') + 1)))) p(clustering, net)
WHERE r.attachment = 'exact_retained_input' AND r.framework_id IS NOT NULL
  AND (p.clustering = 'single-node' OR x.t LIKE '%,%')
  AND NOT EXISTS (SELECT 1 FROM mofs_qa.topologies t
                  WHERE t.claim_id = md5('mofid-run:' || r.group_id || ':' || p.clustering));
ALTER TABLE mofs_ext.failed_topologies ADD PRIMARY KEY (claim_id);
ANALYZE mofs_ext.source_units; ANALYZE mofs_ext.failed_topologies;

-- K. Papers (19 Nov 2026). One node per paper, keyed by its DOI (lower-cased, without a doi.org prefix), shared by
-- the structure records, isotherm curves and synthesis procedures (synthesis.sql) that cite it. Structure records:
-- the paper the CSD gives for an entry, and the DOI that CoRE MOF 2025 and MOFSimplify keep with each value of a
-- record. The year is the one the CSD, CoRE MOF 2025 or NIST gives with the DOI. A shared paper says that two
-- records come from the same work; it does not make them one framework.
CREATE FUNCTION mofs_ext.doi_key(value text) RETURNS text LANGUAGE sql IMMUTABLE AS
$$ SELECT nullif(regexp_replace(lower(trim(value)), '^(https?://(dx\.)?doi\.org/|doi:\s*)', ''), '') $$;

CREATE TABLE mofs_ext.record_papers AS
SELECT entity_id, doi, md5(doi) AS document_key FROM (
  SELECT e.entity_id, mofs_ext.doi_key(c.paper_doi) AS doi
  FROM mofs_reported.csd c JOIN mofs_qa.entries e ON e.source = 'csd' AND e.native_key = c.refcode
  UNION
  SELECT e.entity_id, mofs_ext.doi_key(o.context_json::jsonb->>'doi')
  FROM mofs_qa.entries e
  CROSS JOIN LATERAL (SELECT x.context_json FROM mofs.observations x
                      WHERE x.entity_id = e.entity_id AND x.context_json LIKE '%"doi"%'
                        AND pg_input_is_valid(x.context_json, 'jsonb') LIMIT 1) o
  WHERE e.source IN ('core2025', 'mofsimplify')) p
WHERE doi IS NOT NULL;
ALTER TABLE mofs_ext.record_papers ADD PRIMARY KEY (entity_id, doi);
CREATE INDEX ON mofs_ext.record_papers(document_key);

CREATE TABLE mofs_ext.curve_papers AS
SELECT id, md5(mofs_ext.doi_key(doi)) AS document_key, mofs_ext.doi_key(doi) AS doi
FROM mofs_qa.curves WHERE mofs_ext.doi_key(doi) IS NOT NULL;
ALTER TABLE mofs_ext.curve_papers ADD PRIMARY KEY (id);
CREATE INDEX ON mofs_ext.curve_papers(document_key);

ANALYZE mofs_ext.record_papers; ANALYZE mofs_ext.curve_papers;

-- One row per paper, the only source of its DOI and year. One pass over the three sources of years; OFFSET 0 reads
-- each payload once.
CREATE TABLE mofs_ext.papers AS
WITH known AS (
  SELECT doi FROM mofs_ext.record_papers
  UNION SELECT doi FROM mofs_ext.curve_papers
  UNION SELECT mofs_ext.doi_key(doi) FROM mofs_qa.procedures),
given AS MATERIALIZED (
  SELECT mofs_ext.doi_key(CASE r.dataset WHEN 'csd' THEN p.j->'publication'->>'doi'
           WHEN 'core2025' THEN coalesce(p.j->>'reference.DOI', p.j->'reference'->>'DOI')
           ELSE p.j->>'DOI' END) AS doi,
         substring(CASE r.dataset WHEN 'csd' THEN p.j->'publication'->>'year'
           WHEN 'core2025' THEN coalesce(p.j->>'reference.year', p.j->'reference'->>'year')
           ELSE p.j->>'year' END FROM '^\s*(\d{4})')::int AS year
  FROM mofs_reported.record_values r
  CROSS JOIN LATERAL (SELECT r.payload AS j OFFSET 0) p
  WHERE r.dataset IN ('csd', 'core2025', 'nist'))
SELECT k.doi, md5(k.doi) AS document_key,
       min(g.year) FILTER (WHERE g.year BETWEEN 1900 AND 2100) AS year,
       count(DISTINCT g.year) FILTER (WHERE g.year BETWEEN 1900 AND 2100) AS years_given
FROM known k LEFT JOIN given g ON g.doi = k.doi
WHERE k.doi IS NOT NULL
GROUP BY k.doi;
ALTER TABLE mofs_ext.papers ADD PRIMARY KEY (document_key);
ANALYZE mofs_ext.papers;

-- Let the read-only Ontop account (python3 -m database.setup_reader) read the new schema.
DO $$ BEGIN
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'mofs_qa_reader') THEN
    GRANT USAGE ON SCHEMA mofs_ext TO mofs_qa_reader;
    GRANT SELECT ON ALL TABLES IN SCHEMA mofs_ext TO mofs_qa_reader;
  END IF;
END $$;

-- Checks printed at the end: unit symbols in the release with no OM unit, and what was built.
SELECT o.unit AS unit_without_om_unit, count(*) AS observations
FROM mofs_qa.observations o LEFT JOIN mofs_ext.units_om x ON x.symbol = o.unit
WHERE x.om_unit IS NULL
GROUP BY o.unit ORDER BY count(*) DESC;
SELECT s.symbol AS source_unit_without_om_unit FROM mofs_ext.source_units s
LEFT JOIN mofs_ext.units_om x ON x.symbol = s.symbol WHERE x.om_unit IS NULL ORDER BY 1;
SELECT source, property, unit AS unit_assigned_by_release, count(*) AS observations_with_no_source_unit
FROM mofs_qa.base_observations WHERE coalesce(raw_unit, '') = '' GROUP BY 1, 2, 3 ORDER BY 4 DESC;
SELECT source, method_key, status, count(*) AS failed_topology_claims
FROM mofs_ext.failed_topologies GROUP BY 1, 2, 3 ORDER BY 4 DESC;
SELECT role, count(*) AS building_units FROM mofs_ext.building_units GROUP BY role ORDER BY role;
SELECT source, count(*) AS designs, count(functional_groups) AS with_functional_groups,
       count(DISTINCT functional_groups) AS distinct_group_texts FROM mofs_ext.designs GROUP BY source ORDER BY source;
SELECT e.source, count(DISTINCT p.entity_id) AS records_with_a_paper, count(DISTINCT p.doi) AS papers
FROM mofs_ext.record_papers p JOIN mofs_qa.entries e USING (entity_id) GROUP BY 1 ORDER BY 1;
SELECT count(*) AS curves_with_a_paper, count(DISTINCT doi) AS papers FROM mofs_ext.curve_papers;
SELECT count(*) AS papers, count(year) AS papers_with_a_year, count(*) FILTER (WHERE years_given > 1) AS papers_given_two_years
FROM mofs_ext.papers;
