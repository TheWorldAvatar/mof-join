SELECT p.source, i.role, count(DISTINCT p.record_id) AS procedures, count(DISTINCT i.input_id) AS inputs,
       count(DISTINCT i.species_key) AS species
FROM mofs_qa.procedures p JOIN mofs_ext.syn_inputs i ON i.record_id = p.record_id
WHERE p.source IS NOT NULL AND i.role IS NOT NULL AND i.species_key IS NOT NULL
GROUP BY p.source, i.role
