SELECT x.metal, x.solvent, count(DISTINCT x.record_id) AS procedures, avg(x.ratio) AS avg_mole_ratio
FROM (SELECT DISTINCT p.record_id, m.element AS metal, i.input_id, sp.label AS solvent, a.value AS ratio
      FROM mofs_qa.procedures p
      JOIN mofs_ext.syn_metals m ON m.record_id = p.record_id
      JOIN mofs_ext.syn_inputs i ON i.record_id = p.record_id AND i.role = 'solvent'
      JOIN mofs_ext.syn_species sp ON sp.species_key = i.species_key
      LEFT JOIN mofs_ext.syn_amounts a ON a.input_id = i.input_id
      WHERE p.source = 'synmof' AND m.element IS NOT NULL AND sp.label IS NOT NULL) x
GROUP BY x.metal, x.solvent
HAVING count(DISTINCT x.record_id) >= 10
