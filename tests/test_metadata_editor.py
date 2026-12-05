import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from cliplard.migrations import SCHEMA_VERSION
from cliplard.campaigns import create_campaign,set_paused
from cliplard.clip_candidates import generate_candidates,review_candidate,_row
from cliplard.clip_library import record_prepared,mark_export
from cliplard.eligibility import record_local_permission,revoke_local_permission
from cliplard.media_tools import MediaInfo
from cliplard.storage import database,register_candidate
from cliplard.transcription import Transcript,Segment
from cliplard.metadata_editor import suggest,open_editor,save,approve


class MetadataEditorTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name).resolve()
        self.data=self.root/"db"
        self.source=self.root/"source.mp4"
        self.source.write_bytes(b"synthetic")
        self.output=self.root/"export.mp4"
        self.output.write_bytes(b"export bytes")
        self.clock=lambda:20
        with database(self.data) as conn:
            self.cid=create_campaign(conn,"Library").id
            set_paused(conn,self.cid,False)
            register_candidate(conn,self.source)
            conn.execute("INSERT INTO campaign_candidates VALUES (?,?)",(self.cid,str(self.source)))
            record_local_permission(conn,self.cid,self.source,"Synthetic",now=10)
            sha=conn.execute("SELECT sha256 FROM local_permissions").fetchone()[0]
            t=Transcript("en",6000,(Segment(1000,5000,"Example."),))
            conn.execute("INSERT INTO transcripts VALUES (?,?,?,?,?,?,?,?,?,?)",
                ("t",self.cid,str(self.source),sha,"fixture-test","test",0,6000,11,json.dumps(t.to_dict())))
        with database(self.data) as conn:
            self.candidate=generate_candidates(conn,self.cid,"t",clock=lambda:12,
                min_ms=1000,max_ms=6000,target_ms=4000)[0]["id"]
        with database(self.data) as conn:
            review_candidate(conn,self.cid,self.candidate,"approved",clock=lambda:13)
        with database(self.data) as conn:
            self.clip=self.export(conn,self.output,"exported")

    def export(self,conn,path,state):
        row=_row(conn,self.cid,self.candidate)
        payload=b"export bytes"
        identifier=record_prepared(conn,row,path,hashlib.sha256(payload).hexdigest(),len(payload),
                                   MediaInfo(4,320,180,25,True),now=15)
        if state!="prepared":
            mark_export(conn,identifier,state)
        conn.commit()
        return identifier



    def read(self,conn,platform="youtube"):
        return open_editor(conn,self.cid,self.candidate,platform,clock=self.clock)

    def edit(self,conn,metadata,*,origin="manual",platform="youtube",revision=None,base=None):
        current=self.read(conn,platform)
        return save(conn,self.cid,self.candidate,platform,json.dumps({"origin":origin,"metadata":metadata}),
                    expected_revision=revision if revision is not None else (current["current"]["revision"] if current["current"] else 0),
                    expected_base_sha256=base if base is not None else current["base_sha256"],clock=self.clock)

    def review(self,conn,revision,*,confirmed=True):
        return approve(conn,self.cid,self.candidate,"youtube",revision["revision"],revision["sha256"],
                       confirmed=confirmed,clock=self.clock)

    def test_exact_cue_suggestion_read_only(self):
        with database(self.data) as conn:
            before=conn.total_changes
            result=suggest(conn,self.cid,self.candidate,"youtube",clock=self.clock)
            self.assertEqual(result["metadata"],{"title":"Example.","description":"Example.","hashtags":[]})
            self.assertTrue(result["requires_review"])
            self.assertEqual(conn.total_changes,before)
            self.assertIsNone(self.read(conn)["current"])

    def test_fixture_refuses_unsupported_claim_and_no_complete_cue(self):
        with database(self.data) as conn:
            with self.assertRaises(ValueError):
                self.edit(conn,{"title":"Unverified claim","description":"","hashtags":[]},origin="extractive_fixture_v1")
            with patch("cliplard.metadata_editor.build_cues",return_value=()):
                result=suggest(conn,self.cid,self.candidate,"youtube",clock=self.clock)
                self.assertIsNone(result["metadata"])
                self.assertEqual(result["reason"],"no_supported_cue")

    def test_manual_revision_persistence_and_review(self):
        with database(self.data) as conn:
            first=self.edit(conn,{"title":"Manual title","description":"A draft","hashtags":["#Example"]})
            self.assertFalse(first["extractive_match"])
            self.assertFalse(first["approved"])
            with self.assertRaises(ValueError):
                self.review(conn,first,confirmed=False)
            approved=self.review(conn,first)
            self.assertTrue(approved["approved"])
        with database(self.data) as conn:
            self.assertEqual(self.read(conn)["current"],approved)
            second=self.edit(conn,{"title":"New draft","description":"","hashtags":[]})
            self.assertEqual(second["revision"],2)
            self.assertFalse(second["approved"])
            with self.assertRaises(ValueError):
                self.review(conn,first)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM metadata_revisions").fetchone()[0],2)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM publication_drafts").fetchone()[0],0)

    def test_hashtag_validation_and_fixture_grounding(self):
        with database(self.data) as conn:
            for tags in (["#test","#TEST"],["two words"],["#"],["#"+"x"*41],["#a-b"],["#x"]*11):
                with self.subTest(tags=tags),self.assertRaises(ValueError):
                    self.edit(conn,{"title":"Example.","description":"","hashtags":tags})
            with self.assertRaises(ValueError):
                self.edit(conn,{"title":"Example.","description":"","hashtags":["#Absent"]},origin="extractive_fixture_v1")
            good=self.edit(conn,{"title":"Example.","description":"","hashtags":["#Example"]},origin="extractive_fixture_v1")
            self.assertTrue(good["extractive_match"])
            self.assertTrue(self.review(conn,good)["approved"])

    def test_stale_revision_base_and_platform_scope(self):
        with database(self.data) as conn:
            value={"title":"Example.","description":"","hashtags":[]}
            first=self.edit(conn,value)
            for options in ({"revision":0},{"base":"0"*64}):
                with self.assertRaises(ValueError):
                    self.edit(conn,value,**options)
            self.assertIsNone(self.read(conn,"tiktok")["current"])
            self.assertEqual(self.edit(conn,value,platform="tiktok")["revision"],1)
            other=create_campaign(conn,"Other").id
            conn.commit()
            with self.assertRaises(ValueError):
                open_editor(conn,other,self.candidate,"youtube",clock=self.clock)
            self.assertEqual(self.read(conn)["current"],first)

    def test_revoked_permission_blocks_read_and_review(self):
        with database(self.data) as conn:
            revision=self.edit(conn,{"title":"Example.","description":"","hashtags":[]})
            revoke_local_permission(conn,self.cid,self.source)
            conn.commit()
            with self.assertRaises(ValueError):
                self.read(conn)
            with self.assertRaises(ValueError):
                self.review(conn,revision)

    def test_tampered_revision_rejected(self):
        with database(self.data) as conn:
            revision=self.edit(conn,{"title":"Example.","description":"","hashtags":[]})
            conn.execute("UPDATE metadata_revisions SET payload_json='{}'")
            conn.commit()
            with self.assertRaises(ValueError):
                self.read(conn)
            with self.assertRaises(ValueError):
                self.review(conn,revision)

    def test_schema34_upgrade(self):
        with database(self.data) as conn:
            conn.execute("DROP TABLE IF EXISTS media_runtime_attempts")
            conn.execute("DROP TABLE synthetic_daily_metrics")
            conn.execute("DROP TABLE translation_revisions")
            conn.execute("DROP TABLE metadata_revisions")
            conn.execute("DROP TABLE IF EXISTS synthetic_learning_revisions")
            conn.execute("PRAGMA user_version=34")
        with database(self.data) as conn:
            self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0],SCHEMA_VERSION)
            self.assertIsNone(self.read(conn)["current"])
