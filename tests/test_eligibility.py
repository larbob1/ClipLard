import contextlib
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from cliplard.__main__ import main
from cliplard.campaigns import create_campaign, set_paused
from cliplard.eligibility import (record_local_permission, revoke_local_permission,
                                  local_processing_eligibility)
from cliplard.external_store import retention_preview
from cliplard.storage import database, register_candidate


class EligibilityTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.data = self.root / "db"
        self.path = self.root / "clip.mp4"
        self.path.write_bytes(b"fixture-a")
        with database(self.data) as conn:
            self.a = create_campaign(conn,"First").id
            self.b = create_campaign(conn,"Second").id
            register_candidate(conn,self.path)
            for campaign in (self.a,self.b):
                conn.execute("INSERT INTO campaign_candidates VALUES (?,?)",(campaign,str(self.path)))

    def test_unverified_and_campaign_scope(self):
        with database(self.data) as conn:
            self.assertEqual(local_processing_eligibility(conn,self.a,self.path,now=10),"unverified")
            record_local_permission(conn,self.a,self.path,"Synthetic rights fixture",now=10)
            self.assertEqual(local_processing_eligibility(conn,self.a,self.path,now=10),"eligible")
            self.assertEqual(local_processing_eligibility(conn,self.b,self.path,now=10),"unverified")
        with database(self.data) as conn:
            self.assertEqual(local_processing_eligibility(conn,self.a,self.path,now=11),"eligible")

    def test_expiry_and_revocation(self):
        with database(self.data) as conn:
            record_local_permission(conn,self.a,self.path,"Fixture",now=10,expires_at=20)
            self.assertEqual(local_processing_eligibility(conn,self.a,self.path,now=9),"unverified")
            self.assertEqual(local_processing_eligibility(conn,self.a,self.path,now=20),"expired")
            revoke_local_permission(conn,self.a,self.path)
            self.assertEqual(local_processing_eligibility(conn,self.a,self.path,now=11),"revoked")

    def test_content_change_even_with_same_size_and_mtime(self):
        with database(self.data) as conn:
            record_local_permission(conn,self.a,self.path,"Fixture",now=10)
            old = self.path.stat()
            self.path.write_bytes(b"fixture-b")
            os.utime(self.path,ns=(old.st_atime_ns,old.st_mtime_ns))
            self.assertEqual(local_processing_eligibility(conn,self.a,self.path,now=11),"changed")

    def test_invalid_permission_and_missing_file(self):
        with database(self.data) as conn:
            with self.assertRaises(ValueError):
                record_local_permission(conn,self.a,self.path," ",now=10)
            with self.assertRaises(ValueError):
                record_local_permission(conn,self.a,self.path,"Fixture",now=10,expires_at=10)
            record_local_permission(conn,self.a,self.path,"Fixture",now=10)
            self.path.unlink()
            self.assertEqual(local_processing_eligibility(conn,self.a,self.path,now=11),"unavailable")

    def test_offline_import_cli_and_retention_preview(self):
        fixture = self.root / "metadata.json"
        fixture.write_text(json.dumps({"items":[{"id":"test","snippet":{"channelId":"creator","title":"Interview"}}]}),encoding="utf-8")
        with database(self.data) as conn:
            set_paused(conn,self.a,False)
        prefix = ["--data-dir",str(self.data)]
        with contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(main(prefix+["metadata-import",self.a,"youtube",str(fixture),"--include","interview"]),0)
            self.assertEqual(json.loads(out.getvalue())["matched"],1)
        with contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(main(prefix+["metadata-list",self.a]),0)
            self.assertEqual(json.loads(out.getvalue())["candidates"][0]["rights_status"],"unverified")
        with database(self.data) as conn:
            self.assertEqual(retention_preview(conn,before=4102444800),{"youtube":1})
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM external_metadata").fetchone()[0],1)

    def test_fingerprint_rejects_growth_with_bounded_read(self):
        from cliplard.eligibility import _fingerprint
        original = Path.open
        reads = []
        with original(self.path,"rb") as actual:
            class Growing:
                def __enter__(self):
                    return self
                def __exit__(self,*args):
                    return False
                def fileno(self):
                    return actual.fileno()
                def read(self,n):
                    reads.append(n)
                    return b"x"*n
            with patch("cliplard.eligibility.Path.open",return_value=Growing()):
                with self.assertRaisesRegex(ValueError,"Media changed"):
                    _fingerprint(self.path)
        self.assertEqual(reads,[len(b"fixture-a"),1])

    def test_fingerprint_rejects_short_read(self):
        from cliplard.eligibility import _fingerprint
        with self.path.open("rb") as actual:
            class Short:
                def __enter__(self):
                    return self
                def __exit__(self,*args):
                    return False
                def fileno(self):
                    return actual.fileno()
                def read(self,n):
                    return b""
            with patch("cliplard.eligibility.Path.open",return_value=Short()):
                with self.assertRaisesRegex(ValueError,"Media changed"):
                    _fingerprint(self.path)
