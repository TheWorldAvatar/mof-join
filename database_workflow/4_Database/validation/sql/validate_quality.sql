DO $$ BEGIN
 IF (SELECT count(*) FROM mofs_quality.observation_overrides)<>1194 THEN RAISE EXCEPTION 'Unexpected area override coverage'; END IF;
 IF (SELECT count(DISTINCT entity_id) FROM mofs_quality.observation_overrides)<>551 THEN RAISE EXCEPTION 'Unexpected area entity coverage'; END IF;
 IF EXISTS(SELECT 1 FROM mofs_quality.withheld_observations) THEN RAISE EXCEPTION 'Unresolved area interpretation in frozen release'; END IF;
 IF EXISTS(SELECT 1 FROM mofs_context.observations o JOIN mofs_quality.observation_overrides f USING(observation_id) WHERE o.value<>f.value OR o.field<>f.field) THEN RAISE EXCEPTION 'Area overrides not exposed'; END IF;
 IF EXISTS(SELECT 1 FROM mofs_context.all_observations o LEFT JOIN mofs.property_definitions p USING(property) LEFT JOIN mofs.method_definitions m USING(method) WHERE p.property IS NULL OR m.method IS NULL) THEN RAISE EXCEPTION 'Missing dictionary definition'; END IF;
 IF EXISTS(SELECT 1 FROM mofs.v_searchable_observations WHERE source='boyd' AND property='adsorption_uptake' AND value=363) THEN RAISE EXCEPTION 'Known fill value exposed'; END IF;
 IF (SELECT count(*) FROM mofs_quality.coordinate_equivalences)<>11 THEN RAISE EXCEPTION 'Observed-coordinate duplicate coverage changed'; END IF;
 IF EXISTS(SELECT 1 FROM mofs_quality.coordinate_equivalences e JOIN mofs.representations a ON a.representation_id=e.left_representation JOIN mofs.representations b ON b.representation_id=e.right_representation WHERE a.coordinate_payload<>b.coordinate_payload OR e.automatic_material_merge) THEN RAISE EXCEPTION 'Invalid equivalence evidence'; END IF;
 IF EXISTS(SELECT 1 FROM mofs_quality.point_overrides WHERE uptake_mmol_g<>uptake_raw*conversion_factor OR composition<0 OR composition>1 OR pressure_pa<0) THEN RAISE EXCEPTION 'Invalid point normalization'; END IF;
 IF EXISTS(SELECT 1 FROM mofs_quality.entry_representation_candidates c JOIN mofs.accepted_entries a USING(entity_id) JOIN mofs.representations r ON r.representation_id=c.single_candidate WHERE candidates=1 AND a.mof_id<>r.mof_id) THEN RAISE EXCEPTION 'Inferred representation crosses material assignment'; END IF;
 IF (SELECT count(*) FROM mofs.records WHERE table_id=17)<>1208075 THEN RAISE EXCEPTION 'ARC process rows not conserved'; END IF;
 IF (SELECT count(*) FROM mofs.record_links WHERE evidence='exact_provider_filename_optional_cif_suffix_v1')<>2754740 THEN RAISE EXCEPTION 'ARC supporting links not conserved'; END IF;
 IF EXISTS(SELECT 1 FROM mofs.record_links l LEFT JOIN mofs.accepted_entries a USING(entity_id) WHERE l.evidence='exact_provider_filename_optional_cif_suffix_v1' AND a.entity_id IS NULL) THEN RAISE EXCEPTION 'Auxiliary row linked outside accepted collection'; END IF;
 IF (SELECT count(*) FROM mofs_quality.point_overrides)<>629 THEN RAISE EXCEPTION 'Unexpected mass-unit conversion coverage'; END IF;
 -- Do not manufacture uniqueness by filtering away another material's source-key match.
 IF EXISTS(WITH keys AS (SELECT source,source_key native_key,representation_id FROM mofs.representation_provenance
 UNION SELECT source,native_key,representation_id FROM mofs.structure_files)
 SELECT 1 FROM mofs_quality.entry_representation_candidates c JOIN mofs.entries e USING(entity_id)
 JOIN mofs.accepted_entries a USING(entity_id) JOIN keys p ON p.source=e.source AND p.native_key=e.native_key
 JOIN mofs.representations r ON r.representation_id=p.representation_id
 WHERE c.candidates=1 AND r.mof_id<>a.mof_id) THEN RAISE EXCEPTION 'Conflicting source-key representation hidden by material filter'; END IF;
 -- Synthetic dimensional controls exercise mixed conventions, zeros and ambiguity.
 IF mofs_quality.area_mapping(100,1000,100,10000,.1,.1)<>'declared_consistent' OR
 mofs_quality.area_mapping(100,100,1000,10000,.1,.1)<>'reversed_consistent' OR
 mofs_quality.area_mapping(100,100,100,10000,1,1)<>'both_consistent_declared_retained' OR
 mofs_quality.area_mapping(0,0,0,10000,1,1)<>'zero_invariant' OR
 mofs_quality.area_mapping(100,5,7,10000,1,1)<>'unresolved' OR
 mofs_quality.area_mapping(100,100,1000,10000,.1,.2)<>'unresolved' THEN RAISE EXCEPTION 'Dimensional control failed'; END IF;
END $$;
