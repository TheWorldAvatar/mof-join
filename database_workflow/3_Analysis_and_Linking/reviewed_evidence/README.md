# Reviewed structural evidence

| File | Purpose |
| --- | --- |
| `records/arc_frameworks.json` | Eight reviewed ARC relationships and their structural evidence, identified by content hashes. |
| `records/synmof.json` | Reviewed structural assessments, including no-carbon models and a structure/conditions conflict. |

These records retain their source bindings. Do not apply them to new source
versions without verifying the corresponding records and structures. A flagged
record can remain in the database without becoming an accepted MOF group.

The saved-release policy and numerical ARC ID corrections live in
[stage 4's reconstruction decisions](../../4_Database/reconstruction/decisions/README.md).
Stage 4 checks each correction's evidence hash and original database binding before
installation. The structural evidence here does not itself assign numerical IDs.

Executable comparison rules live in `linking/decisions.py`; fresh structure
eligibility rules live in `linking/admission.py`.
