-- N25. List the property kinds recorded for UiO-66 with their units, and the OM unit each maps to.
SELECT o.property, o.unit, o.unit_id, d.canonical_unit, string_agg(DISTINCT o.source, ', ') AS sources, count(*) AS observations
FROM mofs_qa.observations o LEFT JOIN mofs_qa.property_definitions d USING (property)
WHERE o.framework_id = ANY (ARRAY(SELECT framework_id FROM mofs_qa.names WHERE alias = 'uio-66'))
GROUP BY 1, 2, 3, 4 ORDER BY 1
