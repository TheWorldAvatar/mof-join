-- N07. Which SMILES namespaces appear in the release, and which database uses each?
SELECT namespace, string_agg(DISTINCT source, ', ') AS sources, count(*) AS claims
FROM mofs_qa.chemistry GROUP BY namespace ORDER BY namespace
