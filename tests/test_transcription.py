from contextlib import contextmanager
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import wave

from cliplard.campaigns import create_campaign,set_paused
from cliplard.eligibility import record_local_permission,revoke_local_permission
from cliplard.storage import database,register_candidate
from cliplard.migrations import SCHEMA_VERSION
from cliplard.transcription import Word,Segment,Transcript,FixtureTranscriber
from cliplard.transcript_pipeline import transcribe_local


def fixture():
    return Transcript("en",1000,(Segment(0,1000,"Synthetic text",
        (Word(0,400,"Synthetic"),Word(400,1000,"text"))),))


class TranscriptTests(unittest.TestCase):
    def test_word_and_segment_serialization(self):
        result=fixture().to_dict()
        self.assertEqual(result["segments"][0]["words"][1]["start_ms"],400)

    def test_invalid_timestamps(self):
        for span in ((-1,1),(1,1),(True,2),(3,2)):
            with self.assertRaises(ValueError):
                Word(*span,"test")
        with self.assertRaises(ValueError):
            Segment(0,100,"test",(Word(0,101,"test"),))
        with self.assertRaises(ValueError):
            Transcript("en",100,(Segment(0,101,"test"),))

    def test_overlap_and_empty_speech(self):
        with self.assertRaises(ValueError):
            Transcript("en",1000,(Segment(0,600,"a"),Segment(500,1000,"b")))
        self.assertEqual(Transcript("en",1000,()).segments,())

    def test_fixture_cannot_claim_real_inference(self):
        with self.assertRaises(ValueError):
            FixtureTranscriber(fixture(),simulated=False)


class PipelineTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name).resolve()
        self.data=self.root/"db"
        self.media=self.root/"fixture.mp4"
        self.media.write_bytes(b"synthetic media")
        with database(self.data) as conn:
            self.campaign=create_campaign(conn,"Test").id
            set_paused(conn,self.campaign,False)
            register_candidate(conn,self.media)
            conn.execute("INSERT INTO campaign_candidates VALUES (?,?)",(self.campaign,str(self.media)))
            record_local_permission(conn,self.campaign,self.media,"Synthetic fixture",now=10)

    @contextmanager
    def audio(self,tool,snapshot,*,seconds):
        self.assertNotEqual(snapshot,self.media)
        self.assertEqual(snapshot.read_bytes(),self.media.read_bytes())
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"audio.wav"
            with wave.open(str(path),"wb") as stream:
                stream.setnchannels(1)
                stream.setsampwidth(2)
                stream.setframerate(16000)
                stream.writeframes(bytes(32000))
            yield path

    def test_persistent_simulated_transcript(self):
        with patch("cliplard.transcript_pipeline.extract_audio",side_effect=self.audio):
            with database(self.data) as conn:
                result=transcribe_local(conn,self.campaign,self.media,"fixture",FixtureTranscriber(fixture()),clock=lambda:11)
                self.assertTrue(result["simulated"])
        with database(self.data) as conn:
            row=conn.execute("SELECT simulated,audio_ms,payload_json FROM transcripts WHERE id=?",(result["id"],)).fetchone()
            self.assertEqual(row[:2],(1,1000))
            self.assertEqual(json.loads(row[2])["segments"][0]["text"],"Synthetic text")

    def test_coverage_mismatch_no_storage(self):
        with patch("cliplard.transcript_pipeline.extract_audio",side_effect=self.audio):
            with database(self.data) as conn:
                with self.assertRaises(ValueError):
                    transcribe_local(conn,self.campaign,self.media,"fixture",
                        FixtureTranscriber(Transcript("en",500,())),clock=lambda:11)
                self.assertEqual(conn.execute("SELECT COUNT(*) FROM transcripts").fetchone()[0],0)

    def test_revocation_during_transcription(self):
        class Provider:
            name="fixture"
            model="synthetic"
            simulated=True
            def transcribe(inner,audio):
                with database(self.data) as other:
                    revoke_local_permission(other,self.campaign,self.media)
                return fixture()
        with patch("cliplard.transcript_pipeline.extract_audio",side_effect=self.audio):
            with database(self.data) as conn:
                with self.assertRaises(ValueError):
                    transcribe_local(conn,self.campaign,self.media,"fixture",Provider(),clock=lambda:11)
                self.assertEqual(conn.execute("SELECT COUNT(*) FROM transcripts").fetchone()[0],0)

    def test_v7_upgrade_preserves_permission(self):
        with database(self.data) as conn:
            conn.execute("DROP TABLE local_write_recovery")
            conn.execute("DROP TABLE long_window_execution_observations")
            conn.execute("DROP TABLE advisory_caption_generation")
            conn.execute("DROP TABLE advisory_caption_revisions")
            conn.execute("DROP INDEX advisory_draft_campaign_identity")
            conn.execute("DROP TABLE advisory_edit_drafts")
            conn.execute("DROP TABLE advisory_clip_lineage")
            conn.execute("DROP INDEX long_run_campaign_identity")
            conn.execute("DROP TABLE long_window_attempt_evidence")
            conn.execute("DROP TABLE IF EXISTS media_runtime_attempts")
            conn.execute("DROP TABLE synthetic_daily_metrics")
            conn.execute("DROP TABLE translation_revisions")
            conn.execute("DROP TABLE metadata_revisions")
            conn.execute("DROP TABLE mock_publication_attempts")
            conn.execute("DROP TABLE mock_publication_slots")
            conn.execute("DROP TABLE publication_drafts")
            conn.execute("DROP TABLE mock_accounts")
            conn.execute("DROP TABLE activity_events")
            conn.execute("DROP TABLE scheduler_campaign_schedules")
            conn.execute("DROP TABLE scheduler_state")
            conn.execute("DROP TABLE branding_templates")
            conn.execute("DROP TABLE export_caption_revisions")
            conn.execute("DROP TABLE caption_revisions")
            conn.execute("DROP TABLE timeline_revisions")
            conn.execute("DROP TABLE crop_generation_policies")
            conn.execute("DROP TABLE crop_generation_tasks")
            conn.execute("DROP TABLE transcription_cache")
            conn.execute("DROP TABLE transcription_cache_stats")
            conn.execute("DROP TABLE campaign_model_preferences")
            conn.execute("DROP TABLE local_models")
            conn.execute("DROP TABLE long_transcription_windows")
            conn.execute("DROP TABLE long_transcription_runs")
            conn.execute("DROP TABLE inspection_runs")
            conn.execute("DROP TABLE highlight_deferrals")
            conn.execute("DROP TABLE transcription_runs")
            conn.execute("DROP TABLE transcription_policies")
            conn.execute("DROP TABLE render_runs")
            conn.execute("DROP TABLE render_policies")
            conn.execute("DROP TABLE highlight_runs")
            conn.execute("DROP TABLE workflow_policies")
            conn.execute("DROP TABLE media_tasks")
            conn.execute("DROP TABLE crop_plans")
            conn.execute("DROP TABLE media_slots")
            conn.execute("DROP TABLE rendered_clips")
            conn.execute("DROP TABLE clip_candidates")
            conn.execute("DROP TABLE transcripts")
            conn.execute("DROP TABLE IF EXISTS synthetic_learning_revisions")
            conn.execute("PRAGMA user_version=7")
        with database(self.data) as conn:
            self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0],SCHEMA_VERSION)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM local_permissions").fetchone()[0],1)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM transcripts").fetchone()[0],0)
