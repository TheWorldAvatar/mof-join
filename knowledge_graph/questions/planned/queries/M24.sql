-- M24. Do Park et al. and SynMOF give the same synthesis conditions (solvent, temperature) for the same MOF?
WITH pl AS (SELECT DISTINCT l.framework_id, p.source, p.record_id, p.temperature_k,
                   lower(coalesce(nullif(p.solvents, ''),
                         concat_ws('; ', nullif(p.context_json::jsonb ->> 'solvent1', ''), nullif(p.context_json::jsonb ->> 'solvent2', ''),
                                         nullif(p.context_json::jsonb ->> 'solvent3', '')))) AS solvents
            FROM mofs_qa.procedures p JOIN mofs_qa.procedure_links l ON l.procedure_id = p.record_id),
     pair AS (SELECT a.framework_id, a.record_id AS park_id, b.record_id AS synmof_id,
                     a.temperature_k AS park_t, b.temperature_k AS synmof_t, a.solvents AS park_solv, b.solvents AS synmof_solv
              FROM pl a JOIN pl b USING (framework_id) WHERE a.source = 'park' AND b.source = 'synmof')
SELECT count(DISTINCT framework_id) AS materials_with_both, count(*) AS procedure_pairs,
       count(*) FILTER (WHERE abs(park_t - synmof_t) <= 5) AS pairs_temperature_within_5k,
       count(*) FILTER (WHERE park_solv IS NOT NULL AND synmof_solv IS NOT NULL AND park_solv <> '' AND synmof_solv <> '') AS pairs_both_solvents,
       (array_agg(framework_id || ': park ' || coalesce(round(park_t - 273.15)::text, '?') || 'C [' || coalesce(park_solv, '') || '] vs synmof '
                  || coalesce(round(synmof_t - 273.15)::text, '?') || 'C [' || coalesce(synmof_solv, '') || ']'))[1:10] AS examples
FROM pair
