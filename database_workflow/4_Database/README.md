# Database creation

Store the interpreted records and accepted links in PostgreSQL, check their
integrity and export a portable database. This stage does not make new structure
matching decisions.

## Main commands

Follow [the input setup](../README.md), then run from `database_workflow/`:

```bash
createdb mofs_reconstructed
.venv/bin/python workflow.py run --mode reconstruct \
  --dbname mofs_reconstructed --output output/reconstructed --workers 4
.venv/bin/python 4_Database/build.py validate --dbname mofs_reconstructed \
  --output-dir output/validation --database-only
.venv/bin/python 4_Database/export.py --dbname mofs_reconstructed \
  --output output/mofs_reconstructed.dump
```

The reconstruction reads provider values and coordinates from original inputs,
reuses saved analysis, and checks expected row hashes. It requires an empty target.
No accepted database is used as an input. Logs and completion markers stay under
the selected output directory.

The complete integrated-command test is still pending. The underlying readers and
Framework schema were checked in the isolated reconstruction; focused code and
schema checks do not replace that final full run.

## Code

| File or folder | Purpose |
| --- | --- |
| `build.py`, `export.py` | Load, validate and export commands. |
| `schema/framework_release.sql` | Complete Framework release schema, without Material tables. |
| `reconstruction/source_release.py` | Coordinate extraction and saved-analysis reconstruction. |
| `reconstruction/release_package.py` | Verify the cache and exact source contract. |
| `reconstruction/finalize_source_release.py` | Preserve reviews, check content and finish the release. |
| `reconstruction/reference/` | Small expected inventories, hashes and policies. |
| `loaders/`, `schema/catalogue.sql` | Load fresh research networks. |
| `validation/`, `tests/` | Content, retention and integrity checks; automated tests. |
| `support/` | PostgreSQL connections and shared utilities. |

Other reconstruction modules support older saved-data formats. Their `inputs/`
folder is not needed by the source-and-decisions reconstruction command.

## Database layout

| Schema | Information |
| --- | --- |
| `mofs` | Frameworks, source entries, coordinates, observations and their links. |
| `mofs_reported` | Retained provider records, including unlinked procedures and curves. |
| `mofs_source_data` | Source topology and space-group values. |
| `mofs_recovered` | Fragment calculations and recovered source pore descriptors. |
| `mofs_links` | Structural evidence and reviewed Framework assignments. |
| `mofs_clean`, `mofs_context`, `mofs_quality` | Acceptance decisions, context and quality rules. |
| `mofs_release` | User-facing views, decision history and reconstruction metadata. |

Use `mofs_release.frameworks`, `structures`, `properties`, `park_procedures`,
`synmof_structures`, `nist_curves`, `nist_points`, `fragments` and
`accepted_reference_links`. Frameworks, representations, procedures and isotherms
are different counting units. A reference association does not prove sample identity.

The knowledge-graph block installs its own `mofs_qa` and `mofs_ext` query tables.
They are omitted from the release export and can be rebuilt after restoration:

```bash
createdb mofs_copy
pg_restore --no-owner --no-privileges --exit-on-error \
  --dbname mofs_copy output/mofs_reconstructed.dump
```

For fresh research output, `build.py network --input <network-directory>` loads
the stage-3 JSONL bundle. That research catalogue is a separate format and is not
labelled as an equivalent reconstruction of the complete release.
