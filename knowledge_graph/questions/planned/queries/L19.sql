-- L19. Is MOF-5 interpenetrated according to CoRE MOF 2025?
WITH e AS (SELECT e.* FROM mofs_qa.entries e
           WHERE e.source = 'core2025' AND e.framework_id = ANY (ARRAY(SELECT framework_id FROM mofs_qa.names WHERE alias IN ('mof-5', 'irmof-1')))),
     s AS (SELECT e.native_key,
                  (SELECT string_agg(DISTINCT substring(c.value FROM '\.(cat[0-9]+)'), ', ') FROM mofs_qa.chemistry c
                    WHERE c.entity_id = e.entity_id AND c.namespace = 'mofid') AS mofid_catenation,
                  (SELECT string_agg(DISTINCT r.payload_json::jsonb ->> 'catenation', ', ') FROM mofs.observations o
                     JOIN mofs.records r ON r.id = o.record_id WHERE o.entity_id = e.entity_id) AS raw_catenation_column
           FROM e)
SELECT mofid_catenation, raw_catenation_column, count(*) AS core2025_structures,
       (array_agg(native_key ORDER BY native_key))[1:5] AS examples
FROM s GROUP BY 1, 2
