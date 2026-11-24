-- N06. How many linker SMILES in CoRE MOF 2025 fail to parse or fail RDKit sanitisation?
WITH core_rep AS (SELECT DISTINCT representation_id FROM mofs_qa.representation_provenance WHERE source = 'core2025')
SELECT c.source, c.namespace, c.method, count(*) AS linker_smiles,
       count(*) FILTER (WHERE NOT c.parses) AS fail_parse,
       count(*) FILTER (WHERE c.parses AND NOT c.sanitizes) AS parse_but_fail_rdkit_sanitize,
       count(*) FILTER (WHERE NOT c.sanitizes) AS fail_sanitize_total
FROM mofs_qa.chemistry c JOIN core_rep USING (representation_id)
WHERE c.namespace = 'smiles:linkers'
GROUP BY 1, 2, 3
