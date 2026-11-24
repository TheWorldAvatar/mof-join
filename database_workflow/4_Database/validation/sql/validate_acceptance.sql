-- Read-only assertions; no temporary table or database write is needed.
DO $$DECLARE failures text; BEGIN
 SELECT string_agg(name,', ' ORDER BY name) INTO failures FROM (VALUES
 ('density_method_diagnostics_preserved',(SELECT count(*)=4625 FROM mofs.observations WHERE method='within_row_density_ratios_v1' AND context_json::jsonb->'density_route_diagnostics' IS NOT NULL)),
 ('no_diagnostics_used_as_methods',NOT EXISTS(SELECT 1 FROM mofs.method_definitions WHERE method LIKE '[[%')),
 ('original_material_population',(SELECT count(*)=947640 FROM mofs.mofs)),
 ('original_observations_unchanged',(SELECT count(*)=19665094 FROM mofs.observations)),
 ('known_bad_values_quarantined',(SELECT count(*)=111 FROM mofs_clean.observation_decisions WHERE action='exclude' AND rule_id='boyd_363_failed_row')),
 ('bad_values_not_answerable',NOT EXISTS(SELECT 1 FROM mofs_clean.observations WHERE entity_id LIKE 'boyd:%' AND field='excess_CO2_uptake_P0.15bar_T298K [mmol/g]' AND value=363)),
 ('canonical_copy_targets_retained',NOT EXISTS(SELECT 1 FROM mofs_clean.observation_decisions d JOIN mofs_clean.observation_decisions c ON c.observation_id=d.canonical_observation_id)),
 ('exact_copy_semantics',NOT EXISTS(SELECT 1 FROM mofs_clean.observation_decisions d JOIN mofs.observations a ON a.observation_id=d.observation_id JOIN mofs.observations b ON b.observation_id=d.canonical_observation_id WHERE d.action='source_copy' AND ROW(a.entity_id,a.mof_id,a.representation_id,a.field,a.property,a.value,a.unit,a.method,a.assignment_scope,a.status,a.context_json::jsonb) IS DISTINCT FROM ROW(b.entity_id,b.mof_id,b.representation_id,b.field,b.property,b.value,b.unit,b.method,b.assignment_scope,b.status,b.context_json::jsonb))),
 ('ordinary_uptake_copies_8206',(SELECT count(*)=8206 FROM mofs_clean.observation_decisions d JOIN mofs.observations o USING(observation_id) WHERE action='source_copy' AND field='CO2_uptake_P0.15bar_T298K [mmol/g]')),
 ('ordinary_uptake_count',(SELECT count(*)=324363 FROM mofs_clean.observations WHERE entity_id LIKE 'boyd:%' AND field='CO2_uptake_P0.15bar_T298K [mmol/g]')),
 ('ordinary_uptake_max',(SELECT abs(max(value)-5.955197)<0.000001 FROM mofs_clean.observations WHERE entity_id LIKE 'boyd:%' AND field='CO2_uptake_P0.15bar_T298K [mmol/g]')),
 ('repeat_charge_calculation_preserved',(SELECT count(*)=8206 AND abs(max(value)-6.432732)<0.000001 FROM mofs_clean.observations WHERE entity_id LIKE 'boyd:%' AND field='CO2_uptake_REPEAT_chg_P0.15bar_T298K [mmol/g]')),
 ('repeat_charge_not_deduplicated',NOT EXISTS(SELECT 1 FROM mofs_clean.observation_decisions d JOIN mofs.observations o USING(observation_id) WHERE action='source_copy' AND field LIKE '%REPEAT_chg%')),
 ('arc_methane_filename_context',(SELECT count(*)=484436 AND bool_and(gas='CH4' AND gas_evidence='inferred_source_filename') FROM mofs_clean.adsorption WHERE source='arc' AND context->>'gas_and_process_source'='methane.csv')),
 ('typed_context',(SELECT gas='CO2' AND mixture=false AND uptake_basis='absolute' AND charge_model='REPEAT' AND temperature_k=298 AND pressure_pa=15000 FROM mofs_clean.adsorption WHERE source='boyd' AND field='CO2_uptake_REPEAT_chg_P0.15bar_T298K [mmol/g]' LIMIT 1)),
 ('arc_selected_population',(SELECT count(*)=278819 FROM mofs_clean.arc_membership WHERE provider_collection_member)),
 ('arc_other_population',(SELECT count(*)=241419 FROM mofs_clean.arc_membership WHERE NOT provider_collection_member)),
 ('arc_unknown_is_not_false',(SELECT count(*)>0 FROM mofs_clean.entries WHERE source='arc' AND arc_provider_collection_member IS NULL)),
 ('entry_population_unchanged',(SELECT count(*)=1471546 FROM mofs_clean.entries)),
 ('core_candidates_not_forced',(SELECT count(*)=79 FROM mofs_clean.review_cases WHERE category='unresolved_core_filename')),
 ('qmof_provider_false_conflicts_visible',(SELECT count(*)=3 FROM mofs_clean.review_cases WHERE category='mixed_qmof_provenance' AND evidence->>'provider_synthesized'='false')),
 ('name_is_not_a_unique_key',(SELECT count(distinct mof_id)=7 FROM mofs_clean.names WHERE normalized IN ('zif-8','zif8'))),
 ('optional_topology_population',(SELECT CASE WHEN value='not_in_database' THEN (SELECT count(*)=0 FROM mofs_clean.core2019_topology_input) ELSE (SELECT count(*)=10024 FROM mofs_clean.core2019_topology_input) END FROM mofs_clean.build_info WHERE key='core2019_topology_sha256')),
 ('topology_does_not_assert_coordinate_identity',NOT EXISTS(SELECT 1 FROM mofs_clean.core2019_topology_links WHERE assignment_scope!='source_variant_reference')),
 ('imported_topology_has_links',(SELECT CASE WHEN value='not_in_database' THEN true ELSE EXISTS(SELECT 1 FROM mofs_clean.core2019_topology_links) END FROM mofs_clean.build_info WHERE key='core2019_topology_sha256')),
 ('observation_accounting',(SELECT (SELECT count(*) FROM mofs_clean.observations)+(SELECT count(*) FROM mofs_clean.observation_decisions)=(SELECT count(*) FROM mofs.observations)))) checks(name,passed) WHERE passed IS DISTINCT FROM true;
 IF failures IS NOT NULL THEN RAISE EXCEPTION 'Stage 15 validation failed: %',failures; END IF;
 RAISE NOTICE 'Stage 15: all 26 validation checks passed';
END$$;
