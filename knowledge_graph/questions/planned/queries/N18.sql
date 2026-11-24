-- N18. How many synthesis procedures are recorded for Zr MOFs, and how many distinct Zr materials do they cover?
WITH zr AS (SELECT DISTINCT framework_id FROM mofs_qa.elements WHERE element = 'Zr')
SELECT coalesce(p.source, 'ALL') AS source, count(DISTINCT p.record_id) AS procedures, count(DISTINCT l.framework_id) AS zr_materials
FROM mofs_qa.procedures p JOIN mofs_qa.procedure_links l ON l.procedure_id = p.record_id JOIN zr ON zr.framework_id = l.framework_id
GROUP BY ROLLUP (p.source) ORDER BY 1
