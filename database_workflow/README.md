# MOF database workflow

Reconstruct a PostgreSQL collection from the original 13 datasets and saved
analysis. Each Framework has one numerical `framework_id`. Source records,
coordinate representations and observations retain their own IDs and context.
Unlinked measurements and procedures remain available.

| Folder | Role |
| --- | --- |
| `starting_datasets/` | Original provider files and licensed source exports. |
| `1_Extraction/` | Read source records and structure references. |
| `2_Interpretation/` | Interpret fields, units and observation context. |
| `3_Analysis_and_Linking/` | Establish connections, or replay saved links and calculations. |
| `4_Database/` | Create, check and export PostgreSQL. |
| `output/` | Reconstruction cache, run logs and generated files; ignored by Git. |

## Prepare the inputs

Run commands from `database_workflow/`. Install Python dependencies and use
PostgreSQL 16:

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

Place the separately supplied files as follows:

```text
starting_datasets/<dataset>/       Original files listed in 1_Extraction/datasets.yaml
starting_datasets/csd/reconstruction_exports/
    manifest.json                 Pinned CSD API source exports
    csd_cell_metadata.jsonl.gz
    csd_api_batches/*.zip
output/reconstruction_cache/
    package.json                  Package inventory and checksums
    network/                      IDs, links, source pointers and calculated results
    analysis/                     Calculation evidence and interpretation recipes
    coordinate_plan.jsonl.gz       Source addresses and expected coordinate hashes
    decisions.json                Reviewed assignments and historical policies
    fingerprints.json             Expected table hashes, without table values
```

The cache contains no provider coordinate payloads or copied provider properties.
Those are recovered from `starting_datasets/`. CSD cell metadata and stored pore
properties are source data, so they belong with the licensed inputs, not the cache.
The [source instructions](starting_datasets/README.md) describe the original files.
Cloning the repository alone does not supply these large inputs.

## Reconstruct

Configure `PGHOST`, `PGPORT`, `PGUSER` and `~/.pgpass`, then choose an empty database
and a new output directory:

```bash
createdb mofs_reconstructed
.venv/bin/python workflow.py plan --mode reconstruct
.venv/bin/python workflow.py run --mode reconstruct \
  --dbname mofs_reconstructed --output output/reconstructed --workers 4
```

`--decision-cache PATH` and `--source-exports PATH` override the locations above.
`--config PATH` supplies a relocated dataset YAML. Exact reconstruction requires
all recorded source versions and checksums. New datasets or changed sources belong
to `--mode research`, not this replay route.

The command verifies inputs, extracts source values, replays links and calculated
results, recovers coordinate payloads from source files, and checks PostgreSQL.
It does not rerun pair comparisons, MOFid or CrystalNets, and needs no old database.
`--reuse-extraction PATH` can reuse a complete, checksum-verified extraction.

Logs and `run.json` show progress. Existing databases are never overwritten.
Resume is accepted only at a completed step boundary with unchanged inputs and code;
a partially completed step requires a new target/output, retaining its diagnostic logs.
The PostgreSQL work area is removed only after successful finalization.

The reader routines have reproduced the reference release in the isolated test.
The full run through this newly integrated command remains the final end-to-end test.
A completed reconstruction does not claim that QA or the separate full integrity
campaign has been rerun.

## Use and share the database

Query `mofs_release`, or continue with [the knowledge graph](../knowledge_graph/README.md).
The active schema has no Material layer or retired identity registry.

```bash
.venv/bin/python 4_Database/build.py validate --dbname mofs_reconstructed \
  --output-dir output/validation --database-only
.venv/bin/python 4_Database/export.py --dbname mofs_reconstructed \
  --output output/mofs_reconstructed.dump
```

The export includes the source and Framework schemas and omits rebuildable QA
caches. It writes a checksum manifest and refuses to overwrite an existing dump.
Original datasets, cache files, dumps and credentials remain outside Git.

Older `revised`, `curated` and `replay` commands remain available for their own
saved-data formats; their inputs are not interchangeable with this cache.
