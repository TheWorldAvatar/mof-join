-- Derived query interface. The release schemas remain authoritative.
CREATE TABLE mofs_qa.build_info(key text PRIMARY KEY,value text NOT NULL);
INSERT INTO mofs_qa.build_info VALUES('owner','local-stack-curated-v1'),('built_at',current_timestamp::text);
CREATE VIEW mofs_qa.frameworks AS
SELECT *,experimental_ancestry>0 experimental_evidence,hypothetical_ancestry>0 hypothetical_evidence,
 CASE WHEN experimental_ancestry>0 AND hypothetical_ancestry>0 THEN 'mixed_evidence'
      WHEN experimental_ancestry>0 THEN 'experimental_evidence'
      WHEN hypothetical_ancestry>0 THEN 'hypothetical_evidence'
      WHEN modified_model_ancestry>0 THEN 'modified_model' ELSE 'unresolved' END origin_category
FROM mofs.frameworks;
CREATE VIEW mofs_qa.names AS SELECT DISTINCT framework_id,lower(trim(normalized)) alias FROM mofs.names;
CREATE VIEW mofs_qa.entries AS SELECT * FROM mofs_clean.entries WHERE framework_id IS NOT NULL;
CREATE VIEW mofs_qa.elements AS SELECT DISTINCT framework_id,element FROM mofs.element_presence;
CREATE VIEW mofs_qa.representations AS SELECT representation_id,framework_id,quality,hydrogen_policy,dimension_status,source_sha256,sites,volume_a3,density_g_cm3 FROM mofs.representations;
CREATE VIEW mofs_qa.base_observations AS
SELECT o.observation_id observation_id,o.observation_id base_observation_id,o.framework_id,o.entity_id,
 o.representation_id,o.record_id,o.property,o.value,o.unit,o.method,o.assignment_scope,o.origin,o.field,
 o.raw_json,o.raw_unit,o.status,o.context_json,o.rule_id,e.source,md5(o.unit) unit_id,
 CASE WHEN o.property IN ('thermal_stability_observation','water_stability_ordinal','solvent_stability_observation') THEN 'literature_observation'
 WHEN o.method LIKE '%prediction%' OR o.property LIKE '%prediction%' OR o.property='heat_capacity_prediction' THEN 'prediction'
 WHEN o.status='derived' OR o.method='within_row_density_ratios_v1' THEN 'derived'
 WHEN o.method LIKE 'DFT:%' OR o.method='simulation' THEN 'calculation'
 ELSE 'source_reported_or_calculated' END evidence_kind
FROM mofs_context.observations o JOIN mofs.entries e USING(entity_id);
CREATE VIEW mofs_qa.recovered_observations AS
SELECT p.assertion_id observation_id,NULL::bigint base_observation_id,p.framework_id,NULL::text entity_id,NULL::text representation_id,NULL::bigint record_id,
 p.property,p.value,p.unit,p.method,'material_reference'::text assignment_scope,'csd_stored_properties'::text origin,p.source_field field,
 p.value::text raw_json,p.unit raw_unit,'provider_calculated'::text status,p.context::text context_json,'stored_csd_properties_v1'::text rule_id,'csd'::text source,md5(p.unit) unit_id,'provider_calculated'::text evidence_kind
FROM mofs_recovered.pore_observations p;
CREATE VIEW mofs_qa.observations AS
SELECT observation_id::text observation_id,base_observation_id,framework_id,entity_id,representation_id,record_id,property,value,unit,method,assignment_scope,origin,field,raw_json,raw_unit,status,context_json,rule_id,source,unit_id,evidence_kind FROM mofs_qa.base_observations
UNION ALL SELECT 'recovered:'||observation_id,base_observation_id,framework_id,entity_id,representation_id,record_id,property,value,unit,method,assignment_scope,origin,field,raw_json,raw_unit,status,context_json,rule_id,source,unit_id,evidence_kind FROM mofs_qa.recovered_observations;
CREATE VIEW mofs_qa.units AS SELECT DISTINCT md5(unit) unit_id,unit symbol FROM mofs.observations
 UNION SELECT DISTINCT md5(unit),unit FROM mofs_recovered.pore_observations;
