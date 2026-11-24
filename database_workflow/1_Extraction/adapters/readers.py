"""Streaming file readers emitting source records and structure references.

Archives are read in place, never unpacked or executed. Source values are retained;
unknown fields do not become accepted observations merely because they are numeric.
"""

import collections
import csv
import hashlib
import io
import json
import tarfile
import tempfile
import zipfile
from pathlib import Path, PurePosixPath

import ijson
import openpyxl

csv.field_size_limit(100_000_000)


class UniqueObject(dict):
    """Dictionary used by the standard JSON parser to prevent silent key replacement."""

    def __setitem__(self, key, value):
        """Assign a new key; raise ValueError if it is already present."""
        if key in self:
            raise ValueError("Duplicate JSON key: " + str(key))
        super().__setitem__(key, value)


def unique_object(pairs):
    """Build an object from JSON key/value pairs, rejecting duplicate keys."""
    result = UniqueObject()
    for key, value in pairs:
        result[key] = value
    return result


def checked_events(stream):
    """Yield ijson parsing events while rejecting duplicate keys within each object.

    Used for streaming arrays and keyed records. Checking events first avoids
    ijson's C object builder silently overwriting a repeated dictionary key.
    """
    maps = []
    for prefix, event, value in ijson.parse(stream, use_float=True):
        if event == "start_map":
            maps.append(set())
        elif event == "end_map":
            maps.pop()
        elif event == "map_key":
            if value in maps[-1]:
                raise ValueError("Duplicate JSON key: " + value)
            maps[-1].add(value)
        yield prefix, event, value


def js(value):
    """Serialize compact JSON consistently for events and row hashes.

    Preserve Unicode and key order. Objects such as Excel dates use their string
    representation; no units are converted.
    """
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), default=str)


def stream_hash(stream):
    """Consume a binary stream from its current position and return its SHA-256.

    The caller owns the stream. Bytes are read in blocks; they are not retained.
    """
    h = hashlib.sha256()
    for block in iter(lambda: stream.read(1024 * 1024), b""):
        h.update(block)
    return h.hexdigest()


class ForwardStream(io.RawIOBase):
    """tarfile's streaming members do not implement TextIOWrapper.seekable."""

    def __init__(self, stream):
        """Wrap a forward-only binary stream for BufferedReader and TextIOWrapper."""
        self.stream = stream

    def readable(self):
        """Tell Python's IO wrappers that this stream supports reading."""
        return True

    def readinto(self, buffer):
        """Fill the supplied buffer and return bytes read, or zero at end of stream."""
        data = self.stream.read(len(buffer))
        buffer[: len(data)] = data
        return len(data)


