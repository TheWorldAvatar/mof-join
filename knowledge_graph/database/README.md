# Database interface

Builds the query tables and views over an already restored MOF release.

- `client.py`: PostgreSQL connection and read-only query execution.
- `install.py`: validates the release and builds `mofs_qa`.
- `setup_reader.py`: creates a read-only account and private JDBC settings.
- `reader_access.py`: refreshes reader permissions without changing credentials.
- `migrate_frameworks.py`: generates the audited migration SQL for a separate retained-release copy.
- `sql/`: base interface, retained records, validation and ontology extensions.

Run `python3 stack.py install` from `knowledge_graph/`. To rebuild existing
query schemas, stop Ontop and use `python3 stack.py install --replace`.
This replaces `mofs_qa` and `mofs_ext`; the source release tables are preserved.
See the [root instructions](../README.md) for connection settings.

The Framework release stores one canonical `framework_id` in `mofs.frameworks`. Source records, coordinate representations and observations refer directly to it. `mofs_links.reviewed_framework_assignments` preserves reviewed identity decisions and their evidence. `mofs_release.decision_history` preserves historical policies, explicitly marked as historical. The reconstructed release does not require the retired Material registry.

To restore the portable Framework release into a new database:

```bash
createdb Mofs_frameworks
pg_restore --no-owner --no-privileges --exit-on-error \
  --dbname Mofs_frameworks /path/to/Mofs_frameworks.dump
```

Exports from the reconstruction workflow omit the derived query tables. After
restoring one, run `python3 stack.py install`, then configure the read-only Ontop
account and start the endpoint. Some shared dumps already include `mofs_qa` and
`mofs_ext`; for those, skip installation or explicitly rebuild with `--replace`.
See the [root instructions](../README.md).

The reconstructed release stores source-derived space-group numbers in
`mofs_source_data.spacegroup_numbers`. The SQL interface and Ontop mapping both
read this table; obsolete `mofs.compat_*` tables are not required.
