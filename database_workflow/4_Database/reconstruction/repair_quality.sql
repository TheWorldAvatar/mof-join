-- Interpretation and query-contract repairs; source values and numerical IDs remain intact.
CREATE SCHEMA mofs_quality;
CREATE TABLE mofs_quality.build_info(key text PRIMARY KEY,value text NOT NULL);
INSERT INTO mofs_quality.build_info VALUES('revision','20261030-quality-v1');
CREATE FUNCTION mofs_quality.area_mapping(area float8,g float8,v float8,volume float8,rho float8,coordinate_rho float8)
RETURNS text LANGUAGE sql IMMUTABLE AS $$
 SELECT CASE
 WHEN area=0 AND g=0 AND v=0 THEN 'zero_invariant'
 WHEN area IS NULL OR g IS NULL OR v IS NULL OR volume IS NULL OR rho IS NULL OR coordinate_rho IS NULL
 OR area<=0 OR g<=0 OR v<=0 OR volume<=0 OR rho<=0 OR coordinate_rho<=0
 OR greatest(area,g,v,volume,rho,coordinate_rho) IN ('Infinity'::float8,'NaN'::float8)
 OR abs(rho-coordinate_rho)>.01*abs(coordinate_rho) THEN 'unresolved'
 WHEN abs(v-area*10000/volume)<=.01*abs(area*10000/volume) AND abs(g-area*10000/volume/rho)<=.01*abs(area*10000/volume/rho)
 THEN CASE WHEN abs(g-area*10000/volume)<=.01*abs(area*10000/volume) AND abs(v-area*10000/volume/rho)<=.01*abs(area*10000/volume/rho) THEN 'both_consistent_declared_retained' ELSE 'declared_consistent' END
 WHEN abs(g-area*10000/volume)<=.01*abs(area*10000/volume) AND abs(v-area*10000/volume/rho)<=.01*abs(area*10000/volume/rho) THEN 'reversed_consistent'
 ELSE 'unresolved' END
