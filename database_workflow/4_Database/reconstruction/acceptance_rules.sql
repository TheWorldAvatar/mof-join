-- Run inside the transaction opened by clean.py. No writes target schema mofs.
CREATE TABLE mofs_clean.rules(rule_id text PRIMARY KEY, description text NOT NULL);
INSERT INTO mofs_clean.rules VALUES
 ('boyd_363_failed_row','Exclude Boyd excess CO2 uptake 363 at 0.15 bar / 298 K only when its source row has void_fraction=-1; preserve raw observation.'),
 ('boyd_subset_copy','Omit a top-MOF observation only when a full-table observation for the same entry has identical field, property, value, unit, method, status, representation, assignment scope and context.'),
 ('boyd_uptake_context','Expose basis inferred from source column convention; charge model REPEAT only when explicitly named, otherwise provider-default unspecified.'),
 ('arc_membership','Preserve ARC-MOF membership from geometric_properties.csv; absent membership remains unknown.'),
 ('identifier_review','Keep unresolved filename candidates and mixed QMOF provenance for review; never merge IDs here.'),
 ('topology_reference','Keep method/source fields and raw multi-net labels; older CoRE cleaned filenames attach as reference evidence, not coordinate identity.');

CREATE TABLE mofs_clean.observation_decisions (
 observation_id bigint PRIMARY KEY REFERENCES mofs.observations(observation_id),
 action text NOT NULL CHECK(action IN ('exclude','source_copy')),
 canonical_observation_id bigint REFERENCES mofs.observations(observation_id),
 rule_id text NOT NULL REFERENCES mofs_clean.rules(rule_id),
 evidence jsonb NOT NULL,
 CHECK((action='source_copy')=(canonical_observation_id IS NOT NULL)),
 CHECK(observation_id IS DISTINCT FROM canonical_observation_id)
);
-- Header positions come from the stored source schema, not hard-coded offsets.
INSERT INTO mofs_clean.observation_decisions
SELECT o.observation_id,'exclude',NULL,'boyd_363_failed_row',
 jsonb_build_object('value',o.value,'unit',o.unit,'field',o.field,
                    'record_id',r.id,'void_fraction',r.payload_json::jsonb->>(h.pos::int-1))
FROM mofs.observations o
JOIN mofs.records r ON r.id=o.record_id
JOIN mofs.source_tables t ON t.id=r.table_id
JOIN LATERAL jsonb_array_elements_text(t.headers_json::jsonb) WITH ORDINALITY h(field,pos) ON h.field='void_fraction'
WHERE t.source='boyd' AND o.property='adsorption_uptake' AND o.unit='mmol/g'
 AND o.field='excess_CO2_uptake_P0.15bar_T298K [mmol/g]' AND o.value=363
 AND (r.payload_json::jsonb->>(h.pos::int-1))::numeric=-1;

-- Only this known full-table/subset relationship is eligible for deduplication.
CREATE TEMP TABLE boyd_top ON COMMIT DROP AS
SELECT o.* FROM mofs.observations o JOIN mofs.records r ON r.id=o.record_id
JOIN mofs.source_tables t ON t.id=r.table_id
WHERE t.source='boyd' AND t.locator LIKE '%!top_MOFs_screening_data.csv';
CREATE INDEX ON boyd_top(entity_id,field);
ANALYZE boyd_top;
INSERT INTO mofs_clean.observation_decisions
SELECT t.observation_id,'source_copy',min(f.observation_id),'boyd_subset_copy',
 jsonb_build_object('copied_record_id',t.record_id,'source_pair','top_MOFs_screening_data.csv -> all_MOFs_screening_data.csv')
FROM boyd_top t JOIN mofs.observations f ON f.entity_id=t.entity_id AND f.field=t.field
JOIN mofs.records r ON r.id=f.record_id
JOIN mofs.source_tables s ON s.id=r.table_id
WHERE s.source='boyd' AND s.locator LIKE '%!all_MOFs_screening_data.csv'
 AND ROW(f.mof_id,f.representation_id,f.property,f.value,f.unit,f.method,f.assignment_scope,f.status,f.context_json::jsonb)
 IS NOT DISTINCT FROM ROW(t.mof_id,t.representation_id,t.property,t.value,t.unit,t.method,t.assignment_scope,t.status,t.context_json::jsonb)
 AND NOT EXISTS(SELECT 1 FROM mofs_clean.observation_decisions d WHERE d.observation_id IN (t.observation_id,f.observation_id))
GROUP BY t.observation_id,t.record_id;
CREATE INDEX ON mofs_clean.observation_decisions(canonical_observation_id);
CREATE VIEW mofs_clean.observations AS
SELECT o.* FROM mofs.observations o
WHERE NOT EXISTS(SELECT 1 FROM mofs_clean.observation_decisions d WHERE d.observation_id=o.observation_id);

