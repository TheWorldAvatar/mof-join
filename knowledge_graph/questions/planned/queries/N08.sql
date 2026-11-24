-- N08. How is UiO-66 decomposed into building units, and what are its node and linker?
WITH m AS (SELECT DISTINCT framework_id FROM mofs_qa.names WHERE alias = 'uio-66')
SELECT c.source, c.method, c.namespace, c.value, count(DISTINCT c.decomposition_id) AS decompositions,
       count(DISTINCT c.framework_id) AS materials, bool_and(c.sanitizes) AS sanitizes
FROM mofs_qa.chemistry c JOIN m USING (framework_id)
WHERE c.namespace IN ('smiles:nodes', 'smiles:linkers')
GROUP BY 1, 2, 3, 4 ORDER BY 1, 3 DESC, decompositions DESC
