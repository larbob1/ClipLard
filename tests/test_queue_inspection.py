import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest

from cliplard.campaigns import create_campaign,set_paused
from cliplard.media_tasks import _encode,_digest
from cliplard.queue_inspection import preview,report
from cliplard.storage import database
from cliplard.__main__ import main


class QueueInspectionTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.data=Path(tmp.name).resolve()
        with database(self.data) as conn:
            self.cid=create_campaign(conn,"Queue").id
            self.other=create_campaign(conn,"Other").id
            set_paused(conn,self.cid,False)

    def insert(self,conn,i,*,device="cpu",attempts=0,invalid=False,cid=None,state="queued"):
        cid=cid or self.cid
        raw=_encode({"campaign_id":cid,"kind":"transcribe","device":device,"fixture":i,
                     "path":"/private/secret.mp4"})
        identifier=f"{i:032x}"
        conn.execute("""INSERT INTO media_tasks
            (id,campaign_id,kind,request_json,request_sha256,state,priority,attempts,created_at)
            VALUES (?,?,'transcribe',?,?,?,50,?,?)""",
            (identifier,cid,raw,"0"*64 if invalid else _digest(raw),state,attempts,i))
        return identifier

    def test_scope_bounds_and_sanitized_reasons(self):
        with database(self.data) as conn:
            ids=[self.insert(conn,i) for i in range(30)]
            gpu=self.insert(conn,40,device="cuda")
            broken=self.insert(conn,41,invalid=True)
            exhausted=self.insert(conn,42,attempts=3)
            self.insert(conn,43,cid=self.other)
            self.insert(conn,44,state="completed")
            conn.commit()
            before=conn.total_changes
            first=preview(conn,self.cid,device="cpu")
            last=preview(conn,self.cid,page=99,device="cpu")
            self.assertEqual((first["total"],len(first["items"]),last["page"],len(last["items"])),(33,25,1,8))
            self.assertEqual([x["id"] for x in first["items"]],ids[:25])
            rows={x["id"]:x for x in last["items"]}
            self.assertEqual(rows[gpu]["reasons"],["device_mismatch"])
            self.assertEqual(rows[broken]["reasons"],["request_or_policy_invalid"])
            self.assertEqual(rows[exhausted]["reasons"],["attempt_limit"])
            self.assertEqual(rows[ids[29]]["status"],"eligible_to_check")
            self.assertNotIn("private",json.dumps(last))
            self.assertFalse(last["launch_authorized"])
            self.assertFalse(last["permission_verified"])
            self.assertEqual(conn.total_changes,before)
            self.assertFalse(conn.in_transaction)
            for options in ({"page":True},{"kind":"delete"},{"device":"bad"}):
                with self.assertRaises(ValueError):
                    preview(conn,self.cid,**options)

    def test_cli_read_only_and_missing_database(self):
        with database(self.data) as conn:
            self.insert(conn,1)
        db=self.data/"cliplard.sqlite3"
        before=db.read_bytes()
        with contextlib.redirect_stdout(io.StringIO()) as out,contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(main(["--data-dir",str(self.data),"queue-inspection",self.cid]),0)
        self.assertEqual(json.loads(out.getvalue()),report(self.data,self.cid))
        self.assertEqual(db.read_bytes(),before)
        missing=self.data/"missing"
        with contextlib.redirect_stdout(io.StringIO()),contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(main(["--data-dir",str(missing),"queue-inspection",self.cid]),1)
        self.assertFalse(missing.exists())
