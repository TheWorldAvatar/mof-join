-- P02. Which Zn-containing MOFs are available, grouped by source database?
SELECT coalesce(e.source, 'ALL (distinct materials)') AS source,
       count(DISTINCT e.framework_id) AS zn_materials,
       count(*) AS zn_source_records
FROM mofs_qa.entries e
WHERE e.framework_id IN (SELECT framework_id FROM mofs.element_presence WHERE element = 'Zn')
GROUP BY GROUPING SETS ((e.source), ())
ORDER BY (e.source IS NULL) DESC, zn_materials DESC
