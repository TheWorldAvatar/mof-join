-- N35. What is the N₂ uptake of ZIF-8 at 77 K and 1 bar in the release?
WITH c AS (SELECT DISTINCT c.id, c.external_id, c.doi, c.temperature_k, c.uptake_unit, c.basis FROM mofs_qa.curves c
           JOIN mofs_qa.curve_links l ON l.isotherm_id = c.id
           WHERE c.source = 'nist' AND c.gas = 'Nitrogen' AND c.temperature_k BETWEEN 76 AND 78
             AND l.framework_id = ANY (ARRAY(SELECT framework_id FROM mofs_qa.names WHERE alias = 'zif-8'))),
     p AS (SELECT p.isotherm_id, p.pressure_pa,
                  coalesce(p.uptake_mmol_g, CASE WHEN c.uptake_unit = 'cm3(STP)/g' THEN p.uptake_raw / 22.414 END) AS q
           FROM mofs_qa.points p JOIN c ON c.id = p.isotherm_id WHERE p.pressure_pa IS NOT NULL),
     lo AS (SELECT DISTINCT ON (isotherm_id) * FROM p WHERE q IS NOT NULL AND pressure_pa <= 100000 ORDER BY isotherm_id, pressure_pa DESC),
     hi AS (SELECT DISTINCT ON (isotherm_id) * FROM p WHERE q IS NOT NULL AND pressure_pa >= 100000 ORDER BY isotherm_id, pressure_pa ASC)
SELECT c.id, c.doi, c.temperature_k, c.uptake_unit AS stored_unit, c.basis,
       round(lo.pressure_pa::numeric) AS p_below_pa, round(hi.pressure_pa::numeric) AS p_above_pa,
       round(CASE WHEN lo.pressure_pa = hi.pressure_pa THEN lo.q
                  WHEN lo.pressure_pa IS NOT NULL AND hi.pressure_pa IS NOT NULL
                  THEN lo.q + (hi.q - lo.q) * (100000 - lo.pressure_pa) / (hi.pressure_pa - lo.pressure_pa) END::numeric, 2) AS uptake_mmol_g_at_1bar
FROM c LEFT JOIN lo ON lo.isotherm_id = c.id LEFT JOIN hi ON hi.isotherm_id = c.id
ORDER BY uptake_mmol_g_at_1bar NULLS LAST, c.id
