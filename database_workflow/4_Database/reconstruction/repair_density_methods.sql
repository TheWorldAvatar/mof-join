-- Idempotent ingestion repair. No source input or numerical recalculation.
BEGIN;
SELECT pg_advisory_xact_lock(hashtext('mofs-density-method-v1'));
DO $$ BEGIN
 IF NOT EXISTS (SELECT 1 FROM mofs.metadata WHERE key='density_method_repair_v1') THEN
  IF (SELECT count(*) FROM mofs.observations WHERE method LIKE '[[%') <> 4625
     OR EXISTS (SELECT 1 FROM mofs.observations WHERE method LIKE '[[%'
       AND (entity_id NOT LIKE 'mofsimplify:%' OR property <> 'crystal_density'
         OR field <> 'derived_density' OR status <> 'derived' OR rule_id <> 'stage04_v1'))
  THEN RAISE EXCEPTION 'Unexpected population: density method repair refused'; END IF;
  UPDATE mofs.observations SET
   context_json=(coalesce(context_json::jsonb,'{}'::jsonb) || jsonb_build_object(
     'density_route_diagnostics',method::jsonb,'previous_method_literal',method,
     'method_repair','density_method_repair_v1'))::text,
   method='within_row_density_ratios_v1'
  WHERE method LIKE '[[%';
  UPDATE mofs.compat_numeric c SET method=o.method FROM mofs.observations o
   WHERE c.observation_id=o.observation_id AND c.method LIKE '[[%';
  DELETE FROM mofs.method_definitions WHERE method LIKE '[[%';
  INSERT INTO mofs.method_definitions VALUES('within_row_density_ratios_v1',
   'Derived from VSA/GSA, else POAV fraction/gravimetric volume, else PONAV fraction/gravimetric volume; available routes agree within 1%; diagnostics in observation context');
  INSERT INTO mofs.metadata VALUES('density_method_repair_v1',
   '{"observations":4625,"numerical_values_changed":false,"diagnostics":"context_json.density_route_diagnostics"}');
 END IF;
 IF EXISTS(SELECT 1 FROM mofs.observations WHERE method LIKE '[[%')
 OR EXISTS(SELECT 1 FROM mofs.method_definitions WHERE method LIKE '[[%')
 OR (SELECT count(*) FROM mofs.observations WHERE method='within_row_density_ratios_v1'
   AND context_json::jsonb->>'method_repair'='density_method_repair_v1'
   AND context_json::jsonb->'density_route_diagnostics' IS NOT NULL) <> 4625
 THEN RAISE EXCEPTION 'Density method repair validation failed'; END IF;
END $$;
COMMIT;
