-- M01. What CO₂ uptake at 0.15 bar and 298 K does the Boyd–Woo database give for the unfunctionalised str_m3_o2_o8_pcu?
WITH e AS (SELECT entity_id, native_key, framework_id FROM mofs_qa.entries
           WHERE source = 'boyd' AND native_key LIKE 'str\_m3\_o2\_o8\_pcu\_sym.%')
SELECT e.native_key, e.framework_id, r.payload_json::jsonb ->> 37 AS functional_groups,
       a.gas, a.temperature_k, a.pressure_pa, a.mixture, a.uptake_basis, a.basis_evidence, a.value, a.unit, a.field
FROM mofs_qa.adsorption_cache a
JOIN e ON e.entity_id = a.entity_id
JOIN mofs.records r ON r.id = a.record_id
WHERE a.framework_id IN (SELECT framework_id FROM e) AND a.source = 'boyd' AND a.gas = 'CO2'
  AND a.temperature_k = 298 AND a.pressure_pa = 15000 AND NOT a.mixture
  AND coalesce(r.payload_json::jsonb ->> 37, '') = ''
ORDER BY e.native_key, a.uptake_basis
