-- Keys must be true before telling Ontop about them.
DO $$DECLARE t text; cols text; bad boolean; BEGIN
 FOR t,cols IN SELECT * FROM (VALUES
 ('observation_releases','observation_id,release_id'),('source_releases','release_id'),('frameworks','framework_id'),('entries','entity_id'),('representations','representation_id'),
 ('observations','observation_id'),('base_observations','observation_id'),('recovered_observations','observation_id'),('adsorption','observation_id'),('topologies','claim_id'),
 ('procedures','record_id'),('curves','id'),('framework_summary','framework_id'),('points','point_id'),('decompositions','decomposition_id'),('chemistry','claim_id'),('names','framework_id,alias'),('elements','framework_id,element')) x(a,b)
 LOOP
  EXECUTE format('SELECT EXISTS(SELECT 1 FROM mofs_qa.%I GROUP BY %s HAVING count(*)>1)',t,cols) INTO bad;
  IF bad THEN RAISE EXCEPTION 'False Ontop key: %',t; END IF;
  EXECUTE format('SELECT EXISTS(SELECT 1 FROM mofs_qa.%I WHERE %s)',t,
    (SELECT string_agg(trim(x)||' IS NULL',' OR ') FROM unnest(string_to_array(cols,',')) x)) INTO bad;
  IF bad THEN RAISE EXCEPTION 'Null Ontop key: %',t; END IF;
 END LOOP;
 IF (SELECT count(*) FROM mofs_qa.frameworks)<>(SELECT count(*) FROM mofs.frameworks) THEN RAISE EXCEPTION 'Unexpected release'; END IF;
 IF EXISTS(SELECT 1 FROM mofs_qa.observations WHERE method LIKE '[[%') THEN RAISE EXCEPTION 'Metadata repair missing'; END IF;
 IF (SELECT count(*) FROM mofs_qa.observations)<>(SELECT count(*) FROM mofs_context.all_observations) THEN RAISE EXCEPTION 'Recovered observations missing from QA'; END IF;
 IF (SELECT count(*) FROM mofs_qa.chemistry WHERE origin='computed' AND NOT sanitizes)<>
    (SELECT count(*) FROM mofs_recovered.fragment_outputs WHERE accepted AND NOT sanitizes) THEN RAISE EXCEPTION 'Sanitization incorrectly filters QA'; END IF;
 IF EXISTS(SELECT 1 FROM mofs_qa.observations WHERE origin='csd_stored_properties' AND (entity_id IS NOT NULL OR representation_id IS NOT NULL)) THEN RAISE EXCEPTION 'Invented CSD record or geometry assignment'; END IF;
 IF mofs_qa.canonical_gas('Carbon Dioxide')<>'CO2' OR mofs_qa.canonical_gas(' carbon dioxide ')<>'CO2' OR mofs_qa.canonical_gas('CO2')<>'CO2' THEN RAISE EXCEPTION 'CO2 normalization failed'; END IF;
 IF (SELECT count(*) FROM mofs_qa.curves WHERE source='nist')<>(SELECT count(*) FROM mofs_release.nist_curves) THEN RAISE EXCEPTION 'NIST curves lost'; END IF;
 IF (SELECT count(*) FROM mofs_qa.procedures WHERE source='park')<>(SELECT count(*) FROM mofs_release.park_procedures) THEN RAISE EXCEPTION 'Park procedures lost'; END IF;
 IF (SELECT count(*) FROM mofs_qa.procedures WHERE source='synmof')<>(SELECT count(*) FROM mofs_release.synmof_conditions) THEN RAISE EXCEPTION 'SynMOF conditions lost'; END IF;
 IF (SELECT count(*) FROM mofs_qa.framework_summary)<>(SELECT count(*) FROM mofs_release.frameworks) THEN RAISE EXCEPTION 'Framework corrections lost'; END IF;
 IF EXISTS(SELECT 1 FROM mofs_qa.procedure_links l LEFT JOIN mofs_qa.procedures p ON p.record_id=l.procedure_id WHERE p.record_id IS NULL) THEN RAISE EXCEPTION 'Dangling procedure association'; END IF;
 IF EXISTS(SELECT 1 FROM mofs_qa.curve_links l LEFT JOIN mofs_qa.curves c ON c.id=l.isotherm_id WHERE c.id IS NULL) THEN RAISE EXCEPTION 'Dangling curve association'; END IF;
 IF EXISTS(SELECT 1 FROM (SELECT DISTINCT release_id FROM mofs_qa.observation_releases) o LEFT JOIN mofs_qa.source_releases s USING(release_id) WHERE s.release_id IS NULL) THEN RAISE EXCEPTION 'Observation release not listed'; END IF;
END $$;
