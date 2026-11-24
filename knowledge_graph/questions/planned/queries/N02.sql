-- N02 (query 1 of 2). Does NIST ISODB hold any CO₂/N₂ mixture isotherms for Mg-MOF-74, and what are the component compositions?
WITH m AS (SELECT DISTINCT framework_id FROM mofs_qa.names WHERE alias IN ('mg-mof-74', 'cpo-27-mg', 'mg-cpo-27')),
     c AS (SELECT DISTINCT c.id, c.external_id, c.temperature_k, c.adsorbates_json FROM mofs_qa.curves c
           JOIN mofs_qa.curve_links l ON l.isotherm_id = c.id JOIN m ON m.framework_id = l.framework_id
           WHERE c.source = 'nist' AND jsonb_array_length(c.adsorbates_json::jsonb) > 1)
SELECT (SELECT count(*) FROM c) AS mixture_isotherms_mg_mof_74,
       (SELECT count(*) FROM mofs_qa.curves WHERE source = 'nist' AND jsonb_array_length(adsorbates_json::jsonb) > 1) AS mixture_isotherms_all_nist,
       (SELECT count(*) FROM mofs_qa.curves WHERE source = 'nist' AND jsonb_array_length(adsorbates_json::jsonb) > 1
           AND adsorbates_json ILIKE '%carbon dioxide%' AND adsorbates_json ILIKE '%nitrogen%') AS co2_n2_mixtures_all_nist
