-- Query the retained release without requiring a structure link.
-- Stable negative IDs distinguish new source rows from saved positive IDs.
CREATE FUNCTION mofs_qa.reported_id(key text) RETURNS bigint
LANGUAGE sql IMMUTABLE STRICT AS $$ SELECT -(('x'||substr(md5(key),1,15))::bit(60)::bigint)-1 $$;
CREATE FUNCTION mofs_qa.number(value text) RETURNS double precision
LANGUAGE sql IMMUTABLE STRICT AS $$ SELECT mofs_reported.finite_number(value) $$;

CREATE TABLE mofs_qa.reference_targets AS
SELECT DISTINCT substring(key FROM 5) refcode,substring(key FROM 5 FOR 6) family,framework_id
FROM mofs.identifiers WHERE key ~ '^CSD:[A-Z]{6}([0-9]{2})?$';
CREATE INDEX ON mofs_qa.reference_targets(refcode);
CREATE INDEX ON mofs_qa.reference_targets(family);
ANALYZE mofs_qa.reference_targets;

DROP VIEW mofs_qa.procedure_links;
DROP TABLE mofs_qa.procedures;
CREATE TABLE mofs_qa.procedures AS
WITH inputs AS (
 SELECT 'park'::text source,p.row_id,r.base_record_id,p.temperature_k,
        p.reported_data AS payload,p.paper_doi doi,p.product_label product_name,p.flags,p.product_id subject_id
 FROM mofs_release.park_procedures p JOIN mofs_reported.rows r
   ON r.dataset='park' AND r.row_id=p.row_id
 UNION ALL
 SELECT 'synmof',s.row_id,r.base_record_id,s.temperature_c+273.15,
        CASE WHEN jsonb_typeof(s.reported_data)='array' THEN
          (SELECT jsonb_object_agg(t.headers->>(x.n::int-1),x.value)
           FROM jsonb_array_elements(s.reported_data) WITH ORDINALITY x(value,n)
           WHERE t.headers->>(x.n::int-1) IS NOT NULL)
          ELSE s.reported_data END,NULL,s.filename,
        jsonb_build_array(s.assessment),s.row_id
 FROM mofs_release.synmof_conditions s JOIN mofs_reported.rows r
   ON r.dataset='synmof' AND r.row_id=s.row_id
 JOIN mofs_reported.tables t USING(table_id)
)
SELECT coalesce(p.record_id,mofs_qa.reported_id(i.source||':'||i.row_id)) record_id,
 coalesce(p.temperature_k,i.temperature_k) temperature_k,
 coalesce(p.duration_h,CASE WHEN i.source='synmof' THEN mofs_qa.number(i.payload->>'time_h')
   WHEN lower(i.payload->'time'->>1) IN ('h','hr','hrs','hour','hours') THEN mofs_qa.number(i.payload->'time'->>0)
   WHEN lower(i.payload->'time'->>1) IN ('day','days','d') THEN mofs_qa.number(i.payload->'time'->>0)*24
   WHEN lower(i.payload->'time'->>1) IN ('min','minutes','minute') THEN mofs_qa.number(i.payload->'time'->>0)/60 END) duration_h,
 coalesce(p.yield_percent,CASE WHEN i.source='synmof' THEN mofs_qa.number(i.payload->>'Yield_Percent') END) yield_percent,
 coalesce(p.status,'source_reported') status,i.payload::text context_json,
 i.doi,i.product_name,i.payload->>'method' synthesis_method,
 (SELECT string_agg(x->>'name','; ' ORDER BY n) FROM jsonb_array_elements(
  CASE WHEN jsonb_typeof(i.payload->'S_precursor')='array' THEN i.payload->'S_precursor' ELSE '[]'::jsonb END)
  WITH ORDINALITY j(x,n)) solvents,i.source,i.row_id,i.flags,i.subject_id
FROM inputs i LEFT JOIN mofs.procedures p ON p.record_id=i.base_record_id;
ALTER TABLE mofs_qa.procedures ADD PRIMARY KEY(record_id);
CREATE UNIQUE INDEX ON mofs_qa.procedures(source,row_id);
CREATE TABLE mofs_qa.procedure_links AS
SELECT DISTINCT p.record_id procedure_id,l.framework_id,l.scope
FROM mofs_qa.procedures p JOIN mofs.procedure_links l ON l.procedure_id=p.record_id
UNION
SELECT DISTINCT p.record_id,i.framework_id,'reference:'||l.confidence||':'||l.target_scope
FROM mofs_qa.procedures p JOIN mofs_release.accepted_reference_links l
 ON l.source=p.source AND l.subject_id=p.subject_id
JOIN mofs_qa.reference_targets i ON (l.target_scope='full_refcode' AND i.refcode=l.target_refcode)
 OR (l.target_scope='refcode_family' AND i.family=l.target_refcode);