-- Usable topology claims: those of the sources, and the nets of each MOFid run on a retained structure (the runs that
-- also give the computed node and linker fragments below). MOFid writes its single-node net, followed after a comma by
-- its all-node net when it finds a different one; each part that names a net is one claim, labelled by its method.
CREATE TABLE mofs_qa.topologies AS
SELECT assertion_id,framework_id,entity_id,source,topology,method_key,source_field,status,assignment_scope,method_complete,
 is_answerable,context,md5(assertion_id) claim_id
FROM mofs_clean.topology_assertions WHERE is_answerable
UNION ALL
SELECT 'mofid-run:'||r.group_id||':'||p.clustering,r.framework_id,NULL::text,r.source,p.net,
 'MOFid:'||coalesce(r.method_commit,'unspecified')||':'||p.clustering,'topology',r.mofid_status,r.attachment,
 r.method_commit IS NOT NULL AND r.input_recipe IS NOT NULL,true,
 jsonb_build_object('group_id',r.group_id,'mofid_topology',x.t,'catenation',r.identifiers_json->>'cat',
 'input_recipe',r.input_recipe,'source_sha256',r.source_sha256),md5('mofid-run:'||r.group_id||':'||p.clustering)
FROM mofs_recovered.fragment_runs r
CROSS JOIN LATERAL (SELECT r.identifiers_json->>'topology' t) x
CROSS JOIN LATERAL (VALUES ('single-node',trim(split_part(x.t,',',1))),
 ('all-node',CASE WHEN x.t LIKE '%,%' THEN trim(substr(x.t,strpos(x.t,',')+1)) END)) p(clustering,net)
WHERE r.attachment='exact_retained_input' AND r.framework_id IS NOT NULL
 AND lower(p.net) NOT IN ('','none','null','unknown','error','na','n/a','*','mismatch','timeout');
ALTER TABLE mofs_qa.topologies ADD PRIMARY KEY(claim_id);
CREATE INDEX ON mofs_qa.topologies(framework_id);
CREATE INDEX ON mofs_qa.topologies(topology);
ANALYZE mofs_qa.topologies;
CREATE TABLE mofs_qa.chemistry AS
 SELECT md5(c.assertion_id) claim_id,a.framework_id,c.entity_id,e.source,c.namespace,c.value,c.status,c.source_field,
 CASE WHEN c.namespace IN ('smiles:nodes','smiles:linkers') THEN md5(c.entity_id||':'||c.release_id) END decomposition_id,
 NULL::text representation_id,'provider:'||c.release_id method,NULL::boolean parses,NULL::boolean sanitizes,'provider_reported'::text origin
 FROM mofs.chemistry_assertions c JOIN mofs.accepted_entries a USING(entity_id) JOIN mofs.entries e USING(entity_id)
 UNION ALL
 SELECT md5('computed:'||f.group_id||':'||f.role||':'||f.ordinal::text),r.framework_id,NULL::text,'computed_mofid',
 CASE f.role WHEN 'node' THEN 'smiles:nodes' ELSE 'smiles:linkers' END,f.raw_smiles,'computed_fragment',
 'smiles_'||CASE f.role WHEN 'node' THEN 'nodes' ELSE 'linkers' END,
 md5(f.group_id||':'||r.method_commit),f.group_id,'MOFid:'||r.method_commit,f.parses,f.sanitizes,'computed'
 FROM mofs_recovered.fragment_outputs f JOIN mofs_recovered.fragment_runs r USING(group_id) WHERE f.accepted;
ALTER TABLE mofs_qa.chemistry ADD PRIMARY KEY(claim_id);
CREATE INDEX ON mofs_qa.chemistry(framework_id);
CREATE INDEX ON mofs_qa.chemistry(namespace,decomposition_id);
CREATE VIEW mofs_qa.decompositions AS SELECT DISTINCT decomposition_id,framework_id,representation_id,method,source
 FROM mofs_qa.chemistry WHERE decomposition_id IS NOT NULL;
ANALYZE mofs_qa.chemistry;
CREATE VIEW mofs_qa.spacegroups AS SELECT DISTINCT a.framework_id,e.source,c.value FROM mofs_source_data.spacegroup_numbers c JOIN mofs.accepted_entries a USING(entity_id)
 JOIN mofs.entries e USING(entity_id);
