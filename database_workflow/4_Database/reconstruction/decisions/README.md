# Saved-release decisions

- `accepted_release.json`: identity and admission policy of the saved accepted base.
- `arc_frameworks.json`: original and target numerical IDs for eight reviewed ARC
  corrections, each referencing structural evidence in stage 3 by its content hash.

`../reviewed.py` verifies and combines the ARC evidence and ID bindings. The loader
also checks that the original database IDs still refer to the reviewed source
records. These bindings are specific to this release and are not general matching
rules for new datasets.

The accepted-base policy does not describe all revised-release retention behaviour:
the revised release also retains unlinked procedures and measurements.
