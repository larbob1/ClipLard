import json
from pathlib import Path
import tempfile
import unittest

from cliplard.campaigns import create_campaign,set_paused
from cliplard.clip_candidates import (generate_candidates,list_candidates,review_candidate,
                                      load_approved_candidate)
from cliplard.eligibility import record_local_permission,revoke_local_permission
from cliplard.storage import database,register_candidate
from cliplard.migrations import SCHEMA_VERSION
from cliplard.transcription import Transcript,Segment


class ClipCandidateTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name).resolve()
        self.data=self.root/"db"
        self.media=self.root/"sample.mp4"
        self.media.write_bytes(b"synthetic fixture")
        with database(self.data) as conn:
            self.campaign=create_campaign(conn,"First").id
            self.other=create_campaign(conn,"Other").id
            set_paused(conn,self.campaign,False)
            set_paused(conn,self.other,False)
            register_candidate(conn,self.media)
            conn.execute("INSERT INTO campaign_candidates VALUES (?,?)",(self.campaign,str(self.media)))
            record_local_permission(conn,self.campaign,self.media,"Synthetic fixture",now=10)
            digest=conn.execute("SELECT sha256 FROM local_permissions").fetchone()[0]
            self.transcript=Transcript("en",30000,(Segment(0,15000,"First."),Segment(15000,30000,"Second.")))
            for identifier,simulated in (("test-transcript",0),("test-simulated",1)):
                conn.execute("INSERT INTO transcripts VALUES (?,?,?,?,?,?,?,?,?,?)",
                    (identifier,self.campaign,str(self.media),digest,"test-provider","test",simulated,30000,11,
                     json.dumps(self.transcript.to_dict())))

    def generate(self):
        with database(self.data) as conn:
            return generate_candidates(conn,self.campaign,"test-transcript",clock=lambda:12)

    def test_persistence_and_exact_dedup(self):
        first=self.generate()
        self.assertEqual(len(first),1)
        self.assertEqual(first[0]["state"],"pending")
        self.assertEqual(first,self.generate())
        with database(self.data) as conn:
            self.assertEqual(list_candidates(conn,self.campaign),first)
            self.assertEqual(list_candidates(conn,self.other),[])
            self.assertNotIn("source_sha256",first[0])

    def test_approval_and_rejection(self):
        identifier=self.generate()[0]["id"]
        with database(self.data) as conn:
            with self.assertRaises(ValueError):
                load_approved_candidate(conn,self.campaign,identifier,clock=lambda:13)
            review_candidate(conn,self.campaign,identifier,"approved",clock=lambda:13)
        with database(self.data) as conn:
            self.assertEqual(load_approved_candidate(conn,self.campaign,identifier,clock=lambda:14)["state"],"approved")
            review_candidate(conn,self.campaign,identifier,"rejected",clock=lambda:14)
        self.assertEqual(self.generate()[0]["state"],"rejected")
        with database(self.data) as conn:
            with self.assertRaises(ValueError):
                load_approved_candidate(conn,self.campaign,identifier,clock=lambda:15)

    def test_simulated_and_cross_campaign_blocked(self):
        identifier=self.generate()[0]["id"]
        with database(self.data) as conn:
            with self.assertRaises(ValueError):
                generate_candidates(conn,self.campaign,"test-simulated",clock=lambda:13)
        with self.assertRaises(ValueError):
            with database(self.data) as conn:
                review_candidate(conn,self.other,identifier,"approved",clock=lambda:13)

    def test_revocation_blocks_previously_approved(self):
        identifier=self.generate()[0]["id"]
        with database(self.data) as conn:
            review_candidate(conn,self.campaign,identifier,"approved",clock=lambda:13)
        with database(self.data) as conn:
            revoke_local_permission(conn,self.campaign,self.media)
        with database(self.data) as conn:
            with self.assertRaises(ValueError):
                load_approved_candidate(conn,self.campaign,identifier,clock=lambda:14)
            self.assertEqual(review_candidate(conn,self.campaign,identifier,"rejected",clock=lambda:14)["state"],"rejected")

    def test_modified_transcript_blocks_approval(self):
        identifier=self.generate()[0]["id"]
        changed=Transcript("en",30000,(Segment(0,30000,"Different text."),))
        with database(self.data) as conn:
            conn.execute("UPDATE transcripts SET payload_json=? WHERE id='test-transcript'",
                         (json.dumps(changed.to_dict()),))
        with self.assertRaises(ValueError):
            with database(self.data) as conn:
                review_candidate(conn,self.campaign,identifier,"approved",clock=lambda:13)

    def test_paused_campaign_blocks_approval(self):
        identifier=self.generate()[0]["id"]
        with database(self.data) as conn:
            set_paused(conn,self.campaign,True)
        with self.assertRaises(ValueError):
            with database(self.data) as conn:
                review_candidate(conn,self.campaign,identifier,"approved",clock=lambda:13)

    def test_v8_migration_preserves_transcripts(self):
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
            conn.execute("DROP TABLE IF EXISTS synthetic_learning_revisions")
            conn.execute("PRAGMA user_version=8")
        with database(self.data) as conn:
            self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0],SCHEMA_VERSION)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM transcripts").fetchone()[0],2)
            self.assertEqual(list_candidates(conn,self.campaign),[])
