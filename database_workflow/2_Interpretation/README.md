# Interpretation

Give meaning to the source records produced by extraction: identify names and
refcodes, describe properties and units, preserve measurement conditions, and
record clues for later linking. Original values and unresolved meanings remain
visible. This stage does not compare structures, merge MOFs or write to PostgreSQL.

## Folder guide

```text
interpret.py                     Main command.
interpretation/
    runner.py                    Validate inputs, apply rules and write results.
    registry.py                  Select field definitions and dataset rules.
    mapping.py                   Apply YAML definitions and declared conversions.
    common.py, claims.py          Build consistent observations and evidence.
    normalization.py             Normalize reported identifiers and values.
    structures.py, evidence.py   Handle file references and supplied paper evidence.
    geometry_checks.py           Dispatch checks needing evidence from stage 3.
    datasets/
        example/fields.yaml      Template for a simple dataset.
        park/fields.yaml         Park field definitions.
        park/rules.py            Park checks and procedure handling.
        core2025/                 CoRE definitions and geometry-dependent checks.
        ...                      One folder per dataset.
```

## What the rules do

1. **Define field meanings.** `fields.yaml` describes identifiers, properties,
   units and context. A simple dataset can use only this file.
2. **Handle complex records.** Optional `rules.py` reads nested data, checks
   conflicting values and applies dataset-specific interpretation.
3. **Add linking clues.** Optional enrichment records possible relationships.
   For example, an ARC filename may identify a structure inherited from Boyd–Woo.
   That is a clue to compare those records, not proof that they are identical.

Rules requiring coordinate evidence remain pending until stage 3 supplies it.
The dataset's `resolve_geometry()` hook checks that evidence; it does not calculate
coordinates. Missing or inadequate evidence leaves the property unresolved.

## Run

From `database_workflow/`, after extraction:

```bash
.venv/bin/python 2_Interpretation/interpret.py \
  --input output/extraction/park --output output/interpretation/park
```

Use a new output directory. Existing datasets automatically select their definitions.
For a simple new dataset, copy [the example](interpretation/datasets/example/fields.yaml),
set its dataset ID and fields, then supply `--mapping PATH`.

`--no-enrichment` disables extra linking clues, not unit or context checks.
`--evidence PATH` attaches supplied, cited publication evidence; it does not fetch
papers. Evidence requires enrichment to be enabled.

The same choices can be recorded in `1_Extraction/datasets.yaml`:

```yaml
interpretation:
  mapping: path/to/fields.yaml  # Relative to the configured dataset root.
  enrichment: false
```

## Output and extension

Each dataset produces `interpreted.jsonl.gz` and `manifest.json`. They contain
interpreted claims, original source values and references, issues, counts and rule
checksums. Fields without definitions remain unmapped. Stage 3 consumes this output.

To add built-in definitions, create `interpretation/datasets/<id>/fields.yaml`.
For complex logic, also add `rules.py` and register it in `registry.py`.
`interpret_fields()` performs required checks; `enrich()` adds optional clues.
Do not define the same property twice in YAML and Python.

Park's `procedure()` function supplies the retained-procedure interface used by the
current release. Its behaviour is tested separately from general field claims.
The Boyd folder also preserves a pore-mapping diagnostic as supporting evidence;
it does not automatically authorize a field reassignment.

Database-specific reconstruction rules live in `4_Database/reconstruction/`.
Reviewed structural admission decisions live in stage 3. Neither is part of this
stage's source-record interpretation.

### Exact-release reconstruction

`interpretation/reconstruction/` contains the pinned value, unit, naming and
workbook recipes used to recover the complete release from original records.
Stage 3 calls these recipes while replaying saved observation addresses; their
outputs include raw values, interpreted values, units and context.

`interpretation/reported.py` supplies the retained-procedure and curve projections.
The older `interpretation/replay.py` supports a separate saved-data test route.
