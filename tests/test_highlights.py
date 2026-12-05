import json
from pathlib import Path
import tempfile
import unittest

from cliplard.campaigns import create_campaign,set_paused
from cliplard.eligibility import record_local_permission,revoke_local_permission
from cliplard.storage import database,register_candidate
from cliplard.transcription import Transcript,Segment,Word
from cliplard.transcript_reader import decode_transcript,load_for_processing
from cliplard.highlights import suggest_highlights,preview_highlights


def fixture():
    return Transcript("en",60000,(
        Segment(0,15000,"A sample interview.",(Word(0,100,"A"),)),
        Segment(15000,30000,"A useful example."),
        Segment(35000,50000,"Another topic."),
        Segment(50000,60000,"Conclusion.")))


class HighlightTests(unittest.TestCase):
    def test_round_trip_and_corrupt_payload(self):
        self.assertEqual(decode_transcript(json.dumps(fixture().to_dict())),fixture())
        for payload in ("{}",'{"segments":null}',"not json"):
            with self.assertRaises(ValueError):
                decode_transcript(payload)

    def test_ranked_nonoverlapping_windows(self):
        result = suggest_highlights(fixture(),keywords=("interview",))
        self.assertEqual((result[0].start_ms,result[0].end_ms),(0,30000))
        self.assertEqual(result[0].score,100)
        for a,b in zip(sorted(result,key=lambda c:c.start_ms),sorted(result,key=lambda c:c.start_ms)[1:]):
            self.assertLessEqual(a.end_ms,b.start_ms)
        self.assertTrue(all(0<=c.score<=100 and 15000<=c.end_ms-c.start_ms<=60000 for c in result))
        self.assertEqual(result,suggest_highlights(fixture(),keywords=("interview",)))

    def test_no_speech_and_long_gap(self):
        self.assertEqual(suggest_highlights(Transcript("en",1000,())),())
        sparse=Transcript("en",40000,(Segment(0,8000,"a"),Segment(30000,38000,"b")))
        self.assertEqual(suggest_highlights(sparse),())

    def test_invalid_settings(self):
        for settings in ({"limit":0},{"min_ms":60000},{"keywords":(" ",)},{"target_ms":True}):
            with self.assertRaises(ValueError):
                suggest_highlights(fixture(),**settings)


class RetrievalTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name).resolve()
        self.data=self.root/"db"
        self.media=self.root/"fixture.mp4"
        self.media.write_bytes(b"synthetic media")
        with database(self.data) as conn:
            self.campaign=create_campaign(conn,"Test").id
            self.other=create_campaign(conn,"Other").id
            set_paused(conn,self.campaign,False)
            set_paused(conn,self.other,False)
            register_candidate(conn,self.media)
            conn.execute("INSERT INTO campaign_candidates VALUES (?,?)",(self.campaign,str(self.media)))
            record_local_permission(conn,self.campaign,self.media,"Synthetic fixture",now=10)
            digest=conn.execute("SELECT sha256 FROM local_permissions").fetchone()[0]
            # Synthetic DB rows exercise production-provenance checks only.
            # No model inference or real media permissions are represented.
            for identifier,provider,simulated in (("test-real-row","faster-whisper",0),("test-fixture-row","fixture",1)):
                conn.execute("INSERT INTO transcripts VALUES (?,?,?,?,?,?,?,?,?,?)",
                    (identifier,self.campaign,str(self.media),digest,provider,"test",simulated,60000,11,
                     json.dumps(fixture().to_dict())))

    def test_preview_and_campaign_scope(self):
        with database(self.data) as conn:
            result=preview_highlights(conn,self.campaign,"test-real-row",clock=lambda:12)
            self.assertEqual(result["method"],"heuristic-v1")
            self.assertTrue(result["candidates"])
            with self.assertRaises(ValueError):
                load_for_processing(conn,self.other,"test-real-row",clock=lambda:12)

    def test_simulated_excluded(self):
        with database(self.data) as conn:
            with self.assertRaises(ValueError):
                load_for_processing(conn,self.campaign,"test-fixture-row",clock=lambda:12)

    def test_revoked_and_changed_media_excluded(self):
        self.media.write_bytes(b"changed")
        with database(self.data) as conn:
            with self.assertRaises(ValueError):
                load_for_processing(conn,self.campaign,"test-real-row",clock=lambda:12)
            revoke_local_permission(conn,self.campaign,self.media)
        with database(self.data) as conn:
            with self.assertRaises(ValueError):
                load_for_processing(conn,self.campaign,"test-real-row",clock=lambda:12)

    def test_new_permission_does_not_reuse_old_transcript(self):
        with database(self.data) as conn:
            record_local_permission(conn,self.campaign,self.media,"New synthetic review",now=20)
        with database(self.data) as conn:
            with self.assertRaises(ValueError):
                load_for_processing(conn,self.campaign,"test-real-row",clock=lambda:21)

    def test_coverage_mismatch(self):
        with database(self.data) as conn:
            conn.execute("UPDATE transcripts SET audio_ms=50000 WHERE id='test-real-row'")
        with database(self.data) as conn:
            with self.assertRaises(ValueError):
                load_for_processing(conn,self.campaign,"test-real-row",clock=lambda:12)
