# Analysis and linking

Turn interpreted records and structures into evidence-qualified connections.
This stage finds candidate matches, compares structures and builds framework
groups. Similarity links do not transfer properties. Fresh analysis writes a network
bundle; exact-release replay uses the PostgreSQL working area described below.

## Folder guide

| File or folder | Purpose |
| --- | --- |
| [cache.py and decision_cache/](decision_cache/README.md) | Save and replay Framework decisions without copying coordinates. |
| [reconstruction/](reconstruction/README.md) | Replay the complete release from sources and saved decisions. |
| `analyze.py` | Main command: run analysis and write the completed network. |
| `geometry/` | Read coordinates; compare composition, periodic graphs and geometry. |
| [structure_descriptors/](structure_descriptors/README.md) | Extract node/linker fragments and calculate CrystalNets topology. |
| `linking/` | Find candidates, classify evidence and assemble groups, links and observations. |
| [reviewed_evidence/](reviewed_evidence/README.md) | Preserve structural evidence and reviewed record-specific assessments. |
| [runtime/](runtime/README.md) | Control workers, memory, disk indexes, checkpoints and monitoring. |

## Process

1. **Check inputs.** Verify stage 2's interpreted records and manifests.
2. **Find candidates.** Use identifiers, source references and available structural
   descriptors. Names, shared papers or matching formulae alone do not prove identity.
3. **Prepare structures.** Read CIF coordinates and composition. Optionally extract
   node/linker fragments using MOFid's decomposition and calculate topology using
   CrystalNets. These describe individual structures before pair comparison.
4. **Compare pairs.** Use chemical periodic-graph checks and pymatgen's
   StructureMatcher. Preserve settings and outcomes, including unresolved results.
5. **Classify and group.** Distinguish reported references, supported structural
   relationships, candidates and conflicts. Grouping requires direct support to
   each group's anchor; a chain of similar structures is insufficient.
6. **Preserve observations.** Keep original subjects, units, methods and conditions,
   including records that remain unassigned.

Large DOI and adsorbent-reference candidate lists are represented by shared
identifier groups, with explicit source exclusions and dataset filters. This
preserves the exact possible targets without storing every pair. It does not
change accepted Framework assignments.

A file reference identifies the structure a source names; it does not establish
sample identity. Equal topology or MOFid alone does not merge structures.
Fresh grouping requires usable coordinates, carbon and a metal, and excludes
established nonperiodic structures. Missing hydrogen can be explicitly qualified;
disorder and missing heavy-atom sites remain outside this ordered comparison.

## Run

From `database_workflow/`, with one completed stage 2 subfolder per dataset:

```bash
.venv/bin/python 3_Analysis_and_Linking/analyze.py \
  --input output/interpretation --output output/linking \
  --source-root . --geometry compare --catalogue \
  --max-pairs 10000 --workers 4
```

Choose a new output directory. `--source-root` resolves source paths recorded
by extraction. `--catalogue` enables Framework groups and numerical `framework_id` values.
The network contains `framework` entities and `assigned_to_framework` links;
`framework_registry.json` preserves the numerical IDs for later runs. Pass it with
`--framework-registry PATH`. Original source terminology remains unchanged.
Configure the optional native tools using
[structure_descriptors/example.yaml](structure_descriptors/example.yaml) and add
`--features-config PATH`. This option and the `features.jsonl.gz` output name remain
unchanged for compatibility.

| Option | Meaning |
| --- | --- |
| `--geometry off` | No pair comparisons; catalogue creation still parses structures. |
| `--geometry inventory` | Count composition-compatible candidates without comparing them. |
| `--geometry compare` | Compare selected pairs, reusing compatible cached evidence when supplied. |
| `--geometry reuse --comparison-cache PATH` | Reuse verified pair results without fresh comparisons. |
| `--max-pairs N` | Pair budget; `0` removes the limit. |
| `--max-comparison-sites N` | Atom-count guard for expensive comparisons; default 2,000, `0` removes it. |
| `--workers N` | Maximum parallel workers. |

Shared fragments/topology and identifier/provider clues prioritise candidate pairs.
Missing descriptor results do not alone reject a pair. Budgets, failures and timeouts
leave comparisons unresolved; they are not evidence that structures differ.

## Linking code

| Modules in `linking/` | Responsibility |
| --- | --- |
| `candidates.py`, `source_relations.py` | Discover identifiers and source-reported connections. |
| `reference_links.py` | Qualify reported material references using names, papers and metal evidence; accepts records, not a database connection. |
| `preparation.py`, `pair_queue.py`, `structural.py` | Prepare inputs, select pairs and schedule comparisons. |
| `comparison_cache.py`, `saved_comparisons.py`, `evidence.py` | Verify and reuse scientific evidence. |
| `decisions.py`, `admission.py`, `property_checks.py` | Classify relationships, structure eligibility and property assignments. |
| `catalogue.py`, `network.py` | Assign framework IDs and write entities, links and observations. |

`geometry/compare_pairs.py` also supports explicitly selected CIF pairs. Database
representation lookup is provided separately by stage 4.

## Outputs and restart

Stage 4 consumes the completed `network/` bundle:

| File | Contents |
| --- | --- |
| `entities.jsonl.gz` | Source records, structures, identifiers and calculation results. |
| `links.jsonl.gz` | Connections, decisions and supporting evidence. |
| `observations.jsonl.gz` | Properties with original subjects and context. |
| `manifest.json` | Provenance, settings, counts and checksums. |

Diagnostics and comparison results sit beside the network. Reuse
`framework_registry.json` through `--framework-registry` to retain IDs for unchanged
keys. A `FAILED.json` marks incomplete analysis that must not be loaded as completed.

To resume, choose a new output directory and supply previous completed comparisons
or their checkpoint journal with `--comparison-cache`. `--preparation-cache` accepts
a completed coordinate/descriptor inventory containing `preparation.json`; retain
its referenced files. Configure descriptor reuse in its YAML. Inputs, methods and
settings are verified; changed code does not silently inherit old cache signatures.

## Current-release reconstruction

`workflow.py --mode reconstruct` uses [reconstruction/](reconstruction/README.md)
to replay the complete accepted network: Framework assignments, structural links,
calculated fragments and topology, and observation attachments. Provider values
and coordinates are read again from the supplied source files.

This route uses a PostgreSQL working area under stage 4's control to avoid writing
another full copy of the recovered network. It requires the exact cache and source
versions and performs no new pair comparisons. Stage 4 finalizes the release.

The smaller `decision_cache/` format supports fresh research networks. It and the
older `linking/replay.py` saved-data route are separate formats; their bundles
cannot replace the full-release reconstruction package.
