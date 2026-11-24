# Starting datasets

Each dataset has its own subfolder containing independent copies of the recorded source files. Archives remain compressed. This is the collection acquired for the current aggregation, not a download of today's latest releases.

Edit `../1_Extraction/datasets.yaml` for dataset selection, versions, paths and adapters. `../1_Extraction/source_checksums.tsv` is the fixed inventory of our original files and checksums. Where the provider gave no version number, the record or commit identifies the snapshot. CoRE 2025's CSD-modified and SI components have separate labels.

## Populate this folder

Download the exact files using the `download_url` column of `1_Extraction/source_checksums.tsv`, then place each unopened file at its `file` path, relative to `database_workflow/`. Do not extract archives, filter rows, rename columns or alter units here. The NIST and SynMOF ZIPs use local outer filenames; rename the downloaded ZIP to the listed filename without changing its contents.

The TSV distinguishes four kinds of input:

| Kind | What a new user supplies |
|---|---|
| `provider_download` | 80 original provider files. All match the acquisition SHA-256; 60 also match the archived provider MD5. URLs are acquisition records, not a guarantee of current availability. |
| `licensed_api_export` | 560 locally generated CSD ZIPs. These require the matching licensed export, not an ordinary website download. The recorded correction changes JSON `spacegroup_symbol`; the correction record states CIF bytes were unchanged. The exporter is not yet packaged in this branch. |
| `inherited_archive` | The CoRE 2025 CSD-modified archive inherited from the original work. Its equivalence to an official provider download remains unverified. |
| `local_metadata` | 18 saved provider/API/export metadata files. Optional for checking dataset inputs; users do not have to recreate these snapshots. |

From `database_workflow/`, verify the files with:

```bash
python3 1_Extraction/extract.py check --workers 4
```

The check verifies files selected by `1_Extraction/datasets.yaml`. Use
`--datasets core2019,park` to check a subset. Optional metadata not listed in the
YAML is not required. Locked files with changed contents are rejected; record-mode
inputs receive current hashes without a claim of equivalence to the pinned release.

For a new download, put it in a separate dataset/version directory and add or update its YAML entry. Use `verify: record` to record new hashes; `verify: locked` requires a match with the original TSV. Run `1_Extraction/extract.py plan` and then `run` as described in the main README. A new version may require changes to its adapter if the provider changed the format.

The dataset contents stay outside Git. Reconstruction reads this folder and the
separate links-and-calculations cache under `output/reconstruction_cache/`. Provider packages can contain supplementary models, code and non-MOF collections. Parsing a record does not admit it to the MOF database.

## Additional CSD source exports for exact reconstruction

Place the pinned API export package under `csd/reconstruction_exports/`, with its
`manifest.json`, `csd_cell_metadata.jsonl.gz` and `csd_api_batches/` ZIPs. These are
licensed source inputs, not cached analysis. They supply exact API cell volumes
and asymmetric-unit site exports needed to reproduce retained coordinate models.
The reconstruction command checks every file against the export manifest.
A different CSD/API version is not an interchangeable reconstruction input.
