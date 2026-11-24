-- N24. Which databases in the release may be redistributed, and which are restricted?
SELECT r.source, r.snapshot, r.redistribution_status AS release_status, p.redistribution_status AS policy_status
FROM mofs_qa.source_releases r LEFT JOIN mofs.source_policies p USING (source)
ORDER BY r.source, r.snapshot
