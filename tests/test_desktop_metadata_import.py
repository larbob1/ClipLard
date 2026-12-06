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

    def recovery_reference(self,plan):
        fields=("source_id","entry_sha256","prior_sha256","prior_last_seen","already_linked")
        return {"campaign_id":plan["campaign_id"],"provider":plan["provider"],
                "plan_sha256":plan["plan_sha256"],"file_sha256":plan["file_sha256"],
                "items":[{key:row[key] for key in fields} for row in plan["items"]]}

    def test_recovery_observes_before_after_and_later_changes_without_file(self):
        from cliplard.desktop_metadata_import_recovery import report as recover
        self.write([("a","Example updated"),("b","Example new")])
        with database(self.data) as conn:
            import_metadata(conn,self.cid,FixtureMetadataProvider((VideoMetadata("youtube","a","creator","Old"),)),
                            MetadataFilter(),now=10)
        plan=self.preview()["plan"]
        ref=self.recovery_reference(plan)
        db=self.data/"cliplard.sqlite3"
        before=db.read_bytes()
        first=recover(self.data,json.dumps(ref),clock=lambda:20)
        self.assertEqual(first["counts"],{"matching":0,"unchanged":1,"conflicting":0,"absent":1})
        self.assertEqual(first["items"][0]["record"]["stored_sha256"],plan["items"][0]["prior_sha256"])
        self.assertEqual(db.read_bytes(),before)
        result=report(self.data,json.dumps({**self.request,"mode":"apply","confirmed":True,
                      "plan_sha256":plan["plan_sha256"]}),clock=lambda:21)
        # The recovery path does not read or require the original file.
        self.file.unlink()
        after=db.read_bytes()
        observed=recover(self.data,json.dumps(ref),clock=lambda:22)
        self.assertEqual(observed["counts"],{"matching":2,"unchanged":0,"conflicting":0,"absent":0})
        self.assertFalse(observed["import_attempt_verified"])
        self.assertFalse(observed["absence_proves_failure"])
        self.assertFalse(observed["file_checked"])
        self.assertFalse(observed["metadata_written"])
        self.assertNotIn("PRIVATE-DESCRIPTION",json.dumps(observed))
        self.assertNotIn(str(self.file),json.dumps(observed))
        self.assertEqual(observed["items"][0]["record"]["stored_sha256"],result["receipt"]["items"][0]["stored_sha256"])
        self.assertEqual(db.read_bytes(),after)
        with database(self.data) as conn:
            import_metadata(conn,self.cid,FixtureMetadataProvider((VideoMetadata("youtube","a","creator","Later"),)),
                            MetadataFilter(),now=23)
            set_paused(conn,self.cid,True)
        later=recover(self.data,json.dumps(ref),clock=lambda:24)
        self.assertEqual(later["counts"],{"matching":1,"unchanged":0,"conflicting":1,"absent":0})

    def test_recovery_matching_content_requires_link_and_advanced_time(self):
        from cliplard.desktop_metadata_import_recovery import report as recover
        self.write([("a","Example")])
        entry=VideoMetadata("youtube","a","creator","Example","PRIVATE-DESCRIPTION",5)
        with database(self.data) as conn:
            other=create_campaign(conn,"Other").id
            set_paused(conn,other,False)
            import_metadata(conn,other,FixtureMetadataProvider((entry,)),MetadataFilter(),now=10)
        plan=self.preview()["plan"]
        ref=self.recovery_reference(plan)
        self.assertEqual(recover(self.data,json.dumps(ref),clock=lambda:20)["items"][0]["state"],"unchanged")
        with database(self.data) as conn:
            conn.execute("INSERT INTO campaign_external_candidates VALUES (?,?,?)",(self.cid,"youtube","a"))
            conn.commit()
        self.assertEqual(recover(self.data,json.dumps(ref),clock=lambda:20)["items"][0]["state"],"conflicting")
        with database(self.data) as conn:
            import_metadata(conn,self.cid,FixtureMetadataProvider((entry,)),MetadataFilter(),now=21)
        self.assertEqual(recover(self.data,json.dumps(ref),clock=lambda:22)["items"][0]["state"],"matching")

    def test_recovery_cli_bounds_scope_and_corrupt_record(self):
        from cliplard.__main__ import main
        from cliplard.desktop_metadata_import_recovery import report as recover
        self.write([("a","Example")])
        plan=self.preview()["plan"]
        ref=self.recovery_reference(plan)
        item=ref["items"][0]
        for changes in ({"items":[]},{"items":[item]*11},{"items":[item,item]},
                        {"items":[{**item,"already_linked":True}]},{"items":[{**item,"prior_last_seen":True}]},
                        {"items":[{**item,"source_id":"x"*257}]},{"items":[{**item,"entry_sha256":"bad"}]},
                        {"campaign_id":"b"*32},{"provider":"rss"},{"confirmed":True},{"path":str(self.file)}):
            with self.assertRaises(ValueError):
                recover(self.data,json.dumps({**ref,**changes}),clock=lambda:20)
        with patch("cliplard.__main__.sys.stdin") as stdin,contextlib.redirect_stdout(io.StringIO()) as out:
            stdin.buffer=io.BytesIO(json.dumps(ref).encode())
            self.assertEqual(main(["--data-dir",str(self.data),"desktop-metadata-import-recovery"]),0)
        self.assertEqual(json.loads(out.getvalue())["counts"]["absent"],1)
        with database(self.data) as conn:
            import_metadata(conn,self.cid,FixtureMetadataProvider((VideoMetadata("youtube","a","creator","Example","x"*20001),)),
                            MetadataFilter(),now=10)
        with self.assertRaises(ValueError):
            recover(self.data,json.dumps(ref),clock=lambda:20)

    def test_shared_metadata_import_plan_golden(self):
        from types import SimpleNamespace
        from cliplard.desktop_metadata_import import _plan
        from cliplard.publication_drafts import _json,_digest
        fixture=json.loads((Path(__file__).parent/"fixtures"/"metadata_import_parity_v1.json").read_text(encoding="utf-8"))
        request=fixture["request"]
        payload=fixture["payload"].encode("ascii")
        # Fixed logical campaign/path identifiers are hash inputs, not actual
        # paths or campaign writes. The empty fixture database is real.
        campaign=SimpleNamespace(id=request["campaign_id"],paused=False,automation_mode="manual")
        with database(self.data) as conn,patch("cliplard.desktop_metadata_import.get_campaign",return_value=campaign):
            plan,selected=_plan(conn,request,payload)
        self.assertEqual(plan,fixture["plan"])
        self.assertEqual(len(selected),1)
        self.assertEqual(plan["plan_sha256"],_digest(_json({k:v for k,v in plan.items() if k!="plan_sha256"})))

    def test_metadata_documents_reject_ambiguous_json_before_selection(self):
        from cliplard.provider_contracts import parse_metadata_document,ProviderError
        for provider,key in (("youtube","items"),("twitch","data")):
            for payload in ('{"'+key+'":[],"'+key+'":[]}',
                            '{"'+key+'":[],"ignored":{"x":1,"x":2}}',
                            '{"'+key+'":[],"ignored":NaN}',
                            '{"'+key+'":[],"ignored":Infinity}',
                            '{"'+key+'":[],"ignored":1e400}'):
                with self.subTest(provider=provider,payload=payload):
                    with self.assertRaises(ProviderError):
                        parse_metadata_document(provider,payload.encode("ascii"))
                    self.file.write_bytes(payload.encode("ascii"))
                    with self.assertRaises(ValueError):
                        self.preview(provider=provider)
        with database(self.data) as conn:
            self.assertEqual(conn.execute("SELECT count(*) FROM external_metadata").fetchone()[0],0)
