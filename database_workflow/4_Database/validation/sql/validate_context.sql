DO $$ BEGIN
 IF (SELECT count(*) FROM mofs_context.core_observations)<>25130 THEN RAISE EXCEPTION 'Unexpected core diameter count'; END IF;
 IF EXISTS(SELECT 1 FROM mofs_context.core_observations c JOIN mofs.observations o USING(observation_id)) THEN RAISE EXCEPTION 'Observation ID collision'; END IF;
 IF EXISTS(SELECT 1 FROM mofs_context.core_diameter_input WHERE pld<0 OR lcd<pld-.001005 OR lfpd<pld-.001005 OR lfpd>lcd+.001005 OR pld IS NULL OR lcd IS NULL OR lfpd IS NULL) THEN RAISE EXCEPTION 'Invalid retained core diameters'; END IF;
 IF (SELECT count(*) FROM mofs_context.arc_conditions)<>18 THEN RAISE EXCEPTION 'Unexpected ARC condition coverage'; END IF;
 IF EXISTS(SELECT 1 FROM mofs_context.arc_conditions WHERE component_pressure_bar<>p0_bar AND component_pressure_bar<>p1_bar) THEN RAISE EXCEPTION 'ARC partial-pressure mismatch'; END IF;
 IF EXISTS(SELECT 1 FROM mofs_context.arc_conditions WHERE source_file LIKE '%CO2.csv' AND p1_bar IS NULL) THEN RAISE EXCEPTION 'Unexpected pure CO2 scenario'; END IF;
 IF (SELECT sum(source_rows) FROM mofs_context.arc_conditions)<>4359672 THEN RAISE EXCEPTION 'Incomplete retained ARC rows'; END IF;
END $$;
