"""Combine candidate clues and retain their priority during comparison dispatch."""

from runtime.storage import Index, encode, key_decode

PRIORITY = """CASE
WHEN (evidence & 32) != 0 THEN -1
WHEN (evidence & 12) = 12 THEN 0
WHEN (evidence & 3) != 0 THEN 1
WHEN (evidence & 12) != 0 THEN 2
ELSE 3 END"""
LABELS = {
    -1: "cached_candidate",
    0: "fragments_and_topology",
    1: "identifier_or_provider_reference",
    2: "fragments_or_topology",
    3: "composition_fallback",
}


class PairQueue(Index):
    """Store unique pairs and combine hints; hints never establish identity."""

    def __init__(self, path):
        super().__init__(path)
        self.db.execute(
            "CREATE TABLE items (key TEXT PRIMARY KEY, evidence INTEGER NOT NULL) "
            "WITHOUT ROWID"
        )
        self.size = 0

    def add(self, pair, reason="cached"):
        """Combine independent fragment/topology support on an existing pair."""
        flags = {
            "identifier": 1,
            "provider_relationship": 2,
            "fragments": 4,
            "crystalnets": 8,
            "coordinate_composition": 16,
            "cached": 32,
        }
        flag = flags[reason.split(":", 1)[0]]
        key = encode(pair)
        added = self.db.execute(
            "INSERT OR IGNORE INTO items VALUES (?,?)", (key, flag)
        ).rowcount
        if not added:
            self.db.execute(
                "UPDATE items SET evidence=evidence|? "
                "WHERE key=? AND (evidence & ?) != ?",
                (flag, key, flag, flag),
            )
        self.size += added
        self.changed()
        return bool(added)

    def __len__(self):
        return self.size

    def __contains__(self, pair):
        return (
            self.db.execute(
                "SELECT 1 FROM items WHERE key=?", (encode(pair),)
            ).fetchone()
            is not None
        )

    def __iter__(self):
        for (key,) in self.db.execute(
            "SELECT key FROM items ORDER BY " + PRIORITY + ",key"
        ):
            yield key_decode(key)

    def summary(self):
        """Count disjoint dispatch classes, including pairs without feature support."""
        return {
            LABELS[rank]: count
            for rank, count in self.db.execute(
                "SELECT " + PRIORITY + ",count(*) FROM items GROUP BY 1"
            )
        }
