DO $$
DECLARE expected jsonb; item record; actual bigint;
BEGIN
 SELECT manifest INTO STRICT expected FROM mofs_recovered.imports WHERE run_id='property-recovery-v1';
 FOR item IN SELECT key,value FROM jsonb_each_text(expected->'counts') LOOP
   EXECUTE format('SELECT count(*) FROM mofs_recovered.%I',item.key) INTO actual;
   IF actual<>item.value::bigint THEN RAISE EXCEPTION 'Count mismatch for %',item.key; END IF;
 END LOOP;
 IF (SELECT count(*) FROM mofs_recovered.fragment_outputs WHERE accepted)<>
    (expected#>>'{fragments,counts,accepted_fragments}')::bigint THEN
   RAISE EXCEPTION 'Accepted fragment count mismatch'; END IF;
 IF (SELECT count(*) FROM mofs_recovered.fragment_outputs WHERE accepted AND NOT sanitizes)<>
    (expected#>>'{fragments,counts,accepted_sanitization_failures}')::bigint THEN
   RAISE EXCEPTION 'Sanitization incorrectly controls admission'; END IF;
 IF EXISTS(SELECT 1 FROM mofs_recovered.fragment_runs f LEFT JOIN mofs.representations r
     ON r.representation_id=f.group_id WHERE f.attachment='exact_retained_input'
       AND (r.representation_id IS NULL OR r.source_sha256 IS DISTINCT FROM f.source_sha256
            OR r.mof_id IS DISTINCT FROM f.mof_id)) THEN
   RAISE EXCEPTION 'Retained structure attachment changed'; END IF;
 IF EXISTS(SELECT 1 FROM mofs_recovered.fragment_outputs f JOIN mofs_recovered.fragment_runs r USING(group_id)
   WHERE f.accepted IS DISTINCT FROM (r.attachment='exact_retained_input' AND f.parses AND NOT f.placeholder)) THEN
   RAISE EXCEPTION 'Fragment admission policy mismatch'; END IF;
 IF EXISTS(SELECT 1 FROM mofs_recovered.pore_observations p JOIN mofs_recovered.csd_entries e USING(refcode)
   LEFT JOIN mofs.identifiers i ON i.key='CSD:'||p.refcode AND i.kind='refcode' AND i.mof_id=p.mof_id
   WHERE NOT e.attachment_ready OR i.mof_id IS NULL OR e.mof_id IS DISTINCT FROM p.mof_id
     OR (e.payload->>'frozen_cif_matches')::boolean IS DISTINCT FROM true
     OR (e.payload->>'frozen_csd_version_matches')::boolean IS DISTINCT FROM true) THEN
   RAISE EXCEPTION 'CSD property attachment invalid'; END IF;
 IF EXISTS(SELECT refcode FROM mofs_recovered.pore_observations GROUP BY refcode HAVING count(*)<>5) THEN
   RAISE EXCEPTION 'Incomplete accepted CSD property bundle'; END IF;
 IF EXISTS(SELECT 1 FROM mofs_recovered.pore_observations
   WHERE (source_field='total_surface_area' AND unit<>'angstrom^2')
      OR (source_field='total_geometric_volume' AND unit<>'angstrom^3')
      OR (source_field IN ('pore_limiting_diameter','max_pore_diameter') AND unit<>'angstrom')
      OR (source_field='num_percolated_dimensions' AND unit<>'dimensionless')) THEN
   RAISE EXCEPTION 'Native CCDC units changed'; END IF;
END $$;
SELECT 'recovery_validation_passed' AS result;
