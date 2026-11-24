# twa-mof-join

Code that joins published metal-organic framework (MOF) databases into one PostgreSQL database, exposes it through an
ontology and SQL/SPARQL questions, and draws the figures and numbers of the paper "Metal-Organic Framework Databases
Side by Side: Agreement, Gaps and Links" (citation to be added).

```mermaid
flowchart LR
    A[Source datasets] --> B[Extraction and interpretation]
    B --> C[Analysis and linking]
    C --> D[(PostgreSQL)]
    D --> E[Query views and ontology mappings]
    E --> F[Ontop knowledge graph]
    D --> G[SQL answers]
    F --> H[SPARQL answers]
    D --> P[Paper tables and figures]
```

| Folder | Purpose |
| --- | --- |
| [database_workflow/](database_workflow/README.md) | Extract, interpret and link dataset records; build, validate and export the PostgreSQL database. |
| [knowledge_graph/](knowledge_graph/README.md) | Build query views, map them to the ontology, serve Ontop and answer the benchmark questions. |
| [paper/](paper/README.md) | Export the tables the paper reads, draw every figure, and recompute the numbers in the text. |

Each framework has one numerical `framework_id`. Source records, coordinate representations, observations and
procedures stay distinct, and reported information that could not be linked is kept. The query block adds derived views
and tables without replacing the source tables.

## Data and licences

This repository holds code only: no source datasets, database dumps, structures or outputs. Each source database is
obtained by the user under its own terms and put in the locations listed in the
[database instructions](database_workflow/README.md).

- The CSD MOF Subset and the CoRE MOF 2025 structures modified from the CSD need the user's own licence from the
  Cambridge Crystallographic Data Centre (CCDC). The steps that read them (`paper/csd/`, `paper/structures/export_cif.py`,
  `paper/realised_hyp/csd_not_made.py`) also need the CSD Python API.
- The reconstruction cache that `workflow.py run --mode reconstruct` reads (saved links and calculated results) is not
  included, because it carries links to CSD entries. Without it, use `--mode research` (fresh analysis) or restore a
  supplied database dump.

## 1. Build or obtain the database

Requirements: Python 3.10+ and PostgreSQL 16. Large data files, dumps, outputs and credentials are not supplied by
cloning.

```bash
cd database_workflow
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
# Configure PGHOST, PGPORT and PGUSER; keep passwords in ~/.pgpass.
createdb mofs_frameworks
.venv/bin/python workflow.py run --mode reconstruct --dbname mofs_frameworks \
  --output output/framework_release --workers 4
```

Or restore a supplied dump into an empty database:

```bash
createdb mofs_frameworks
pg_restore --no-owner --no-privileges --exit-on-error \
  --dbname mofs_frameworks /path/to/framework_release.dump
```

## 2. Build the graph and answer questions

Requirements: Java 17 and Ontop 5.5 with its PostgreSQL JDBC driver. The Python query tools use the standard library.

```bash
cd knowledge_graph
export PGDATABASE=mofs_frameworks
python3 stack.py install
python3 -m database.setup_reader \
  --jdbc-url jdbc:postgresql://127.0.0.1:5432/mofs_frameworks
python3 stack.py serve --ontop /path/to/ontop/ontop \
  --properties results/ontop.properties
```

In another terminal, with the same PostgreSQL settings:

```bash
cd knowledge_graph
python3 -m questions.ask G15 --route sql
python3 -m questions.ask G15
python3 stack.py test
```

The default local endpoint is `http://127.0.0.1:18080/sparql`. The scripts answer the reviewed question IDs; routing
of free natural-language questions is done by Marie (link to be added). Agreement between the SQL and SPARQL answers
checks the implementation, not scientific completeness.

## 3. Paper tables and figures

From `paper/`, after the database is built: export the tables, key them by framework, and draw every figure. The order,
the inputs of each figure and the steps that need extra software are in [paper/README.md](paper/README.md).

```bash
cd paper
python3 release_ext/export_tables.py
python3 release_ext/export_extras.py
python3 release_ext/release_inputs.py
python3 release_ext/by_framework.py
bash figures/run_all.sh
```

## Licence

The code is under the MIT licence (see [LICENSE](LICENSE)). `database_workflow/` keeps its own licence file and the
notices of the upstream code it imports. The source datasets are not part of this repository and keep their own terms.
