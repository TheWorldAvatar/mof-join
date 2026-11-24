-- Check of the open copy after open_copy_filter.sql and the rebuild of mofs_qa. Counts only: safe to share.
-- Every line of part 1 must read 0.
\set ON_ERROR_STOP 1
\pset footer off
\echo '1. protected data left (every number must be 0)'
SELECT 'mofs_qa.observations from csd' what, count(*) n FROM mofs_qa.observations WHERE source = 'csd'
UNION ALL SELECT 'mofs_qa.geometry from csd', count(*) FROM mofs_qa.geometry WHERE source = 'csd'
UNION ALL SELECT 'mofs_qa.crystal_metadata from csd', count(*) FROM mofs_qa.crystal_metadata WHERE source = 'csd'
UNION ALL SELECT 'mofs_qa.recovered_observations', count(*) FROM mofs_qa.recovered_observations
UNION ALL SELECT 'observations of csd entries', count(*) FROM mofs.observations o JOIN mofs.entries e USING (entity_id) WHERE e.source = 'csd'
UNION ALL SELECT 'observations of CSD-modified CoRE 2025 entries', count(*) FROM mofs.observations o
   JOIN mofs.record_links l ON l.entity_id = o.entity_id JOIN mofs.core2025_import_audit a ON a.record_id = l.record_id WHERE a.origin = 'csd'
UNION ALL SELECT 'raw rows of csd source tables', count(*) FROM mofs.records r JOIN mofs.source_tables t ON t.id = r.table_id WHERE t.source = 'csd'
UNION ALL SELECT 'mofs_reported.rows_csd', count(*) FROM mofs_reported.rows_csd
UNION ALL SELECT 'mofs_reported.csd_models', count(*) FROM mofs_reported.csd_models
UNION ALL SELECT 'mofs_reported.csd with formula, DOI, synonyms or metals', count(*) FROM mofs_reported.csd
   WHERE formula IS NOT NULL OR paper_doi IS NOT NULL OR coalesce(synonyms, '[]') <> '[]' OR coalesce(metals, '[]') <> '[]'
UNION ALL SELECT 'mofs_recovered.csd_entries with payload', count(*) FROM mofs_recovered.csd_entries WHERE coalesce(payload, '{}') <> '{}'
UNION ALL SELECT 'csd structures with coordinates', count(*) FROM mofs.representations r JOIN mofs.representation_provenance p USING (representation_id)
   WHERE p.source = 'csd' AND r.coordinate_payload IS NOT NULL
UNION ALL SELECT 'CSD-modified CoRE 2025 structures with coordinates', count(*) FROM mofs.representations r
   JOIN mofs.core2025_import_audit a USING (representation_id) WHERE a.origin = 'csd' AND r.coordinate_payload IS NOT NULL
UNION ALL SELECT 'fragment runs on csd structures', count(*) FROM mofs_recovered.fragment_runs WHERE source = 'csd'
UNION ALL SELECT 'structure files of csd', count(*) FROM mofs.structure_files WHERE source = 'csd';

\echo '2. what stays (compare with the expected counts in open_copy_lean_export.sql)'
SELECT source, count(*) entries, count(DISTINCT framework_id) frameworks FROM mofs_qa.entries GROUP BY 1 ORDER BY 1;
SELECT 'core2025 raw rows left' what, count(*) n FROM mofs_reported.rows_core2025
UNION ALL SELECT 'frameworks', count(*) FROM mofs_qa.frameworks
UNION ALL SELECT 'frameworks whose only entries are protected', count(*) FROM mofs_qa.frameworks f
   WHERE NOT EXISTS (SELECT 1 FROM mofs_qa.entries e WHERE e.framework_id = f.framework_id AND e.source <> 'csd'
                     AND e.entity_id NOT IN (SELECT l.entity_id FROM mofs.record_links l JOIN mofs.core2025_import_audit a
                                             ON a.record_id = l.record_id WHERE a.origin = 'csd'))
UNION ALL SELECT 'names', count(*) FROM mofs_qa.names
UNION ALL SELECT 'structural relationships (links kept)', count(*) FROM mofs_qa.relationships
UNION ALL SELECT 'observations', count(*) FROM mofs_qa.observations;
SELECT source, count(*) observations FROM mofs_qa.observations GROUP BY 1 ORDER BY 1;

\echo '3. values of other databases attached to a protected structure (kept: their own published values)'
SELECT e.source, o.method, count(*) observations
FROM mofs.observations o JOIN mofs.entries e USING (entity_id)
WHERE o.representation_id IN (SELECT representation_id FROM mofs.representation_provenance WHERE source = 'csd'
                              UNION SELECT representation_id FROM mofs.core2025_import_audit WHERE origin = 'csd')
GROUP BY 1, 2 ORDER BY 3 DESC LIMIT 30;

\echo '4. schemas in the copy (any not named in the README needs a look)'
SELECT n.nspname schema, count(c.oid) tables, pg_size_pretty(sum(pg_total_relation_size(c.oid))) size
FROM pg_namespace n LEFT JOIN pg_class c ON c.relnamespace = n.oid AND c.relkind IN ('r','m','p')
WHERE n.nspname NOT LIKE 'pg\_%' AND n.nspname <> 'information_schema'
GROUP BY 1 ORDER BY 1;
