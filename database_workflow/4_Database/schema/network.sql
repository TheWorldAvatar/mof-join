CREATE SCHEMA mofs_network;
CREATE TABLE mofs_network.entities (
 id text PRIMARY KEY, kind text NOT NULL, dataset text, version text,
 source_id text, payload jsonb NOT NULL
);
CREATE TABLE mofs_network.links (
 id text PRIMARY KEY,
 source text NOT NULL REFERENCES mofs_network.entities(id),
 target text NOT NULL REFERENCES mofs_network.entities(id),
 relation text NOT NULL, status text NOT NULL, evidence jsonb NOT NULL,
 property_transfer boolean NOT NULL CHECK (NOT property_transfer)
);
CREATE TABLE mofs_network.observations (
 id text PRIMARY KEY,
 subject text NOT NULL REFERENCES mofs_network.entities(id),
 payload jsonb NOT NULL, assignment_scope text NOT NULL, status text NOT NULL
);
CREATE TABLE mofs_network.build_info (manifest jsonb NOT NULL);
