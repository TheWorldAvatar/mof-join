-- Q27. Metal analogues of MIL-53 (isostructural frameworks): frameworks with the same net and the same linker as a
-- framework named MIL-53, counted per metal node; MIL-47 is the vanadium member. Net, node and linker come from the
-- MOFid run on the structure. MIL-53 stands in for MOF-74, whose net MOFid cannot name. "Isostructural" is asked
-- here, not stored, and only as far as net and linker go: space group and atom positions are not compared, and a
-- framework with a further linker also counts. Only nodes that contain a metal are listed: MOFid also lists the
-- bridging oxygen or hydroxide of the chain as a node of its own.
-- Rows with experimental evidence come first; the rest of the series is mostly hypothetical structures.
-- MATERIALIZED keeps the steps in this order (inlined, the planner chose a plan that ran past 300 s).
-- Asked in SQL so that it starts from MIL-53's linker (indexed unit key). The SPARQL form beside it names the
-- net and the linker and gives the same rows.
WITH ref AS MATERIALIZED (
  SELECT DISTINCT t.topology AS net, t.method_key AS net_method, b.unit_key AS linker_key, b.method
  FROM (SELECT DISTINCT framework_id FROM mofs.names WHERE lower(trim(normalized)) = 'mil-53') n
  JOIN mofs_qa.topologies t ON t.framework_id = n.framework_id
  JOIN mofs_qa.chemistry c ON c.framework_id = n.framework_id
  JOIN mofs_ext.building_unit_claims b ON b.claim_id = c.claim_id AND b.role = 'linker'
  WHERE t.method_key LIKE 'MOFid:%:single-node' AND b.method LIKE 'MOFid:%'
), fw AS MATERIALIZED (
  SELECT DISTINCT r.net, r.linker_key, r.method, b.framework_id
  FROM ref r
  JOIN mofs_ext.building_unit_claims b ON b.unit_key = r.linker_key AND b.method = r.method
  JOIN mofs_qa.topologies t ON t.framework_id = b.framework_id AND t.topology = r.net AND t.method_key = r.net_method
), pairs AS MATERIALIZED (
  SELECT DISTINCT f.net, f.linker_key, nd.unit_key AS node_key, f.framework_id
  FROM fw f
  JOIN mofs_qa.chemistry c ON c.framework_id = f.framework_id AND c.method = f.method AND c.namespace = 'smiles:nodes'
  JOIN mofs_ext.building_unit_claims nd ON nd.claim_id = c.claim_id AND nd.role = 'node'
  WHERE nd.smiles ~ '\[(Li|Be|Na|Mg|Al|K|Ca|Sc|Ti|V|Cr|Mn|Fe|Co|Ni|Cu|Zn|Ga|Rb|Sr|Y|Zr|Nb|Mo|Ru|Rh|Pd|Ag|Cd|In|Sn|Cs|Ba|La|Ce|Pr|Nd|Sm|Eu|Gd|Tb|Dy|Ho|Er|Tm|Yb|Lu|Hf|Ta|W|Re|Os|Ir|Pt|Au|Hg|Tl|Pb|Bi|Th|U)[^a-z]'
)
SELECT p.net, lu.smiles AS linker, nu.smiles AS node, count(*) AS frameworks,
       count(*) FILTER (WHERE fr.experimental_evidence) AS with_experimental_evidence
FROM pairs p
JOIN mofs_ext.building_units lu ON lu.unit_key = p.linker_key
JOIN mofs_ext.building_units nu ON nu.unit_key = p.node_key
JOIN mofs_qa.frameworks fr ON fr.framework_id = p.framework_id
GROUP BY 1, 2, 3
ORDER BY with_experimental_evidence DESC, frameworks DESC, node
LIMIT 25
