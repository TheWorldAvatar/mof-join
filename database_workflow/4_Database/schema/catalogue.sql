-- Query projections of decisions already made by the analysis stage.
-- No new links, conversions or material merges are performed here.
CREATE SCHEMA mofs;

-- Framework is the only material-identity object. Source entities retain their IDs.
CREATE TABLE mofs.frameworks (
 framework_id bigint PRIMARY KEY CHECK (framework_id > 0),
 framework_node text NOT NULL UNIQUE REFERENCES mofs_network.entities(id),
 grouping_key text NOT NULL,
 representations bigint NOT NULL CHECK (representations > 0),
 grouping_scope text,
 provenance jsonb NOT NULL
);
INSERT INTO mofs.frameworks
SELECT (payload->>'framework_id')::bigint, id, payload->>'grouping_key',
       (payload->>'representations')::bigint, payload->>'grouping_scope', payload
FROM mofs_network.entities WHERE kind='framework';

-- One association per subject/framework; every supporting edge remains available.
CREATE TABLE mofs.subject_framework_links (
 subject_id text NOT NULL REFERENCES mofs_network.entities(id),
 framework_id bigint NOT NULL REFERENCES mofs.frameworks(framework_id),
 subject_kind text NOT NULL CHECK (subject_kind IN ('record','structure')),
 assignment_scope text NOT NULL,
 evidence_link_ids text[] NOT NULL,
 PRIMARY KEY (subject_id, framework_id)
);
DO $$ BEGIN
 IF EXISTS (
  SELECT 1 FROM mofs_network.links l
  JOIN mofs_network.entities s ON s.id=l.source
  JOIN mofs_network.entities t ON t.id=l.target
  WHERE l.status='accepted'
    AND l.relation IN ('representation_of','assigned_to_framework')
    AND (t.kind<>'framework' OR s.kind <>
         CASE l.relation WHEN 'representation_of' THEN 'structure' ELSE 'record' END)
 ) THEN RAISE EXCEPTION 'Invalid Framework assignment endpoint types'; END IF;
 IF EXISTS (SELECT 1 FROM mofs_network.entities WHERE kind='material')
 THEN RAISE EXCEPTION 'Material entities are not part of the Framework schema'; END IF;
END $$;
INSERT INTO mofs.subject_framework_links
SELECT l.source, f.framework_id, s.kind,
       string_agg(DISTINCT coalesce(l.evidence->>'scope',
          CASE s.kind WHEN 'structure' THEN 'source_structure' ELSE 'accepted_link' END),
          ';' ORDER BY coalesce(l.evidence->>'scope',
          CASE s.kind WHEN 'structure' THEN 'source_structure' ELSE 'accepted_link' END)),
       array_agg(l.id ORDER BY l.id)
FROM mofs_network.links l
JOIN mofs_network.entities s ON s.id=l.source
JOIN mofs.frameworks f ON f.framework_node=l.target
WHERE l.status='accepted'
 AND l.relation IN ('representation_of','assigned_to_framework')
GROUP BY l.source,f.framework_id,s.kind;
CREATE INDEX ON mofs.subject_framework_links(framework_id);
-- A representation cannot silently belong to two accepted identity groups.
CREATE UNIQUE INDEX one_framework_per_representation
 ON mofs.subject_framework_links(subject_id) WHERE subject_kind='structure';

DO $$ BEGIN
 IF EXISTS (
  SELECT 1 FROM mofs.frameworks f LEFT JOIN (
   SELECT framework_id,count(*) AS n FROM mofs.subject_framework_links
   WHERE subject_kind='structure' GROUP BY framework_id
  ) actual USING(framework_id)
  WHERE f.representations <> coalesce(actual.n,0)
 ) THEN RAISE EXCEPTION 'Framework representation count differs from assignments';
 END IF;
END $$;

