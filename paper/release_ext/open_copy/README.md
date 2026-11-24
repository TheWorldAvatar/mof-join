# Open copy of the joined database

A copy of the joined database without the rows that need a CCDC licence, for serving questions in public (for example
through Marie). Answers on it can differ from the paper, because the CSD entries and the CoRE MOF 2025 entries
modified from CSD structures are not in it.

**What it is:** a second database, `mofs_open`, made from `mofs_frameworks`, with the same schemas, tables, columns,
keys, indexes, query interface (`mofs_qa`) and ontology extension (`mofs_ext`), so the mappings in `knowledge_graph/`
run on it unchanged and queries are as fast. `mofs_frameworks` is only read.

**Removed:**
- every CSD entry: its values, raw rows, stored CSD properties (`mofs_recovered.pore_observations`), space groups,
  labels and chemistry claims. The CSD CIFs (`mofs_reported.csd_models`) are removed, and the formula, DOI, synonyms
  and metals of `mofs_reported.csd` and the payload of `mofs_recovered.csd_entries` are emptied (the last three as
  empty JSON, because the columns are NOT NULL).
- the CoRE MOF 2025 entries modified from CSD structures (origin `csd` in the CoRE import audit), with their raw rows.
- for the structures of both: the coordinates, composition, volume and density, element counts, structure files and
  fragment (MOFid) runs.
- the schemas `frozen_1027` and `twa_audit`, if they exist (working copies of earlier tables).

**Kept:**
- the frameworks and their identifiers. Refcodes stay as identifiers (CCDC licence clause 10.2), and CSD entry names
  are replaced by the refcode.
- the links: entry links, structural relationships, structure-matching results and reported links.
- the CoRE MOF 2025 entries of the open set.
- every value of the other databases, including values that a database attaches to a CSD structure (for example
  MOFSimplify or ARC-MOF values for a refcode). These are the published values of those databases, under their own
  licences. The check counts them (part 3).

`open_copy_lean_export.sql` checks the number of entries it removes and keeps against expected counts before it copies
anything, and stops if they differ.

**How it works** (`make_open_copy_lean.sh`): it makes an empty `mofs_open` with the schema of `mofs_frameworks`,
copies only the open rows into it (one consistent read; the rules are in `open_copy_lean_export.sql`), then builds
every key and index, rebuilds the query interface and the extension with `stack.py install`, runs the check
(`open_copy_check.sql`) and writes the dump. Nothing is copied and then deleted, so the copy has no dead space, and
Ontop can keep running on `mofs_frameworks`. With `DROP_AFTER_DUMP=1` it drops `mofs_open` once the dump is written
and readable.

**Disk and time:** the full joined database takes about 64 GB (base tables 30 GB, query interface 22 GB, raw source
rows 7.4 GB, extension 1.5 GB); the open copy is a little smaller, because the hypothetical databases are open. The
copy and the indexes take about 2.5 hours, the query interface rebuild about 4 hours, the dump about an hour.

**Run** (from the top folder of the paper code; `RELEASE_REPO` is the folder that holds `knowledge_graph/`):

    PGHOST=/var/run/postgresql PGPORT=5432 RELEASE_REPO=.. DROP_AFTER_DUMP=1 \
      nohup bash release_ext/open_copy/make_open_copy_lean.sh > results/open_copy_lean_run.log 2>&1 &

`tail -f results/open_copy_lean_run.log` shows the progress. Resume with `FROM_STEP=N` (and `OUT_DIR` set to the
results folder of the first run if the day changed). `results/open_copy_<date>/check.txt` and `progress.txt` hold
counts, sizes and object names only.

**Tested** on an empty copy of the schema with planted rows in nearly every table: the build gives the expected rows in
all 89 tables and the materialized view, the same 113 indexes and 31 foreign keys, the grants and the sequence
positions, and the dump restores into a new database with the same rows. Part 1 of the check reads 0 on every line.

**Serving it:** check the dump with `sha256sum -c mofs_open_<date>.dump.sha256`, then `createdb mofs_open` and
`pg_restore --no-owner --no-privileges --exit-on-error --jobs=4 --dbname=mofs_open mofs_open_<date>.dump`
(PostgreSQL 16 with zstd). The dump already holds `mofs_qa` and `mofs_ext`, so skip `stack.py install`; from
`knowledge_graph/` run `python3 -m database.setup_reader`, `python3 -m database.reader_access` and
`python3 stack.py serve ...`.
