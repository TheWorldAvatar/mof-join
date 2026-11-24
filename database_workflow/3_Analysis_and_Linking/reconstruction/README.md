# Replay saved analysis

Recover the accepted Framework network from exact source records and a verified
cache. Run through `workflow.py --mode reconstruct`; these are supporting modules.

| Modules | Role |
| --- | --- |
| `replay_runtime.py`, `source_staging.py` | Configured inputs and bounded PostgreSQL staging. |
| `assignments.py`, `restore_parts.py`, `restore_direct.py` | Framework IDs, typed links, fragments and accepted decisions. |
| `restore_entities.py`, `core_source_map.py`, `entry_counts.py` | Source identities and record attachments. |
| `scalar_values.py`, `observation_metadata.py`, `restore_observations.py` | Apply stage-2 recipes and attach source values with context. |
| `restore_coordinates.py`, `pinned_coordinates.py`, `pinned_cif_repair.py`, `coordinate_metrics.py` | Recover source coordinates and verify their expected payload hashes. |
| `restore_reported.py`, `restore_curves.py`, `restore_auxiliary.py` | Recover retained records, curves, procedures and source names. |
| `restore_claims.py`, `restore_csd_metadata.py`, `restore_pores.py` | Recover provider assertions and stored descriptors. |
| `restore_overlays.py`, `restore_additional.py`, `restore_reviews.py` | Apply saved acceptance and context decisions. |
| `restore_reference_claims.py`, `restore_query_inputs.py`, `restore_metadata.py` | Qualified references, source topology and provenance. |
| `fingerprints.py` | Compare regenerated rows with saved hashes. |

No new pair matching or fragment/topology calculations run here. Dataset-specific
value recipes are in `2_Interpretation/interpretation/reconstruction/`.

For this exact-release route, the network is rebuilt in the target PostgreSQL
working area, avoiding another full JSONL copy. Stage 4 controls loading and marks
the release complete only after its checks. The cache remains read-only; source
values and coordinates are written only to the run output and target database.
