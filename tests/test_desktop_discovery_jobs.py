import json
from pathlib import Path
import tempfile
import unittest

from cliplard.storage import database
from cliplard.campaigns import create_campaign,update_campaign,set_paused
from cliplard.campaign_discovery import add_source,enable_source
from cliplard.jobs import enqueue_due,claim,finish,get_job,recover_expired
from cliplard.desktop_discovery_jobs import list_discovery_jobs,cancel_discovery_job


class DiscoveryQueueTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name).resolve()
        self.data=self.root/"db"
        with database(self.data) as conn:
            self.cid=self.campaign(conn,"Alpha")
            self.other=self.campaign(conn,"Beta")
            self.source=self.add(conn,self.cid,"private-media")
            self.job=enqueue_due(conn,1000)[0]

    def campaign(self,conn,name):
        cid=create_campaign(conn,name).id
        update_campaign(conn,cid,automation_mode="semi_automatic")
        set_paused(conn,cid,False)
        return cid

    def add(self,conn,cid,name):
        path=self.root/name
        path.mkdir()
        source=add_source(conn,cid,path)
        enable_source(conn,source.id,True)
        return source.id

    def page(self,conn,**kwargs):
        return list_discovery_jobs(conn,**{"clock":lambda:1000,**kwargs})

    def test_filters_privacy_and_scope(self):
        with database(self.data) as conn:
            self.add(conn,self.other,"other-media")
            enqueue_due(conn,1000)
            conn.commit()
            page=self.page(conn,search="alpha",state="queued")
            self.assertEqual(page["total"],1)
            item=page["items"][0]
            self.assertEqual(item["id"],self.job)
            self.assertEqual(item["folder_name"],"private-media")
            self.assertNotIn(str(self.root),json.dumps(page))
            self.assertNotIn("lease_token",json.dumps(page))
            self.assertEqual(self.page(conn,search=self.other)["total"],1)
            self.assertEqual(self.page(conn,search="--help")["total"],0)

    def test_page_bounds_and_validation(self):
        with database(self.data) as conn:
            for i in range(28):
                self.add(conn,self.cid,str(i))
            enqueue_due(conn,1000)
            conn.commit()
            first=self.page(conn)
            second=self.page(conn,page=99)
            self.assertEqual(first["total"],29)
            self.assertEqual(len(first["items"]),25)
            self.assertEqual(second["page"],1)
            self.assertEqual(len(second["items"]),4)
            self.assertFalse({i["id"] for i in first["items"]}&{i["id"] for i in second["items"]})
            for kwargs in ({"page":True},{"page":40001},{"state":"unknown"},{"search":"x"*101}):
                with self.assertRaises(ValueError):
                    self.page(conn,**kwargs)

    def test_lease_status_is_read_only(self):
        with database(self.data) as conn:
            job=claim(conn,1000,lease_seconds=10)
            conn.commit()
            live=self.page(conn)["items"][0]
            expired=self.page(conn,clock=lambda:1010)["items"][0]
            self.assertEqual(live["readiness"],"lease_active")
            self.assertEqual(expired["readiness"],"lease_expired")
            self.assertNotIn(job["lease_token"],json.dumps(expired))
            self.assertEqual(get_job(conn,self.job)["state"],"running")
            self.assertEqual(recover_expired(conn,1010),1)
            conn.commit()
            self.assertEqual(self.page(conn,clock=lambda:1010)["items"][0]["readiness"],"eligible_to_claim")

    def test_queued_policy_and_retry_delay(self):
        with database(self.data) as conn:
            job=claim(conn,1000)
            finish(conn,self.job,job["lease_token"],False,1001)
            conn.commit()
            self.assertEqual(self.page(conn,clock=lambda:1002)["items"][0]["readiness"],"waiting")
            set_paused(conn,self.cid,True)
            conn.commit()
            self.assertEqual(self.page(conn)["items"][0]["readiness"],"policy_blocked")

    def test_confirmed_cancel_and_wrong_campaign(self):
        with database(self.data) as conn:
            item=self.page(conn)["items"][0]
            with self.assertRaises(ValueError):
                cancel_discovery_job(conn,self.cid,self.job,item["revision"])
            with self.assertRaises(ValueError):
                cancel_discovery_job(conn,self.other,self.job,item["revision"],confirmed=True)
            self.assertEqual(cancel_discovery_job(conn,self.cid,self.job,item["revision"],confirmed=True)["state"],"cancelled")
            self.assertEqual(self.page(conn,state="cancelled")["total"],1)
            self.assertIsNone(claim(conn,1001))
            conn.rollback()

    def test_stale_revision_rejects_requeued_job(self):
        with database(self.data) as conn:
            old=self.page(conn)["items"][0]
            job=claim(conn,1000)
            conn.commit()
            with self.assertRaises(ValueError):
                cancel_discovery_job(conn,self.cid,self.job,old["revision"],confirmed=True)
            finish(conn,self.job,job["lease_token"],False,1001)
            conn.commit()
            with self.assertRaises(ValueError):
                cancel_discovery_job(conn,self.cid,self.job,old["revision"],confirmed=True)
            self.assertEqual(get_job(conn,self.job)["state"],"queued")

    def test_cli_roundtrip(self):
        from cliplard.__main__ import main
        from contextlib import redirect_stdout,redirect_stderr
        from io import StringIO
        def call(*args):
            out=StringIO()
            with redirect_stdout(out),redirect_stderr(StringIO()):
                code=main(["--data-dir",str(self.data),*args])
            self.assertEqual(code,0)
            return json.loads(out.getvalue())
        item=call("desktop-discovery-jobs","--search=Alpha")["items"][0]
        self.assertEqual(call("desktop-discovery-cancel",self.cid,self.job,item["revision"],"--confirm-cancel")["state"],"cancelled")
        self.assertEqual(call("desktop-discovery-jobs","--state","cancelled")["total"],1)
