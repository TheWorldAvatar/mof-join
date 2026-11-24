# Ontology and mappings

Maps PostgreSQL records to a virtual knowledge graph served by Ontop.

- `base/`: core classes, database mappings and validated uniqueness constraints.
- `extensions/`: units, provenance, synthesis and building-unit relationships.
- `reference/`: small unit, dataset-lineage and PubChem lookup tables.
- `tools/`: regenerate mappings, lineage facts and an optional OWL export.
- `serve.py`: combines the definitions and starts the endpoint.

Use `python3 stack.py serve --ontop /path/to/ontop --properties results/ontop.properties`.
To build the combined files without starting a server:
`python3 -m ontology.serve --merge-only`. Generated files go to `results/build/`.

The checked-in mappings and reference tables are sufficient for normal use.
Run `python3 -m ontology.tools.build_mapping` after editing the base vocabulary,
and `python3 -m ontology.tools.make_datasets` after editing `reference/datasets.csv`.
The optional `make_merged` tool exports OWL when `rdflib` is installed.
`fetch_pubchem_cids` explicitly refreshes compound names through the PubChem API;
it is not part of installation.

## How the database becomes a graph

```mermaid
flowchart LR
    I -->|hasReferenceClaim| RC[Reference claim: relation and confidence]
    S -->|hasReferenceClaim| RC
    E[Source record] -->|recordOf| M[Framework: numerical ID]
    R[Coordinate representation] -->|representationOf| M
    O[Observation: value and unit] -->|aboutFramework| M
    O -->|reportedBy| E
    O -->|associatedRepresentation, when known| R
    O -->|usedMethod| X[Source-scoped method]
    O -->|fromRelease| D[Dataset snapshot]
    O -->|ofProperty| P[Property definition]
    I[Isotherm] -->|associatedFramework, with link evidence| M
    A[Adsorption point] -->|pointOf| I
    S[Synthesis procedure] -->|associatedFramework, with link evidence| M
    T[Provider topology or chemical claim] -->|reportedBy| E
    F[Computed fragment] -->|partOfDecomposition| DCP[Decomposition and method]
    F -->|fragmentOfRepresentation| R
    L[Typed structural relationship] -->|from and to| R
```

A framework can have experimental and hypothetical evidence simultaneously. Names and refcodes are searchable identifiers, not unique keys. A structure is separate from the source record that describes it. Measurements, predictions and derived values keep their own evidence; a framework association does not establish the exact experimental sample. Similarity links do not imply `owl:sameAs`.

The ontology deliberately does not invent a reference node/linker decomposition, a measured sample, missing method settings or a single preferred property value. Numeric Framework IDs are unrelated to chemical MOFid strings. Provider and computed MOFid fragments remain chemical assertions. Computed fragments retain their parent representation and decomposition method; RDKit sanitization failures remain searchable. Node/linker pairing uses the same decomposition, not a framework-wide combination of unrelated fragments.


The graph exposes reviewed fields. Complete coordinates and raw source JSON remain in PostgreSQL; mappings can be extended for additional questions.

Unlinked curves and synthesis procedures remain graph entities. Their absence of
an `associatedFramework` edge does not remove them. Reference claims preserve
source subjects, target refcodes, relation, method and confidence. `contains` and
low-confidence claims are not treated as identity links. G13 uses the same `Framework` objects as other questions;
all framework-counting questions use that same identity layer.

## Ontology extensions

The base graph describes frameworks, structural representations, source records,
observations and synthesis procedures. Extensions add:

| Area | What it provides |
| --- | --- |
| Units | OM unit identifiers for supported symbols, with explicit lookup status. |
| Provenance | Dataset releases, source lineage and PROV-O relationships. |
| Building units | Nodes and linkers, distinguishing generator-design labels from computed fragments. |
| Synthesis | Procedure conditions, reagents and PubChem compound references. |
| Coordinates | A checksum linking a representation to its coordinate payload. |
| Vocabulary links | Reviewed relationships to related World Avatar ontologies. |

`extensions/curated-ext.ttl` defines these terms;
`extensions/curated-ext.obda` maps them to `mofs_qa` and `mofs_ext`.
The extension preserves uncertain reference claims as claims. Sharing a name,
a node or a linker does not assert that two frameworks are identical.

Small lookup tables live in `reference/`; derived PostgreSQL objects are installed
from `database/sql/`. The full graph is assembled by `serve.py`.

The database uses `mofs.frameworks.framework_id`; the graph exposes it as `m:Framework` with `m:ID`. There is no intermediate MOF Material object. Retired IDs remain only in the migration audit, outside the graph. The OntoCAPE `ocm:Material` class still describes synthesis reagents and is unrelated to MOF grouping.
