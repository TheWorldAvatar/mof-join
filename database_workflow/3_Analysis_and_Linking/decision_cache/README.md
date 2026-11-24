# Reusable Framework decisions

Save the network's decisions so the same sources can be rebuilt without repeating
structure comparisons, fragment decomposition or topology calculations.

The cache contains:

- **Source bindings:** dataset versions, file hashes and source-record fingerprints.
- **Derived entities:** Framework IDs and grouping rules, calculated fragments,
  topology results and their methods.
- **Links:** endpoints, relationship types, confidence/status and supporting evidence.

It does not copy source records, reported observations or coordinate payloads.
Those are rebuilt from the supplied datasets. The final database can therefore
contain source coordinates even though the decision cache does not.

## Save decisions

From `database_workflow/`, after a completed source-based analysis:

```bash
.venv/bin/python 3_Analysis_and_Linking/cache.py freeze \
  --analysis output/run/3_Analysis_and_Linking \
  --interpretation output/run/2_Interpretation \
  --config 1_Extraction/datasets.yaml --output output/decisions
```

Use `--datasets id1,id2` if the analysis used a subset. Keep this directory alongside
its matching code version. No database connection or dump is needed to create it.

## Reconstruct

Supply the same dataset files and interpretation settings. To compare with the
database built from the frozen analysis (`mofs_source_baseline`), run:

```bash
createdb mofs_reconstructed
.venv/bin/python workflow.py run --mode reconstruct \
  --decision-cache output/decisions --config 1_Extraction/datasets.yaml \
  --dbname mofs_reconstructed --output output/reconstructed --workers 4 \
  --reference-db mofs_source_baseline
```

The four stages extract sources, interpret fields, replay the network, and load
PostgreSQL. Coordinate parsing is repeated; expensive matching and descriptor
engines are not. Framework IDs are preserved. There is no Material identity layer.
All entity, link and observation rows must match the frozen analysis before loading.
Changed source bytes, rules, versions or cache files stop reconstruction.

This reproduces a completed **source-based analysis**. It is not yet a replacement
for the older saved-release reconstruction: equivalence to that complete release
and its `mofs_release` query interface still require validation. This route exposes
`mofs_network` evidence, constrained `mofs` Framework/association tables, and core
`mofs_release` views. The older release's provider-specific QA views are not yet
all reproduced.

`--reference-db` compares complete scientific table contents and SQL definitions.
Only `mofs_network.build_info` rows are excluded because they describe the new run.
The comparison writes `comparison.json` and fails on differences; physical database
file sizes and row order do not need to match.

Keep caches under ignored `output/`. Derived results retain their source provenance;
being coordinate-free does not by itself establish permission to redistribute them.