-- A typed view, not a new preferred value per material. Units are unchanged.
CREATE VIEW mofs_clean.adsorption AS
WITH a AS(SELECT o.*,e.source,o.context_json::jsonb ctx
 FROM mofs_clean.observations o JOIN mofs.entries e USING(entity_id) WHERE o.property='adsorption_uptake')
SELECT observation_id,mof_id,entity_id,representation_id,record_id,source,value,unit,method,assignment_scope,field,
 coalesce(ctx->>'gas',CASE WHEN source='arc' AND ctx->>'gas_and_process_source'='methane.csv' THEN 'CH4' END,
 substring(ctx->>'gas_and_process_source' FROM '-([A-Za-z0-9]+)\.csv$')) gas,
 CASE WHEN ctx->>'gas' IS NOT NULL THEN 'inherited_explicit_context'
      WHEN source='arc' THEN 'inferred_source_filename' ELSE 'unresolved' END gas_evidence,
 CASE WHEN ctx->>'mixture' IN ('true','false') THEN (ctx->>'mixture')::boolean END mixture,
 (ctx->>'temperature_K')::double precision temperature_k,
 (ctx->>'pressure_Pa')::double precision pressure_pa,
 coalesce(ctx->>'pressure_role','unspecified') pressure_role,
 CASE WHEN source='boyd' AND field LIKE 'excess\_%' ESCAPE '\' THEN 'excess'
      WHEN source='boyd' AND field LIKE '%uptake%' THEN 'absolute'
      WHEN ctx->>'basis' IN ('absolute','excess') THEN ctx->>'basis' ELSE 'unknown' END uptake_basis,
 CASE WHEN source='boyd' AND field NOT LIKE 'excess\_%' ESCAPE '\' THEN 'inferred_provider_column_convention'
      WHEN ctx->>'basis' IN ('absolute','excess') THEN 'inherited_explicit_context' ELSE 'unresolved' END basis_evidence,
 CASE WHEN source='boyd' AND field LIKE '%REPEAT_chg%' THEN 'REPEAT'
      WHEN source='boyd' THEN 'provider_default_unspecified' ELSE 'unspecified' END charge_model,
 CASE WHEN source='boyd' AND field LIKE '%REPEAT_chg%' THEN 'boyd:simulation:REPEAT'
      WHEN source='boyd' THEN 'boyd:simulation:provider_default_unspecified'
      ELSE source||':'||coalesce(method,'unspecified')||':'||coalesce(ctx->>'gas_and_process_source','unspecified') END calculation_key,
 ctx context
FROM a;

CREATE TABLE mofs_clean.arc_membership AS
SELECT l.entity_id,r.id record_id,r.ordinal source_ordinal,a.mof_id,
 (r.payload_json::jsonb->>(h.pos::int-1))::boolean provider_collection_member,
 r.payload_json::jsonb->>(db.pos::int-1) provider_subdatabase,
 'geometric_properties.csv:ARC-MOF'::text evidence
FROM mofs.records r JOIN mofs.source_tables t ON t.id=r.table_id
JOIN mofs.record_links l ON l.record_id=r.id
JOIN mofs.accepted_entries a USING(entity_id)
JOIN LATERAL jsonb_array_elements_text(t.headers_json::jsonb) WITH ORDINALITY h(field,pos) ON h.field='ARC-MOF'
JOIN LATERAL jsonb_array_elements_text(t.headers_json::jsonb) WITH ORDINALITY db(field,pos) ON db.field='DB_num'
WHERE t.source='arc' AND t.locator='geometric_properties.csv';
ALTER TABLE mofs_clean.arc_membership ADD PRIMARY KEY(entity_id);
CREATE INDEX ON mofs_clean.arc_membership(mof_id);
CREATE VIEW mofs_clean.arc_material_membership AS
SELECT mof_id,bool_or(provider_collection_member) has_selected_arc_entry,
 bool_or(NOT provider_collection_member) has_nonselected_arc_entry,
 count(*) geometry_entries FROM mofs_clean.arc_membership GROUP BY mof_id;
CREATE VIEW mofs_clean.materials AS SELECT * FROM mofs.mofs;
CREATE VIEW mofs_clean.names AS SELECT * FROM mofs.names;
CREATE VIEW mofs_clean.entries AS
SELECT e.*,a.mof_id,a.assignment_scope,m.provider_collection_member arc_provider_collection_member
FROM mofs.entries e LEFT JOIN mofs.accepted_entries a USING(entity_id)
LEFT JOIN mofs_clean.arc_membership m USING(entity_id);

