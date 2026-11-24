-- Q26. Isoreticular series of MOF-5: frameworks with MOF-5's net and node as MOFid writes them, counted per
-- linker. MOF-5's MOFid is [O-]C(=O)c1ccc(cc1)C(=O)[O-].[Zn][O]([Zn])([Zn])[Zn] MOFid-v1.pcu.cat0
-- (Bucior et al., Cryst. Growth Des. 2019), so the node is [Zn][O]([Zn])([Zn])[Zn] and the net pcu (single-node).
-- "Isoreticular" is asked here, not stored. Rows with experimental evidence come first; the rest of the series is
-- mostly hypothetical structures. Net and node are named, not looked up from MOF-5's records, so the database can
-- estimate the size of this large family (about 95,000 frameworks) and read the tables in one pass each.
-- The SPARQL form is beside it and gives the same rows.
WITH fw AS MATERIALIZED (
  SELECT DISTINCT b.method, b.framework_id
  FROM mofs_ext.building_unit_claims b
  JOIN mofs_qa.topologies t ON t.framework_id = b.framework_id AND t.topology = 'pcu' AND t.method_key = b.method || ':single-node'
  WHERE b.unit_key = md5('node:' || '[Zn][O]([Zn])([Zn])[Zn]') AND b.role = 'node' AND b.method LIKE 'MOFid:%'
), pairs AS MATERIALIZED (
  SELECT DISTINCT l.unit_key AS linker_key, f.framework_id
  FROM fw f
  JOIN mofs_ext.building_unit_claims l ON l.framework_id = f.framework_id AND l.method = f.method AND l.role = 'linker'
), top AS MATERIALIZED (
  SELECT p.linker_key, count(*) AS frameworks, count(*) FILTER (WHERE fr.experimental_evidence) AS with_experimental_evidence
  FROM pairs p JOIN mofs_qa.frameworks fr ON fr.framework_id = p.framework_id
  GROUP BY 1
)
SELECT 'pcu' AS net, '[Zn][O]([Zn])([Zn])[Zn]' AS node, lu.smiles AS linker, t.frameworks, t.with_experimental_evidence
FROM top t JOIN mofs_ext.building_units lu ON lu.unit_key = t.linker_key
ORDER BY t.with_experimental_evidence DESC, t.frameworks DESC, lu.smiles
LIMIT 25
