import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from cliplard.campaigns import create_campaign,set_paused
from cliplard.storage import database,register_candidate
from cliplard.eligibility import record_local_permission,revoke_local_permission
from cliplard.local_models import register_model,set_preference
from cliplard.long_readiness import preview,report
from cliplard.resources import Resources,GIB
from cliplard.whisper_adapter import _REQUIRED


class LongReadinessTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name).resolve()
        self.data=self.root/"db"
        self.source=self.root/"private-source.mp4"
        self.source.write_bytes(b"fixture")
        self.model=self.root/"private-model"
        self.model.mkdir()
        for name in _REQUIRED:
            (self.model/name).write_bytes(b"fixture "+name.encode())
        with database(self.data) as conn:
            self.cid=create_campaign(conn,"Test").id
            self.other=create_campaign(conn,"Other").id
            set_paused(conn,self.cid,False)
            register_candidate(conn,self.source)
            conn.execute("INSERT INTO campaign_candidates VALUES (?,?)",(self.cid,str(self.source)))
            record_local_permission(conn,self.cid,self.source,"private-evidence",now=1,expires_at=100)
        # Registration and preference APIs require their own idle transaction.
        with database(self.data) as conn:
            self.assertFalse(conn.in_transaction)
            self.model_id=register_model(conn,self.model,"fixture",confirmed=True)["id"]
            self.options={"device":"cpu","compute_type":"int8","cpu_threads":2,"language":"en","beam_size":5}
            self.selected=set_preference(conn,self.cid,self.model_id,self.options,confirmed=True)["preference"]
        self.sid=hashlib.sha256((self.cid+"\0"+str(self.source)).encode()).hexdigest()
        self.sample=Resources(30*GIB,8*GIB,10)

    def review(self,conn,**kwargs):
        return preview(conn,self.cid,self.sid,**{"total_ms":601000,"ram_bytes":2*GIB,"vram_bytes":0,
                        "sample":self.sample,"clock":lambda:10,**kwargs})

    def test_plan_and_verified_assets_without_runtime_or_mutation(self):
        with database(self.data) as conn:
            before=conn.total_changes
            with patch("cliplard.eligibility._fingerprint",side_effect=AssertionError("no media read")), \
                 patch("subprocess.Popen",side_effect=AssertionError("no subprocess")), \
                 patch("cliplard.long_readiness._tool",return_value="detected"), \
                 patch("cliplard.long_readiness._package",return_value={"state":"detected"}):
                result=self.review(conn,verify_assets=True)
            self.assertEqual(result["asset_status"],"matches")
            self.assertEqual(result["config_sha256"],self.selected["config_sha256"])
            self.assertEqual(result["window_count"],3)
            self.assertEqual(result["planned_audio_ms"],608000)
            self.assertEqual(result["largest_pcm_bytes"],303000*32)
            self.assertTrue(result["admission"]["allowed"])
            self.assertFalse(result["launch_authorized"])
            self.assertFalse(result["runtime_verified"])
            self.assertFalse(result["media_bytes_checked"])
            self.assertEqual(conn.total_changes,before)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM long_transcription_runs").fetchone()[0],0)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM media_slots").fetchone()[0],0)
            self.assertNotIn("private-",json.dumps(result))

    def test_changed_assets_and_unknown_resources_are_blockers(self):
        (self.model/"model.bin").write_bytes(b"changed")
        with database(self.data) as conn:
            result=self.review(conn,verify_assets=True,sample=Resources())
            self.assertEqual(result["asset_status"],"changed")
            self.assertIn("model_assets_changed",result["blockers"])
            self.assertIn("ram_unknown",result["blockers"])
            self.assertFalse(result["admission"]["allowed"])
            with patch("cliplard.long_readiness.fingerprint_assets",side_effect=AssertionError("explicit only")):
                self.assertEqual(self.review(conn)["asset_status"],"not_checked")

    def test_scope_expiration_revocation_and_pause(self):
        with database(self.data) as conn:
            self.assertEqual(self.review(conn,clock=lambda:100)["source_record_status"],"expired")
            revoke_local_permission(conn,self.cid,self.source)
            set_paused(conn,self.cid,True)
            conn.commit()
            result=self.review(conn)
            self.assertIn("campaign_paused",result["blockers"])
            self.assertIn("permission_revoked",result["blockers"])
            with self.assertRaises(ValueError):
                preview(conn,self.other,self.sid,total_ms=1000,ram_bytes=1,vram_bytes=0)

    def test_missing_preference_and_invalid_inputs(self):
        with database(self.data) as conn:
            conn.execute("DELETE FROM campaign_model_preferences")
            conn.commit()
            self.assertIn("model_not_configured",self.review(conn)["blockers"])
            for values in ({"total_ms":7200001},{"core_ms":True},{"ram_bytes":0},{"vram_bytes":True}):
                with self.assertRaises(ValueError):
                    self.review(conn,**values)

    def test_cli_existing_database_only_and_default_no_hash(self):
        from cliplard.__main__ import main
        from contextlib import redirect_stdout,redirect_stderr
        from io import StringIO
        missing=self.root/"absent"
        args=["long-transcription-readiness",self.cid,self.sid,"--total-ms","601000","--ram-bytes","2147483648","--vram-bytes","0"]
        with redirect_stdout(StringIO()),redirect_stderr(StringIO()):
            self.assertEqual(main(["--data-dir",str(missing),*args]),1)
        self.assertFalse(missing.exists())
        before=(self.data/"cliplard.sqlite3").read_bytes()
        with redirect_stdout(StringIO()) as out,redirect_stderr(StringIO()), \
             patch("cliplard.long_readiness.fingerprint_assets",side_effect=AssertionError("explicit only")):
            self.assertEqual(main(["--data-dir",str(self.data),*args]),0)
        result=json.loads(out.getvalue())
        self.assertEqual(result["asset_status"],"not_checked")
        self.assertFalse(result["resources_measured"])
        self.assertEqual((self.data/"cliplard.sqlite3").read_bytes(),before)
