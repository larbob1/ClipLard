import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from cliplard.storage import database,register_candidate
from cliplard.campaigns import create_campaign
from cliplard.desktop_permissions import source_detail,change_permission,check_source
from cliplard.eligibility import record_local_permission


class DesktopPermissionTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root=Path(tmp.name).resolve()
        self.data=root/"db"
        self.source=root/"video.mp4"
        self.source.write_bytes(b"synthetic")
        with database(self.data) as conn:
            self.campaign=create_campaign(conn,"Alpha").id
            self.other=create_campaign(conn,"Other").id
            register_candidate(conn,self.source)
            conn.execute("INSERT INTO campaign_candidates VALUES (?,?)",(self.campaign,str(self.source)))
        self.id=hashlib.sha256((self.campaign+"\0"+str(self.source)).encode()).hexdigest()

    def detail(self,conn):
        return source_detail(conn,self.campaign,self.id)

    def payload(self,conn,action="record",**changes):
        data={"action":action,"campaign_id":self.campaign,"source_id":self.id,
              "revision":self.detail(conn)["revision"],"confirmed":True}
        if action=="record":
            data.update(evidence="Reviewed local rights",expires_at=100)
        data.update(changes)
        return json.dumps(data)

    def test_record_and_check_with_expiration(self):
        with database(self.data) as conn:
            self.assertFalse(self.detail(conn)["permission_exists"])
            result=change_permission(conn,self.payload(conn),clock=lambda:20)
            self.assertFalse(result["publishing_enabled"])
            self.assertEqual(self.detail(conn)["expires_at"],100)
            self.assertNotIn("Reviewed local rights",json.dumps(self.detail(conn)))
            self.assertEqual(check_source(conn,self.campaign,self.id,clock=lambda:21)["eligibility"],"eligible")
            self.assertEqual(check_source(conn,self.campaign,self.id,clock=lambda:100)["eligibility"],"expired")

    def test_revoke_missing_source(self):
        with database(self.data) as conn:
            change_permission(conn,self.payload(conn),clock=lambda:20)
            self.source.unlink()
            change_permission(conn,self.payload(conn,"revoke"),clock=lambda:21)
            self.assertTrue(self.detail(conn)["revoked"])
            self.assertEqual(check_source(conn,self.campaign,self.id,clock=lambda:22)["eligibility"],"revoked")

    def test_stale_revision_and_cross_campaign(self):
        with database(self.data) as conn:
            original=self.payload(conn)
            change_permission(conn,original,clock=lambda:20)
            with self.assertRaises(ValueError):
                change_permission(conn,original,clock=lambda:21)
            with self.assertRaises(ValueError):
                source_detail(conn,self.other,self.id)
            with self.assertRaises(ValueError):
                change_permission(conn,self.payload(conn,campaign_id=self.other),clock=lambda:21)

    def test_changed_file_and_global_revocation_block_record(self):
        with database(self.data) as conn:
            self.source.write_bytes(b"changed bytes")
            with self.assertRaises(ValueError):
                change_permission(conn,self.payload(conn),clock=lambda:20)
            conn.execute("UPDATE source_videos SET rights_status='revoked'")
            conn.commit()
            with self.assertRaises(ValueError):
                change_permission(conn,self.payload(conn),clock=lambda:20)
            self.assertFalse(self.detail(conn)["permission_exists"])

    def test_invalid_requests_no_record(self):
        with database(self.data) as conn:
            for changes in ({"confirmed":False},{"evidence":""},{"expires_at":19},{"expires_at":True},
                            {"path":str(self.source)},{"action":"delete"}):
                with self.assertRaises(ValueError):
                    change_permission(conn,self.payload(conn,**changes),clock=lambda:20)
            self.assertFalse(self.detail(conn)["permission_exists"])

    def test_cli_uses_stdin_not_evidence_argument(self):
        from cliplard.__main__ import main
        from contextlib import redirect_stdout,redirect_stderr
        from io import StringIO,BytesIO,TextIOWrapper
        with database(self.data) as conn:
            payload=self.payload(conn,expires_at=None,evidence="Reviewed local rights — café")
        out=StringIO()
        with patch("sys.stdin",TextIOWrapper(BytesIO(payload.encode("utf-8")))),redirect_stdout(out),redirect_stderr(StringIO()):
            code=main(["--data-dir",str(self.data),"desktop-permission-change"])
        self.assertEqual(code,0)
        self.assertNotIn("Reviewed local rights",out.getvalue())
        self.assertEqual(json.loads(out.getvalue())["id"],self.id)
