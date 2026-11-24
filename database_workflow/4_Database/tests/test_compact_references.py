"""Check that grouped candidate references preserve their exact possible targets."""

import gzip
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

BASE = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(BASE / s) for s in ("2_Interpretation", "3_Analysis_and_Linking")]
from linking.network import Network, identity


class CompactReferenceTests(unittest.TestCase):
    def test_group_is_exact_and_excludes_source_and_other_dataset(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            directory = root / "network"
            directory.mkdir()
            streams = {
                key: io.StringIO() for key in ("entities", "links", "observations")
            }
            net = Network(directory, streams)
            net.versions = {"a": "v1", "b": "v1"}
            members = []
            for source in ("a", "b"):
                for i in range(72):
                    key = str(i)
                    net.entity(
                        identity("record", source, "v1", key),
                        "record",
                        {},
                        source,
                        "v1",
                        key,
                    )
                    members.append(dict(dataset=source, kind="record", record_id=key))
            with gzip.open(root / "candidate_groups.jsonl.gz", "wt") as out:
                out.write(
                    json.dumps(
                        dict(
                            strategy="doi",
                            value="10.1234/test",
                            evidence_type="publication",
                            members=members,
                        )
                    )
                    + "\n"
                )
            net.groups(root)
            claim = net.entity("claim", "relationship_claim", {})
            targets = [
                dict(
                    dataset="a",
                    kind="record",
                    id=str(i),
                    endpoint_role="identifier_evidence",
                    representation_role=None,
                )
                for i in range(1, 72)
            ]
            row = dict(
                source_dataset="a",
                source_record_id="0",
                target=dict(scheme="doi", value="10.1234/test", dataset="a"),
                targets=targets,
                relation="reported_in_publication",
                claim_id="test",
                context={"sample": "unresolved"},
                target_cardinality="multiple",
            )
            self.assertTrue(net.compact_reference(row, claim))
            edges = [
                json.loads(line) for line in streams["links"].getvalue().splitlines()
            ]
            grouped = edges[-1]
            self.assertEqual(grouped["status"], "candidate")
            self.assertFalse(grouped["property_transfer"])
            recovered = {
                edge["source"]
                for edge in edges[:-1]
                if edge["target"] == grouped["target"]
                and edge["source"] != grouped["evidence"]["source_record"]
                and edge["source"]
                in {identity("record", "a", "v1", str(i)) for i in range(72)}
            }
            self.assertEqual(
                recovered, {identity("record", "a", "v1", str(i)) for i in range(1, 72)}
            )
            self.assertEqual(net.counts["candidate_edges_not_materialized"], 70)
            row["targets"] = targets[:-1]
            self.assertFalse(net.compact_reference(row, claim))
            row["targets"] = targets[:64]
            self.assertFalse(net.compact_reference(row, claim))
            self.assertEqual(grouped["evidence"]["context"], row["context"])


if __name__ == "__main__":
    unittest.main()
