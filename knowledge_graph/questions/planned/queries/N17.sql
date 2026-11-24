-- N17. Which reagents and metal products does the release record for the Park procedures for MOF-5?
WITH m AS (SELECT DISTINCT framework_id FROM mofs_qa.names WHERE alias IN ('mof-5', 'irmof-1')),
     p AS (SELECT DISTINCT p.record_id, p.context_json::jsonb AS j FROM mofs_qa.procedures p
           JOIN mofs_qa.procedure_links l ON l.procedure_id = p.record_id JOIN m ON m.framework_id = l.framework_id WHERE p.source = 'park')
SELECT p.record_id, p.j ->> 'name' AS product_name, k.role, x ->> 'name' AS reagent,
       (SELECT string_agg(c ->> 0 || ' ' || regexp_replace(c ->> 1, '1\.0$', ''), ', ') FROM jsonb_array_elements(x -> 'composition') c) AS amounts
FROM p CROSS JOIN LATERAL (VALUES ('metal precursor', 'M_precursor'), ('organic precursor', 'O_precursor'), ('solvent', 'S_precursor')) k(role, key)
CROSS JOIN LATERAL jsonb_array_elements(CASE WHEN jsonb_typeof(p.j -> k.key) = 'array' THEN p.j -> k.key ELSE '[]'::jsonb END) x
ORDER BY p.record_id, k.role
