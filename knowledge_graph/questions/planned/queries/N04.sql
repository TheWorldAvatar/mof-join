-- N04. Where two databases give different pore limiting diameters for the same material, what does the release report: an average, one value, or none?
WITH h AS (SELECT DISTINCT framework_id FROM mofs_qa.names WHERE alias = 'uio-66'),
     g AS (SELECT g.framework_id, g.source, g.method, g.native_key, g.pld FROM mofs_qa.geometry g JOIN h USING (framework_id) WHERE g.pld >= 0)
SELECT framework_id, source, method, native_key, round(pld::numeric, 3) AS pld_A,
       (SELECT round((max(pld) - min(pld))::numeric, 3) FROM g g2 WHERE g2.framework_id = g.framework_id) AS spread_within_material_A
FROM g ORDER BY framework_id, source, method
