"""Framework publication preserves source evidence and rejects old graph contracts."""

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from loaders.network import verify_bundle
from reconstruction.saved_identity import finalize, generate, rename, view_sql


class FrameworkIdentityTests(unittest.TestCase):
    def test_rename_preserves_provider_identifiers_and_source_scope(self):
        sql = (
            "SELECT mof_id,left_mof_id,right_mof_id,material_key,qmof_id,"
            "'material_reference' FROM mofs.mofs"
        )
        self.assertEqual(
            rename(sql),
            (
                "SELECT framework_id,left_framework_id,right_framework_id,grouping_key,"
                "qmof_id,'material_reference' FROM mofs.frameworks"
            ),
        )

    def test_release_view_has_one_identity_and_preserves_context(self):
        relation = dict(
            schema="mofs_release",
            name="sample",
            definition="""
            SELECT o.mof_id AS legacy_mof_id,
                COALESCE(c.framework_id, o.mof_id) AS framework_id,
                o.value, o.unit, o.context_json
            FROM mofs.observations o
            LEFT JOIN mofs_release.framework_corrections c ON c.legacy_mof_id=o.mof_id
        """,
        )
        result = view_sql(relation)
        self.assertNotIn("legacy_mof_id", result)
        self.assertNotIn("framework_corrections", result)
        self.assertIn("o.framework_id AS framework_id", result)
        self.assertIn("o.value, o.unit, o.context_json", result)

    def test_dependency_cycle_is_rejected_before_any_sql_runs(self):
        data = dict(
            relations=[
                dict(oid="1", schema="mofs", name="a", kind="v"),
                dict(oid="2", schema="mofs", name="b", kind="v"),
            ],
            dependencies=[dict(child="1", parent="2"), dict(child="2", parent="1")],
        )
        with self.assertRaisesRegex(ValueError, "Cyclic"):
            generate(data)

    def test_completed_projection_is_validated_without_repeating_updates(self):
        pg = Mock()
        pg.query.return_value = "t"
        with tempfile.TemporaryDirectory() as tmp:
            with patch("validation.frameworks.validate", return_value={"passed": True}):
                self.assertTrue(finalize(pg, Path(tmp))["passed"])
            pg.stream.assert_not_called()

    def test_old_network_is_not_silently_loaded_without_catalogue_views(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "manifest.json").write_text(
                json.dumps(
                    dict(
                        status="complete",
                        schema_version=1,
                        material_grouping={"materials": 2},
                    )
                )
            )
            with self.assertRaisesRegex(ValueError, "Legacy Material network"):
                verify_bundle(root)


class PublicationWiringTests(unittest.TestCase):
    def test_replay_finalizes_before_publishing_complete_manifest(self):
        """A saved-base replay must not finish with retired Material IDs."""
        from loaders import replay

        events = []
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "loaded"
            with (
                patch.object(
                    replay, "verify", return_value=({"calculations": {}}, Path(tmp), {})
                ),
                patch.object(replay, "assert_empty"),
                patch.object(replay, "restore"),
                patch.object(
                    replay,
                    "load_additions",
                    side_effect=lambda *a: events.append("load"),
                ),
                patch.object(
                    replay,
                    "finalize",
                    side_effect=lambda *a: events.append("frameworks"),
                ),
                patch.object(
                    replay,
                    "validate",
                    side_effect=lambda *a: events.append("validate")
                    or {"checks": {"retention": True}},
                ),
                patch.object(replay, "digest", return_value="test-hash"),
            ):
                replay.run(Mock(), Path(tmp), output)
            self.assertEqual(events, ["load", "frameworks", "validate"])
            self.assertEqual(
                json.loads((output / "manifest.json").read_text())["status"], "complete"
            )

    def test_changed_reviewed_corrections_never_execute_projection(self):
        """Even eight arbitrary merges must not substitute for the reviewed rules."""
        pg = Mock()
        pg.query.return_value = "f"
        pg.rows.return_value = []
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(ValueError, "differ from reviewed"):
                finalize(pg, Path(tmp))
        pg.stream.assert_not_called()


if __name__ == "__main__":
    unittest.main()