-- Same source row, method and representation only: never join pore metrics across different calculations.
CREATE TABLE mofs_qa.geometry AS
SELECT md5(o.entity_id||':'||coalesce(o.record_id::text,'none')||':'||o.method||':'||coalesce(o.representation_id,'none')) profile_id,
 o.entity_id,o.framework_id,o.record_id,o.representation_id,e.source,e.native_key,o.method,
 CASE WHEN count(DISTINCT value) FILTER(WHERE property='pore_limiting_diameter' AND unit='angstrom')=1
 THEN min(value) FILTER(WHERE property='pore_limiting_diameter' AND unit='angstrom') END pld,
 CASE WHEN count(DISTINCT value) FILTER(WHERE property='largest_cavity_diameter' AND unit='angstrom')=1
 THEN min(value) FILTER(WHERE property='largest_cavity_diameter' AND unit='angstrom') END lcd,
 CASE WHEN count(DISTINCT value) FILTER(WHERE property='free_path_cavity_diameter' AND unit='angstrom')=1
 THEN min(value) FILTER(WHERE property='free_path_cavity_diameter' AND unit='angstrom') END lfpd,
 CASE WHEN count(DISTINCT value) FILTER(WHERE property='void_fraction' AND unit='1')=1
 THEN min(value) FILTER(WHERE property='void_fraction' AND unit='1') END void_fraction,
 CASE WHEN count(DISTINCT value) FILTER(WHERE property='surface_area_gravimetric' AND unit='m^2/g')=1
 THEN min(value) FILTER(WHERE property='surface_area_gravimetric' AND unit='m^2/g') END surface_area,
 CASE WHEN count(DISTINCT value) FILTER(WHERE property='void_volume_gravimetric' AND unit='cm^3/g')=1
 THEN min(value) FILTER(WHERE property='void_volume_gravimetric' AND unit='cm^3/g') END pore_volume
FROM mofs_context.observations o JOIN mofs.entries e USING(entity_id)
WHERE property IN ('pore_limiting_diameter','largest_cavity_diameter','free_path_cavity_diameter','void_fraction','surface_area_gravimetric','void_volume_gravimetric')
GROUP BY o.entity_id,o.framework_id,o.record_id,o.representation_id,e.source,e.native_key,o.method;
-- Boyd-Woo diameters: the provider's three columns under corrected headers (mofs_release.boyd_pore_properties),
-- added to the provider geometry profile of the same source row.
UPDATE mofs_qa.geometry g SET pld=p.pore_limiting_diameter,lcd=p.largest_cavity_diameter,lfpd=p.free_path_cavity_diameter
FROM mofs_release.boyd_pore_properties p JOIN mofs_reported.record_values r ON r.dataset='boyd' AND r.row_id=p.row_id
WHERE g.source='boyd' AND g.method='source_geometry' AND g.record_id=r.base_record_id;
ALTER TABLE mofs_qa.geometry ADD COLUMN ccdc_max_pore_diameter double precision;
-- One profile per exact full refcode and stored method; no fabricated source row/representation.
INSERT INTO mofs_qa.geometry(profile_id,entity_id,framework_id,record_id,representation_id,source,native_key,method,pld,ccdc_max_pore_diameter)
SELECT md5('ccdc-stored:'||refcode),NULL,framework_id,NULL,NULL,'csd',refcode,method,
 max(value) FILTER(WHERE source_field='pore_limiting_diameter'),
 max(value) FILTER(WHERE source_field='max_pore_diameter')
FROM mofs_recovered.pore_observations GROUP BY refcode,framework_id,method;
ALTER TABLE mofs_qa.geometry ADD PRIMARY KEY(profile_id);
CREATE INDEX ON mofs_qa.geometry(framework_id,source);
CREATE INDEX ON mofs_qa.geometry(entity_id);
CREATE INDEX ON mofs_qa.geometry(source,native_key);
CREATE TABLE mofs_qa.arc_uptake_membership AS
SELECT child.entity_id,min(am.entity_id) parent_entity_id,bool_and(am.provider_collection_member) provider_collection_member,
 'same retained material and exact provider name after removing terminal _repeat'::text evidence
