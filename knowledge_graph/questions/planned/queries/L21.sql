-- L21. Which gases does NIST ISODB hold isotherms for on HKUST-1?
WITH h AS (SELECT DISTINCT framework_id FROM mofs_qa.names WHERE alias IN ('hkust-1', 'hkust1', 'cu-btc', 'cubtc', 'mof-199', 'cu3(btc)2'))
SELECT coalesce(nullif(c.gas, ''), 'mixture: ' || (SELECT string_agg(x ->> 'name', ' + ') FROM jsonb_array_elements(c.adsorbates_json::jsonb) x)) AS gas,
       count(DISTINCT c.id) AS isotherms
FROM mofs_qa.curves c JOIN mofs_qa.curve_links l ON l.isotherm_id = c.id JOIN h ON h.framework_id = l.framework_id
WHERE c.source = 'nist' GROUP BY 1 ORDER BY 2 DESC
