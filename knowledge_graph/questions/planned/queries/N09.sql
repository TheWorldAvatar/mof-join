-- N09. Which MOFs share the terephthalate (BDC) linker with UiO-66 but have a different metal node?
WITH m AS (SELECT DISTINCT framework_id FROM mofs_qa.names WHERE alias = 'uio-66'),
     uio AS (SELECT namespace, value FROM mofs_qa.chemistry JOIN m USING (framework_id)
             WHERE source = 'computed_mofid' AND namespace IN ('smiles:nodes', 'smiles:linkers')),
     bdc AS (SELECT DISTINCT value FROM uio WHERE namespace = 'smiles:linkers'),
     uio_nodes AS (SELECT DISTINCT value FROM uio WHERE namespace = 'smiles:nodes'),
     dec AS (SELECT DISTINCT decomposition_id, framework_id FROM mofs_qa.chemistry
             WHERE source = 'computed_mofid' AND namespace = 'smiles:linkers' AND value IN (SELECT value FROM bdc)),
     other AS (SELECT DISTINCT d.framework_id, n.value AS node FROM dec d
               JOIN mofs_qa.chemistry n ON n.decomposition_id = d.decomposition_id AND n.namespace = 'smiles:nodes'
               WHERE n.value NOT IN (SELECT value FROM uio_nodes) AND d.framework_id NOT IN (SELECT framework_id FROM m))
SELECT (SELECT string_agg(value, ' | ') FROM bdc) AS uio66_linker_smiles,
       (SELECT string_agg(value, ' | ') FROM uio_nodes) AS uio66_node_smiles,
       count(DISTINCT framework_id) AS materials_same_linker_different_node,
       (SELECT string_agg(node || ' (' || n || ')', '; ') FROM (SELECT node, count(DISTINCT framework_id) n FROM other GROUP BY node ORDER BY 2 DESC LIMIT 8) t) AS top_nodes
FROM other
