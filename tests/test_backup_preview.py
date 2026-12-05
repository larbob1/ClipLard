import contextlib
import io
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from cliplard.__main__ import main
from cliplard.backup import backup_database
from cliplard.backup_preview import backup_preview,restore_preview
from cliplard.campaigns import create_campaign
from cliplard.storage import database


class BackupPreviewTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.data=self.root/"original"
        self.target=self.root/"copy.sqlite3"
        with database(self.data) as conn:
            create_campaign(conn,"Private campaign")
            conn.execute("INSERT INTO source_videos VALUES ('private-source.mp4', 5, 4, 'unverified')")

    def test_backup_manifest_no_file_creation_or_private_paths(self):
        p=backup_preview(self.data,self.target)
        self.assertTrue(p["preview_only"])
        self.assertFalse(p["destination_reserved"])
        self.assertFalse(self.target.exists())
        self.assertEqual(p["manifest"]["record_counts"]["campaigns"],1)
        self.assertEqual(p["manifest"]["record_counts"]["source_records"],1)
        self.assertFalse(p["manifest"]["media_files_included"])
        self.assertFalse(p["manifest"]["model_files_included"])
        self.assertNotIn("private-source",json.dumps(p))
        self.assertNotIn("Private campaign",json.dumps(p))
        self.assertNotIn(str(self.root),json.dumps(p))

    def test_restore_preview_preserves_original_and_snapshot(self):
        backup_database(self.data,self.target)
        before=self.target.read_bytes()
        restored=self.root/"restored"
        p=restore_preview(self.target,restored)
        self.assertEqual(p["mode"],"restore")
        self.assertFalse(restored.exists())
        self.assertEqual(self.target.read_bytes(),before)
        self.assertFalse(p["source_trust_verified"])

    def test_existing_and_sidecar_destinations_rejected(self):
        self.target.write_bytes(b"keep")
        with self.assertRaises(FileExistsError):
            backup_preview(self.data,self.target)
        self.assertEqual(self.target.read_bytes(),b"keep")
        self.target.unlink()
        Path(str(self.target)+"-wal").touch()
        with self.assertRaises(FileExistsError):
            backup_preview(self.data,self.target)
        with self.assertRaises(FileExistsError):
            restore_preview(self.target,self.data)

    def test_missing_and_invalid_source_not_created(self):
        with self.assertRaises(FileNotFoundError):
            backup_preview(self.root/"missing",self.target)
        self.assertFalse((self.root/"missing").exists())
        corrupt=self.root/"corrupt.sqlite3"
        corrupt.write_bytes(b"invalid")
        with self.assertRaises((ValueError,sqlite3.Error)):
            restore_preview(corrupt,self.root/"restored")
        self.assertFalse((self.root/"restored").exists())

    def test_old_schema_and_restore_sidecars(self):
        backup_database(self.data,self.target)
        with contextlib.closing(sqlite3.connect(self.target)) as conn:
            conn.execute("PRAGMA user_version=38")
            conn.commit()
        with self.assertRaises(ValueError):
            restore_preview(self.target,self.root/"restored")
        Path(str(self.target)+"-wal").touch()
        with self.assertRaises(ValueError):
            restore_preview(self.target,self.root/"restored")

    def test_insufficient_space_is_not_success(self):
        from collections import namedtuple
        usage=namedtuple("Usage","total used free")
        with patch("cliplard.backup_preview.shutil.disk_usage",return_value=usage(100,99,1)):
            p=backup_preview(self.data,self.target)
        self.assertFalse(p["space_check_passed"])
        self.assertTrue(p["execution_requires_recheck"])
        self.assertFalse(self.target.exists())

    def test_active_worker_warning(self):
        with database(self.data) as conn:
            conn.execute("INSERT INTO media_slots VALUES ('fixture','inspect',10)")
        p=backup_preview(self.data,self.target)
        self.assertTrue(p["requires_stopped_worker_review"])
        self.assertEqual(p["manifest"]["active_records"]["media_slots"],1)

    def test_cli_preflight(self):
        with contextlib.redirect_stdout(io.StringIO()) as out,contextlib.redirect_stderr(io.StringIO()):
            rc=main(["--data-dir",str(self.data),"backup-preview",str(self.target)])
            self.assertEqual(rc,0)
            self.assertTrue(json.loads(out.getvalue())["preview_only"])
        self.assertFalse(self.target.exists())
