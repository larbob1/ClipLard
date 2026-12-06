import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from cliplard.migrations import SCHEMA_VERSION
from cliplard.__main__ import main
from cliplard.activity import record,page,export,emit_local,CAPACITY
from cliplard.storage import database


class ActivityTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name).resolve()
        self.data=self.root/"db"

    def test_persistence_filters_and_keyset(self):
        with database(self.data) as conn:
            for code in ("campaign.completed","resources.deferred","command.failed","render.completed"):
                record(conn,code,clock=lambda:10)
        with database(self.data) as conn:
            result=page(conn,limit=2)
            self.assertEqual([e["sequence"] for e in result["items"]],[4,3])
            self.assertEqual(result["next_before"],3)
            self.assertEqual([e["sequence"] for e in page(conn,before=3)["items"]],[2,1])
            self.assertEqual(page(conn,severity="warning")["items"][0]["event"],"resources.deferred")
            self.assertEqual(len(page(conn,category="campaign")["items"]),1)

    def test_bounded_ring(self):
        with database(self.data) as conn:
            for i in range(CAPACITY+3):
                record(conn,"campaign.completed",clock=lambda:20)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM activity_events").fetchone()[0],CAPACITY)
            self.assertEqual(conn.execute("SELECT MIN(sequence),MAX(sequence) FROM activity_events").fetchone(),
                             (4,CAPACITY+3))
            self.assertEqual(page(conn)["items"][0]["sequence"],CAPACITY+3)

    def test_invalid_and_tampered_records_fail_closed(self):
        with database(self.data) as conn:
            for value in ("secret=token","/home/private","https://example.invalid",None):
                with self.assertRaises(ValueError):
                    record(conn,value)
            record(conn,"command.failed",clock=lambda:10)
            conn.execute("UPDATE activity_events SET event='private text'")
            conn.commit()
            with self.assertRaises(ValueError):
                page(conn)
            for options in ({"limit":101},{"before":True},{"severity":"secret"},{"category":"invalid"}):
                with self.assertRaises(ValueError):
                    page(conn,**options)

    def test_export_non_overwrite_and_filter(self):
        destination=self.root/"diagnostics.json"
        with database(self.data) as conn:
            record(conn,"resources.deferred",clock=lambda:10)
            record(conn,"command.failed",clock=lambda:20)
            result=export(conn,destination,severity="error")
            self.assertEqual(result["exported"],1)
            self.assertEqual(json.loads(destination.read_text())["events"][0]["event"],"command.failed")
            original=destination.read_bytes()
            with self.assertRaises(FileExistsError):
                export(conn,destination)
            self.assertEqual(destination.read_bytes(),original)
            self.assertEqual(len(page(conn)["items"]),2)

    def test_cli_diagnostics_no_raw_arguments_or_recursive_reads(self):
        prefix=["--data-dir",str(self.data)]
        secret="PRIVATE_FIXTURE"
        with contextlib.redirect_stdout(io.StringIO()),contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(main(prefix+["campaign-create",secret]),0)
            self.assertEqual(main(prefix+["settings-set","gpu_busy_percent","false"]),1)
        with contextlib.redirect_stdout(io.StringIO()) as out,contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(main(prefix+["activity-list"]),0)
            result=json.loads(out.getvalue())
        self.assertNotIn(secret,str(result))
        self.assertNotIn(str(self.data),str(result))
        self.assertEqual([e["event"] for e in result["items"]],["command.failed","campaign.completed"])
        with database(self.data) as conn:
            self.assertEqual(len(page(conn)["items"]),2)

    def test_logging_failure_does_not_raise_or_create_db(self):
        with contextlib.redirect_stderr(io.StringIO()):
            emit_local(self.data,"command.failed")
            self.assertFalse(self.data.exists())
            with database(self.data):
                pass
            with patch("cliplard.activity.record",side_effect=ValueError("private")):
                emit_local(self.data,"campaign.completed")
        with database(self.data) as conn:
            self.assertEqual(page(conn)["items"],[])

    def test_schema29_upgrade(self):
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
            conn.execute("DROP TABLE IF EXISTS synthetic_learning_revisions")
            conn.execute("PRAGMA user_version=29")
        with database(self.data) as conn:
            self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0],SCHEMA_VERSION)
            self.assertEqual(page(conn)["items"],[])
