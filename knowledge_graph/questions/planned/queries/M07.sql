-- M07. Which databases hold data on UiO-66, and what does each contribute?
WITH k AS (SELECT source, 'records: ' || count(*) || ' (' || string_agg(DISTINCT native_key, ', ') || ')' AS what
             FROM mofs_qa.entries WHERE framework_id = ANY (ARRAY(SELECT framework_id FROM mofs_qa.names WHERE alias = 'uio-66')) GROUP BY source
           UNION ALL
           SELECT source, 'observations: ' || string_agg(DISTINCT property, ', ')
             FROM mofs_qa.observations WHERE framework_id = ANY (ARRAY(SELECT framework_id FROM mofs_qa.names WHERE alias = 'uio-66')) GROUP BY source
           UNION ALL
           SELECT source, 'geometry profiles: ' || count(*)
             FROM mofs_qa.geometry WHERE framework_id = ANY (ARRAY(SELECT framework_id FROM mofs_qa.names WHERE alias = 'uio-66')) GROUP BY source
           UNION ALL
           SELECT source, 'topology: ' || string_agg(DISTINCT topology, ', ')
             FROM mofs_qa.topologies WHERE framework_id = ANY (ARRAY(SELECT framework_id FROM mofs_qa.names WHERE alias = 'uio-66')) GROUP BY source
           UNION ALL
           SELECT source, 'chemistry: ' || string_agg(DISTINCT namespace, ', ')
             FROM mofs_qa.chemistry WHERE framework_id = ANY (ARRAY(SELECT framework_id FROM mofs_qa.names WHERE alias = 'uio-66')) GROUP BY source
           UNION ALL
           SELECT source, 'crystal metadata: ' || string_agg(DISTINCT field, ', ')
             FROM mofs_qa.crystal_metadata WHERE framework_id = ANY (ARRAY(SELECT framework_id FROM mofs_qa.names WHERE alias = 'uio-66')) GROUP BY source
           UNION ALL
           SELECT p.source, 'synthesis procedures: ' || count(DISTINCT p.record_id)
             FROM mofs_qa.procedures p JOIN mofs_qa.procedure_links l ON l.procedure_id = p.record_id
             WHERE l.framework_id = ANY (ARRAY(SELECT framework_id FROM mofs_qa.names WHERE alias = 'uio-66')) GROUP BY p.source
           UNION ALL
           SELECT c.source, 'isotherms: ' || count(DISTINCT c.id) || ' (' || string_agg(DISTINCT c.gas, ', ') || ')'
             FROM mofs_qa.curves c JOIN mofs_qa.curve_links l ON l.isotherm_id = c.id
             WHERE l.framework_id = ANY (ARRAY(SELECT framework_id FROM mofs_qa.names WHERE alias = 'uio-66')) GROUP BY c.source)
SELECT source, string_agg(what, ' | ' ORDER BY what) AS contributes FROM k GROUP BY source ORDER BY source
