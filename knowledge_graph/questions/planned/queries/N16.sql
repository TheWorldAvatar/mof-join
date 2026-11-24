-- N16. For the SynMOF procedure for UiO-66, list the steps in order with temperatures and durations.
WITH m AS (SELECT DISTINCT framework_id FROM mofs_qa.names WHERE alias = 'uio-66')
SELECT DISTINCT p.record_id, p.context_json::jsonb ->> 'filename' AS synmof_structure,
       round((p.temperature_k - 273.15)::numeric, 1) AS temperature_c, p.duration_h, p.yield_percent,
       concat_ws('; ', nullif(p.context_json::jsonb ->> 'solvent1', ''), nullif(p.context_json::jsonb ->> 'solvent2', ''),
                       nullif(p.context_json::jsonb ->> 'solvent3', '')) AS solvents,
       concat_ws('; ', nullif(p.context_json::jsonb ->> 'additive1', ''), nullif(p.context_json::jsonb ->> 'additive2', '')) AS additives,
       p.context_json::jsonb ? 'operation' AS has_step_list
FROM mofs_qa.procedures p JOIN mofs_qa.procedure_links l ON l.procedure_id = p.record_id JOIN m ON m.framework_id = l.framework_id
WHERE p.source = 'synmof' ORDER BY p.record_id
