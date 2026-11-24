-- N32. Who first reported MOF-5, and in what year?
WITH m AS (SELECT DISTINCT framework_id FROM mofs_qa.names WHERE alias IN ('mof-5', 'irmof-1'))
SELECT p.source, min(p.context_json::jsonb #>> '{metadata,date}') AS earliest_park_paper_date,
       count(DISTINCT p.record_id) AS procedures
FROM mofs_qa.procedures p JOIN mofs_qa.procedure_links l ON l.procedure_id = p.record_id JOIN m ON m.framework_id = l.framework_id
GROUP BY 1