CREATE VIEW mofs.representations AS
SELECT e.id AS representation_id, f.framework_id, f.grouping_key,
       e.dataset AS source, e.source_id, e.payload->>'sha256' AS source_sha256,
       e.payload->'coordinate_analysis'->>'status' AS quality,
       (e.payload->'coordinate_analysis'->>'sites')::bigint AS sites,
       e.payload->'coordinate_analysis' AS coordinate_metadata,
       decode(e.payload->>'coordinate_payload_base64','base64') AS coordinate_payload,
       e.payload->>'locator' AS raw_locator, e.payload AS provenance
FROM mofs_network.entities e
LEFT JOIN mofs.subject_framework_links l ON l.subject_id=e.id
LEFT JOIN mofs.frameworks f ON f.framework_id=l.framework_id
WHERE e.kind='structure';

CREATE VIEW mofs.entries AS
SELECT id AS entity_id, dataset AS source, version, source_id AS native_key,
       payload->>'record_type' AS entity_type, payload AS source_information
FROM mofs_network.entities WHERE kind='record';

CREATE VIEW mofs.accepted_entries AS
SELECT subject_id AS entity_id, framework_id, assignment_scope
FROM mofs.subject_framework_links WHERE subject_kind='record';

-- Multiple accepted references are associations, not duplicate observations.
CREATE VIEW mofs.observation_framework_links AS
SELECT o.id AS observation_id, a.framework_id, a.assignment_scope,
       a.evidence_link_ids
FROM mofs_network.observations o
JOIN mofs.subject_framework_links a ON a.subject_id=o.subject;

CREATE VIEW mofs.subject_assignment_summary AS
SELECT subject_id, count(*) AS framework_count,
       CASE WHEN count(*)=1 THEN min(framework_id) END AS framework_id,
       CASE WHEN count(*)=1 THEN min(assignment_scope)
            ELSE 'multiple_frameworks' END AS assignment_scope
FROM mofs.subject_framework_links GROUP BY subject_id;

CREATE VIEW mofs.observations AS
SELECT o.id AS observation_id, a.framework_id, o.subject AS entity_id,
       o.payload->>'property' AS property,
       CASE WHEN jsonb_typeof(o.payload->'value')='number'
            THEN (o.payload->>'value')::double precision END AS value,
       o.payload->>'unit' AS unit,
       coalesce(o.payload->>'method',o.payload->'context'->>'method') AS method,
       coalesce(a.assignment_scope,'unassigned') AS assignment_scope,
       coalesce(a.framework_count,0) AS framework_count,
       o.assignment_scope AS original_assignment_scope,
       o.payload->>'field' AS field, o.status,
       o.payload->'context' AS context_json, o.payload->'raw_value' AS raw_json,
       o.payload->>'raw_unit' AS raw_unit, o.payload->>'rule_id' AS rule_id
FROM mofs_network.observations o
LEFT JOIN mofs.subject_assignment_summary a ON a.subject_id=o.subject;

CREATE VIEW mofs.accepted_observations AS
SELECT * FROM mofs.observations
WHERE framework_count > 0 AND status='interpreted' AND value IS NOT NULL;

CREATE VIEW mofs.observation_exclusions AS
SELECT e.dataset AS source,o.property,
       CASE WHEN o.framework_count=0 THEN 'unassigned_subject'
            WHEN o.status<>'interpreted' THEN o.status
            ELSE 'missing_numeric_value' END AS reason, count(*) AS observations
FROM mofs.observations o JOIN mofs_network.entities e ON e.id=o.entity_id
WHERE o.framework_count=0 OR o.status<>'interpreted' OR o.value IS NULL
GROUP BY 1,2,3;

CREATE VIEW mofs.identifiers AS
SELECT e.id AS entity_id, coalesce(a.framework_id,r.framework_id) AS framework_id,
       i->>'scheme' AS kind, i->>'value' AS identifier,
       i AS evidence
FROM mofs_network.entities e
CROSS JOIN LATERAL jsonb_array_elements(coalesce(e.payload->'identifiers','[]')) i
LEFT JOIN mofs.accepted_entries a ON a.entity_id=e.id
LEFT JOIN mofs.representations r ON r.representation_id=e.id
WHERE e.kind IN ('record','structure');

