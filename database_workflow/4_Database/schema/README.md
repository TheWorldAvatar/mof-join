# PostgreSQL schema

- `network.sql`, `indexes.sql`: storage and indexes for completed stage-3 networks.
- `catalogue.sql`: query views for networks with material-group decisions.
- `retained_schema.sql`, `retained_views.sql`: reported records and revised-release views.
- `schema.sql`: reference DDL of the accepted base. Reconstruction loads its saved
  SQL archive, which contains both schema and data.

Release-specific SQL transformations are in `../reconstruction/`; integrity
checks are in `../validation/sql/`.
