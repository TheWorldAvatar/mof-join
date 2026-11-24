SELECT count(DISTINCT r.representation_id) AS structures, count(DISTINCT r.source_sha256) AS distinct_checksums
FROM mofs_qa.representations r
WHERE r.source_sha256 IS NOT NULL