FROM mofs.entries child JOIN mofs.accepted_entries ca ON ca.entity_id=child.entity_id
JOIN mofs.entries parent ON parent.source='arc' AND parent.native_key=regexp_replace(child.native_key,'_repeat$','')
JOIN mofs_clean.arc_membership am ON am.entity_id=parent.entity_id AND am.framework_id=ca.framework_id
WHERE child.source='arc'
GROUP BY child.entity_id HAVING count(DISTINCT am.entity_id)=1;
ALTER TABLE mofs_qa.arc_uptake_membership ADD PRIMARY KEY(entity_id);
ANALYZE mofs_qa.arc_uptake_membership;

CREATE TABLE mofs_qa.adsorption_cache AS SELECT *,
 CASE WHEN source='boyd' AND field='CO2_uptake_P0.15bar_T298K [mmol/g]' THEN 'boyd_CO2_015bar_298K_default'
 WHEN source='boyd' AND field='CO2_binary_uptake_P0.15bar_T298K [mmol/g]' THEN 'boyd_CO2_N2_provider_mixture'
 WHEN source='arc' AND context->>'gas_and_process_source'='post_comb_vsa-CO2.csv' AND temperature_k=298 AND abs(pressure_pa-15000)<0.001 AND EXISTS(SELECT 1 FROM mofs_qa.arc_uptake_membership am WHERE am.entity_id=mofs_context.adsorption.entity_id AND am.provider_collection_member) THEN 'arc_CO2_N2_post_comb_vsa_adsorption' ELSE NULL END benchmark_scenario,
 (context->>'total_pressure_Pa')::double precision total_pressure_pa,
 (context->>'component_mole_fraction')::double precision component_mole_fraction,context::text interpreted_context
FROM mofs_context.adsorption;
ALTER TABLE mofs_qa.adsorption_cache ADD PRIMARY KEY(observation_id);
CREATE INDEX ON mofs_qa.adsorption_cache(benchmark_scenario);
CREATE INDEX adsorption_scenario_value_idx ON mofs_qa.adsorption_cache(benchmark_scenario,value DESC) WHERE unit='mmol/g';
CREATE INDEX ON mofs_qa.adsorption_cache(framework_id,source,gas);
ANALYZE mofs_qa.adsorption_cache;
CREATE VIEW mofs_qa.adsorption AS SELECT * FROM mofs_qa.adsorption_cache;
-- One procedure with separate product links. No replication of the procedure per candidate material.
CREATE TABLE mofs_qa.procedures AS
SELECT p.*,coalesce(p.context_json::jsonb->>'doi',p.context_json::jsonb->'metadata'->>'doi') doi,
 p.context_json::jsonb->>'name' product_name,p.context_json::jsonb->>'method' synthesis_method,
 (SELECT string_agg(x->>'name','; ' ORDER BY n) FROM jsonb_array_elements(
 CASE WHEN jsonb_typeof(p.context_json::jsonb->'S_precursor')='array' THEN p.context_json::jsonb->'S_precursor' ELSE '[]'::jsonb END) WITH ORDINALITY j(x,n)) solvents,
 t.source
FROM mofs.procedures p JOIN mofs.records r ON r.id=p.record_id JOIN mofs.source_tables t ON t.id=r.table_id;
ALTER TABLE mofs_qa.procedures ADD PRIMARY KEY(record_id);
CREATE VIEW mofs_qa.procedure_links AS SELECT DISTINCT procedure_id,framework_id,scope FROM mofs.procedure_links;
CREATE FUNCTION mofs_qa.canonical_gas(value text) RETURNS text LANGUAGE sql IMMUTABLE AS $$ SELECT CASE WHEN lower(trim(value)) IN ('co2','carbon dioxide') THEN 'CO2' ELSE trim(value) END $$;
CREATE TABLE mofs_qa.curves AS
SELECT i.*,t.source,
 CASE WHEN jsonb_array_length(adsorbates_json::jsonb)=1 THEN mofs_qa.canonical_gas(coalesce(adsorbates_json::jsonb->0->>'formula',adsorbates_json::jsonb->0->>'name')) END gas,
 context_json::jsonb->>'DOI' doi
