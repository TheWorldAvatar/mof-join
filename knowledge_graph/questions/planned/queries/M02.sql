-- M02 (query 1 of 2). Which measured CO₂ isotherms near 298 K does NIST ISODB hold for Mg-MOF-74, and what uptake do they give at 0.15 bar?
WITH m AS (SELECT DISTINCT framework_id FROM mofs_qa.names WHERE alias IN ('mg-mof-74', 'cpo-27-mg', 'mg-cpo-27')),
     c AS (SELECT DISTINCT c.id, c.external_id, c.doi, c.temperature_k, c.uptake_unit, c.basis, c.method, l.route
           FROM mofs_qa.curves c JOIN mofs_qa.curve_links l ON l.isotherm_id = c.id JOIN m ON m.framework_id = l.framework_id
           WHERE c.source = 'nist' AND c.gas = 'CO2' AND c.temperature_k BETWEEN 293 AND 303),
     p AS (SELECT p.isotherm_id, p.pressure_pa, p.uptake_mmol_g FROM mofs_qa.points p
           WHERE p.isotherm_id IN (SELECT id FROM c) AND p.uptake_mmol_g IS NOT NULL AND p.pressure_pa IS NOT NULL),
     lo AS (SELECT DISTINCT ON (isotherm_id) * FROM p WHERE pressure_pa <= 15000 ORDER BY isotherm_id, pressure_pa DESC),
     hi AS (SELECT DISTINCT ON (isotherm_id) * FROM p WHERE pressure_pa >= 15000 ORDER BY isotherm_id, pressure_pa ASC)
SELECT c.id, c.external_id, c.doi, c.temperature_k, c.uptake_unit AS stored_unit, c.basis, c.method, c.route,
       (SELECT count(*) FROM p WHERE p.isotherm_id = c.id) AS points,
       lo.pressure_pa AS p_below_pa, hi.pressure_pa AS p_above_pa,
       round(CASE WHEN lo.pressure_pa = hi.pressure_pa THEN lo.uptake_mmol_g
                  WHEN lo.pressure_pa IS NOT NULL AND hi.pressure_pa IS NOT NULL
                  THEN lo.uptake_mmol_g + (hi.uptake_mmol_g - lo.uptake_mmol_g) * (15000 - lo.pressure_pa) / (hi.pressure_pa - lo.pressure_pa)
             END::numeric, 3) AS uptake_mmol_g_at_015bar
FROM c LEFT JOIN lo ON lo.isotherm_id = c.id LEFT JOIN hi ON hi.isotherm_id = c.id
ORDER BY c.temperature_k, c.id
