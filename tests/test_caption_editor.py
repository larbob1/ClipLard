import json
from pathlib import Path
import tempfile
import unittest

from cliplard.campaigns import create_campaign,set_paused
from cliplard.clip_candidates import generate_candidates,review_candidate,_row
from cliplard.eligibility import record_local_permission,revoke_local_permission
from cliplard.storage import database,register_candidate
from cliplard.caption_editor import open_editor,save,approve,approved_payload
from cliplard.transcription import Transcript,Segment,Word


class CaptionEditorTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root=Path(tmp.name).resolve()
        self.data=root/"db"
        self.source=root/"source.mp4"
        self.source.write_bytes(b"synthetic")
        self.clock=lambda:20
        with database(self.data) as conn:
            self.cid=create_campaign(conn,"Timeline").id
            set_paused(conn,self.cid,False)
            register_candidate(conn,self.source)
            conn.execute("INSERT INTO campaign_candidates VALUES (?,?)",(self.cid,str(self.source)))
            record_local_permission(conn,self.cid,self.source,"Synthetic",now=10)
            sha=conn.execute("SELECT sha256 FROM local_permissions").fetchone()[0]
            t=Transcript("en",6000,(Segment(1000,5000,"Example words.",(Word(1000,2000,"Example"),Word(2000,5000,"words."))),))
            conn.execute("INSERT INTO transcripts VALUES (?,?,?,?,?,?,?,?,?,?)",
                ("t",self.cid,str(self.source),sha,"fixture-test","test",0,6000,11,json.dumps(t.to_dict())))
        with database(self.data) as conn:
            self.candidate=generate_candidates(conn,self.cid,"t",clock=lambda:12,
                min_ms=1000,max_ms=6000,target_ms=4000)[0]["id"]
        with database(self.data) as conn:
            review_candidate(conn,self.cid,self.candidate,"approved",clock=lambda:13)


    def open(self,conn,mode="segments"):
        return open_editor(conn,self.cid,self.candidate,mode=mode,clock=self.clock)

    def save(self,conn,session,cues=None):
        return save(conn,self.cid,self.candidate,session["cues"] if cues is None else cues,
                    mode=session["mode"],expected_revision=session["revision"],
                    expected_base_sha256=session["base_sha256"],clock=self.clock)

    def approve(self,conn,revision,confirmed=True):
        return approve(conn,self.cid,self.candidate,revision["revision"],revision["sha256"],
                       confirmed=confirmed,clock=self.clock)

    def compile(self,conn,revision):
        return approved_payload(conn,self.cid,self.candidate,revision["revision"],
                                revision["sha256"],style="outline",clock=self.clock)

    def test_word_and_segment_initialization(self):
        with database(self.data) as conn:
            self.assertEqual(self.open(conn)["cues"],[{"start_ms":0,"end_ms":4000,"text":"Example words."}])
            self.assertEqual(self.open(conn,"words")["cues"],
                             [{"start_ms":0,"end_ms":1000,"text":"Example"},
                              {"start_ms":1000,"end_ms":4000,"text":"words."}])

    def test_persist_correction_and_explicit_approval(self):
        with database(self.data) as conn:
            before=conn.execute("SELECT payload_json FROM transcripts").fetchone()[0]
            first=self.save(conn,self.open(conn),[{"start_ms":0,"end_ms":3000,"text":"Corrected."}])
            self.assertFalse(first["approved"])
            with self.assertRaises(ValueError):
                self.compile(conn,first)
            with self.assertRaises(ValueError):
                self.approve(conn,first,False)
            self.approve(conn,first)
            self.assertIn(b"Corrected.",self.compile(conn,first))
            self.assertEqual(before,conn.execute("SELECT payload_json FROM transcripts").fetchone()[0])
        with database(self.data) as conn:
            self.assertTrue(self.open(conn)["approved"])
            self.assertEqual(self.open(conn)["revision"],1)

    def test_timing_and_text_validation(self):
        with database(self.data) as conn:
            s=self.open(conn)
            a={"start_ms":0,"end_ms":2000,"text":"First"}
            for bad in ([],[a,{**a,"start_ms":1000}], [{**a,"end_ms":4001}],
                        [{**a,"start_ms":True}],[{**a,"text":"bad\nline"}],
                        [{**a,"text":" "}],[{**a,"text":"a"*501}]):
                with self.subTest(bad=bad),self.assertRaises(ValueError):
                    self.save(conn,s,bad)
            self.assertEqual(self.open(conn)["revision"],0)

    def test_new_revision_blocks_old_approved_payload_and_stale_save(self):
        with database(self.data) as conn:
            s=self.open(conn)
            first=self.save(conn,s)
            self.approve(conn,first)
            second=self.save(conn,self.open(conn))
            self.assertEqual(second["revision"],2)
            with self.assertRaises(ValueError):
                self.compile(conn,first)
            with self.assertRaises(ValueError):
                self.approve(conn,first)
            with self.assertRaises(ValueError):
                self.save(conn,s)
            self.assertFalse(self.open(conn)["approved"])

    def test_safe_ass_compilation(self):
        with database(self.data) as conn:
            first=self.save(conn,self.open(conn),[{"start_ms":0,"end_ms":3000,"text":r"{\pos(1,1)} hello"}])
            self.approve(conn,first)
            payload=self.compile(conn,first)
            self.assertNotIn(b"{\\pos",payload)
            self.assertIn(b"hello",payload)

    def test_review_and_permission_invalidate_revision(self):
        with database(self.data) as conn:
            first=self.save(conn,self.open(conn))
            self.approve(conn,first)
            review_candidate(conn,self.cid,self.candidate,"approved",clock=lambda:21)
            conn.commit()
            self.clock=lambda:22
            self.assertEqual(self.open(conn)["status"],"stale")
            with self.assertRaises(ValueError):
                self.compile(conn,first)
            revoke_local_permission(conn,self.cid,self.source)
            conn.commit()
            with self.assertRaises(ValueError):
                self.open(conn)

    def test_tampered_payload_fails_closed(self):
        with database(self.data) as conn:
            first=self.save(conn,self.open(conn))
            self.approve(conn,first)
            conn.execute("UPDATE caption_revisions SET payload_json='{}'")
            conn.commit()
            with self.assertRaises(ValueError):
                self.compile(conn,first)
            with self.assertRaises(ValueError):
                self.open(conn)

    def test_schema24_upgrade(self):
        with database(self.data) as conn:
            conn.execute("DROP TABLE caption_revisions")
            conn.execute("PRAGMA user_version=24")
        with database(self.data) as conn:
            self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0],25)
            self.assertEqual(self.open(conn)["revision"],0)
