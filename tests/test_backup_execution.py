import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from cliplard.__main__ import main
from cliplard.backup_preview import backup_preview,restore_preview
from cliplard.backup_execution import backup_confirmed,restore_confirmed
from cliplard.campaigns import create_campaign,set_paused
from cliplard.storage import database
from cliplard.settings import write_setting,read_settings


class ConfirmedBackupTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.data=self.root/"original"
        self.target=self.root/"copy.sqlite3"
        with database(self.data) as conn:
            self.cid=create_campaign(conn,"Fixture").id
            write_setting(conn,"gpu_busy_percent",55)

    def backup(self):
        p=backup_preview(self.data,self.target)
        return backup_confirmed(self.data,self.target,preview_sha256=p["preview_sha256"],confirmed=True)

    def test_confirmed_roundtrip_new_directory_only(self):
        result=self.backup()
        self.assertTrue(result["created"])
        self.assertFalse(result["activation_performed"])
        new=self.root/"restored"
        p=restore_preview(self.target,new)
        self.assertTrue(p["execution_eligible"])
        with self.assertRaises(ValueError):
            restore_confirmed(self.target,new,preview_sha256=p["preview_sha256"],confirmed=True)
        result=restore_confirmed(self.target,new,preview_sha256=p["preview_sha256"],confirmed=True,trusted_source=True)
        self.assertFalse(result["activation_performed"])
        with database(new) as conn:
            self.assertEqual(read_settings(conn)["gpu_busy_percent"],55)
        with database(self.data) as conn:
            self.assertEqual(read_settings(conn)["gpu_busy_percent"],55)

    def test_confirmation_and_destination_binding(self):
        p=backup_preview(self.data,self.target)
        token=p["preview_sha256"]
        self.assertEqual(token,backup_preview(self.data,self.target)["preview_sha256"])
        with self.assertRaises(ValueError):
            backup_confirmed(self.data,self.target,preview_sha256=token)
        with self.assertRaises(ValueError):
            backup_confirmed(self.data,self.root/"elsewhere",preview_sha256=token,confirmed=True)
        self.target.write_bytes(b"keep")
        with self.assertRaises(FileExistsError):
            backup_confirmed(self.data,self.target,preview_sha256=token,confirmed=True)
        self.assertEqual(self.target.read_bytes(),b"keep")

    def test_changed_database_rejected(self):
        p=backup_preview(self.data,self.target)
        with database(self.data) as conn:
            create_campaign(conn,"Another")
        with self.assertRaises(ValueError):
            backup_confirmed(self.data,self.target,preview_sha256=p["preview_sha256"],confirmed=True)
        self.assertFalse(self.target.exists())

    def test_worker_and_unpaused_restore_blockers(self):
        with database(self.data) as conn:
            conn.execute("INSERT INTO media_slots VALUES ('fixture','inspect',10)")
        p=backup_preview(self.data,self.target)
        self.assertFalse(p["execution_eligible"])
        with self.assertRaises(ValueError):
            backup_confirmed(self.data,self.target,preview_sha256=p["preview_sha256"],confirmed=True)
        with database(self.data) as conn:
            conn.execute("DELETE FROM media_slots WHERE id='fixture'")
            set_paused(conn,self.cid,False)
        self.backup()
        new=self.root/"restored"
        p=restore_preview(self.target,new)
        self.assertTrue(p["requires_paused_campaign_snapshot"])
        with self.assertRaises(ValueError):
            restore_confirmed(self.target,new,preview_sha256=p["preview_sha256"],confirmed=True,trusted_source=True)
        self.assertFalse(new.exists())

    def test_ready_scheduler_blocks_confirmed_execution(self):
        with database(self.data) as conn:
            conn.execute("UPDATE scheduler_state SET state='ready' WHERE id=1")
        p=backup_preview(self.data,self.target)
        self.assertTrue(p["requires_stopped_worker_review"])
        with self.assertRaises(ValueError):
            backup_confirmed(self.data,self.target,preview_sha256=p["preview_sha256"],confirmed=True)

    def test_copied_manifest_mismatch_removes_only_new_snapshot(self):
        p=backup_preview(self.data,self.target)
        with patch("cliplard.backup_execution.manifest_from_connection",return_value={}):
            with self.assertRaises(ValueError):
                backup_confirmed(self.data,self.target,preview_sha256=p["preview_sha256"],confirmed=True)
        self.assertFalse(self.target.exists())
        self.assertTrue((self.data/"cliplard.sqlite3").is_file())

    def test_cli_confirmation_roundtrip(self):
        p=backup_preview(self.data,self.target)
        with contextlib.redirect_stdout(io.StringIO()) as out,contextlib.redirect_stderr(io.StringIO()):
            rc=main(["--data-dir",str(self.data),"backup-confirmed",str(self.target),
                     "--preview-sha256",p["preview_sha256"],"--confirm"])
            self.assertEqual(rc,0)
            self.assertTrue(json.loads(out.getvalue())["created"])
