-- M19. Which Zr MOFs without a measured water-stability label are likely water-stable and have good CO₂ uptake?
WITH pred AS (SELECT framework_id, avg(value) AS p_water FROM mofs_qa.observations
              WHERE property = 'water_stability_probability_prediction' AND source = 'core2025' GROUP BY framework_id),
     co2 AS (SELECT framework_id, max(value) AS co2_mmol_g FROM mofs_qa.adsorption_cache
             WHERE benchmark_scenario = 'arc_CO2_N2_post_comb_vsa_adsorption' AND unit = 'mmol/g' GROUP BY framework_id)
SELECT pred.framework_id, m.origin_category,
       (SELECT string_agg(DISTINCT native_key, ', ') FROM mofs_qa.entries e
         WHERE e.framework_id = pred.framework_id AND e.source IN ('core2025', 'arc') AND e.native_key !~ '_repeat$') AS names,
       round(pred.p_water::numeric, 3) AS core2025_predicted_p_water,
       round(co2.co2_mmol_g::numeric, 3) AS arc_postcomb_co2_mmol_g
FROM pred JOIN co2 USING (framework_id) JOIN mofs_qa.frameworks m USING (framework_id)
WHERE pred.framework_id IN (SELECT framework_id FROM mofs.element_presence WHERE element = 'Zr')
  AND pred.framework_id NOT IN (SELECT framework_id FROM mofs_qa.observations WHERE property = 'water_stability_ordinal')
  AND pred.p_water > 0.5
ORDER BY co2.co2_mmol_g DESC
