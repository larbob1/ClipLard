import json
from pathlib import Path
import tempfile
import unittest

from cliplard.storage import database
from cliplard.campaigns import create_campaign
from cliplard.campaign_discovery import get_source
from cliplard.desktop_discovery import list_folders,folder_detail,save_folder


class DesktopDiscoveryTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name).resolve()
        self.folder=self.root/"media"
        self.folder.mkdir()
        self.data=self.root/"db"
        with database(self.data) as conn:
            self.campaign=create_campaign(conn,"Alpha").id
            self.other=create_campaign(conn,"Beta").id

    def save(self,conn,**data):
        return save_folder(conn,json.dumps({"campaign_id":self.campaign,"confirmed":True,**data}))

    def add(self,conn,folder=None,**changes):
        return self.save(conn,**{"action":"add","folder":str(folder or self.folder),"include":[" Interview "],
                                "exclude":["draft"],**changes})

    def change(self,conn,source,**changes):
        return self.save(conn,id=source["id"],revision=source["revision"],**changes)

    def test_registration_is_disabled_and_does_not_scan(self):
        with database(self.data) as conn:
            source=self.add(conn)
            self.assertFalse(source["enabled"])
            self.assertEqual(source["include"],("interview",))
            self.assertEqual(list_folders(conn,self.campaign)["total"],1)
            self.assertEqual(list_folders(conn,self.other)["total"],0)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM source_videos").fetchone()[0],0)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM discovery_runs").fetchone()[0],0)
            with self.assertRaises(ValueError):
                self.add(conn)
        with database(self.data) as conn:
            self.assertEqual(folder_detail(conn,self.campaign,source["id"]),source)

    def test_filter_edit_and_stale_revision(self):
        with database(self.data) as conn:
            source=self.add(conn)
            edited=self.change(conn,source,action="edit",include=["new","NEW"],exclude=["skip"])
            self.assertEqual(edited["include"],("new",))
            self.assertNotEqual(edited["revision"],source["revision"])
            self.assertTrue(get_source(conn,source["id"]).matches("new.mp4"))
            self.assertFalse(get_source(conn,source["id"]).matches("new skip.mp4"))
            with self.assertRaises(ValueError):
                self.change(conn,source,action="state",enabled=True)

    def test_enable_disable_and_missing_folder(self):
        with database(self.data) as conn:
            source=self.add(conn)
            enabled=self.change(conn,source,action="state",enabled=True)
            self.assertTrue(enabled["enabled"])
            with self.assertRaises(ValueError):
                self.change(conn,enabled,action="edit",include=[],exclude=[])
            self.folder.rmdir()
            disabled=self.change(conn,enabled,action="state",enabled=False)
            self.assertFalse(disabled["enabled"])
            with self.assertRaises(OSError):
                self.change(conn,disabled,action="state",enabled=True)

    def test_active_job_blocks_edit_and_cross_campaign(self):
        with database(self.data) as conn:
            source=self.add(conn)
            conn.execute("""INSERT INTO jobs(id,source_id,state,priority,created_at,available_at,max_attempts)
                        VALUES ('job',?,'queued',50,1,1,3)""",(source["id"],))
            conn.commit()
            with self.assertRaises(ValueError):
                self.change(conn,source,action="edit",include=[],exclude=[])
            with self.assertRaises(ValueError):
                folder_detail(conn,self.other,source["id"])
            with self.assertRaises(ValueError):
                self.change(conn,source,action="state",enabled=True,campaign_id=self.other)

    def test_invalid_registration(self):
        with database(self.data) as conn:
            for changes in ({"confirmed":False},{"folder":"relative"},{"folder":str(self.root.anchor)},
                            {"include":[""]},{"include":["bad\nkeyword"]},{"enabled":True}):
                with self.assertRaises(ValueError):
                    self.add(conn,**changes)
            self.assertEqual(list_folders(conn,self.campaign)["total"],0)

    def test_pagination(self):
        with database(self.data) as conn:
            for i in range(28):
                folder=self.root/str(i)
                folder.mkdir()
                self.add(conn,folder)
            first=list_folders(conn,self.campaign)
            second=list_folders(conn,self.campaign,page=100)
            self.assertEqual(len(first["items"]),25)
            self.assertEqual(second["page"],1)
            self.assertEqual(len(second["items"]),3)
            self.assertFalse({i["id"] for i in first["items"]}&{i["id"] for i in second["items"]})

    def test_cli_stdin_round_trip(self):
        from cliplard.__main__ import main
        from contextlib import redirect_stdout,redirect_stderr
        from io import BytesIO,TextIOWrapper,StringIO
        from unittest.mock import patch
        payload=json.dumps({"action":"add","campaign_id":self.campaign,"confirmed":True,
                            "folder":str(self.folder),"include":["café"],"exclude":[]},ensure_ascii=False)
        out=StringIO()
        with patch("sys.stdin",TextIOWrapper(BytesIO(payload.encode("utf-8")))),redirect_stdout(out),redirect_stderr(StringIO()):
            code=main(["--data-dir",str(self.data),"desktop-discovery-save"])
        self.assertEqual(code,0)
        self.assertEqual(json.loads(out.getvalue())["include"],["café"])
