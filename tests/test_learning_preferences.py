import json
from pathlib import Path
import tempfile
import unittest

from cliplard.campaigns import create_campaign
from cliplard.storage import database
from cliplard.learning_preferences import status, preview, apply, reset
from cliplard.migrations import SCHEMA_VERSION


def fixture(completed=90):
    def batch(prefix):
        return [dict(clip_id=f"{prefix}c{i}",source_group=f"{prefix}s{i}",
                     heuristic=10,semantic=90,views=100,completed_views=completed)
                for i in range(10)]
    return json.dumps({"training":batch("a"),"holdout":batch("b"),"simulated":True})


class LearningPreferencesTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        with database(self.root) as conn:
            self.cid=create_campaign(conn,"A").id
            self.other=create_campaign(conn,"B").id

    def accept(self,conn,payload=None):
        raw=fixture() if payload is None else payload
        p=preview(conn,self.cid,raw)
        return apply(conn,self.cid,raw,expected_revision=p["revision"],
                     expected_sha256=p["proposal_sha256"],confirmed=True,clock=lambda:10)

    def test_apply_reset_and_reopen(self):
        with database(self.root) as conn:
            self.assertEqual(status(conn,self.cid)["semantic"],40)
            self.assertEqual(self.accept(conn)["semantic"],45)
        with database(self.root) as conn:
            s=status(conn,self.cid)
            self.assertEqual(s["revision"],1)
            self.assertFalse(s["production_enabled"])
            self.assertEqual(reset(conn,self.cid,expected_revision=1,confirmed=True,
                                   clock=lambda:11)["semantic"],40)
            self.assertEqual([r["action"] for r in status(conn,self.cid)["history"]],["apply","reset"])

    def test_stale_revision_and_replay(self):
        with database(self.root) as conn:
            p=preview(conn,self.cid,fixture())
            self.accept(conn)
            with self.assertRaises(ValueError):
                apply(conn,self.cid,fixture(),expected_revision=0,
                      expected_sha256=p["proposal_sha256"],confirmed=True)
            self.assertEqual(status(conn,self.cid)["revision"],1)

    def test_campaign_and_fixture_binding(self):
        with database(self.root) as conn:
            p=preview(conn,self.cid,fixture())
            for cid,raw in ((self.other,fixture()),(self.cid,fixture(95))):
                with self.assertRaises(ValueError):
                    apply(conn,cid,raw,expected_revision=0,
                          expected_sha256=p["proposal_sha256"],confirmed=True)
                self.assertEqual(status(conn,cid)["revision"],0)

    def test_rejected_proposal_and_confirmation(self):
        with database(self.root) as conn:
            for raw,confirm in ((fixture(42),True),(fixture(),False)):
                p=preview(conn,self.cid,raw)
                with self.assertRaises(ValueError):
                    apply(conn,self.cid,raw,expected_revision=0,
                          expected_sha256=p["proposal_sha256"],confirmed=confirm)
            with self.assertRaises(ValueError):
                reset(conn,self.cid,expected_revision=0)
            self.assertEqual(status(conn,self.cid)["history"],[])

    def test_clock_and_corrupt_history(self):
        with database(self.root) as conn:
            self.accept(conn)
            with self.assertRaises(ValueError):
                reset(conn,self.cid,expected_revision=1,confirmed=True,clock=lambda:9)
            conn.execute("UPDATE synthetic_learning_revisions SET evidence_json='{}'")
            conn.commit()
            with self.assertRaises(ValueError):
                status(conn,self.cid)

    def test_preview_read_only_and_canonical(self):
        with database(self.root) as conn:
            data=json.loads(fixture())
            a=preview(conn,self.cid,fixture())
            data["training"].reverse()
            b=preview(conn,self.cid,json.dumps(data))
            self.assertEqual(a["proposal_sha256"],b["proposal_sha256"])
            self.assertEqual(status(conn,self.cid)["revision"],0)

    def test_upgrade_from_37_preserves_campaigns(self):
        with database(self.root) as conn:
            conn.execute("DROP TABLE long_window_execution_observations")
            conn.execute("DROP TABLE advisory_caption_generation")
            conn.execute("DROP TABLE advisory_caption_revisions")
            conn.execute("DROP INDEX advisory_draft_campaign_identity")
            conn.execute("DROP TABLE advisory_edit_drafts")
            conn.execute("DROP TABLE advisory_clip_lineage")
            conn.execute("DROP INDEX long_run_campaign_identity")
            conn.execute("DROP TABLE long_window_attempt_evidence")
            conn.execute("DROP TABLE IF EXISTS media_runtime_attempts")
            conn.execute("DROP TABLE synthetic_learning_revisions")
            conn.execute("PRAGMA user_version=37")
            conn.commit()
        with database(self.root) as conn:
            self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0],SCHEMA_VERSION)
            self.assertEqual(status(conn,self.cid)["revision"],0)

    def test_input_bounds_and_unknown_campaign(self):
        with database(self.root) as conn:
            for raw in ("x"*131073,"{}",json.dumps({"training":[],"holdout":[],"simulated":True})):
                with self.assertRaises(ValueError):
                    preview(conn,self.cid,raw)
            with self.assertRaises(ValueError):
                status(conn,"f"*32)