CREATE INDEX ON mofs_qa.procedure_links(procedure_id);
CREATE INDEX ON mofs_qa.procedure_links(framework_id);

DROP VIEW mofs_qa.curve_links;
DROP VIEW mofs_qa.points;
DROP TABLE mofs_qa.curves;
CREATE TABLE mofs_qa.curves AS
SELECT coalesce(i.id,mofs_qa.reported_id('nist:'||c.row_id)) id,
 r.base_record_id record_id,coalesce(i.ordinal,0) ordinal,c.isotherm_id external_id,
 c.temperature_k,c.pressure_unit,c.adsorption_unit uptake_unit,
 coalesce(i.basis,'unknown') basis,
 c.category raw_category,coalesce(i.method,CASE lower(c.category)
 WHEN 'exp' THEN 'source_reported_experiment' WHEN 'sim' THEN 'source_reported_simulation'
 WHEN 'mod' THEN 'source_reported_model' WHEN 'qua' THEN 'unresolved_category_qua'
 ELSE 'unresolved' END) method,
 c.gases::text adsorbates_json,r.payload::text context_json,
 coalesce(i.status,'source_reported') status,'nist'::text source,
 CASE WHEN jsonb_array_length(c.gases)=1 THEN mofs_qa.canonical_gas(coalesce(c.gases->0->>'formula',c.gases->0->>'name')) END gas,
 c.paper_doi doi,c.row_id,c.adsorbent_key,c.adsorbent_name
FROM mofs_release.nist_curves c JOIN mofs_reported.record_values r
 ON r.dataset='nist' AND r.row_id=c.row_id
LEFT JOIN mofs.isotherms i ON i.record_id=r.base_record_id
UNION ALL
SELECT i.id,i.record_id,i.ordinal,i.external_id,i.temperature_k,i.pressure_unit,i.uptake_unit,
 i.basis,i.raw_category,i.method,i.adsorbates_json,i.context_json,i.status,t.source,
 CASE WHEN jsonb_array_length(i.adsorbates_json::jsonb)=1 THEN mofs_qa.canonical_gas(coalesce(i.adsorbates_json::jsonb->0->>'formula',i.adsorbates_json::jsonb->0->>'name')) END,
 i.context_json::jsonb->>'DOI',NULL,NULL,NULL
FROM mofs.isotherms i JOIN mofs.records r ON r.id=i.record_id JOIN mofs.source_tables t ON t.id=r.table_id
WHERE t.source<>'nist';
ALTER TABLE mofs_qa.curves ADD PRIMARY KEY(id);
CREATE UNIQUE INDEX ON mofs_qa.curves(source,row_id);
CREATE INDEX ON mofs_qa.curves(source,gas);
CREATE TABLE mofs_qa.curve_links AS
SELECT DISTINCT c.id isotherm_id,l.framework_id,l.route
FROM mofs_qa.curves c JOIN mofs.curve_links l ON l.isotherm_id=c.id
UNION
SELECT DISTINCT c.id,i.framework_id,'reference:'||l.confidence||':'||l.target_scope
FROM mofs_qa.curves c JOIN mofs_release.accepted_reference_links l
 ON l.source='nist' AND l.subject_id=c.row_id
JOIN mofs_qa.reference_targets i ON (l.target_scope='full_refcode' AND i.refcode=l.target_refcode)
 OR (l.target_scope='refcode_family' AND i.family=l.target_refcode)
WHERE c.source='nist';
CREATE INDEX ON mofs_qa.curve_links(isotherm_id);
CREATE INDEX ON mofs_qa.curve_links(framework_id);