$$;
CREATE TABLE mofs_quality.area_decisions AS
WITH raw AS (
 SELECT a.entity_id,a.mof_id,ca.representation_id,r.id record_id,p.volume_a3,p.density_g_cm3,r.payload_json::jsonb data
 FROM mofs.accepted_entries a JOIN mofs.record_links l USING(entity_id) JOIN mofs.records r ON r.id=l.record_id
 JOIN mofs.core2025_import_audit ca ON ca.record_id=r.id JOIN mofs.representations p ON p.representation_id=ca.representation_id
 WHERE a.entity_id LIKE 'core2025:si:%'
), v AS (
 SELECT *,mofs_context.finite_number(data#>>'{Zeopp,density}') rho FROM raw
)
SELECT entity_id,mof_id,representation_id,record_id,volume_a3,density_g_cm3,rho,pair.kind,
 pair.area_field,pair.g_field,pair.v_field,pair.area,pair.g,pair.v,
 mofs_quality.area_mapping(pair.area,pair.g,pair.v,volume_a3,rho,density_g_cm3) decision
FROM v CROSS JOIN LATERAL (VALUES
 ('accessible','ASA','GSA','VSA',mofs_context.finite_number(data#>>'{Zeopp,ASA}'),mofs_context.finite_number(data#>>'{Zeopp,GSA}'),mofs_context.finite_number(data#>>'{Zeopp,VSA}')),
 ('nonaccessible','NASA','NGSA','NVSA',mofs_context.finite_number(data#>>'{Zeopp,NASA}'),mofs_context.finite_number(data#>>'{Zeopp,NGSA}'),mofs_context.finite_number(data#>>'{Zeopp,NVSA}'))
) pair(kind,area_field,g_field,v_field,area,g,v);
ALTER TABLE mofs_quality.area_decisions ADD PRIMARY KEY(entity_id,kind);
CREATE TABLE mofs_quality.observation_overrides AS
SELECT o.*,o.value original_value,o.field original_field,d.decision
FROM mofs_clean.observations o JOIN mofs_quality.area_decisions d USING(entity_id)
WHERE o.field IN ('Zeopp.'||d.g_field,'Zeopp.'||d.v_field) AND d.decision='reversed_consistent';
ALTER TABLE mofs_quality.observation_overrides ADD PRIMARY KEY(observation_id);
UPDATE mofs_quality.observation_overrides o SET value=CASE WHEN original_field='Zeopp.'||d.g_field THEN d.v ELSE d.g END,
 field=CASE WHEN original_field='Zeopp.'||d.g_field THEN 'Zeopp.'||d.v_field ELSE 'Zeopp.'||d.g_field END,
 raw_json=(CASE WHEN original_field='Zeopp.'||d.g_field THEN d.v ELSE d.g END)::text,
 status='unit_interpretation_corrected',rule_id='core_si_area_dimensions_v1',
 context_json=(o.context_json::jsonb||jsonb_build_object('interpretation_rule','core_si_area_dimensions_v1',
 'previous_normalized_value',original_value,'previous_source_field',original_field,'density_check','provider_vs_coordinate_within_1_percent',
 'evidence','source area A2 and independently stored cell volume; relative tolerance 0.01','raw_provider_row_preserved',true))::text
FROM mofs_quality.area_decisions d WHERE d.entity_id=o.entity_id AND original_field IN ('Zeopp.'||d.g_field,'Zeopp.'||d.v_field);
CREATE TABLE mofs_quality.withheld_observations AS
SELECT o.observation_id,'area_mapping_unresolved'::text reason FROM mofs_clean.observations o JOIN mofs_quality.area_decisions d USING(entity_id)
WHERE o.field IN ('Zeopp.'||d.g_field,'Zeopp.'||d.v_field) AND d.decision='unresolved';
ALTER TABLE mofs_quality.withheld_observations ADD PRIMARY KEY(observation_id);
CREATE OR REPLACE VIEW mofs_context.observations AS
SELECT o.observation_id,o.mof_id,o.entity_id,o.representation_id,o.record_id,o.property,
 coalesce(f.value,o.value) value,o.unit,o.method,o.assignment_scope,o.origin,coalesce(f.field,o.field) field,
 coalesce(f.raw_json,o.raw_json) raw_json,o.raw_unit,coalesce(f.status,o.status) status,coalesce(f.context_json,o.context_json) context_json,coalesce(f.rule_id,o.rule_id) rule_id
FROM mofs_clean.observations o LEFT JOIN mofs_quality.observation_overrides f USING(observation_id)
WHERE NOT EXISTS(SELECT 1 FROM mofs_quality.withheld_observations w WHERE w.observation_id=o.observation_id)
UNION ALL SELECT * FROM mofs_context.core_observations;
CREATE OR REPLACE VIEW mofs_context.all_observations AS
SELECT 'base:'||o.observation_id observation_key,o.mof_id,o.representation_id,o.entity_id,o.property,o.value,o.unit,o.method,
 o.assignment_scope,o.origin,o.status,o.context_json::jsonb context FROM mofs_context.observations o
UNION ALL SELECT 'recovered:'||p.assertion_id,p.mof_id,NULL::text,NULL::text,p.property,p.value,p.unit,p.method,'material_reference',
 'csd_stored_properties','provider_calculated',p.context FROM mofs_recovered.pore_observations p;
CREATE OR REPLACE VIEW mofs.v_searchable_observations AS SELECT o.*,e.source,e.native_key FROM mofs_context.observations o JOIN mofs.entries e USING(entity_id);
COMMENT ON VIEW mofs.v_searchable_observations IS 'Accepted normalized source observations. Use mofs_context.all_observations to include recovered properties. Raw values remain in mofs.observations.';
INSERT INTO mofs.property_definitions
SELECT property,unit,'provider_stored_calculation','CSD full refcode; provider stored result, not recalculated for every representation'
FROM (SELECT DISTINCT property,unit FROM mofs_recovered.pore_observations) p
WHERE NOT EXISTS(SELECT 1 FROM mofs.property_definitions d WHERE d.property=p.property);
INSERT INTO mofs.method_definitions SELECT DISTINCT method,'provider_stored_calculation' FROM mofs_recovered.pore_observations p
WHERE NOT EXISTS(SELECT 1 FROM mofs.method_definitions d WHERE d.method=p.method);
-- Exact observed coordinates establish a relationship, not complete protonation/sample identity.
CREATE TABLE mofs_quality.coordinate_equivalences AS
WITH hashes AS (SELECT representation_id,mof_id,quality,hydrogen_policy,sha256(coordinate_payload) hash FROM mofs.representations),
 repeated AS(SELECT hash FROM hashes GROUP BY hash HAVING count(DISTINCT mof_id)>1)
SELECT a.representation_id left_representation,b.representation_id right_representation,a.mof_id left_mof_id,b.mof_id right_mof_id,
 encode(a.hash,'hex') payload_sha256,'exact_observed_coordinate_payload'::text relation,
 (a.hydrogen_policy LIKE '%missing%' OR a.quality LIKE '%incomplete%' OR a.quality LIKE '%uncertain%' OR b.hydrogen_policy LIKE '%missing%' OR b.quality LIKE '%incomplete%' OR b.quality LIKE '%uncertain%') hydrogen_incomplete,
 false automatic_material_merge
FROM hashes a JOIN repeated USING(hash) JOIN hashes b ON b.hash=a.hash AND b.representation_id>a.representation_id AND b.mof_id<>a.mof_id;
ALTER TABLE mofs_quality.coordinate_equivalences ADD PRIMARY KEY(left_representation,right_representation);
-- Unique source-entry provenance is evidence for an inferred attachment, not a family broadcast.
CREATE TABLE mofs_quality.entry_representation_candidates AS
WITH source_keys AS (
 SELECT source,source_key native_key,representation_id FROM mofs.representation_provenance
 UNION SELECT source,native_key,representation_id FROM mofs.structure_files
)
SELECT a.entity_id,count(DISTINCT p.representation_id) candidates,min(p.representation_id) single_candidate
FROM mofs.accepted_entries a JOIN mofs.entries e USING(entity_id)
JOIN source_keys p ON p.source=e.source AND p.native_key=e.native_key
JOIN mofs.representations r ON r.representation_id=p.representation_id AND r.mof_id=a.mof_id
WHERE a.assignment_scope='source_structure' GROUP BY a.entity_id;
ALTER TABLE mofs_quality.entry_representation_candidates ADD PRIMARY KEY(entity_id);
CREATE VIEW mofs_quality.observation_representation_links AS
SELECT o.observation_key,o.mof_id,o.entity_id,o.representation_id explicit_representation,
 CASE WHEN o.representation_id IS NOT NULL THEN o.representation_id WHEN o.assignment_scope='source_structure' AND c.candidates=1 THEN c.single_candidate END resolved_representation,
 CASE WHEN o.representation_id IS NOT NULL THEN 'direct' WHEN o.assignment_scope='source_structure' AND c.candidates=1 THEN 'unique_source_structure_key'
 WHEN o.assignment_scope='source_structure' AND c.candidates>1 THEN 'ambiguous_source_provenance' ELSE 'reference_only' END link_status
FROM mofs_context.all_observations o LEFT JOIN mofs_quality.entry_representation_candidates c USING(entity_id);
-- Simple mass-based conversions do not require STP assumptions or structure density.
CREATE TABLE mofs_quality.point_overrides AS
SELECT p.*,i.uptake_unit original_uptake_unit,
 CASE WHEN i.uptake_unit='mol/g' THEN 1000.0::float8 ELSE 0.001::float8 END conversion_factor
FROM mofs.adsorption_points p JOIN mofs.isotherms i ON i.id=p.isotherm_id
WHERE i.uptake_unit IN ('mol/g','mmol/kg') AND p.uptake_mmol_g IS NULL AND p.uptake_raw IS NOT NULL
 AND p.uptake_raw NOT IN ('NaN'::float8,'Infinity'::float8,'-Infinity'::float8)
 AND p.pressure_pa>=0 AND p.pressure_pa NOT IN ('NaN'::float8,'Infinity'::float8)
 AND (p.composition IS NULL OR (p.composition>=0 AND p.composition<=1));
ALTER TABLE mofs_quality.point_overrides ADD PRIMARY KEY(isotherm_id,point_index,component_index);
UPDATE mofs_quality.point_overrides SET uptake_mmol_g=uptake_raw*conversion_factor,status='unit_normalized';
CREATE VIEW mofs_context.adsorption_points AS
SELECT p.isotherm_id,p.point_index,p.component_index,p.species_key,p.pressure_raw,p.pressure_pa,p.uptake_raw,
 coalesce(f.uptake_mmol_g,p.uptake_mmol_g) uptake_mmol_g,p.composition,coalesce(f.status,p.status) status,p.raw_json,
 CASE WHEN f.isotherm_id IS NOT NULL THEN 'mass_units_v1' WHEN p.status='unit_normalized' THEN 'original_normalization' ELSE 'unresolved_or_invalid' END normalization_rule
FROM mofs.adsorption_points p LEFT JOIN mofs_quality.point_overrides f USING(isotherm_id,point_index,component_index);
CREATE VIEW mofs_quality.observation_context AS
SELECT o.observation_key,CASE WHEN a.observation_id IS NOT NULL THEN a.context ELSE o.context END context,
 CASE WHEN a.observation_id IS NOT NULL THEN 'typed_adsorption_context' ELSE 'observation_context' END context_route
FROM mofs_context.all_observations o LEFT JOIN mofs_context.adsorption a ON o.observation_key='base:'||a.observation_id;
ANALYZE mofs_quality.area_decisions;
ANALYZE mofs_quality.entry_representation_candidates;
