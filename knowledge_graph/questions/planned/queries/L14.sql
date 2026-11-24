-- L14. Which publication (DOI) does CoRE MOF 2025 give for DUT-67?
WITH d AS (SELECT DISTINCT framework_id FROM mofs_qa.names WHERE alias = 'dut-67')
SELECT e.native_key, c.framework_id, c.value AS stored_doi
FROM mofs_qa.chemistry c JOIN d USING (framework_id) JOIN mofs_qa.entries e ON e.entity_id = c.entity_id
WHERE c.source = 'core2025' AND c.namespace = 'core2025:hasReferenceDOI'
