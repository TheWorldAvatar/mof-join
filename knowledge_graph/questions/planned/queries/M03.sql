-- M03. What thermal-stability values exist for UiO-66, and which are measured?
WITH m AS (SELECT DISTINCT framework_id FROM mofs_qa.names WHERE alias = 'uio-66')
SELECT o.source, o.property, o.evidence_kind, o.method, o.framework_id, e.native_key,
       round(o.value::numeric, 1) AS value_k, round((o.value - 273.15)::numeric, 1) AS value_c, o.unit
FROM mofs_qa.observations o JOIN m USING (framework_id)
LEFT JOIN mofs_qa.entries e ON e.entity_id = o.entity_id
WHERE o.property IN ('thermal_stability_observation', 'thermal_stability_prediction')
ORDER BY o.evidence_kind, o.source, o.value