FROM mofs.isotherms i JOIN mofs.records r ON r.id=i.record_id JOIN mofs.source_tables t ON t.id=r.table_id;
ALTER TABLE mofs_qa.curves ADD PRIMARY KEY(id);
CREATE INDEX ON mofs_qa.curves(source,gas);
CREATE VIEW mofs_qa.curve_links AS SELECT DISTINCT isotherm_id,framework_id,route FROM mofs.curve_links;
CREATE VIEW mofs_qa.points AS SELECT *,isotherm_id::text||':'||point_index||':'||component_index point_id FROM mofs.adsorption_points;
CREATE VIEW mofs_qa.relationships AS SELECT *,md5(left_representation||':'||right_representation||':'||relation) link_id FROM mofs.structural_relationships
UNION ALL SELECT left_representation,right_representation,relation,jsonb_build_object('payload_sha256',payload_sha256,'hydrogen_incomplete',hydrogen_incomplete,'automatic_material_merge',false)::text,md5(left_representation||':'||right_representation||':'||relation) FROM mofs_quality.coordinate_equivalences;
ANALYZE mofs_qa.geometry;
ANALYZE mofs_qa.curves;
ANALYZE mofs_qa.procedures;

-- Expose crystal metadata already preserved in source JSON; no external dataset access.
CREATE TABLE mofs_qa.crystal_metadata AS
SELECT md5(e.entity_id||':spacegroup_symbol:'||r.id) claim_id,a.framework_id,e.entity_id,e.source,
 'spacegroup_symbol'::text field,r.payload_json::jsonb->>'spacegroup_symbol' value
FROM mofs.entries e JOIN mofs.accepted_entries a USING(entity_id)
JOIN mofs.record_links l USING(entity_id) JOIN mofs.records r ON r.id=l.record_id
WHERE e.source='csd' AND r.payload_json::jsonb->>'spacegroup_symbol' IS NOT NULL
UNION ALL
SELECT md5(c.entity_id||':spacegroup_number:'||c.value),a.framework_id,c.entity_id,e.source,
 'spacegroup_number',c.value
FROM mofs_source_data.spacegroup_numbers c JOIN mofs.accepted_entries a USING(entity_id) JOIN mofs.entries e USING(entity_id);
ALTER TABLE mofs_qa.crystal_metadata ADD PRIMARY KEY(claim_id);
CREATE INDEX ON mofs_qa.crystal_metadata(framework_id);
ANALYZE mofs_qa.crystal_metadata;
CREATE VIEW mofs_qa.methods AS
 SELECT DISTINCT md5(source||':'||method) method_id,source,method FROM mofs_qa.observations;
CREATE VIEW mofs_qa.observation_methods AS SELECT observation_id,md5(source||':'||method) method_id FROM mofs_qa.base_observations;
CREATE VIEW mofs_qa.observation_releases AS
 SELECT DISTINCT o.observation_id,tr.release_id FROM mofs_context.observations o
 JOIN mofs.records r ON r.id=o.record_id JOIN mofs.source_table_releases tr ON tr.table_id=r.table_id;
CREATE VIEW mofs_qa.representation_provenance AS
SELECT DISTINCT md5(jsonb_build_array(representation_id,source,source_key,material_origin,representation_origin,evidence)::text) provenance_id,
 representation_id,source,source_key,material_origin,representation_origin,evidence FROM mofs.representation_provenance;

CREATE VIEW mofs_qa.property_definitions AS SELECT * FROM mofs.property_definitions
 UNION ALL SELECT p.property,min(p.unit),'provider_native_definition','Stored CCDC definition; historical settings unavailable; do not infer mass normalization or accessible area'
 FROM mofs_recovered.pore_observations p WHERE NOT EXISTS(SELECT 1 FROM mofs.property_definitions d WHERE d.property=p.property) GROUP BY p.property;
CREATE VIEW mofs_qa.source_releases AS SELECT release_id,source,snapshot,redistribution_status FROM mofs.source_releases
 UNION ALL SELECT 'csd-recovery-20261029','csd','CSD '||(manifest#>>'{csd,csd_version}')||'; API recovery 20261029','restricted_licensed'
 FROM mofs_recovered.imports WHERE run_id='property-recovery-v1';
INSERT INTO mofs_qa.build_info VALUES('recovery_manifest',(SELECT manifest_sha256 FROM mofs_recovered.imports WHERE run_id='property-recovery-v1'));
