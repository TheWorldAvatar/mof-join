-- Additive interpretation repair. Only retained source rows are used; no new material links.
CREATE SCHEMA mofs_context;
CREATE TABLE mofs_context.build_info(key text PRIMARY KEY,value text NOT NULL);
INSERT INTO mofs_context.build_info VALUES('revision','context-20261029-v1');
CREATE FUNCTION mofs_context.finite_number(v text) RETURNS double precision LANGUAGE sql IMMUTABLE AS $$
 SELECT CASE WHEN v ~ '^[-+]?[0-9]*\.?[0-9]+([eE][-+]?[0-9]+)?$' THEN v::double precision END
$$;
CREATE TABLE mofs_context.core_diameter_input AS
WITH anchor AS (
 SELECT DISTINCT ON(entity_id) * FROM mofs.observations WHERE origin='core2025' ORDER BY entity_id,observation_id
)
SELECT a.*,mofs_context.finite_number(coalesce(r.payload_json::jsonb->>'LCD (Å)',r.payload_json::jsonb#>>'{Zeopp,LCD}')) lcd,
 mofs_context.finite_number(coalesce(r.payload_json::jsonb->>'PLD (Å)',r.payload_json::jsonb#>>'{Zeopp,PLD}')) pld,
 mofs_context.finite_number(coalesce(r.payload_json::jsonb->>'LFPD (Å)',r.payload_json::jsonb#>>'{Zeopp,LFPD}')) lfpd
FROM anchor a JOIN mofs.records r ON r.id=a.record_id;
CREATE TABLE mofs_context.core_observations (LIKE mofs.observations);
INSERT INTO mofs_context.core_observations
SELECT -(a.record_id*2+f.ordinal),a.mof_id,a.entity_id,a.representation_id,a.record_id,f.property,f.value,'angstrom',
 'CoRE2025 provider Zeo++ calculation; probe/protocol not harmonized',a.assignment_scope,a.origin,
 CASE WHEN a.entity_id LIKE 'core2025:csd:%' THEN f.label||' (Å)' ELSE 'Zeopp.'||f.label END,
 f.value::text,'angstrom','usable',
 (a.context_json::jsonb||jsonb_build_object('interpretation_rule','core_diameters_v1','provider_code_commit','64ecfc616ada9b76371b4424be84757b9638dae9',
 'README_definitions_reversed',true,'values_swapped',false,'verification','provider code; full ordering audit; stratified Zeo++ reproduction'))::text,
 'core_diameters_v1'
FROM mofs_context.core_diameter_input a
CROSS JOIN LATERAL (VALUES (0,'LCD','largest_cavity_diameter',a.lcd),(1,'PLD','pore_limiting_diameter',a.pld)) f(ordinal,label,property,value)
WHERE a.pld>=0 AND a.lcd>=a.pld-.001005 AND a.lfpd>=a.pld-.001005 AND a.lfpd<=a.lcd+.001005;
ALTER TABLE mofs_context.core_observations ADD PRIMARY KEY(observation_id);
CREATE UNIQUE INDEX ON mofs_context.core_observations(entity_id,field);
CREATE VIEW mofs_context.observations AS SELECT * FROM mofs_clean.observations UNION ALL SELECT * FROM mofs_context.core_observations;
CREATE VIEW mofs_context.all_observations AS SELECT * FROM mofs_recovered.all_observations
UNION ALL SELECT 'base:'||o.observation_id,o.mof_id,o.representation_id,o.entity_id,o.property,o.value,o.unit,o.method,o.assignment_scope,o.origin,o.status,o.context_json::jsonb FROM mofs_context.core_observations o;
-- Retain the exact conditions of each provider row; do not replace them with rounded SI values.
CREATE TABLE mofs_context.arc_conditions AS
WITH columns AS (
 SELECT t.id,t.locator,
 (SELECT (pos-1)::int FROM jsonb_array_elements_text(t.headers_json::jsonb) WITH ORDINALITY h(name,pos) WHERE name='p(g0)') p0,
 (SELECT (pos-1)::int FROM jsonb_array_elements_text(t.headers_json::jsonb) WITH ORDINALITY h(name,pos) WHERE name='p(g1)') p1,
 (SELECT (pos-1)::int FROM jsonb_array_elements_text(t.headers_json::jsonb) WITH ORDINALITY h(name,pos) WHERE name='f/bar') fugacity
 FROM mofs.source_tables t WHERE t.source='arc' AND t.locator IN ('methane.csv','post_comb_vsa-CO2.csv','post_comb_vsa-N2.csv','pre_comb_4040-CO2.csv','pre_comb_4040-H2.csv','methane_purification-CO2.csv','methane_purification-CH4.csv','landfill-CO2.csv','landfill-CH4.csv')
), raw AS (
 SELECT t.locator source_file,mofs_context.finite_number(r.payload_json::jsonb->>1) temperature_k,
 mofs_context.finite_number(r.payload_json::jsonb->>2) component_pressure_bar,
 mofs_context.finite_number(r.payload_json::jsonb->>t.p0) p0_bar,
 CASE WHEN t.p1 IS NOT NULL THEN mofs_context.finite_number(r.payload_json::jsonb->>t.p1) END p1_bar,
 mofs_context.finite_number(r.payload_json::jsonb->>t.fugacity) fugacity_bar
 FROM columns t JOIN mofs.records r ON r.table_id=t.id
)
SELECT *,count(*) source_rows FROM raw GROUP BY source_file,temperature_k,component_pressure_bar,p0_bar,p1_bar,fugacity_bar;
ALTER TABLE mofs_context.arc_conditions ADD PRIMARY KEY(source_file,temperature_k,component_pressure_bar);
ALTER TABLE mofs_context.arc_conditions ADD COLUMN context jsonb;
UPDATE mofs_context.arc_conditions SET context=jsonb_build_object(
 'interpretation_rule','arc_conditions_v1','source','provider CSV p(g0),p(g1),p/bar,f/bar; DOI 10.1021/acs.chemmater.2c02485 SI Table S6',
 'process',split_part(source_file,'.csv',1),'mixture',p1_bar IS NOT NULL,'pressure_role',CASE WHEN p1_bar IS NULL THEN 'total' ELSE 'component_partial' END,
 'total_pressure_Pa',(p0_bar+coalesce(p1_bar,0))*100000,
 'component_pressure_Pa',component_pressure_bar*100000,'fugacity_bar',fugacity_bar,
 'component_mole_fraction',component_pressure_bar/(p0_bar+coalesce(p1_bar,0)),
 'component_pressures_bar',jsonb_build_object('g0',p0_bar,'g1',p1_bar),
 'gas0',CASE WHEN source_file='methane.csv' THEN 'CH4' ELSE 'CO2' END,
 'gas1',CASE WHEN source_file LIKE 'post_comb%' THEN 'N2' WHEN source_file LIKE 'pre_comb%' THEN 'H2' WHEN source_file='methane.csv' THEN NULL ELSE 'CH4' END,
 'basis','absolute','basis_evidence','inferred_particle_loading_molc_per_unit_cell_and_equilibrium_GCMC_description',
 'charge_model','REPEAT','uncertainty_definition','standard deviation of five production-window averages',
 'paper_rounding_not_used',true);
ANALYZE mofs_context.arc_conditions;

CREATE VIEW mofs_context.adsorption AS
WITH a AS(SELECT o.*,e.source,o.context_json::jsonb || coalesce(ac.context,'{}'::jsonb) ctx
 FROM mofs_clean.observations o JOIN mofs.entries e USING(entity_id) LEFT JOIN mofs_context.arc_conditions ac ON e.source='arc' AND ac.source_file=o.context_json::jsonb->>'gas_and_process_source' AND ac.temperature_k=(o.context_json::jsonb->>'temperature_K')::double precision AND ac.component_pressure_bar=round(((o.context_json::jsonb->>'pressure_Pa')::numeric/100000),6)::double precision WHERE o.property='adsorption_uptake')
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
      WHEN ctx ? 'basis_evidence' THEN ctx->>'basis_evidence' WHEN ctx->>'basis' IN ('absolute','excess') THEN 'inherited_explicit_context' ELSE 'unresolved' END basis_evidence,
 CASE WHEN source='boyd' AND field LIKE '%REPEAT_chg%' THEN 'REPEAT'
      WHEN source='boyd' THEN 'provider_default_unspecified' WHEN ctx ? 'charge_model' THEN ctx->>'charge_model' ELSE 'unspecified' END charge_model,
 CASE WHEN source='boyd' AND field LIKE '%REPEAT_chg%' THEN 'boyd:simulation:REPEAT'
      WHEN source='boyd' THEN 'boyd:simulation:provider_default_unspecified'
      ELSE source||':'||coalesce(method,'unspecified')||':'||coalesce(ctx->>'gas_and_process_source','unspecified') END calculation_key,
 ctx context
FROM a;
