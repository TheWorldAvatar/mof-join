# Extraction

Read dataset files and preserve their records and structure-file references.
This stage does not interpret properties, merge MOFs or write to PostgreSQL.

## Configure and run

Place original provider files in `starting_datasets/<dataset>/`. Edit
[datasets.yaml](datasets.yaml) to select files, versions and adapters.
Run from `database_workflow/`:

```bash
.venv/bin/python 1_Extraction/extract.py plan
.venv/bin/python 1_Extraction/extract.py check --workers 4
.venv/bin/python 1_Extraction/extract.py run --output output/extraction --workers 4
```

| Command | What it does |
| --- | --- |
| `plan` | Check configuration and file availability; list the selected datasets. |
| `check` | Read and hash selected files without extracting records or writing output. |
| `run` | Verify files and extract records into a new output directory. |

All commands accept `--datasets park,core2019` or another comma-separated selection,
and `--config PATH` for another YAML. Existing extraction directories are never
overwritten. Workers process separate datasets in parallel.

`verify: locked` requires files to match `source_checksums.tsv`.
`verify: record` records current hashes for new inputs; it does not certify their
origin or compatibility with an existing database release. Checking a subset does
not establish completeness of the other datasets.

## Code

| File or folder | Responsibility |
| --- | --- |
| `extract.py` | User commands and parallel extraction. |
| `datasets.yaml` | Dataset versions, paths, adapters and options. |
| `source_checksums.tsv` | Fixed checksums for the supplied source snapshot. |
| [adapters/](adapters/README.md) | Dataset layout rules, shared readers, validation and output handling. |

Dataset-specific layouts belong in the adapters. The generic adapter preserves
unfamiliar fields and reports unclear layouts; field meanings belong to stage 2.

## Output

Each dataset gets its own subfolder containing:

- `records.jsonl.gz`: source rows, table descriptions and structure-file references.
- `manifest.json`: versions, checksums, row counts, reader settings and issues.

Keep the original archives: structure references point into them rather than copy
all CIFs. Stage 2 consumes these records. `run.json` summarises success or failure;
a failed dataset has `FAILED.json` and must not be treated as complete.
`--audit-only` saves fingerprints instead of record events and is for diagnostics,
not downstream database construction.

## Optional CSD export

`adapters/csd.py` retrieves pore properties already stored in a licensed CSD;
it never starts fresh pore calculations. Run it with the CCDC Python interpreter:

```bash
/path/to/ccdc/python 1_Extraction/adapters/csd.py \
  --extraction output/extraction/csd --expected-version 601 \
  --output starting_datasets/csd/stored_pores.jsonl
```

Use the actual installed version. For a first export, extract the CSD ZIPs first,
then add the generated JSONL to the YAML and extract again into a new directory.
For locked inputs, register its checksum in the TSV; for a new snapshot use
`verify: record`. Values are tied to the exported CIF hashes and CSD version.
Existing supplied exports can be read without rerunning this helper.
