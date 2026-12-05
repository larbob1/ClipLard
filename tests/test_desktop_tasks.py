import json
from pathlib import Path
import tempfile
import unittest

from cliplard.storage import database,register_candidate
from cliplard.campaigns import create_campaign,set_paused
from cliplard.eligibility import record_local_permission
from cliplard.media_tasks import enqueue_transcribe,claim_task
from cliplard.resources import Resources,GIB
from cliplard.desktop_tasks import list_desktop_tasks,control_desktop_task


class DesktopTaskTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root=Path(tmp.name).resolve()
        self.data=root/"db"
        self.source=root/"private.mp4"
        self.source.write_bytes(b"fixture")
        with database(self.data) as conn:
            self.campaign=create_campaign(conn,"Alpha").id
            set_paused(conn,self.campaign,False)
            register_candidate(conn,self.source)
            conn.execute("INSERT INTO campaign_candidates VALUES (?,?)",(self.campaign,str(self.source)))
            record_local_permission(conn,self.campaign,self.source,"private evidence",now=10)

    def enqueue(self,conn,seconds=60):
        return enqueue_transcribe(conn,self.campaign,self.source,seconds=seconds,clock=lambda:11)

    def test_filtered_history_and_privacy(self):
        with database(self.data) as conn:
            task=self.enqueue(conn)
            page=list_desktop_tasks(conn,kind="transcribe",state="queued",search="alpha")
            self.assertEqual(page["tasks"][0]["id"],task["id"])
            self.assertEqual(page["total"],1)
            for term in ("private.mp4","private evidence","request_json","slot_id","request_sha256"):
                self.assertNotIn(term,json.dumps(page))
            self.assertEqual(list_desktop_tasks(conn,kind="render")["total"],0)
            self.assertEqual(list_desktop_tasks(conn,search="--help")["total"],0)

    def test_pagination_and_filters(self):
        with database(self.data) as conn:
            for seconds in range(1,31):
                self.enqueue(conn,seconds)
            first=list_desktop_tasks(conn)
            second=list_desktop_tasks(conn,page=99)
            self.assertEqual(first["total"],30)
            self.assertEqual(len(first["tasks"]),25)
            self.assertEqual(second["page"],1)
            self.assertEqual(len(second["tasks"]),5)
            self.assertFalse({x["id"] for x in first["tasks"]}&{x["id"] for x in second["tasks"]})
            for kwargs in ({"page":True},{"state":"unknown"},{"kind":"delete"},{"search":"x"*101}):
                with self.assertRaises(ValueError):
                    list_desktop_tasks(conn,**kwargs)

    def test_cancel_queued_and_reject_running(self):
        with database(self.data) as conn:
            first=self.enqueue(conn)
            second=self.enqueue(conn,120)
            claim_task(conn,second["id"],Resources(30*GIB,8*GIB,10),clock=lambda:12)
            self.assertEqual(control_desktop_task(conn,first["id"],"cancel",attempts=0)["state"],"cancelled")
            for action in ("cancel","retry","recover-stopped"):
                with self.assertRaises(ValueError):
                    control_desktop_task(conn,second["id"],action,attempts=1)
            self.assertEqual(list_desktop_tasks(conn,state="running")["total"],1)

    def test_retry_stale_attempt_and_limit(self):
        with database(self.data) as conn:
            task=self.enqueue(conn)
            conn.execute("UPDATE media_tasks SET state='failed',attempts=2 WHERE id=?",(task["id"],))
            conn.commit()
            with self.assertRaises(ValueError):
                control_desktop_task(conn,task["id"],"retry",attempts=1)
            self.assertEqual(control_desktop_task(conn,task["id"],"retry",attempts=2)["state"],"queued")
            conn.execute("UPDATE media_tasks SET state='failed',attempts=3 WHERE id=?",(task["id"],))
            conn.commit()
            with self.assertRaises(ValueError):
                control_desktop_task(conn,task["id"],"retry",attempts=3)

    def test_duplicate_retry_blocked(self):
        with database(self.data) as conn:
            old=self.enqueue(conn)
            conn.execute("UPDATE media_tasks SET state='failed',attempts=1 WHERE id=?",(old["id"],))
            conn.commit()
            new=self.enqueue(conn)
            self.assertNotEqual(old["id"],new["id"])
            with self.assertRaises(ValueError):
                control_desktop_task(conn,old["id"],"retry",attempts=1)

    def test_cli_roundtrip(self):
        from cliplard.__main__ import main
        from contextlib import redirect_stdout,redirect_stderr
        from io import StringIO
        with database(self.data) as conn:
            task=self.enqueue(conn)
        def call(*args):
            out=StringIO()
            with redirect_stdout(out),redirect_stderr(StringIO()):
                code=main(["--data-dir",str(self.data),*args])
            self.assertEqual(code,0)
            return json.loads(out.getvalue())
        self.assertEqual(call("desktop-tasks","--search=Alpha")["total"],1)
        self.assertEqual(call("desktop-task-control",task["id"],"cancel","0")["state"],"cancelled")
        self.assertEqual(call("desktop-tasks","--state","cancelled")["total"],1)
