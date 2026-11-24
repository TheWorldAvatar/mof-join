-- N26. Which release of ARC-MOF is loaded, and what is the checksum of the source file?
SELECT r.source, r.release_id, r.snapshot, r.redistribution_status, r.artifact_manifest_json AS artifact_manifest
FROM mofs.source_releases r WHERE r.source = 'arc'
