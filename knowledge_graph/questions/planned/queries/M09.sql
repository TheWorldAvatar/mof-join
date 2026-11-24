-- M09. Which solvents and temperature does Park et al. give for the synthesis of MOF-5?
-- One row per procedure; a procedure linked to several frameworks of that name is listed once.
WITH m AS (SELECT DISTINCT framework_id FROM mofs_qa.names WHERE alias IN ('mof-5', 'irmof-1'))
SELECT p.record_id, count(DISTINCT l.framework_id) AS linked_frameworks, p.product_name, p.doi, p.solvents,
       round((p.temperature_k - 273.15)::numeric, 1) AS temperature_c, p.duration_h, p.synthesis_method
FROM mofs_qa.procedures p JOIN mofs_qa.procedure_links l ON l.procedure_id = p.record_id JOIN m ON m.framework_id = l.framework_id
WHERE p.source = 'park'
GROUP BY p.record_id, p.product_name, p.doi, p.solvents, p.temperature_k, p.duration_h, p.synthesis_method
ORDER BY p.record_id
