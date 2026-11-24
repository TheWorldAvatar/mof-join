-- N36. Which Zn MOFs in CoRE MOF 2025 have a predicted water-stability above 0.5 and a largest cavity diameter above 10 Å?
WITH zn AS (SELECT DISTINCT framework_id FROM mofs_qa.elements WHERE element = 'Zn'),
     pred AS (SELECT entity_id, framework_id, value AS p_water FROM mofs_qa.observations
              WHERE source = 'core2025' AND property = 'water_stability_probability_prediction'),
     lcd AS (SELECT entity_id, value AS lcd FROM mofs_qa.observations
             WHERE source = 'core2025' AND property = 'largest_cavity_diameter')
SELECT count(DISTINCT e.framework_id) AS zn_core2025_materials, count(*) AS core2025_records,
       (array_agg(e.native_key || ' (p=' || round(pred.p_water::numeric, 2) || ', LCD=' || round(lcd.lcd::numeric, 1) || ')'
                  ORDER BY pred.p_water DESC, e.native_key))[1:15] AS examples
FROM pred JOIN lcd USING (entity_id) JOIN zn USING (framework_id) JOIN mofs_qa.entries e USING (entity_id)
WHERE pred.p_water > 0.5 AND lcd.lcd > 10
