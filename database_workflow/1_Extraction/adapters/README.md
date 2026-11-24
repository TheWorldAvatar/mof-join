# Dataset adapters

These files read datasets and save their contents in a common format:

**YAML settings → adapter rules → shared readers → extracted records**

| File | Purpose |
|---|---|
| [config.py](config.py) | Read YAML settings and check input files. |
| [adapters.py](adapters.py) | Define each dataset’s layout rules and select its adapter. |
| [readers.py](readers.py) | Read archives, tables and JSON; index CIF files. |
| [validation.py](validation.py) | Check source files and saved extraction events; stream records. |
| [csd.py](csd.py) | Optionally export stored pore properties using licensed CSD access. |
| [output.py](output.py) | Save records, file references, checksums and parsing issues. |

## Choose an adapter

Edit [datasets.yaml](../../1_Extraction/datasets.yaml):

- `adapter: auto` selects a registered adapter by dataset ID, otherwise the generic reader.
- `adapter: park` explicitly selects a dataset’s rules; other registered names work the same way.
- `verify: locked` checks saved file hashes. Use `verify: record` to record hashes for new inputs.

The generic reader preserves unfamiliar fields and flags unclear layouts. It does not infer property meanings or units.

To support a special layout, extend `Adapter` in `adapters.py` and register it in `BUILTINS`. Its documented methods control headers, JSON layout, file grouping and table roles. Shared readers handle the file formats.

## Outputs and testing

Each dataset produces `records.jsonl.gz` and `manifest.json`. Keep the source archives: CIF entries reference their files rather than copy their contents. Extraction does not identify unique MOFs or build the final PostgreSQL database.

From `database_workflow/`, test the readers with:

```bash
.venv/bin/python -m unittest discover -s 4_Database/tests -p test_adapters.py
```

See the [main README](../../README.md) for installation and extraction commands.
