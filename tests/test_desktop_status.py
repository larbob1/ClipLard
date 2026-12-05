import json
from pathlib import Path
import tempfile
import unittest

from cliplard.storage import database,register_candidate
from cliplard.campaigns import create_campaign,set_paused
from cliplard.eligibility import record_local_permission
from cliplard.media_tasks import enqueue_transcribe
from cliplard.desktop_status import desktop_status
from cliplard.status import dashboard_status
from cliplard.transcription_workflow import configure


class DesktopStatusTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name).resolve()
        self.data=self.root/"db"

    def test_empty_and_legacy_contract(self):
        with database(self.data) as conn:
            status=desktop_status(conn,clock=lambda:20)
            self.assertEqual(status["schema_version"],2)
            self.assertEqual(status["page"],0)
            self.assertEqual(status["page_size"],25)
            self.assertEqual(status["campaigns"],[])
            self.assertEqual(status["clips"]["exported"],0)
            self.assertFalse(status["publishing_enabled"])
            self.assertEqual(dashboard_status(conn)["schema_version"],2)
            self.assertFalse(conn.in_transaction)

    def test_campaign_and_global_counts_without_private_fields(self):
        source=self.root/"private-source.mp4"
        source.write_bytes(b"fixture")
        with database(self.data) as conn:
            c=create_campaign(conn,"Alpha").id
            other=create_campaign(conn,"Beta").id
            set_paused(conn,c,False)
            register_candidate(conn,source)
            conn.execute("INSERT INTO campaign_candidates VALUES (?,?)",(c,str(source)))
            record_local_permission(conn,c,source,"secret evidence",now=10)
            conn.commit()
            enqueue_transcribe(conn,c,source,clock=lambda:11)
            configure(conn,c,enabled=True)
            report=desktop_status(conn,clock=lambda:20)
            self.assertEqual(report["campaign_count"],2)
            self.assertEqual(report["permission_records"],1)
            self.assertEqual(report["media_tasks"]["transcribe"]["queued"],1)
            alpha,beta=report["campaigns"]
            self.assertEqual(alpha["id"],c)
            self.assertTrue(alpha["stage_enabled"]["transcription"])
            self.assertEqual(alpha["media_tasks"]["transcribe"]["queued"],1)
            self.assertEqual(beta["id"],other)
            self.assertEqual(beta["media_tasks"]["transcribe"]["queued"],0)
            self.assertNotIn(str(source),json.dumps(report))
            self.assertNotIn("secret evidence",json.dumps(report))

    def test_bounded_campaign_payload(self):
        with database(self.data) as conn:
            for i in range(30):
                create_campaign(conn,f"{i:02d} "+("界"*95))
            conn.commit()
            report=desktop_status(conn,clock=lambda:20)
            self.assertEqual(report["campaign_count"],30)
            self.assertEqual(len(report["campaigns"]),25)
            self.assertLess(len(json.dumps(report).encode()),65536)

    def test_rejects_uncommitted_snapshot(self):
        with database(self.data) as conn:
            create_campaign(conn,"Uncommitted")
            with self.assertRaises(ValueError):
                desktop_status(conn)


    def test_pagination_and_out_of_range_clamping(self):
        with database(self.data) as conn:
            for i in range(30):
                create_campaign(conn,f"Campaign {i:02d}")
            conn.commit()
            first=desktop_status(conn,page=0)
            second=desktop_status(conn,page=1)
            self.assertEqual(len(second["campaigns"]),5)
            self.assertEqual(second["campaign_count"],30)
            self.assertEqual(second,desktop_status(conn,page=999))
            self.assertFalse({c["id"] for c in first["campaigns"]}&{c["id"] for c in second["campaigns"]})
            for invalid in (-1,True,40001,"1"):
                with self.assertRaises(ValueError):
                    desktop_status(conn,page=invalid)

    def test_explicit_campaign_state_preserves_other_settings(self):
        from cliplard.desktop_status import change_campaign_state
        from cliplard.campaigns import get_campaign,update_campaign
        with database(self.data) as conn:
            first=create_campaign(conn,"First").id
            other=create_campaign(conn,"Second").id
            update_campaign(conn,first,automation_mode="semi_automatic")
            conn.commit()
            configure(conn,first,enabled=True)
            self.assertFalse(change_campaign_state(conn,first,paused=False,expected_mode="semi_automatic")["paused"])
            self.assertTrue(get_campaign(conn,other).paused)
            self.assertTrue(change_campaign_state(conn,first,paused=True,expected_mode="manual")["paused"])
            report=desktop_status(conn)
            self.assertTrue(report["campaigns"][0]["stage_enabled"]["transcription"])
            self.assertEqual(report["campaigns"][0]["automation_mode"],"semi_automatic")
            self.assertFalse(report["publishing_enabled"])

    def test_resume_rejects_changed_mode_and_invalid_id(self):
        from cliplard.desktop_status import change_campaign_state
        from cliplard.campaigns import get_campaign,update_campaign
        with database(self.data) as conn:
            identifier=create_campaign(conn,"Example").id
            update_campaign(conn,identifier,automation_mode="autonomous")
            conn.commit()
            with self.assertRaises(ValueError):
                change_campaign_state(conn,identifier,paused=False,expected_mode="manual")
            self.assertTrue(get_campaign(conn,identifier).paused)
            for invalid in ("--help","a"*31,"A"*32,"0"*32):
                with self.assertRaises(ValueError):
                    change_campaign_state(conn,invalid,paused=False,expected_mode="autonomous")
            self.assertFalse(conn.in_transaction)

    def test_cli_desktop_page_and_state(self):
        from cliplard.__main__ import main
        from contextlib import redirect_stdout,redirect_stderr
        from io import StringIO
        with database(self.data) as conn:
            identifier=create_campaign(conn,"CLI").id
        def call(*args):
            output=StringIO()
            with redirect_stdout(output),redirect_stderr(StringIO()):
                code=main(["--data-dir",str(self.data),*args])
            self.assertEqual(code,0)
            return json.loads(output.getvalue())
        self.assertFalse(call("desktop-campaign-state",identifier,"resumed","manual")["paused"])
        self.assertFalse(call("desktop-status","--page","1")["campaigns"][0]["paused"])

    def test_dashboard_uses_constant_page_queries_and_scoped_counts(self):
        source=self.root/"fixture.mp4"
        source.write_bytes(b"synthetic")
        with database(self.data) as conn:
            ids=[create_campaign(conn,f"Campaign {i:02d}").id for i in range(30)]
            for cid in (ids[0],ids[29]):
                set_paused(conn,cid,False)
            register_candidate(conn,source)
            for cid in (ids[0],ids[29]):
                conn.execute("INSERT INTO campaign_candidates VALUES (?,?)",(cid,str(source)))
                record_local_permission(conn,cid,source,"Synthetic fixture",now=10)
            conn.commit()
            for cid in (ids[0],ids[29]):
                enqueue_transcribe(conn,cid,source,clock=lambda:11)
            configure(conn,ids[29],enabled=True)
            for page,wanted in ((0,ids[:25]),(1,ids[25:]),(999,ids[25:])):
                statements=[]
                conn.set_trace_callback(statements.append)
                try:
                    report=desktop_status(conn,page=page,clock=lambda:20)
                finally:
                    conn.set_trace_callback(None)
                self.assertEqual(sum(s.lstrip().upper().startswith("SELECT") for s in statements),13)
                self.assertEqual([row["id"] for row in report["campaigns"]],wanted)
                self.assertEqual(report["media_tasks"]["transcribe"]["queued"],2)
                self.assertEqual(report["permission_records"],2)
                for row in report["campaigns"]:
                    selected=row["id"] in (ids[0],ids[29])
                    self.assertEqual(row["discovered_local"],int(selected))
                    self.assertEqual(row["media_tasks"]["transcribe"]["queued"],int(selected))
                    self.assertEqual(row["stage_enabled"]["transcription"],row["id"]==ids[29])
                    self.assertEqual(row["exported_clips"],0)
                    self.assertEqual(row["production_transcripts"],0)
                self.assertFalse(conn.in_transaction)
                self.assertFalse(report["publishing_enabled"])

    def test_global_task_counts_preserve_kind_and_state_across_campaigns(self):
        from cliplard.automation import TASK_STATES,media_task_counts
        from cliplard.media_tasks import _encode,_digest
        with database(self.data) as conn:
            first=create_campaign(conn,"First").id
            second=create_campaign(conn,"Second").id
            for i,(cid,kind,state) in enumerate(((first,"render","queued"),(second,"render","queued"),
                                                (second,"transcribe","failed"),(first,"transcribe","cancelled"))):
                raw=_encode({"campaign_id":cid,"kind":kind,"fixture":i})
                conn.execute("""INSERT INTO media_tasks
                    (id,campaign_id,kind,request_json,request_sha256,state,priority,created_at)
                    VALUES (?,?,?,?,?,?,50,10)""",(f"global-{i}",cid,kind,raw,_digest(raw),state))
            conn.commit()
            report=desktop_status(conn)
            self.assertEqual(report["media_tasks"],{
                "render":{state:2 if state=="queued" else 0 for state in TASK_STATES},
                "transcribe":{state:int(state in ("failed","cancelled")) for state in TASK_STATES}})
            self.assertEqual(report["campaigns"][0]["media_tasks"],media_task_counts(conn,first))
            self.assertEqual(report["campaigns"][1]["media_tasks"],media_task_counts(conn,second))
            self.assertFalse(conn.in_transaction)
