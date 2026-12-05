import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest

from cliplard.__main__ import main
from cliplard.backup import backup_database
from cliplard.desktop_backup import request
from cliplard.storage import database
from cliplard.campaigns import create_campaign


class DesktopBackupTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name).resolve()
        self.data=self.root/"data"
        self.dest=self.root/"copy.sqlite3"
        with database(self.data) as conn:
            create_campaign(conn,"Private")

    def payload(self,**changes):
        return json.dumps({"mode":"backup","destination":str(self.dest),
                           "source":None,"trusted_source":False,**changes})

    def test_read_only_manifest(self):
        result=request(self.data,self.payload())
        self.assertTrue(result["preview_only"])
        self.assertNotIn("preview_sha256",result)
        self.assertFalse(self.dest.exists())
        self.assertNotIn(str(self.root),json.dumps(result))

    def test_restore_requires_trust(self):
        backup_database(self.data,self.dest)
        target=self.root/"restored"
        data={"mode":"restore","source":str(self.dest),"destination":str(target)}
        with self.assertRaises(ValueError):
            request(self.data,self.payload(**data))
        result=request(self.data,self.payload(**data,trusted_source=True))
        self.assertEqual(result["mode"],"restore")
        self.assertFalse(target.exists())

    def test_invalid_paths_and_modes(self):
        for dest in ("relative.db","//host/share/db","\\\\host\\share\\db",
                     str(self.root/".."/"out"),str(self.root/"bad\nname"),"x"*4097):
            with self.subTest(dest=dest),self.assertRaises(ValueError):
                request(self.data,self.payload(destination=dest))
        for changes in ({"mode":"execute"},{"trusted_source":1},{"source":"unexpected"},{"extra":True}):
            with self.assertRaises(ValueError):
                request(self.data,self.payload(**changes))

    def test_cli_stdin_read_only(self):
        from unittest.mock import patch
        with patch("cliplard.__main__.sys.stdin") as stdin,contextlib.redirect_stdout(io.StringIO()) as out:
            stdin.buffer.read.return_value=self.payload().encode()
            self.assertEqual(main(["--data-dir",str(self.data),"desktop-backup-preview"]),0)
            self.assertTrue(json.loads(out.getvalue())["preview_only"])
        self.assertFalse(self.dest.exists())
