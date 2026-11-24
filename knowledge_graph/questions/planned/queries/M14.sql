-- M14. A question only the CSD can answer, asked where the CSD is not installed (e.g. which CSD entries have a given refcode and R-factor?)
SELECT r.source, r.release_id, r.snapshot, r.redistribution_status,
       (SELECT count(*) FROM mofs_qa.entries e WHERE e.source = 'csd') AS csd_records,
       (SELECT count(*) FROM mofs_qa.observations o WHERE o.source = 'csd' AND o.property ILIKE '%r%factor%') AS r_factor_observations
FROM mofs_qa.source_releases r WHERE r.source = 'csd'
