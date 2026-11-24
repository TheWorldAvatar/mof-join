-- M08 (query 1 of 2). Which paper does SynMOF cite for the synthesis of UiO-66?
WITH m AS (SELECT DISTINCT framework_id FROM mofs_qa.names WHERE alias = 'uio-66')
SELECT DISTINCT p.record_id, p.context_json::jsonb ->> 'filename' AS synmof_structure, nullif(p.doi, '') AS stored_doi,
       (SELECT string_agg(DISTINCT c.value, ', ') FROM mofs_qa.chemistry c
         WHERE c.framework_id = l.framework_id AND c.namespace = 'csd_refcode' AND c.source = 'synmof') AS synmof_refcode
FROM mofs_qa.procedures p JOIN mofs_qa.procedure_links l ON l.procedure_id = p.record_id JOIN m ON m.framework_id = l.framework_id
WHERE p.source = 'synmof'
