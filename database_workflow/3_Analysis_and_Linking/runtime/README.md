# Execution support

| Module | Purpose |
| --- | --- |
| `workers.py` | Bound parallel jobs and numerical-library threads. |
| `storage.py` | Keep large indexes in temporary SQLite files to limit memory use. |
| `checkpoints.py` | Save completed calculations and read resumable journals. |
| `files.py` | Hash inputs and read/write analysis metadata. |
| `preparation.py` | Optionally freeze source checksums and scientific-tool settings before a campaign. |
| `measure.py` | Optionally measure runtime, process memory and free disk space. |

The main analysis command uses the workers, storage and checkpoint helpers
automatically. The optional utilities expose their arguments through `--help`:

```bash
.venv/bin/python 3_Analysis_and_Linking/runtime/preparation.py --help
.venv/bin/python 3_Analysis_and_Linking/runtime/measure.py --help
```

Scratch SQLite files are working indexes, not database deliverables. Keep them
while a run is active. Checkpoints and completed comparison evidence are distinct
reusable artifacts; preserve them until the final output has been validated.
