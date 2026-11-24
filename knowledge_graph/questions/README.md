# Questions and answers

Each reviewed question has an explicit scope and paired SQL/SPARQL queries.

- `competency/`: G01–G21, with scope recorded in `contracts.tsv`.
- `extension/`: E01–E11 for provenance, units and synthesis.
- `examples/`: 27 example SPARQL queries. From Q10 on, each answers a planned question named in its first comment line. Q26 and Q27 also have their SQL form beside them (`.sql`), which gives the same rows.
- `planned/`: SQL answers to 84 further planned questions (P, M, L and N series), written by Thitikarn for the release of 29 October 2026 and ported to this one. Each file opens with its question. SQL only; where a question needs a second query it is `<ID>_2.sql`; M09, M18, N02, N36 and P05 were adjusted for this release (see the git log).
- `ask.py`: answers a competency question and adds relevant details.
- `details.py`: supplementary queries and comparison statistics.
- `client.py`: SPARQL requests, typed answer comparison and rank statistics.
- `build.py`: regenerates competency queries and their contracts.

From `knowledge_graph/`:

```bash
python3 -m questions.ask G15
python3 -m questions.ask G15 --route sql
```

The SQL route uses the PostgreSQL connection variables in the root README.
Use `--endpoint URL` for a different SPARQL endpoint. These commands answer
reviewed IDs; they do not translate arbitrary natural-language questions.

## Answer scope

The active interface targets releases with `mofs_reported` and `mofs_release`,
including `Mofs_database_last`. Coverage checks compare against the actual release,
not a hard-coded database size.

The current release exposes 46,679 Park procedures, 2,663 SynMOF condition records,
39,988 NIST curves and 947,632 corrected framework groups. SynMOF condition records
are not a count of independent structures. Unlinked records remain searchable.

- **G13:** counts Frameworks by provenance, using the single canonical Framework ID. Source records, representations and measured samples are different counting units.
- **G15:** searches all retained Park procedures, not only structurally linked ones.
  Flags do not automatically exclude a reported procedure.
- **G17:** requires compatible gas, temperature and absolute/excess convention.
  An unknown convention is not inferred from `mmol/g`; a zero answer is not proof
  that no related experimental measurements exist.
- **G19:** reference-associated NIST curves are retrievable through Framework names.
  The association does not prove the measured sample matches a specific crystal.
- Low-confidence links and composite `contains` claims remain separate reference
  claims; they do not establish identity or automatically transfer properties.

Run `python3 stack.py test` for current results under `results/current/`. It checks
release coverage, accepted-link completeness, primary questions, graph safeguards,
detailed answers and ontology extensions. SQL/SPARQL parity alone is not a test
of source correctness or completeness. The full Marie natural-language agent is
outside this test suite.