CREATE VIEW mofs.names AS
SELECT * FROM mofs.identifiers WHERE kind IN ('material_name','reported_product_name');

CREATE VIEW mofs.chemistry_assertions AS
SELECT l.source AS calculation_id,l.target AS fragment_id,
       r.representation_id,r.framework_id,
       e.payload->>'role' AS role,e.payload->>'smiles' AS smiles,
       e.payload->>'quality' AS quality,l.evidence
FROM mofs_network.links l JOIN mofs_network.entities e ON e.id=l.target
JOIN mofs_network.entities calculation ON calculation.id=l.source
LEFT JOIN mofs.representations r
 ON r.representation_id=calculation.payload->>'structure'
WHERE l.relation IN ('reports_node','reports_linker');

CREATE VIEW mofs.topology_assertions AS
SELECT e.id AS calculation_id, e.payload->>'structure' AS representation_id,
       r.framework_id,e.payload->>'method_signature' AS method_signature,
       e.payload->'result' AS result
FROM mofs_network.entities e
LEFT JOIN mofs.representations r ON r.representation_id=e.payload->>'structure'
WHERE e.kind='feature_run' AND e.payload->>'engine'='crystalnets';

CREATE VIEW mofs.procedures AS
SELECT e.*,a.framework_id,a.assignment_scope,coalesce(a.framework_count,0) AS framework_count
FROM mofs.entries e
LEFT JOIN mofs.subject_assignment_summary a ON a.subject_id=e.entity_id
WHERE source_information->>'record_type' IN ('synthesis_procedure','procedure');

CREATE VIEW mofs.isotherms AS
SELECT e.*,a.framework_id,a.assignment_scope,coalesce(a.framework_count,0) AS framework_count
FROM mofs.entries e
LEFT JOIN mofs.subject_assignment_summary a ON a.subject_id=e.entity_id
WHERE source_information->>'record_type'='adsorption_curve';

CREATE VIEW mofs.adsorption_points AS
SELECT * FROM mofs.observations
WHERE property IN ('adsorption_uptake','total_adsorption_uptake');

CREATE VIEW mofs.structural_relationships AS
SELECT * FROM mofs_network.links WHERE relation IN
 ('coordinate_equivalent','same_chemical_periodic_network',
  'compatible_framework_and_geometry','geometric_similarity_only',
  'observed_sites_coordinate_equivalent');

CREATE VIEW mofs.coverage AS
SELECT e.source,count(DISTINCT e.entity_id) AS records,
       count(DISTINCT e.entity_id) FILTER (WHERE a.framework_id IS NOT NULL)
         AS assigned_records,
       count(DISTINCT a.framework_id) AS frameworks
FROM mofs.entries e LEFT JOIN mofs.accepted_entries a USING(entity_id)
GROUP BY e.source;

CREATE VIEW mofs.records AS
SELECT entity_id AS record_id,source,native_key,
       source_information->'source'->>'content_sha256' AS content_sha256,
       source_information->'source' AS provenance,
       source_information->'raw_source' AS raw_source
FROM mofs.entries;

CREATE VIEW mofs.framework_labels AS
SELECT e.entity_id,a.framework_id,e.source,label->>'property' AS property,
       label->'value' AS value,label->>'method' AS method,label->'context' AS context
FROM mofs.entries e
LEFT JOIN mofs.subject_assignment_summary a ON a.subject_id=e.entity_id
CROSS JOIN LATERAL jsonb_array_elements(coalesce(e.source_information->'labels','[]')) label;

CREATE VIEW mofs.element_presence AS
SELECT r.representation_id,r.framework_id,element.key AS element,
       element.value::bigint AS atom_count
FROM mofs.representations r
CROSS JOIN LATERAL jsonb_each_text((r.coordinate_metadata->>'composition')::jsonb) element;
