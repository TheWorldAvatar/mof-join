-- N02 (query 2 of 2). Does NIST ISODB hold any CO₂/N₂ mixture isotherms for Mg-MOF-74, and what are the component compositions?
-- The mixture isotherms linked to Mg-MOF-74, per set of adsorbates and temperature, with the compositions their points give.
WITH m AS (SELECT DISTINCT framework_id FROM mofs_qa.names WHERE alias IN ('mg-mof-74', 'cpo-27-mg', 'mg-cpo-27')),
     c AS (SELECT DISTINCT c.id, c.temperature_k, c.adsorbates_json FROM mofs_qa.curves c
           JOIN mofs_qa.curve_links l ON l.isotherm_id = c.id JOIN m ON m.framework_id = l.framework_id
           WHERE c.source = 'nist' AND jsonb_array_length(c.adsorbates_json::jsonb) > 1)
SELECT c.adsorbates_json AS adsorbates, c.temperature_k,
       (c.adsorbates_json ILIKE '%carbon dioxide%' AND c.adsorbates_json ILIKE '%nitrogen%') AS co2_and_n2,
       count(DISTINCT c.id) AS mixture_isotherms,
       string_agg(DISTINCT p.species_key || '=' || round(p.composition::numeric, 3), ', '
                  ORDER BY p.species_key || '=' || round(p.composition::numeric, 3)) AS compositions
FROM c LEFT JOIN mofs_qa.points p ON p.isotherm_id = c.id AND p.composition IS NOT NULL
GROUP BY 1, 2, 3 ORDER BY 3 DESC, 1, 2
