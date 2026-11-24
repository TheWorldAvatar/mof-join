# Nodes, linkers and topology

These optional calculations describe each eligible, ordered structure before
pair comparison. Source atoms are retained: no hydrogen is added and no guests
are removed before passing an explicit full-cell CIF to the tools.

| Code | Purpose |
| --- | --- |
| `runner.py` | Check settings, prepare inputs, enforce limits and reuse verified results |
| `fragments.py` | Run MOFid's metal-oxo decomposition and preserve node/linker SMILES |
| `crystalnets.py`, `crystalnets_worker.jl` | Run CrystalNets and retain component genomes for each clustering method |
| `process.py` | Bound external processes and terminate them on timeout |

Copy `example.yaml`, set the installed tool paths and pass
`--features-config /path/to/features.yaml` to `analyze.py` or `workflow.py assemble`.
Use the geometry Python requirements, a built [MOFid](https://github.com/snurr-group/mofid)
installation and a Julia project with CrystalNets and JSON3. Keep its generated
`Manifest.toml` to pin dependencies. The worker is tested with CrystalNets 1.2.0.
`--workers` runs independent structures in parallel, with one numerical thread
per worker. Optional YAML `workers: 8` caps this phase within the command-line
worker budget. Each CrystalNets worker keeps its Julia process alive. Identical source
bytes stay together and reuse one calculation. Limits apply across all workers,
not separately to each worker.

`compute` runs missing calculations. `reuse` only reads the specified cache;
unavailable results remain `cache_miss`. Both modes verify source and derived-CIF
hashes, tool files, code and package versions. Keep the tools installed for this
verification, and list native scientific libraries under `dependency_files`.
`max_structures` (or `all`), `max_sites` and timeouts limit fresh work. Each skipped or failed
calculation receives an explicit status. A timeout is not evidence of difference.

`features.jsonl.gz` records outputs, method and input provenance, timing and status.
The database network contains calculation entities, role-labelled fragments and
method-specific signature links. Cached results must use this format; older
campaign outputs are not silently treated as equivalent inputs.

**What the results establish:**

- MOFid's fragment step does not need full MOFid or Systre success. Returned
  fragments are reported chemical assignments, not independently validated ones.
  Wildcards remain visible but cannot supply a complete signature. RDKit
  sanitization is not an acceptance gate. SMILES are preserved as returned;
  these calculations do not establish parent-atom coverage or multiplicities.
- CrystalNets signatures retain all periodic components and their multiplicity,
  separately for SingleNodes, AllNodes, Standard and PE. A missing or erroneous
  component withholds that method's signature. An unnamed valid genome is usable.
- Shared signatures nominate comparisons, partitioned by elemental composition.
  They never merge materials or transfer properties. Different signatures do not
  exclude a pair: bond perception and decomposition can depend on the geometry.
