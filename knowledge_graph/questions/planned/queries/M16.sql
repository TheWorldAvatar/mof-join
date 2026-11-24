-- M16. Is the Boyd–Woo structure str_m3_o2_o8_pcu water-stable?
WITH e AS (SELECT entity_id, framework_id FROM mofs_qa.entries WHERE source = 'boyd' AND native_key = 'str_m3_o2_o8_pcu_sym.1')
SELECT m.framework_id, m.origin_category,
       (SELECT string_agg(DISTINCT source, ', ') FROM mofs_qa.entries x WHERE x.framework_id = m.framework_id) AS sources_for_material,
       (SELECT count(*) FROM mofs_qa.observations o WHERE o.framework_id = m.framework_id
          AND (o.property LIKE 'water_stability%' OR o.property LIKE 'solvent_stability%')) AS stability_observations
FROM mofs_qa.frameworks m WHERE m.framework_id IN (SELECT framework_id FROM e)
