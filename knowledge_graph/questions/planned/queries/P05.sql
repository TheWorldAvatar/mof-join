-- P05. What synthesis routes are recorded for UiO-66?
-- One row per procedure; a procedure linked to several frameworks of that name is listed once.
WITH m AS (SELECT DISTINCT framework_id FROM mofs_qa.names WHERE alias = 'uio-66')
SELECT p.source, p.record_id, count(DISTINCT l.framework_id) AS linked_frameworks,
       string_agg(DISTINCT l.scope, ', ' ORDER BY l.scope) AS link_scope,
       p.context_json::jsonb ->> 'filename' AS synmof_structure,
       p.product_name, p.doi, p.synthesis_method,
       coalesce(nullif(p.solvents, ''),
                concat_ws('; ', nullif(p.context_json::jsonb ->> 'solvent1', ''), nullif(p.context_json::jsonb ->> 'solvent2', ''),
                                nullif(p.context_json::jsonb ->> 'solvent3', ''))) AS solvents,
       concat_ws('; ', nullif(p.context_json::jsonb ->> 'additive1', ''), nullif(p.context_json::jsonb ->> 'additive2', ''),
                       nullif(p.context_json::jsonb ->> 'additive3', '')) AS additives_modulators,
       round((p.temperature_k - 273.15)::numeric, 1) AS temperature_c,
       p.duration_h, p.yield_percent
FROM mofs_qa.procedures p
JOIN mofs_qa.procedure_links l ON l.procedure_id = p.record_id
JOIN m ON m.framework_id = l.framework_id
GROUP BY p.source, p.record_id, p.context_json, p.product_name, p.doi, p.synthesis_method, p.solvents, p.temperature_k,
         p.duration_h, p.yield_percent
ORDER BY p.source, p.record_id
