-- L11. What band gap does QMOF report for MOF-5, and how was it computed?
WITH m AS (SELECT DISTINCT framework_id FROM mofs_qa.names WHERE alias IN ('mof-5', 'irmof-1'))
SELECT e.native_key AS qmof_entry, o.framework_id, o.method, round(o.value::numeric, 3) AS bandgap, o.unit, o.evidence_kind
FROM mofs_qa.observations o JOIN m USING (framework_id) JOIN mofs_qa.entries e ON e.entity_id = o.entity_id
WHERE o.property = 'bandgap' AND o.source = 'qmof' ORDER BY e.native_key, o.method
