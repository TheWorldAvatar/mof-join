Saved inputs: `release/` (base PostgreSQL, repaired source data and recovered properties), `registry/` (numerical IDs), `evidence/` (links and historical reference answers).

All 20 files are listed in `4_Database/reconstruction/reference/artifacts.json`. From `database_workflow/`, run `python3 4_Database/build.py check`. Data are distributed separately from Git, subject to source terms. Acceptance rules run automatically during restoration.

`release/arc_auxiliary.postgresql.sql.gz` restores linked ARC process rows and supporting rows joined by unique exact provider filename. Its checksum is pinned alongside the other inputs.

`evidence/source_relationships.jsonl.gz` contains the frozen relationship evidence, endpoint hashes and campaign provenance. It is sufficient for reconstruction; the original campaign checkpoints are not delivery requirements.
