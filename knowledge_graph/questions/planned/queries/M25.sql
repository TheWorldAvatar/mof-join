-- M25. In what units are the NIST CO₂ uptakes for HKUST-1 reported?
WITH h AS (SELECT DISTINCT framework_id FROM mofs_qa.names WHERE alias IN ('hkust-1', 'hkust1', 'cu-btc', 'cubtc', 'mof-199', 'cu3(btc)2')),
     c AS (SELECT DISTINCT c.id, c.uptake_unit, c.pressure_unit, c.status FROM mofs_qa.curves c
           JOIN mofs_qa.curve_links l ON l.isotherm_id = c.id JOIN h ON h.framework_id = l.framework_id
           WHERE c.source = 'nist' AND c.gas = 'CO2')
SELECT c.uptake_unit AS stored_uptake_unit, c.pressure_unit, c.status AS curve_status,
       count(DISTINCT c.id) AS isotherms,
       string_agg(DISTINCT p.status, ', ') AS point_status,
       count(p.*) FILTER (WHERE p.uptake_mmol_g IS NOT NULL) AS points_normalised_to_mmol_g,
       count(p.*) FILTER (WHERE p.uptake_mmol_g IS NULL) AS points_not_normalised
FROM c LEFT JOIN mofs_qa.points p ON p.isotherm_id = c.id
GROUP BY 1, 2, 3 ORDER BY isotherms DESC
