-- P06. What is the identity of DUT-67, including its space group and source databases?
WITH d AS (SELECT DISTINCT framework_id FROM mofs_qa.names WHERE alias = 'dut-67')
SELECT e.framework_id, e.source, e.native_key, e.assignment_scope,
       (SELECT string_agg(DISTINCT c.field || '=' || c.value, '; ')
          FROM mofs_qa.crystal_metadata c WHERE c.entity_id = e.entity_id) AS space_group,
       (SELECT string_agg(DISTINCT m.origin_category, ',') FROM mofs_qa.frameworks m WHERE m.framework_id = e.framework_id) AS origin_category
FROM mofs_qa.entries e JOIN d USING (framework_id)
ORDER BY e.framework_id, e.source, e.native_key
