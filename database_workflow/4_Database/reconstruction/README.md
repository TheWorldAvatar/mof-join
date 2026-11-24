# Reconstruction support

The main route is `workflow.py run --mode reconstruct`, described in
[the workflow guide](../../README.md). It reads the exact source datasets and
replays saved links and calculated results, using Framework IDs throughout.

- `source_release.py`: bounded execution, logs, empty-target checks and checkpoints.
- `release_package.py`: verify the cache inventory and source versions/checksums.
- `finalize_source_release.py`: retain reviews and policies, verify scientific
  rows, and remove the private PostgreSQL work area.
- `reference/reconstruction_cache.json`: small tracked cache inventory; no result rows.
- `reference/source_readers.json`: expected adapters and source-reader settings.
- `reference/framework_policy.json`: active retention and Framework-ID policy.

The large cache belongs in `output/reconstruction_cache/`. Provider data belong in
`starting_datasets/`, including the separately pinned CSD API exports. Exact API
cell volumes come from those exports, rather than rounded CIF cell parameters.
No existing PostgreSQL release is required to reconstruct values.

The cache's `network/` and `analysis/` components carry accepted links, source
addresses, calculation results and evidence. `coordinate_plan.jsonl.gz` carries
addresses and hashes, not atomic coordinates. The command verifies every cache
file against the tracked inventory before loading anything.

`network_export.py`, `network_contract.py` and `network_policy.py` export and audit
base network components. This export alone is not the complete reconstruction
package: the reader also needs analysis evidence, decisions, coordinate addresses
and table fingerprints. `validation/network_package.py` checks the base component's
source-data exclusion policy.

The remaining modules support the older `curated`, `revised` and `replay`
saved-data routes. Their inputs are deliberately separate; missing source bindings
never fall back to copying provider values from an old database.
