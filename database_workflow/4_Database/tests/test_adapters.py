import csv
import gzip
import hashlib
import io
import json
import sys
import tarfile
import tempfile
import unittest
import zipfile
from pathlib import Path

sys.path[:0] = [
    str(Path(__file__).resolve().parents[2] / stage)
    for stage in (
        "1_Extraction",
        "2_Interpretation",
        "3_Analysis_and_Linking",
        "4_Database",
    )
]

BASE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(BASE / "1_Extraction"))
from adapters.adapters import Adapter, resolve
from adapters.config import load, verify_file
from adapters.output import Sink
from adapters.readers import Reader


class AdapterTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.dataset = dict(
            id="example", version="1", root=self.root, lock={}, verify="record"
        )

    def tearDown(self):
        self.tmp.cleanup()

    def read(self, name, data, adapter="generic", options=None):
        path = self.root / name
        path.write_bytes(data)
        output = self.root / "out.jsonl.gz"
        sink = Sink(self.dataset, output)
        sink.start(verify_file(self.dataset, path))
        try:
            Reader(Adapter(adapter), sink, options).read(path)
        finally:
            sink.close()
        with gzip.open(output, "rt") as f:
            events = [json.loads(line) for line in f]
        return sink.summary(), events

    def config(self, extra="", version="'1'"):
        (self.root / "data.csv").write_text("name,value\na,2\n")
        p = self.root / "input.yaml"
        p.write_text(
            f"schema_version: 1\nroot: .\ndatasets:\n  - id: example\n"
            f"    version: {version}\n    files: [data.csv]\n" + extra
        )
        return p

    def test_unknown_source_uses_generic(self):
        dataset = load(self.config())[0]
        self.assertEqual(resolve(dataset).name, "generic")

    def test_custom_adapter(self):
        (self.root / "custom.py").write_text(
            (
                "from adapters.adapters import Adapter\n"
                "class Custom(Adapter):\n"
                "    def headers(self, name): return ['name','value']\n"
            )
        )
        dataset = load(self.config("    adapter: custom.py:Custom\n"))[0]
        self.assertEqual(resolve(dataset).headers("file.csv"), ["name", "value"])

    def test_unknown_adapter_is_not_silently_generic(self):
        with self.assertRaises(ValueError):
            resolve(dict(self.dataset, adapter="typo"))

    def test_duplicate_yaml_keys_rejected(self):
        with self.assertRaises(ValueError):
            load(self.config("    version: '2'\n"))

    def test_unknown_yaml_keys_rejected(self):
        with self.assertRaises(ValueError):
            load(self.config("    adaptr: park\n"))

    def test_version_not_silently_parsed_as_number(self):
        with self.assertRaises(ValueError):
            load(self.config(version="1.0"))

    def test_missing_glob_fails(self):
        p = self.config()
        p.write_text(p.read_text().replace("data.csv", "missing*.csv"))
        with self.assertRaises(ValueError):
            load(p)

    def test_path_escape_fails(self):
        p = self.config()
        p.write_text(p.read_text().replace("data.csv", "../outside.csv"))
        with self.assertRaises(ValueError):
            load(p)

    def test_corrupt_locked_bytes_fail(self):
        p = self.root / "data.csv"
        p.write_bytes(b"good")
        dataset = dict(
            self.dataset,
            verify="locked",
            lock={
                "data.csv": dict(bytes=4, sha256=hashlib.sha256(b"good").hexdigest())
            },
        )
        verify_file(dataset, p)
        p.write_bytes(b"evil")
        with self.assertRaises(ValueError):
            verify_file(dataset, p)

    def test_duplicate_headers_and_blank_rows_preserved(self):
        summary, events = self.read("a.csv", b"a,a\nx,y\n,\nextra,cells,retained\n")
        records = [e for e in events if e["kind"] == "record"]
        self.assertEqual(records[0]["payload"], ["x", "y"])
        self.assertEqual(summary["tables"][0]["headers"], ["a", "a"])
        self.assertEqual(summary["tables"][0]["blank_count"], 1)
        self.assertEqual(summary["issues"]["row_width_mismatch"], 1)
        self.assertEqual(records[2]["payload"][-1], "retained")

    def test_park_columns_remain_procedures(self):
        _, events = self.read(
            "park.json",
            (
                b'{"product":{"7":"2"},"temperature":{"7":{"Value":80,"Uni'
                b't":"C"},"9":null}}'
            ),
            "park",
        )
        rows = [e for e in events if e["kind"] == "record"]
        self.assertEqual([r["locator"] for r in rows], ["7", "9"])
        self.assertEqual(rows[0]["payload"]["temperature"]["Value"], 80)
        self.assertIsNone(rows[1]["payload"]["product"])

    def test_core_headerless_does_not_drop_first_row(self):
        summary, events = self.read(
            "ASR-full_unmodified.csv", b"0,ABCDEF\n1,GHIJKL\n", "core2019"
        )
        self.assertEqual(summary["tables"][0]["row_count"], 2)
        self.assertEqual(summary["tables"][0]["headers"], ["source_index", "filename"])

    def test_core_si_keyed_json(self):
        _, events = self.read(
            "CR_meta_data_SI.json",
            b'{"one":{"Zeopp":{"PLD":2}},"two":{"foo":9}}',
            "core2025",
        )
        rows = [e for e in events if e["kind"] == "record"]
        self.assertEqual([r["locator"] for r in rows], ["one", "two"])

    def test_qmof_array_schema_drift_fails(self):
        with self.assertRaises(ValueError):
            self.read("qmof.json", b'{"new_schema":[]}', "qmof")

    def test_duplicate_json_fields_fail_instead_of_losing_values(self):
        for raw in (b'{"x":1,"x":2}', b'[{"x":1,"x":2}]'):
            with self.assertRaises(ValueError):
                self.read("values.json", raw)
        with self.assertRaises(ValueError):
            self.read(
                "values.json",
                b'{"x":1,"x":2}',
                options={"json_layout": "keyed_records"},
            )

    def test_unclosed_csv_quote_fails(self):
        with self.assertRaises(csv.Error):
            self.read("bad.csv", b'name,value\n"never closed,5\n')

    def test_generic_nested_json_is_not_guessed(self):
        summary, events = self.read("data.json", b'{"a":{"x":1},"b":{"x":2}}')
        self.assertEqual(summary["tables"][0]["row_count"], 1)
        self.assertEqual(summary["issues"]["nested_json_layout_unresolved"], 1)

    def test_user_can_specify_keyed_layout(self):
        summary, events = self.read(
            "data.json",
            b'{"a":{"x":1},"b":{"x":2}}',
            options={"json_layout": "keyed_records"},
        )
        self.assertEqual(summary["tables"][0]["row_count"], 2)

    def test_archives_and_structure_hashes(self):
        child = io.BytesIO()
        with zipfile.ZipFile(child, "w") as z:
            z.writestr("a.cif", b"data_test\n")
        outer = io.BytesIO()
        with zipfile.ZipFile(outer, "w") as z:
            z.writestr("nested.zip", child.getvalue())
            z.writestr("unknown.pkl", b"not executed")
        summary, events = self.read("outer.zip", outer.getvalue())
        structure = next(e for e in events if e["kind"] == "structure")
        self.assertEqual(
            structure["sha256"], hashlib.sha256(b"data_test\n").hexdigest()
        )
        self.assertEqual(structure["coordinate_status"], "not_parsed")
        self.assertEqual(summary["counts"]["retained_in_archive_not_interpreted"], 1)

    def test_archive_path_traversal_rejected(self):
        data = io.BytesIO()
        with zipfile.ZipFile(data, "w") as z:
            z.writestr("../file.csv", "x\n1\n")
        with self.assertRaises(ValueError):
            self.read("bad.zip", data.getvalue())

    def test_member_budget_rejected(self):
        data = io.BytesIO()
        with zipfile.ZipFile(data, "w") as z:
            z.writestr("file.csv", "x\n1\n")
        with self.assertRaises(ValueError):
            self.read("bad.zip", data.getvalue(), options={"max_member_bytes": 1})

    def test_streaming_tar_csv(self):
        data = io.BytesIO()
        with tarfile.open(fileobj=data, mode="w:gz") as tar:
            info = tarfile.TarInfo("values.csv")
            info.size = 4
            tar.addfile(info, io.BytesIO(b"x\n1\n"))
        summary, events = self.read("example.tar.gz", data.getvalue())
        self.assertEqual(summary["tables"][0]["row_count"], 1)

    def test_record_ids_change_with_snapshot(self):
        _, one = self.read("a.csv", b"x\n1\n")
        self.dataset["version"] = "2"
        _, two = self.read("a.csv", b"x\n1\n")
        a = next(e for e in one if e["kind"] == "record")
        b = next(e for e in two if e["kind"] == "record")
        self.assertNotEqual(a["record_id"], b["record_id"])
        self.assertEqual(a["content_sha256"], b["content_sha256"])

    def test_excel_formula_text_preserved(self):
        from openpyxl import Workbook

        book = Workbook()
        sheet = book.active
        sheet.append(["x", "calculated"])
        sheet.append([2, "=A2*3"])
        buffer = io.BytesIO()
        book.save(buffer)
        _, events = self.read("a.xlsx", buffer.getvalue())
        self.assertEqual(
            next(e for e in events if e["kind"] == "record")["payload"], [2, "=A2*3"]
        )

    def test_event_verifier_detects_payload_changes(self):
        from adapters.config import sha256
        from check_extracted_events import check

        summary, events = self.read("values.csv", b"name,value\na,2\n")
        path = self.root / "records.jsonl.gz"
        (self.root / "out.jsonl.gz").rename(path)
        manifest = dict(
            summary,
            status="complete",
            dataset="example",
            audit_only=False,
            event_file_sha256=sha256(path),
        )
        (self.root / "manifest.json").write_text(json.dumps(manifest))
        self.assertTrue(check(self.root)["passed"])
        next(e for e in events if e["kind"] == "record")["payload"][1] = "999"
        with gzip.open(path, "wt") as stream:
            for e in events:
                stream.write(json.dumps(e) + "\n")
        manifest["event_file_sha256"] = sha256(path)
        (self.root / "manifest.json").write_text(json.dumps(manifest))
        with self.assertRaisesRegex(ValueError, "Payload changed"):
            check(self.root)

    def test_selection_does_not_read_other_sources(self):
        path = self.config()
        path.write_text(
            path.read_text()
            + "  - id: excluded\n    version: '1'\n    files: [absent.csv]\n"
        )
        self.assertEqual([d["id"] for d in load(path, "example")], ["example"])
        with self.assertRaises(ValueError):
            load(path)

    def test_same_file_cannot_be_counted_as_two_sources(self):
        path = self.config()
        path.write_text(
            path.read_text()
            + "  - id: duplicate\n    version: '1'\n    files: [data.csv]\n"
        )
        with self.assertRaisesRegex(ValueError, "two datasets"):
            load(path)


if __name__ == "__main__":
    unittest.main()
