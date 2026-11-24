"""Bounded-memory scratch indexes; final deliverables remain PostgreSQL and JSON.

These SQLite files are disposable working storage, not scientific caches. Keys
and values are JSON, and transactions are batched. One owner process writes each
index; worker processes receive small jobs or shard filenames instead.
"""

import json
import sqlite3
from collections.abc import MutableMapping
from pathlib import Path


def encode(value):
    """Encode string/tuple keys and JSON-compatible values deterministically."""
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def key_decode(value):
    """Restore tuple keys from their JSON representation."""
    result = json.loads(value)
    return tuple(result) if isinstance(result, list) else result


class Index:
    """Own a small SQLite page cache and periodically commit scratch writes."""

    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if self.path.exists():
            raise ValueError("Choose a new scratch index: " + str(path))
        self.db = sqlite3.connect(self.path)
        self.db.execute("PRAGMA cache_size=-8192")
        self.db.execute("PRAGMA temp_store=FILE")
        self.db.execute("PRAGMA synchronous=NORMAL")
        self.pending = 0

    def changed(self):
        """Commit bounded batches rather than syncing every individual claim."""
        self.pending += 1
        if self.pending >= 10000:
            self.db.commit()
            self.pending = 0

    def close(self):
        """Persist remaining scratch changes and release the page cache."""
        self.db.commit()
        self.db.close()


class DiskMap(Index, MutableMapping):
    """Store JSON values on disk; retrieved values are independent copies."""

    def __init__(self, path):
        super().__init__(path)
        self.db.execute(
            "CREATE TABLE items (key TEXT PRIMARY KEY, value TEXT NOT NULL) "
            "WITHOUT ROWID"
        )
        self.size = 0

    def __getitem__(self, key):
        row = self.db.execute(
            "SELECT value FROM items WHERE key=?", (encode(key),)
        ).fetchone()
        if row is None:
            raise KeyError(key)
        return json.loads(row[0])

    def __setitem__(self, key, value):
        key = encode(key)
        cursor = self.db.execute(
            "INSERT OR IGNORE INTO items VALUES (?,?)", (key, encode(value))
        )
        self.size += cursor.rowcount
        if not cursor.rowcount:
            self.db.execute(
                "UPDATE items SET value=? WHERE key=?", (encode(value), key)
            )
        self.changed()

    def __delitem__(self, key):
        count = self.db.execute(
            "DELETE FROM items WHERE key=?", (encode(key),)
        ).rowcount
        if not count:
            raise KeyError(key)
        self.size -= count
        self.changed()

    def __contains__(self, key):
        return (
            self.db.execute(
                "SELECT 1 FROM items WHERE key=?", (encode(key),)
            ).fetchone()
            is not None
        )

    def __len__(self):
        return self.size

    def __iter__(self):
        for (key,) in self.db.execute("SELECT key FROM items ORDER BY key"):
            yield key_decode(key)

    def items(self):
        """Stream keys and values together without an extra lookup per row."""
        for key, value in self.db.execute("SELECT key,value FROM items ORDER BY key"):
            yield key_decode(key), json.loads(value)

    def values(self):
        for _, value in self.items():
            yield value


class DiskSet(Index):
    """Store unique scalar/tuple values without a collection-sized Python set."""

    def __init__(self, path):
        super().__init__(path)
        self.db.execute("CREATE TABLE items (key TEXT PRIMARY KEY) WITHOUT ROWID")
        self.size = 0

    def add(self, key):
        """Return whether a value was newly inserted."""
        count = self.db.execute(
            "INSERT OR IGNORE INTO items VALUES (?)", (encode(key),)
        ).rowcount
        self.size += count
        self.changed()
        return bool(count)

    def __contains__(self, key):
        return (
            self.db.execute(
                "SELECT 1 FROM items WHERE key=?", (encode(key),)
            ).fetchone()
            is not None
        )

    def __len__(self):
        return self.size

    def __iter__(self):
        for (key,) in self.db.execute("SELECT key FROM items ORDER BY key"):
            yield key_decode(key)


class SetView:
    """A write-through set of values belonging to one index key."""

    def __init__(self, owner, key):
        self.owner, self.key = owner, encode(key)

    def add(self, value):
        self.owner.db.execute(
            "INSERT OR IGNORE INTO items VALUES (?,?)", (self.key, encode(value))
        )
        self.owner.changed()

    def update(self, values):
        for value in values:
            self.add(value)

    def __iter__(self):
        for (value,) in self.owner.db.execute(
            "SELECT value FROM items WHERE key=? ORDER BY value", (self.key,)
        ):
            yield key_decode(value)

    def __len__(self):
        return self.owner.db.execute(
            "SELECT count(*) FROM items WHERE key=?", (self.key,)
        ).fetchone()[0]


class DiskSets(Index):
    """Map keys to write-through sets, without retaining empty default sets."""

    def __init__(self, path):
        super().__init__(path)
        self.db.execute(
            "CREATE TABLE items (key TEXT,value TEXT,PRIMARY KEY(key,value)) "
            "WITHOUT ROWID"
        )

    def __getitem__(self, key):
        return SetView(self, key)

    def items(self):
        for (key,) in self.db.execute("SELECT DISTINCT key FROM items ORDER BY key"):
            decoded = key_decode(key)
            yield decoded, self[decoded]


class Endpoints:
    """Derive endpoint IDs from source versions instead of indexing every record."""

    def __init__(self, versions):
        self.versions = versions

    def __getitem__(self, key):
        from linking.network import identity

        dataset, kind, local = key
        return identity(kind, dataset, self.versions[dataset], local)
