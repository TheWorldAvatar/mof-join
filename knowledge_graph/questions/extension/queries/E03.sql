-- observation_releases has a verified (observation_id, release_id) primary key.
-- Aggregate each disjoint observation namespace before joining release metadata.
WITH counts AS (
  SELECT release_id::text AS release_id,count(*) AS n_values
  FROM mofs_qa.observation_releases GROUP BY release_id
  UNION ALL
  SELECT 'csd-recovery-20261029',count(*) FROM mofs_qa.recovered_observations
)
SELECT s.source AS release_source,s.snapshot,s.redistribution_status AS redistribution,
       sum(c.n_values)::bigint AS n_values
FROM counts c JOIN mofs_qa.source_releases s ON s.release_id::text=c.release_id
WHERE s.source IS NOT NULL
GROUP BY s.source,s.snapshot,s.redistribution_status
