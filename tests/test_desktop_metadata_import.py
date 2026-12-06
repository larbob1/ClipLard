import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from cliplard.campaigns import create_campaign,set_paused
from cliplard.storage import database
from cliplard.desktop_metadata_import import report
from cliplard.external_store import import_metadata
from cliplard.metadata import FixtureMetadataProvider,MetadataFilter,VideoMetadata


class DesktopMetadataImportTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name).resolve()
        self.data=self.root/"db"
        self.file=self.root/"metadata.json"
        with database(self.data) as conn:
            self.cid=create_campaign(conn,"Import").id
            set_paused(conn,self.cid,False)
        self.request={"mode":"preview","campaign_id":self.cid,"provider":"youtube",
                      "path":str(self.file),"feed_id":None,"include":["example"],"exclude":[],"limit":100}

    def write(self,items):
        self.file.write_text(json.dumps({"items":[{"id":identifier,"snippet":{"channelId":"creator",
            "title":title,"description":"PRIVATE-DESCRIPTION"},"contentDetails":{"duration":"PT5S"}}
            for identifier,title in items]}),encoding="utf-8")

    def preview(self,**changes):
        return report(self.data,json.dumps({**self.request,**changes}),clock=lambda:20)

    def test_preview_deterministic_counts_existing_metadata_and_no_writes(self):
        self.write([("a","Example one"),("a","Example duplicate"),("b","Other"),("c","Example three")])
        with database(self.data) as conn:
            import_metadata(conn,self.cid,FixtureMetadataProvider((VideoMetadata("youtube","a","creator","Old"),)),
                            MetadataFilter(),now=10)
        before=(self.data/"cliplard.sqlite3").read_bytes()
        result=self.preview()
        plan=result["plan"]
        self.assertEqual((plan["parsed_count"],plan["examined_count"],plan["duplicate_count"],
                          plan["filtered_count"],plan["selected_count"]),(4,4,1,1,2))
        self.assertEqual((plan["new_metadata_count"],plan["existing_metadata_count"],plan["new_link_count"]),(1,1,1))
        self.assertEqual([x["source_id"] for x in plan["items"]],["a","c"])
        self.assertTrue(plan["items"][0]["already_linked"])
        self.assertIsNotNone(plan["items"][0]["prior_sha256"])
        self.assertEqual(self.preview()["plan"],plan)
        self.assertNotIn("PRIVATE-DESCRIPTION",json.dumps(result))
        self.assertNotIn(str(self.file),json.dumps(result))
        self.assertFalse(result["metadata_written"])
        self.assertFalse(result["permission_granted"])
        self.assertEqual((self.data/"cliplard.sqlite3").read_bytes(),before)
        self.write([("a","Example changed")])
        self.assertNotEqual(self.preview()["plan"]["plan_sha256"],plan["plan_sha256"])

    def test_valid_cli_and_rejection(self):
        from cliplard.__main__ import main
        self.write([("a","Example")])
        with patch("cliplard.__main__.sys.stdin") as stdin,contextlib.redirect_stdout(io.StringIO()) as out:
            stdin.buffer=io.BytesIO(json.dumps(self.request).encode())
            self.assertEqual(main(["--data-dir",str(self.data),"desktop-metadata-import"]),0)
        self.assertEqual(json.loads(out.getvalue())["plan"]["selected_count"],1)
        for change in ({"mode":"apply"},{"limit":101},{"limit":True},{"provider":"rss"},{"feed_id":"unexpected"},
                       {"path":"https://example.com/file.json"},{"include":[""]},{"confirmed":True}):
            with self.assertRaises(ValueError):
                self.preview(**change)
        self.file.write_bytes(b"x"*(2*1024*1024+1))
        with self.assertRaises(ValueError):
            self.preview()
        self.write([("a","Example")])
        with database(self.data) as conn:
            set_paused(conn,self.cid,True)
        with self.assertRaises(ValueError):
            self.preview()
        missing=self.root/"absent"
        with self.assertRaises(OSError):
            report(missing,json.dumps(self.request),clock=lambda:20)
        self.assertFalse(missing.exists())

    def test_rss_and_twitch_metadata_only(self):
        self.file.write_text(json.dumps({"data":[{"id":"v","user_id":"creator","title":"Example",
                                                "duration":"1m2s"}]}),encoding="utf-8")
        twitch=self.preview(provider="twitch")["plan"]
        self.assertEqual(twitch["items"][0]["duration_seconds"],62)
        rss=self.root/"feed.xml"
        rss.write_text('<rss><channel><item><guid>v</guid><title>Example</title>'
                       '<enclosure type="video/mp4" url="https://example.invalid/video"/>'
                       '</item></channel></rss>',encoding="utf-8")
        result=self.preview(provider="rss",feed_id="feed",path=str(rss))
        self.assertEqual(result["plan"]["selected_count"],1)
        self.assertNotIn("https://",json.dumps(result))
        self.assertFalse(result["network_contacted"])
        self.assertFalse(result["media_acquired"])
        self.assertEqual(result["plan"]["items"][0]["rights_status"],"unverified")

    def test_windows_handle_double_read_checks_exact_bytes_and_identity(self):
        from cliplard.desktop_metadata_import import _read
        self.write([("a","Example")])
        self.assertEqual(_read(self.file,windows=True),self.file.read_bytes())
        for second in ((b"changed",(1,2)),(b"same",(1,3))):
            with patch("cliplard.desktop_metadata_import._read_once",side_effect=[(b"same",(1,2)),second]):
                with self.assertRaises(ValueError):
                    _read(self.file,windows=True)

    def test_regular_file_handle_size_and_change_checks(self):
        from cliplard.desktop_metadata_import import _read
        self.file.write_bytes(b"")
        for windows in (False,True):
            with self.assertRaises(ValueError):
                _read(self.file,windows=windows)
        self.file.write_bytes(b"x"*(2*1024*1024+1))
        for windows in (False,True):
            with self.assertRaises(ValueError):
                _read(self.file,windows=windows)
        self.file.write_bytes(b"fixture")
        import os
        from types import SimpleNamespace
        actual=os.stat(self.file)
        fields=("st_dev","st_ino","st_mode","st_size","st_mtime_ns","st_ctime_ns")
        base={name:getattr(actual,name) for name in fields}
        # Simulate stale path timestamps while the file handle is stable.
        stale=SimpleNamespace(**{**base,"st_mtime_ns":base["st_mtime_ns"]-1})
        with patch("cliplard.desktop_metadata_import._path_info",return_value=stale):
            self.assertEqual(_read(self.file,windows=True),b"fixture")
        changed=SimpleNamespace(**{**base,"st_size":base["st_size"]+1})
        with patch("cliplard.desktop_metadata_import.os.fstat",side_effect=[actual,changed]):
            with self.assertRaises(ValueError):
                _read(self.file,windows=True)

    def test_confirmed_apply_exact_plan_shared_metadata_and_receipt(self):
        from cliplard.external_store import list_external
        self.write([("a","Example updated"),("a","Example ignored"),("b","Example new"),("c","Other")])
        with database(self.data) as conn:
            other=create_campaign(conn,"Other").id
            set_paused(conn,other,False)
            import_metadata(conn,other,FixtureMetadataProvider((VideoMetadata("youtube","a","creator","Old"),)),
                            MetadataFilter(),now=10)
        plan=self.preview()["plan"]
        self.assertTrue(plan["existing_metadata_shared_across_campaigns"])
        self.assertEqual(plan["items"][0]["prior_first_seen"],10)
        self.assertEqual(plan["items"][0]["prior_last_seen"],10)
        self.assertFalse(plan["items"][0]["already_linked"])
        req={**self.request,"mode":"apply","confirmed":True,"plan_sha256":plan["plan_sha256"]}
        def apply(now=21,**changes):
            return report(self.data,json.dumps({**req,**changes}),clock=lambda:now)
        db=self.data/"cliplard.sqlite3"
        before=db.read_bytes()
        for changes in ({"confirmed":False},{"confirmed":1},{"plan_sha256":"0"*64},{"limit":99},{"include":[]},
                        {"provider":"twitch"},{"campaign_id":other}):
            with self.assertRaises(ValueError):
                apply(**changes)
        with self.assertRaises(ValueError):
            apply(now=10)
        with patch("cliplard.desktop_metadata_import.MAX_RESPONSE",1):
            with self.assertRaises(ValueError):
                apply()
        self.assertEqual(db.read_bytes(),before)
        result=apply()
        self.assertEqual(result["plan"],plan)
        self.assertFalse(result["read_only"])
        self.assertTrue(result["metadata_written"])
        self.assertFalse(result["permission_granted"])
        self.assertFalse(result["network_contacted"])
        receipt=result["receipt"]
        self.assertEqual((receipt["applied_count"],receipt["created_count"],receipt["updated_count"],receipt["link_created_count"]),(2,1,1,2))
        self.assertEqual(receipt["items"][0]["first_seen"],10)
        self.assertEqual(receipt["items"][0]["last_seen"],21)
        self.assertEqual(receipt["items"][1]["first_seen"],21)
        self.assertEqual(receipt["items"][1]["rights_status"],"unverified")
        self.assertNotIn("PRIVATE-DESCRIPTION",json.dumps(result))
        with database(self.data) as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM external_metadata").fetchone()[0],2)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM campaign_external_candidates").fetchone()[0],3)
            self.assertEqual(list_external(conn,other)[0]["title"],"Example updated")
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM local_permissions").fetchone()[0],0)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM campaign_candidates").fetchone()[0],0)
        after=db.read_bytes()
        with self.assertRaises(ValueError):
            apply(now=22)
        self.assertEqual(db.read_bytes(),after)
        # A fresh preview of the same metadata permits an explicit newer
        # observation, but not a repeat at its existing observation time.
        refreshed=report(self.data,json.dumps(self.request),clock=lambda:22)["plan"]
        with self.assertRaises(ValueError):
            apply(now=21,plan_sha256=refreshed["plan_sha256"])

    def test_confirmed_apply_changed_file_path_prior_state_and_pause(self):
        self.write([("a","Example")])
        plan=self.preview()["plan"]
        req={**self.request,"mode":"apply","confirmed":True,"plan_sha256":plan["plan_sha256"]}
        def apply(**changes):
            return report(self.data,json.dumps({**req,**changes}),clock=lambda:21)
        copy=self.root/"copy.json"
        copy.write_bytes(self.file.read_bytes())
        with self.assertRaises(ValueError):
            apply(path=str(copy))
        self.write([("a","Example changed")])
        with self.assertRaises(ValueError):
            apply()
        self.write([("a","Example")])
        with database(self.data) as conn:
            import_metadata(conn,self.cid,FixtureMetadataProvider((VideoMetadata("youtube","a","creator","Other"),)),
                            MetadataFilter(),now=19)
        with self.assertRaises(ValueError):
            apply()
        latest=self.preview()["plan"]
        with database(self.data) as conn:
            set_paused(conn,self.cid,True)
        with self.assertRaises(ValueError):
            apply(plan_sha256=latest["plan_sha256"])
        missing=self.root/"missing-apply"
        with self.assertRaises(OSError):
            report(missing,json.dumps(req),clock=lambda:21)
        self.assertFalse(missing.exists())

    def test_confirmed_apply_cli_and_empty_selection(self):
        from cliplard.__main__ import main
        self.write([("a","Other")])
        empty=self.preview()["plan"]
        self.assertEqual(empty["selected_count"],0)
        with self.assertRaises(ValueError):
            report(self.data,json.dumps({**self.request,"mode":"apply","confirmed":True,
                                         "plan_sha256":empty["plan_sha256"]}),clock=lambda:21)
        self.write([("a","Example")])
        plan=self.preview()["plan"]
        req={**self.request,"mode":"apply","confirmed":True,"plan_sha256":plan["plan_sha256"]}
        with patch("cliplard.__main__.sys.stdin") as stdin,contextlib.redirect_stdout(io.StringIO()) as out:
            stdin.buffer=io.BytesIO(json.dumps(req).encode())
            self.assertEqual(main(["--data-dir",str(self.data),"desktop-metadata-import"]),0)
        result=json.loads(out.getvalue())
        self.assertEqual(result["receipt"]["applied_count"],1)
        self.assertTrue(result["metadata_written"])
        self.assertFalse(result["source_registered"])
