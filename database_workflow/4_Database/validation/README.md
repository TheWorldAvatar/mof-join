# Validation

Run `4_Database/build.py validate` to check a reconstructed release. It detects
whether the revised schemas are present and checks the corresponding records,
counts and linking safeguards. A partial revised schema fails validation.

- `base.py`: accepted-base integrity and reference-query checks.
- `release.py`: revised source retention and linking checks.
- `sql/`: database invariants used by the base checks.
- `compare_snapshot.py`: consistent-snapshot comparison of the accepted-base schemas.
- `compare_content.py`, `content_inventory.py`: compare source records and properties
  between network and accepted-base databases. This does not compare every link,
  grouping decision or calculated coordinate property.

Example, from `database_workflow/`:

```bash
.venv/bin/python 4_Database/validation/compare_content.py --dbname mofs_network \
  --reference-db mofs_curated --reference-kind curated \
  --output output/content_comparison.json
```
