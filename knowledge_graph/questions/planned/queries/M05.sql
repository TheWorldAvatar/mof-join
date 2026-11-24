-- M05. How many MOFs have both a measured water-stability label and a measured decomposition temperature?
WITH ws AS (SELECT DISTINCT framework_id, entity_id FROM mofs_qa.observations
            WHERE property = 'water_stability_ordinal' AND source = 'ws24'),
     td AS (SELECT DISTINCT framework_id, entity_id FROM mofs_qa.observations
            WHERE property = 'thermal_stability_observation' AND source = 'mofsimplify'),
     fam AS (SELECT entity_id, upper(left(value, 6)) AS f FROM mofs_qa.chemistry
             WHERE namespace = 'csd_refcode' AND source IN ('ws24', 'mofsimplify') AND value ~* '^[A-Z]{6}')
SELECT (SELECT count(*) FROM (SELECT framework_id FROM ws INTERSECT SELECT framework_id FROM td) x) AS by_material_id,
       (SELECT count(*) FROM (SELECT f FROM ws JOIN fam USING (entity_id)
                              INTERSECT SELECT f FROM td JOIN fam USING (entity_id)) x) AS by_refcode_family,
       (SELECT count(DISTINCT framework_id) FROM ws) AS ws24_materials,
       (SELECT count(DISTINCT framework_id) FROM td) AS mofsimplify_td_materials
