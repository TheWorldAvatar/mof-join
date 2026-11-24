-- L12. What decomposition temperature does MOFSimplify give for HKUST-1?
WITH h AS (SELECT DISTINCT framework_id FROM mofs_qa.names WHERE alias IN ('hkust-1', 'hkust1', 'cu-btc', 'cubtc', 'mof-199', 'cu3(btc)2'))
SELECT e.native_key, o.framework_id, o.property, o.evidence_kind, round(o.value::numeric, 1) AS value_k,
       round((o.value - 273.15)::numeric, 1) AS value_c, o.unit
FROM mofs_qa.observations o JOIN h USING (framework_id) JOIN mofs_qa.entries e ON e.entity_id = o.entity_id
WHERE o.source = 'mofsimplify' AND o.property IN ('thermal_stability_observation', 'thermal_stability_prediction')
ORDER BY o.property, e.native_key