class Reader:
    """Read supported formats using an Adapter's rules and send results to a Sink.

    Format handling is shared across sources. The adapter chooses layout and
    table roles; this class does not decide material identity or property meaning.
    """

    def __init__(self, adapter, sink, options=None):
        """Validate YAML reader options and initialize the archive-byte counter.

        Options override adapter layout defaults. A None sink is allowed during
        plan validation only; actual reading requires a Sink-compatible object.
        """
        self.adapter, self.sink = adapter, sink
        self.options = options or {}
        allowed = {
            "json_layout",
            "delimiter",
            "encoding",
            "max_member_bytes",
            "max_archive_bytes",
            "max_depth",
            "headers",
        }
        if set(self.options) - allowed:
            raise ValueError(
                "Unknown reader options: " + str(set(self.options) - allowed)
            )
        if self.options.get("json_layout", "auto") not in (
            "auto",
            "array",
            "keyed_records",
            "columns",
        ):
            raise ValueError("Unknown JSON layout")
        if "delimiter" in self.options and (
            not isinstance(self.options["delimiter"], str)
            or len(self.options["delimiter"]) != 1
        ):
            raise ValueError("delimiter must be a single character")
        if "headers" in self.options and (
            not isinstance(self.options["headers"], list)
            or not all(isinstance(h, str) for h in self.options["headers"])
        ):
            raise ValueError("headers must be a list of column names")
        for key in ("max_depth", "max_member_bytes", "max_archive_bytes"):
            if key in self.options and (
                type(self.options[key]) is not int or self.options[key] <= 0
            ):
                raise ValueError(key + " must be a positive integer")
        self.budget = 0

    def member(self, name, size, kind, disposition, sha=None):
        """Forward a file/member inventory entry without reading its bytes."""
        self.sink.member(name, size, kind, disposition, sha)

    def check_member(self, name, size, depth):
        """Reject unsafe paths or exceeded archive limits; count declared member bytes.

        The cumulative byte budget is reset for each outer input file by read().
        Nested archives and their members both contribute to that budget.
        """
        normalized = name.replace("\\", "/")
        if (
            PurePosixPath(normalized).is_absolute()
            or ".." in PurePosixPath(normalized).parts
        ):
            raise ValueError("Unsafe archive path: " + name)
        if depth > int(self.options.get("max_depth", 8)):
            raise ValueError("Archive nesting limit exceeded")
        if size > int(self.options.get("max_member_bytes", 30 * 1024**3)):
            raise ValueError("Archive member size limit exceeded: " + name)
        self.budget += size
        if self.budget > int(self.options.get("max_archive_bytes", 150 * 1024**3)):
            raise ValueError("Expanded archive size limit exceeded")

    def table(self, name, rows, headers=None):
        """Send rows to the sink with array/object format and the adapter's table role.

        ``name`` is a source locator, including archive members or sheets when
        relevant. The sink consumes the row iterator and preserves the headers.
        """
        self.sink.table(
            name,
            "object" if headers is None else "row_array",
            rows,
            headers,
            self.adapter.role(name),
        )

    def csv(self, name, stream):
        """Read delimited rows, taking supplied headers or consuming the first row.

        YAML can specify encoding, delimiter and header names. Otherwise TSV uses
        tabs and CSV uses commas; adapter headers handle known headerless lists.
        Malformed quoting raises an error. The caller retains stream ownership.
        """
        f = io.TextIOWrapper(
            stream, encoding=self.options.get("encoding", "utf-8-sig"), newline=""
        )
        try:
            reader = csv.reader(
                f,
                delimiter=self.options.get(
                    "delimiter", "\t" if name.endswith(".tsv") else ","
                ),
                strict=True,
            )
            headers = self.options.get("headers", self.adapter.headers(name))
            if headers is None:
                headers = next(reader, [])
            self.table(name, reader, headers)
        finally:
            f.detach()

    def xlsx(self, name, stream):
        """Read each workbook sheet as a table, preserving formula text and empty cells.

        The first row supplies headers; the sheet name becomes part of the source
        locator. Workbook/temp-file resources are closed after reading. Formulas
        are neither executed nor replaced with assumed cached results.
        """
        # Excel files and nested ZIPs need seeking; spill large members to disk.
        with self.seekable(stream) as file:
            book = openpyxl.load_workbook(file, read_only=True, data_only=False)
            try:
                for sheet in book:
                    rows = sheet.iter_rows(values_only=True)
                    headers = [str(v) if v is not None else "" for v in next(rows, [])]
                    self.table(
                        name + "#" + sheet.title, (list(r) for r in rows), headers
                    )
            finally:
                book.close()

    @staticmethod
    def seekable(stream):
        """Copy remaining bytes into a temporary file and rewind it before returning.

        Contents up to 32 MiB stay in memory; larger files spill to disk. The
        caller must close the returned file, usually with a ``with`` block.
        """
        target = tempfile.SpooledTemporaryFile(max_size=32 * 1024**2)
        try:
            for block in iter(lambda: stream.read(4 * 1024**2), b""):
                target.write(block)
            target.seek(0)
            return target
        except BaseException:
            target.close()
            raise

    def json(self, name, stream):
        """Read JSON according to the YAML override or adapter's selected layout.

        Arrays yield items; keyed objects retain their keys as row locators;
        column-oriented objects are rearranged into rows. Automatic mode keeps
        objects intact and flags ambiguous nested objects for the generic reader.
        Unexpected root types and duplicate keys raise errors rather than losing data.
        """
        layout = self.options.get("json_layout", self.adapter.json_layout(name))
        if layout == "array":
            # Verify the root: ijson.items would silently yield no rows for a dict.
            with self.seekable(stream) as f:
                first = next(ijson.parse(f), None)
                if first is None or first[1] != "start_array":
                    raise ValueError("Expected JSON array: " + name)
                f.seek(0)
                self.table(name, ijson.items(checked_events(f), "item"))
        elif layout == "keyed_records":
            with self.seekable(stream) as f:
                first = next(ijson.parse(f), None)
                if first is None or first[1] != "start_map":
                    raise ValueError("Expected keyed JSON object: " + name)
                f.seek(0)
                # kvitems streams the outer keys separately; check them as well.
                seen = set()

                def rows():
                    """Yield keyed records in order, rejecting repeated keys."""
                    for key, value in ijson.kvitems(checked_events(f), ""):
                        if key in seen:
                            raise ValueError("Duplicate JSON key: " + key)
                        seen.add(key)
                        yield key, value

                self.table(name, rows())
        elif layout == "columns":
            data = json.load(stream, object_pairs_hook=unique_object)
            if not isinstance(data, dict) or not all(
                isinstance(v, dict) for v in data.values()
            ):
                raise ValueError("Expected column-oriented JSON: " + name)
            keys = dict.fromkeys(k for values in data.values() for k in values)
            self.table(
                name,
                (
                    (k, {field: values.get(k) for field, values in data.items()})
                    for k in keys
                ),
            )
        elif layout == "auto":
            with self.seekable(stream) as f:
                first = next(ijson.parse(f), None)
                f.seek(0)
                if first and first[1] == "start_array":
                    self.table(name, ijson.items(checked_events(f), "item"))
                else:
                    data = json.load(f, object_pairs_hook=unique_object)
                    # Never guess whether a dictionary is keyed rows or one record.
                    self.table(
                        name, [data if isinstance(data, dict) else {"@value": data}]
                    )
                    if (
                        isinstance(data, dict)
                        and any(isinstance(v, (dict, list)) for v in data.values())
                        and self.adapter.name == "generic"
                    ):
                        self.sink.issue(
                            name,
                            "nested_json_layout_unresolved",
                            (
                                "Preserved as one record; set json_layout or add an "
                                "adapter."
                            ),
                        )
        else:
            raise ValueError("Unknown json_layout: " + str(layout))

    def zip(self, z, prefix, depth):
        """Read a ZIP in place, grouping JSON members when the adapter requests it.

        ``prefix`` preserves the outer archive locator; ``depth`` tracks nesting.
        Check member names and budgets before reading. Other supported members
        go through content(); operating-system metadata is listed as excluded.
        The caller owns the open ZipFile.
        """
        entries = [i for i in z.infolist() if not i.is_dir()]
        if len({i.filename for i in entries}) != len(entries):
            raise ValueError("Duplicate ZIP member names: " + prefix)
        for entry in entries:
            self.check_member(entry.filename, entry.file_size, depth)
        groups = collections.defaultdict(list)
        for entry in entries:
            if entry.filename.endswith(".json"):
                group = self.adapter.json_group(entry.filename)
                if group:
                    groups[group].append(entry.filename)
        for group, names in groups.items():
            self.table(
                prefix + "::" + group,
                (
                    (n, json.loads(z.read(n), object_pairs_hook=unique_object))
                    for n in names
                ),
            )
        for entry in entries:
            name = entry.filename
            label = prefix + "!" + name
            if "__MACOSX/" in name or Path(name).name.startswith("._"):
                self.member(
                    label,
                    entry.file_size,
                    Path(name).suffix.lower(),
                    "excluded_os_metadata",
                )
            elif name.endswith(".json") and self.adapter.json_group(name):
                self.member(label, entry.file_size, ".json", "records_imported")
            else:
                with z.open(entry) as stream:
                    self.content(label, entry.file_size, stream, depth, archive=True)

    def tar(self, archive, prefix, depth):
        """Read regular TAR members sequentially, preserving their archive locators.

        Links are reported and not followed. Duplicate names, unsafe paths and
        exceeded budgets raise errors. Buffered wrappers let delimited readers
        consume forward-only members without unpacking the archive to disk.
        """
        seen = set()
        for entry in archive:
            if not entry.isfile():
                if entry.issym() or entry.islnk():
                    self.sink.issue(
                        prefix + "!" + entry.name,
                        "archive_link_ignored",
                        "Links are never followed",
                    )
                continue
            if entry.name in seen:
                raise ValueError("Duplicate TAR member: " + entry.name)
            seen.add(entry.name)
            self.check_member(entry.name, entry.size, depth)
            with archive.extractfile(entry) as stream:
                with io.BufferedReader(ForwardStream(stream)) as buffered:
                    self.content(
                        prefix + "!" + entry.name,
                        entry.size,
                        buffered,
                        depth,
                        archive=True,
                    )

    def content(self, name, size, stream, depth=0, archive=False):
        """Dispatch one binary file/member to the reader matching its filename suffix.

        ``archive`` distinguishes member inventory labels from standalone files.
        Nested archives recurse; CIFs are hashed only. Unsupported formats are
        listed as uninterpreted. Provider code, models and notebooks are not run.
        """
        suffix = Path(name).suffix.lower()
        if suffix in (".csv", ".tsv", ".cvs"):
            self.member(name, size, suffix, "records_imported")
            self.csv(name, stream)
        elif suffix == ".xlsx":
            self.member(name, size, suffix, "records_imported_formula_text_preserved")
            self.xlsx(name, stream)
        elif suffix == ".json":
            self.member(name, size, suffix, "records_imported")
            self.json(name, stream)
        elif suffix in (".jsonl", ".ndjson"):
            self.member(name, size, suffix, "records_imported")
            self.table(
                name,
                (
                    (str(i), json.loads(line, object_pairs_hook=unique_object))
                    for i, line in enumerate(stream, 1)
                    if line.strip()
                ),
            )
        elif suffix == ".zip":
            self.member(
                name,
                size,
                suffix,
                "nested_archive_enumerated" if archive else "archive_enumerated",
            )
            with self.seekable(stream) as f, zipfile.ZipFile(f) as z:
                self.zip(z, name, depth + 1)
        elif name.endswith((".tar.gz", ".tgz", ".tar")):
            self.member(name, size, suffix, "archive_enumerated")
            with tarfile.open(fileobj=stream, mode="r|*") as tar:
                self.tar(tar, name, depth + 1)
        elif suffix == ".cif":
            self.member(
                name, size, suffix, "structure_bytes_indexed", stream_hash(stream)
            )
        else:
            self.member(
                name,
                size,
                suffix,
                "retained_in_archive_not_interpreted"
                if archive
                else "retained_not_interpreted",
            )

    def read(self, path):
        """Read one local input file with a fresh archive budget.

        Outer ZIPs are opened directly to avoid copying large seekable files.
        Other files use content(). The worker must verify the input and call
        Sink.start() first so every emitted item has the correct provenance.
        """
        self.budget = 0
        # Avoid copying multi-GB outer ZIPs merely to obtain a seekable stream.
        if path.suffix.lower() == ".zip":
            with zipfile.ZipFile(path) as z:
                self.zip(z, path.name, 1)
        else:
            with path.open("rb") as stream:
                self.content(path.name, path.stat().st_size, stream)
