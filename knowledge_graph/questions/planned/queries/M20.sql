-- M20. Is ARC-MOF DB0-m2_o3_o14_f0_pcu.sym.65 the same structure as the Boyd–Woo str_m2_o3_o14_pcu_sym.65?
WITH e AS (SELECT e.source, e.native_key, e.framework_id, f.representation_id
           FROM mofs_qa.entries e LEFT JOIN mofs.structure_files f ON f.source = e.source AND f.native_key = e.native_key
           WHERE (e.source = 'arc' AND e.native_key = 'DB0-m2_o3_o14_f0_pcu.sym.65')
              OR (e.source = 'boyd' AND e.native_key = 'str_m2_o3_o14_pcu_sym.65'))
SELECT e.source, e.native_key, e.framework_id, e.representation_id,
       (SELECT count(DISTINCT framework_id) FROM e) AS distinct_material_ids,
       (SELECT count(DISTINCT representation_id) FROM e) AS distinct_representations,
       (SELECT coalesce(string_agg(DISTINCT x.relation, ', '), 'none recorded') FROM mofs_qa.relationships x
         WHERE x.left_representation IN (SELECT representation_id FROM e)
           AND x.right_representation IN (SELECT representation_id FROM e)) AS recorded_relationship
FROM e ORDER BY e.source
