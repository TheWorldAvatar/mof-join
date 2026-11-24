"""Versioned extraction events and compact, order-sensitive audit fingerprints."""

import collections
import gzip
import hashlib

from adapters.readers import js


def digest(value):
    """Hash the shared JSON representation used to generate stable source IDs."""
    return hashlib.sha256(js(value).encode()).hexdigest()


def row_fingerprint(hasher, ordinal, locator, content_sha256, blank):
    """Update a table hash with a row's position, locator, hash and blank flag.

    This mutates the supplied hasher; including order detects reordered or omitted
    rows even when the remaining values have not changed.
    """
    hasher.update((js([ordinal, locator, content_sha256, int(blank)]) + "\n").encode())


class Sink:
    """Collect extraction metadata and optionally write compressed JSON-line events."""

    def __init__(self, dataset, path=None):
        """Initialize counters and events; path=None selects audit-only mode."""
        self.dataset = dataset
        self.output = (
            gzip.open(path, "wt", encoding="utf-8", compresslevel=1) if path else None
        )
        self.tables = []
        self.members = []
        self.issues = collections.Counter()
        self.issue_examples = []
        self.counts = collections.Counter()
        self.artifact = None
        self.table_keys = set()

    def emit(self, kind, **data):
        """Write an event with dataset/version context, unless in audit-only mode."""
        if self.output:
            self.output.write(
                js(
                    dict(
                        schema_version=1,
                        kind=kind,
                        dataset=self.dataset["id"],
                        version=self.dataset["version"],
                        **data,
                    )
                )
                + "\n"
            )

    def start(self, artifact):
        """Select the verified input file for subsequent records and members."""
        self.artifact = artifact
        self.emit("artifact", **artifact)

    def issue(self, locator, code, detail):
        """Count a parsing concern, keep up to 30 examples, and emit its full event.

        Recording an issue does not reject or remove a row. Fatal parser errors
        are raised by the reader and handled separately by the extraction worker.
        """
        self.issues[code] += 1
        if len(self.issue_examples) < 30:
            self.issue_examples.append(
                dict(
                    artifact=self.artifact["file"],
                    locator=locator,
                    code=code,
                    detail=detail,
                )
            )
        self.emit(
            "issue",
            artifact=self.artifact["file"],
            locator=locator,
            code=code,
            detail=detail,
        )

    def table(self, name, fmt, rows, headers, role):
        """Read a table once, retaining rows and calculating ordered fingerprints.

        ``rows`` yields payloads or (locator, payload) tuples. Array rows use the
        original headers; object rows use headers=None. All rows, including blanks
        and width mismatches, remain present. Duplicate table locators are rejected.
        Generated table/record IDs identify source positions, not unique MOFs.
        """
        key = (self.artifact["file"], name)
        if key in self.table_keys:
            raise ValueError("Duplicate table locator: " + name)
        self.table_keys.add(key)
        tid = digest(
            [
                self.dataset["id"],
                self.dataset["version"],
                self.artifact["file"],
                self.artifact["sha256"],
                name,
            ]
        )
        table = dict(
            artifact=self.artifact["file"],
            locator=name,
            format=fmt,
            headers=headers,
            role=role,
        )
        self.emit("table", table_id=tid, **table)
        schema_hash = hashlib.sha256(js(headers).encode() + b"\0")
        fingerprint = hashlib.sha256()
        count = blank_count = 0
        for count, item in enumerate(rows, 1):
            locator, row = item if isinstance(item, tuple) else (str(count), item)
            blank = isinstance(row, list) and all(
                v is None or isinstance(v, str) and not v.strip() for v in row
            )
            blank_count += int(blank)
            payload = js(row)
            h = schema_hash.copy()
            h.update(payload.encode())
            sha = h.hexdigest()
            row_fingerprint(fingerprint, count, locator, sha, blank)
            if headers is not None and len(row) != len(headers):
                self.issue(
                    name + ":" + str(locator),
                    "row_width_mismatch",
                    f"{len(row)} cells; {len(headers)} headers; all cells retained",
                )
            # The record ID is a source-row ID, never a material or framework ID.
            if self.output:
                self.emit(
                    "record",
                    table_id=tid,
                    record_id=digest([tid, count, locator]),
                    ordinal=count,
                    locator=locator,
                    payload=row,
                    content_sha256=sha,
                    blank=blank,
                )
        table.update(
            row_count=count,
            blank_count=blank_count,
            rows_sha256=fingerprint.hexdigest(),
        )
        self.tables.append(table)
        self.counts["records"] += count
        self.emit("table_end", table_id=tid, **table)

    def member(self, name, size, kind, disposition, sha=None):
        """Record a file/member's locator, size, extension and handling decision.

        A hashed CIF produces a structure-reference event, with coordinates still
        unparsed. Other files produce inventory events. Source bytes remain in
        their original files or archives; this method does not duplicate them.
        """
        item = dict(
            artifact=self.artifact["file"],
            locator=name,
            bytes=size,
            format=kind,
            disposition=disposition,
            sha256=sha,
        )
        self.members.append(item)
        self.counts[disposition] += 1
        if sha is not None and kind == ".cif":
            self.emit(
                "structure",
                structure_id=digest(
                    [
                        self.dataset["id"],
                        self.dataset["version"],
                        self.artifact["file"],
                        self.artifact["sha256"],
                        name,
                    ]
                ),
                coordinate_status="not_parsed",
                **item,
            )
        else:
            self.emit("file", **item)

    def close(self):
        """Close the event stream, completing its gzip footer; safe to call again."""
        if self.output:
            self.output.close()

    def summary(self):
        """Return counts, table fingerprints, member inventory and issue summaries.

        The returned collections describe this sink's current state; they are
        intended for serialization into the manifest after reading has finished.
        """
        return dict(
            counts=dict(self.counts),
            tables=self.tables,
            members=self.members,
            issues=dict(self.issues),
            issue_examples=self.issue_examples,
        )
