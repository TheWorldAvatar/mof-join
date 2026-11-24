-- N03 (query 2 of 2). For a mixture isotherm in the release, is the pressure the total pressure or the CO₂ partial pressure?
SELECT source, pressure_role, mixture, count(*) AS observations,
       min(total_pressure_pa) AS min_total_pressure_pa, max(total_pressure_pa) AS max_total_pressure_pa
FROM mofs_qa.adsorption_cache GROUP BY 1, 2, 3 ORDER BY 1, 2, 3
