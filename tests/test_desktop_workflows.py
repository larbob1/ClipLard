import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from cliplard.__main__ import main
from cliplard.campaigns import create_campaign,update_campaign,set_paused
from cliplard.desktop_workflows import snapshot,save
from cliplard.render_profiles import DYNAMIC,VERTICAL_CROP,PROFILES
from cliplard.storage import database
from cliplard.transcription_workflow import configure


class DesktopWorkflowTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.data=Path(tmp.name).resolve()
        with database(self.data) as conn:
            self.cid=create_campaign(conn,"First").id
            self.other=create_campaign(conn,"Other").id

    def payload(self,conn,stage,**changes):
        current=snapshot(conn,self.cid)["policies"][stage]
        return {"campaign_id":self.cid,"stage":stage,"revision":current["revision"],
                "settings":{**current["settings"],**changes},"confirmed":True}

    def apply(self,conn,stage,**changes):
        return save(conn,json.dumps(self.payload(conn,stage,**changes)))

    def test_defaults_and_read_only_preview(self):
        with database(self.data) as conn:
            result=snapshot(conn,self.cid)
            self.assertFalse(result["publishing_enabled"])
            self.assertEqual(set(result["policies"]),{"transcription","highlights","render"})
            self.assertEqual(set(result["preview"].values()),{"campaign_inactive"})
            self.assertEqual(len(result["profiles"]),len(PROFILES))
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM transcription_policies").fetchone()[0],0)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM media_tasks").fetchone()[0],0)

    def test_persistence_and_campaign_isolation(self):
        with database(self.data) as conn:
            self.apply(conn,"transcription",enabled=True,seconds=120,device="cpu")
            self.apply(conn,"highlights",enabled=True,min_ms=1000,target_ms=3000,max_ms=5000,limit=2)
            self.apply(conn,"render",enabled=True,folder=str(self.data),profile=VERTICAL_CROP)
        with database(self.data) as conn:
            result=snapshot(conn,self.cid)
            self.assertEqual(result["policies"]["transcription"]["settings"]["seconds"],120)
            self.assertEqual(result["policies"]["highlights"]["settings"]["target_ms"],3000)
            self.assertEqual(result["policies"]["render"]["settings"]["folder"],str(self.data))
            self.assertTrue(all(p["settings"]["enabled"] for p in result["policies"].values()))
            self.assertFalse(any(p["settings"]["enabled"] for p in snapshot(conn,self.other)["policies"].values()))
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM media_tasks").fetchone()[0],0)

    def test_stale_edit_rejected_against_cli_change(self):
        with database(self.data) as conn:
            payload=self.payload(conn,"transcription",enabled=True,seconds=60)
        with database(self.data) as other:
            configure(other,self.cid,enabled=True,seconds=90)
        with database(self.data) as conn:
            with self.assertRaisesRegex(ValueError,"refresh"):
                save(conn,json.dumps(payload))
            self.assertEqual(snapshot(conn,self.cid)["policies"]["transcription"]["settings"]["seconds"],90)

    def test_invalid_settings_and_confirmation(self):
        with database(self.data) as conn:
            for stage,changes in (("transcription",{"seconds":True}),("highlights",{"min_ms":60000,"target_ms":1000}),
                                  ("render",{"enabled":True,"folder":"relative"}),("render",{"profile":"unknown"}),
                                  ("render",{"profile":VERTICAL_CROP,"allow_cpu_fallback":True})):
                with self.subTest(stage=stage,changes=changes),self.assertRaises(ValueError):
                    self.apply(conn,stage,**changes)
            payload=self.payload(conn,"transcription",enabled=True)
            payload["confirmed"]=False
            with self.assertRaises(ValueError):
                save(conn,json.dumps(payload))
            self.assertFalse(snapshot(conn,self.cid)["policies"]["transcription"]["settings"]["enabled"])

    def test_dynamic_profile_and_disable_preserve_values(self):
        with database(self.data) as conn:
            result=self.apply(conn,"render",enabled=True,folder=str(self.data),profile=DYNAMIC)
            self.assertEqual(result["settings"]["profile"],DYNAMIC)
            result=self.apply(conn,"render",enabled=False)
            self.assertFalse(result["settings"]["enabled"])
            self.assertEqual(result["settings"]["profile"],DYNAMIC)
            self.assertEqual(result["settings"]["folder"],str(self.data))

    def test_preview_reflects_modes_without_dispatch(self):
        with database(self.data) as conn:
            self.apply(conn,"transcription",enabled=True)
            update_campaign(conn,self.cid,automation_mode="semi_automatic")
            set_paused(conn,self.cid,False)
            conn.commit()
            with patch("cliplard.automation.tick") as worker:
                result=snapshot(conn,self.cid)
                worker.assert_not_called()
            self.assertEqual(result["preview"]["transcription"],"eligible_to_check")
            self.assertEqual(result["preview"]["render"],"policy_disabled")
            self.assertEqual(result["progress"]["production_transcripts"],0)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM media_tasks").fetchone()[0],0)

    def test_cli_roundtrip(self):
        prefix=["--data-dir",str(self.data)]
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(main(prefix+["desktop-workflows",self.cid]),0)
            result=json.loads(out.getvalue())
        current=result["policies"]["highlights"]
        payload={"campaign_id":self.cid,"stage":"highlights","revision":current["revision"],
                 "settings":{**current["settings"],"enabled":True},"confirmed":True}
        with patch("cliplard.__main__.sys.stdin") as stdin,contextlib.redirect_stdout(io.StringIO()) as out:
            stdin.buffer.read.return_value=json.dumps(payload).encode()
            self.assertEqual(main(prefix+["desktop-workflow-save"]),0)
            self.assertTrue(json.loads(out.getvalue())["settings"]["enabled"])
