import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from cliplard.migrations import SCHEMA_VERSION
from cliplard.__main__ import main
from cliplard.mock_accounts import change,snapshot,detail,capabilities,CAPACITY
from cliplard.storage import database


class MockAccountsTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.data=Path(temp.name).resolve()

    def create(self,conn,platform="youtube",now=10):
        return change(conn,json.dumps({"action":"create","platform":platform,"confirmed":True}),clock=lambda:now)

    def apply(self,conn,account,action,now=20):
        return change(conn,json.dumps({"action":action,"id":account["id"],"revision":account["revision"],
                                     "confirmed":True}),clock=lambda:now)

    def test_offline_capabilities_and_persistence(self):
        with database(self.data) as conn:
            account=self.create(conn)
        with database(self.data) as conn:
            data=snapshot(conn,clock=lambda:10)
            self.assertEqual(data["accounts"],[account])
            self.assertEqual(len(data["capabilities"]),5)
            self.assertTrue(all(not c["live_connection"] and not c["live_publication"] and
                                not c["eligibility_verified"] for c in capabilities()))
            self.assertTrue(account["simulated"])
            self.assertFalse(account["publishing_enabled"])

    def test_expiration_and_refresh(self):
        with database(self.data) as conn:
            account=self.apply(conn,self.create(conn),"authorize")
            self.assertEqual(account["expires_at"],3620)
            self.assertEqual(detail(conn,account["id"],clock=lambda:3619)["health"],"mock_ready")
            expired=detail(conn,account["id"],clock=lambda:3620)
            self.assertEqual(expired["health"],"expired")
            refreshed=self.apply(conn,expired,"refresh",now=3700)
            self.assertEqual(refreshed["expires_at"],7300)
            self.assertEqual(refreshed["health"],"mock_ready")
            self.assertFalse(refreshed["eligibility_verified"])

    def test_disconnect_and_terminal_revocation(self):
        with database(self.data) as conn:
            account=self.apply(conn,self.create(conn),"authorize")
            account=self.apply(conn,account,"disconnect")
            self.assertIsNone(account["expires_at"])
            account=self.apply(conn,account,"revoke")
            self.assertEqual(account["health"],"revoked")
            for action in ("authorize","refresh","disconnect","revoke"):
                with self.assertRaises(ValueError):
                    self.apply(conn,account,action)

    def test_stale_revision_and_clock_rollback(self):
        with database(self.data) as conn:
            account=self.create(conn)
            updated=self.apply(conn,account,"authorize")
            with self.assertRaises(ValueError):
                self.apply(conn,account,"revoke")
            self.assertEqual(detail(conn,updated["id"],clock=lambda:19)["health"],"clock_regressed")
            with self.assertRaises(ValueError):
                self.apply(conn,updated,"refresh",now=19)
            self.assertEqual(detail(conn,updated["id"],clock=lambda:20),updated)

    def test_reject_credentials_and_unconfirmed_requests(self):
        with database(self.data) as conn:
            for payload in ({"action":"create","platform":"youtube","confirmed":False},
                            {"action":"create","platform":"youtube","confirmed":True,"token":"private"},
                            {"action":"create","platform":"invalid","confirmed":True},
                            {"action":"connect","platform":"youtube","confirmed":True}):
                with self.assertRaises(ValueError):
                    change(conn,json.dumps(payload))
            self.assertEqual(snapshot(conn)["accounts"],[])

    def test_capacity(self):
        with database(self.data) as conn:
            for _ in range(CAPACITY):
                self.create(conn)
            with self.assertRaises(ValueError):
                self.create(conn)
            self.assertEqual(len(snapshot(conn)["accounts"]),CAPACITY)

    def test_cli_roundtrip(self):
        prefix=["--data-dir",str(self.data)]
        payload={"action":"create","platform":"tiktok","confirmed":True}
        with patch("cliplard.__main__.sys.stdin") as stdin,contextlib.redirect_stdout(io.StringIO()) as out:
            stdin.buffer.read.return_value=json.dumps(payload).encode()
            self.assertEqual(main(prefix+["mock-account-change"]),0)
            account=json.loads(out.getvalue())
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(main(prefix+["mock-accounts"]),0)
            self.assertEqual(json.loads(out.getvalue())["accounts"],[account])

    def test_cli_inventory_and_static_capabilities_no_database_writes(self):
        from cliplard.export_presets import inventory
        from cliplard.offline_adapters import capabilities as adapter_capabilities
        missing=self.data/"missing"
        with database(self.data) as conn:
            account=self.create(conn)
        path=self.data/"cliplard.sqlite3"
        before=path.read_bytes()
        def call(directory,command):
            with contextlib.redirect_stdout(io.StringIO()) as out,contextlib.redirect_stderr(io.StringIO()):
                code=main(["--data-dir",str(directory),command])
            return code,json.loads(out.getvalue()) if code==0 else None
        with (patch("cliplard.__main__.database",side_effect=AssertionError("no writable opener")),
              patch("cliplard.activity.record",side_effect=AssertionError("no persistent diagnostics"))):
            code,result=call(self.data,"mock-accounts")
            self.assertEqual(code,0)
            self.assertEqual(result["accounts"],[account])
            self.assertEqual(call(missing,"mock-accounts"),(1,None))
            for directory in (missing,self.data):
                self.assertEqual(call(directory,"mock-export-presets"),(0,inventory()))
                self.assertEqual(call(directory,"mock-adapter-capabilities"),(0,adapter_capabilities()))
        self.assertFalse(missing.exists())
        self.assertEqual(path.read_bytes(),before)

    def test_schema30_upgrade(self):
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
            conn.execute("DROP TABLE IF EXISTS synthetic_learning_revisions")
            conn.execute("PRAGMA user_version=30")
        with database(self.data) as conn:
            self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0],SCHEMA_VERSION)
            self.assertEqual(snapshot(conn)["accounts"],[])
