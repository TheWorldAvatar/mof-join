-- N03 (query 1 of 2). For a mixture isotherm in the release, is the pressure the total pressure or the CO₂ partial pressure?
WITH c AS (SELECT id, external_id, adsorbates_json FROM mofs_qa.curves
           WHERE source = 'nist' AND jsonb_array_length(adsorbates_json::jsonb) > 1
             AND adsorbates_json ILIKE '%carbon dioxide%' ORDER BY id LIMIT 1)
SELECT c.id, c.external_id, p.point_index, p.component_index, p.species_key, p.pressure_raw, p.pressure_pa,
       p.composition, p.uptake_raw, p.status, left(p.raw_json, 200) AS raw_point
FROM c JOIN mofs_qa.points p ON p.isotherm_id = c.id
ORDER BY p.point_index, p.component_index LIMIT 6
