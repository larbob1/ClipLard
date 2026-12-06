from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from importlib import metadata

from cliplard.migrations import SCHEMA_VERSION
from cliplard.storage import database
from cliplard.campaigns import create_campaign
from cliplard.local_models import (register_model,verify_model,inventory,set_preference,
    preference,verified_preference,fingerprint_assets)
from cliplard.whisper_adapter import _REQUIRED


class LocalModelTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name).resolve()
        self.data=self.root/"db"
        self.model=self.root/"model"
        self.model.mkdir()
        for name in _REQUIRED:
            (self.model/name).write_bytes(b"synthetic "+name.encode())
        self.options={"device":"cpu","compute_type":"int8","cpu_threads":2,"language":"en","beam_size":5}
        with database(self.data) as conn:
            self.cid=create_campaign(conn,"Alpha").id
            self.other=create_campaign(conn,"Beta").id

    def register(self,conn):
        return register_model(conn,self.model,"local-test",confirmed=True,clock=lambda:10)

    def test_fingerprint_stable_and_optional_asset_changes(self):
        first,digest=fingerprint_assets(self.model)
        self.assertEqual((first,digest),fingerprint_assets(self.model))
        (self.model/"vocabulary.json").write_bytes(b"fixture")
        self.assertNotEqual(digest,fingerprint_assets(self.model)[1])

    def test_registration_verification_and_inventory_privacy(self):
        with database(self.data) as conn:
            model=self.register(conn)
            self.assertEqual(verify_model(conn,model["id"])["state"],"matches")
            with self.assertRaises(ValueError):
                self.register(conn)
            page=inventory(conn)
            self.assertEqual(page["total"],1)
            self.assertNotIn(str(self.root),str(page))
            self.assertEqual(page["items"][0]["asset_status"],"not_checked")
            (self.model/"model.bin").write_bytes(b"changed")
            self.assertEqual(verify_model(conn,model["id"])["state"],"changed")
            (self.model/"model.bin").unlink()
            self.assertEqual(verify_model(conn,model["id"])["state"],"unavailable")

    def test_invalid_directory_and_confirmation(self):
        with database(self.data) as conn:
            with self.assertRaises(ValueError):
                register_model(conn,self.model,"unconfirmed")
            with self.assertRaises(ValueError):
                register_model(conn,Path("relative"),"relative",confirmed=True)
            (self.model/"subdir").mkdir()
            with self.assertRaises(ValueError):
                self.register(conn)
            self.assertEqual(inventory(conn)["total"],0)

    def test_preference_scope_digest_and_fresh_validation(self):
        with database(self.data) as conn:
            model=self.register(conn)
            p=set_preference(conn,self.cid,model["id"],self.options,confirmed=True,clock=lambda:11)
            self.assertIsNone(preference(conn,self.other)["preference"])
            config,digest=verified_preference(conn,self.cid)
            self.assertEqual(config.cpu_threads,2)
            self.assertEqual(digest,p["preference"]["config_sha256"])
            updated=set_preference(conn,self.cid,model["id"],{**self.options,"beam_size":3},confirmed=True)
            self.assertNotEqual(updated["preference"]["config_sha256"],digest)
            (self.model/"tokenizer.json").write_bytes(b"changed")
            with self.assertRaises(ValueError):
                verified_preference(conn,self.cid)

    def test_invalid_preference_rejected(self):
        with database(self.data) as conn:
            model=self.register(conn)
            for opts in ({**self.options,"compute_type":"float16"},{**self.options,"cpu_threads":0},
                         {**self.options,"extra":True}):
                with self.assertRaises(ValueError):
                    set_preference(conn,self.cid,model["id"],opts,confirmed=True)
            self.assertIsNone(preference(conn,self.cid)["preference"])

    def test_dependency_metadata_only(self):
        def version(name):
            if name=="av":
                raise metadata.PackageNotFoundError(name)
            return "fixture-version"
        with database(self.data) as conn,patch("cliplard.local_models.metadata.version",side_effect=version):
            result=inventory(conn)
            self.assertFalse(result["runtime_verified"])
            self.assertEqual(result["dependencies"][-1],{"name":"av","installed":False,"version":None})

    def test_schema19_upgrade(self):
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
            conn.execute("DROP TABLE IF EXISTS synthetic_learning_revisions")
            conn.execute("PRAGMA user_version=19")
        with database(self.data) as conn:
            self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0],SCHEMA_VERSION)
            self.assertEqual(inventory(conn)["total"],0)
            self.assertIsNone(preference(conn,self.cid)["preference"])

    def test_cli_inventory(self):
        from cliplard.__main__ import main
        from contextlib import redirect_stdout,redirect_stderr
        from io import StringIO
        import json
        out=StringIO()
        with redirect_stdout(out),redirect_stderr(StringIO()):
            code=main(["--data-dir",str(self.data),"models-list"])
        self.assertEqual(code,0)
        self.assertEqual(json.loads(out.getvalue())["total"],0)

    def test_memory_preview_is_bound_to_recorded_configuration(self):
        from cliplard.local_models import memory_preview
        from cliplard.resources import Resources,GIB
        with database(self.data) as conn:
            model=self.register(conn)
            pref=set_preference(conn,self.cid,model["id"],self.options,confirmed=True)
            sample=Resources(30*GIB,8*GIB,10)
            result=memory_preview(conn,self.cid,sample,ram_bytes=9*GIB,vram_bytes=0)
            self.assertEqual(result["estimate"]["config_sha256"],pref["preference"]["config_sha256"])
            self.assertEqual(result["admission"]["reasons"],["ram_low"])
            self.assertFalse(result["assets_verified"])
            self.assertFalse(result["runtime_verified"])
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM media_slots").fetchone()[0],0)
            with self.assertRaises(ValueError):
                memory_preview(conn,self.other,sample,ram_bytes=GIB,vram_bytes=0)
