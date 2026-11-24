-- M13. How many Cu MOFs can be found from the open databases alone?
WITH cu AS (SELECT DISTINCT framework_id FROM mofs_qa.elements WHERE element = 'Cu')
SELECT count(DISTINCT e.framework_id) FILTER (WHERE e.source <> 'csd') AS cu_materials_open_sources,
       count(DISTINCT e.framework_id) AS cu_materials_all_sources_incl_csd,
       count(DISTINCT e.framework_id) - count(DISTINCT e.framework_id) FILTER (WHERE e.source <> 'csd') AS cu_materials_only_in_csd
FROM mofs_qa.entries e JOIN cu USING (framework_id)
