# Checks

Run `python3 stack.py test` after installing the interface and starting Ontop.
Use `--endpoint URL` and `--output PATH` to change the defaults.

- `test_semantics`: offline checks of comparison rules and query availability.
- `test_release`: retained data coverage and association rules.
- `test_queries`: the 21 competency questions, SQL versus SPARQL.
- `test_graph`: identifiers, provenance and other graph safeguards.
- `test_details`: supplementary answers and statistics.
- `test_extension`: the 11 extension questions, SQL versus SPARQL.
- `test_examples`: execution of the 27 example queries.
- `test_planned`: execution of the SQL answers to the 84 planned questions.
- `test_framework_migration`: additional checks for the migrated release, including direct Framework references and removal of the old identity layer; run separately with `--endpoint` and `--out`.

Individual checks run as modules, for example `python3 -m tests.test_semantics`.
Results go to ignored `results/`. SQL/SPARQL agreement verifies implementation
consistency; it does not establish scientific completeness.
