-- N01. For HKUST-1 CO₂ isotherms in NIST ISODB, how many report excess uptake, how many absolute, and how many state neither?
WITH h AS (SELECT DISTINCT framework_id FROM mofs_qa.names WHERE alias IN ('hkust-1', 'hkust1', 'cu-btc', 'cubtc', 'mof-199', 'cu3(btc)2'))
SELECT coalesce(c.basis, 'NULL') AS uptake_basis, count(DISTINCT c.id) AS co2_isotherms
FROM mofs_qa.curves c JOIN mofs_qa.curve_links l ON l.isotherm_id = c.id JOIN h ON h.framework_id = l.framework_id
WHERE c.source = 'nist' AND c.gas = 'CO2'
GROUP BY ROLLUP (1) ORDER BY 1