-- Keep original normalized points, including the accepted mass-unit corrections.
-- New curves retain raw values; only explicitly supported dimensions are converted.
CREATE TABLE mofs_qa.additional_points AS
WITH raw AS (
 SELECT c.id isotherm_id,(p.n-1)::bigint point_index,s.n::bigint component_index,
 s.v->>'InChIKey' species_key,mofs_qa.number(p.v->>'pressure') pressure_raw,
 mofs_qa.number(s.v->>'adsorption') uptake_raw,mofs_qa.number(s.v->>'composition') composition,
 p.v::text raw_json,c.pressure_unit,c.uptake_unit,
 CASE WHEN s.v->>'InChIKey'='@total' AND jsonb_array_length(c.adsorbates_json::jsonb)=1 THEN c.adsorbates_json::jsonb->0->>'InChIKey' ELSE s.v->>'InChIKey' END conversion_species
 FROM mofs_qa.curves c
 CROSS JOIN LATERAL jsonb_array_elements(c.context_json::jsonb->'isotherm_data') WITH ORDINALITY p(v,n)
 CROSS JOIN LATERAL (
   SELECT jsonb_build_object('InChIKey','@total','adsorption',p.v->'total_adsorption') v,0::bigint n
   UNION ALL SELECT v,n FROM jsonb_array_elements(coalesce(p.v->'species_data','[]'::jsonb)) WITH ORDINALITY j(v,n)
 ) s
 WHERE c.source='nist' AND c.id<0
), normalized AS (
 SELECT *,pressure_raw*CASE lower(pressure_unit) WHEN 'bar' THEN 100000 WHEN 'pa' THEN 1 WHEN 'kpa' THEN 1000 WHEN 'mpa' THEN 1000000 WHEN 'atm' THEN 101325 END pressure_pa,
 uptake_raw*CASE lower(uptake_unit) WHEN 'mmol/g' THEN 1 WHEN 'mol/kg' THEN 1 WHEN 'mol/g' THEN 1000 WHEN 'mmol/kg' THEN 0.001
 WHEN 'cm3(stp)/g' THEN 1/22.414 WHEN 'ml(stp)/g' THEN 1/22.414
 WHEN 'wt%' THEN CASE WHEN conversion_species='CURLTUGMZLYLDI-UHFFFAOYSA-N' THEN 10/44.0095 END
 WHEN 'mg/g' THEN CASE WHEN conversion_species='CURLTUGMZLYLDI-UHFFFAOYSA-N' THEN 1/44.0095 END
 WHEN 'g/g' THEN CASE WHEN conversion_species='CURLTUGMZLYLDI-UHFFFAOYSA-N' THEN 1000/44.0095 END
 WHEN 'mg/kg' THEN CASE WHEN conversion_species='CURLTUGMZLYLDI-UHFFFAOYSA-N' THEN 0.001/44.0095 END END uptake_mmol_g
 FROM raw
)
SELECT isotherm_id,point_index,component_index,species_key,pressure_raw,pressure_pa,uptake_raw,uptake_mmol_g,composition,
 CASE WHEN pressure_pa IS NOT NULL AND uptake_mmol_g IS NOT NULL THEN 'unit_normalized' ELSE 'unresolved_or_partial_units' END status,
 raw_json,'retained_points_v1; STP=22.414 L/mol; CO2=44.0095 g/mol'::text normalization_rule
FROM normalized;
ALTER TABLE mofs_qa.additional_points ADD PRIMARY KEY(isotherm_id,point_index,component_index);
CREATE VIEW mofs_qa.points AS
SELECT p.*,isotherm_id::text||':'||point_index||':'||component_index point_id FROM mofs_context.adsorption_points p
UNION ALL
SELECT p.*,isotherm_id::text||':'||point_index||':'||component_index point_id FROM mofs_qa.additional_points p;

-- Reference claims are retained with confidence and relationship type. Only
-- accepted material_reference/source_reported_reference claims feed associations.
CREATE VIEW mofs_qa.reference_claims AS
SELECT md5(jsonb_build_array(source,subject_id,target_refcode,relation,method)::text) claim_id,l.*
FROM mofs_reported.links l;
CREATE TABLE mofs_qa.framework_summary AS
SELECT framework_id,representations,origin_category FROM mofs_qa.frameworks;
ALTER TABLE mofs_qa.framework_summary ADD PRIMARY KEY(framework_id);

-- Indexed pairs avoid repeatedly scanning 20 million observation records for E03.
DROP VIEW mofs_qa.observation_releases;
CREATE TABLE mofs_qa.observation_releases AS
SELECT DISTINCT o.observation_id,tr.release_id
FROM mofs_context.observations o JOIN mofs.records r ON r.id=o.record_id
JOIN mofs.source_table_releases tr ON tr.table_id=r.table_id;
ALTER TABLE mofs_qa.observation_releases ADD PRIMARY KEY(observation_id,release_id);
CREATE INDEX ON mofs_qa.observation_releases(release_id);
INSERT INTO mofs_qa.build_info VALUES ('retained_release',
 (SELECT value->>'release' FROM mofs_release.build_info WHERE key='release_metadata'));
ANALYZE mofs_qa.procedures;
ANALYZE mofs_qa.procedure_links;
ANALYZE mofs_qa.curves;
ANALYZE mofs_qa.curve_links;
ANALYZE mofs_qa.additional_points;
ANALYZE mofs_qa.observation_releases;
ANALYZE mofs_qa.framework_summary;

-- Keep SynMOF table variants distinguishable; they are not independent samples.
CREATE VIEW mofs_qa.procedure_variants AS
SELECT p.record_id,s.variant FROM mofs_qa.procedures p
JOIN mofs_reported.synmof s ON s.row_id=p.row_id
WHERE p.source='synmof';
