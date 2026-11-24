-- L10. What space group does QMOF give for HKUST-1?
WITH h AS (SELECT DISTINCT framework_id FROM mofs_qa.names WHERE alias IN ('hkust-1', 'hkust1', 'cu-btc', 'cubtc', 'mof-199', 'cu3(btc)2'))
SELECT c.framework_id, e.native_key AS qmof_entry, c.field, c.value
FROM mofs_qa.crystal_metadata c JOIN h USING (framework_id) JOIN mofs_qa.entries e ON e.entity_id = c.entity_id
WHERE c.source = 'qmof' ORDER BY e.native_key
