-- Build search indexes after bulk loading.
CREATE INDEX ON mofs_network.entities(dataset,kind);
CREATE INDEX ON mofs_network.links(source);
CREATE INDEX ON mofs_network.links(target);
CREATE INDEX ON mofs_network.links(relation,status);
CREATE INDEX ON mofs_network.observations(subject);