CREATE TABLE mofs_clean.review_cases(case_id text PRIMARY KEY,category text,entity_id text,mof_id bigint,candidate text,evidence jsonb);
INSERT INTO mofs_clean.review_cases
SELECT 'core-filename:'||e.entity_id,'unresolved_core_filename',e.entity_id,a.mof_id,
 substring(e.native_key FROM '^([A-Z]{6}([0-9]{2})?)'),
 jsonb_build_object('filename',e.native_key,'candidate_materials',
 (SELECT jsonb_agg(i.mof_id) FROM mofs.identifiers i WHERE i.key='CSD:'||substring(e.native_key FROM '^([A-Z]{6}([0-9]{2})?)')),
 'decision','review; no identifier or grouping changed')
FROM mofs.entries e JOIN mofs.accepted_entries a USING(entity_id)
WHERE e.source='core2019' AND e.native_key ~ '^[A-Z]{6}([0-9]{2})?([_.-]|$)'
AND NOT EXISTS(SELECT 1 FROM mofs.identifiers i WHERE i.mof_id=a.mof_id AND i.key='CSD:'||substring(e.native_key FROM '^([A-Z]{6}([0-9]{2})?)'));
INSERT INTO mofs_clean.review_cases
SELECT 'qmof-origin:'||e.entity_id,'mixed_qmof_provenance',e.entity_id,c.mof_id,NULL,
 jsonb_build_object('provider_synthesized',r.payload_json::jsonb->'info'->'synthesized',
 'native_key',e.native_key,'name',e.display_name,'decision','keep unresolved; no grouping changed')
FROM mofs.records r JOIN mofs.source_tables s ON s.id=r.table_id
JOIN mofs.record_links l ON l.record_id=r.id JOIN mofs.entries e USING(entity_id)
JOIN mofs.compat_entries c USING(entity_id)
WHERE s.source='qmof' AND s.locator LIKE '%/qmof.json' AND c.is_experimental IS NULL;

-- Input is a view of an already-ingested PostgreSQL source table, or empty if absent.
CREATE VIEW mofs_clean.core2019_topology_links AS
SELECT t.*,e.entity_id,a.mof_id,
 CASE WHEN e.native_key=regexp_replace(t.filename,'\.cif$','') THEN 'exact_source_filename'
      ELSE 'older_cleaned_variant_filename' END link_rule,
 'source_variant_reference'::text assignment_scope
FROM mofs_clean.core2019_topology_input t
JOIN mofs.entries e ON e.source='core2019'
 AND regexp_replace(e.native_key,'_pacman$','')=regexp_replace(t.filename,'\.cif$','')
JOIN mofs.accepted_entries a USING(entity_id);
CREATE VIEW mofs_clean.topology_assertions AS
SELECT c.assertion_id,a.mof_id,c.entity_id,e.source,c.value topology,
 e.source||':'||c.namespace||':'||coalesce(c.source_field,'unspecified') method_key,
 c.source_field,c.status,'source_entry_reference'::text assignment_scope,
 false method_complete,
 (c.status NOT LIKE '%failure%' AND lower(trim(c.value)) NOT IN ('','none','null','unknown','error','na','n/a','*')) is_answerable,
 jsonb_build_object('namespace',c.namespace,'source_evidence',c.evidence_json,'method_warning','provider method/version not fully specified') context
FROM mofs.chemistry_assertions c JOIN mofs.accepted_entries a USING(entity_id)
JOIN mofs.entries e USING(entity_id) WHERE c.namespace LIKE 'topology:%'
UNION ALL
SELECT 'core19-topology:'||t.row_no||':'||t.entity_id,t.mof_id,t.entity_id,'core2019',t.topology,
 'core2019:provider_topology:ring_cutoff='||t.ring_cutoff,
 'topologies_individual_with_domains.tsv:topology','provider_unvalidated',t.assignment_scope,false,
 lower(trim(t.topology)) NOT IN ('','none','null','unknown','error','na','n/a','*'),
 jsonb_build_object('filename',t.filename,'ring_cutoff',t.ring_cutoff,'catenated_copies',t.catenated_copies,
 'reported_refcode_unvalidated',t.reported_refcode,'link_rule',t.link_rule,
 'input_sha256',(SELECT value FROM mofs_clean.build_info WHERE key='core2019_topology_sha256'),
 'method_warning','older provider topology; not a fresh calculation on current coordinates')
FROM mofs_clean.core2019_topology_links t;
CREATE VIEW mofs_clean.topology_coverage AS
WITH t AS MATERIALIZED(SELECT DISTINCT entity_id FROM mofs_clean.topology_assertions WHERE is_answerable)
SELECT e.source,count(DISTINCT a.mof_id) retained_materials,
 count(DISTINCT a.mof_id) FILTER(WHERE t.entity_id IS NOT NULL) with_topology
FROM mofs.entries e JOIN mofs.accepted_entries a USING(entity_id) LEFT JOIN t USING(entity_id) GROUP BY e.source;
ANALYZE mofs_clean.observation_decisions;
ANALYZE mofs_clean.arc_membership;
ANALYZE mofs_clean.core2019_topology_input;
