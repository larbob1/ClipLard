import json
from pathlib import Path
import tempfile
import unittest

from cliplard.campaigns import create_campaign,set_paused
from cliplard.external_store import import_metadata
from cliplard.metadata import MetadataFilter,FixtureMetadataProvider,VideoMetadata
from cliplard.metadata_workflow import preview_import,apply_import,metadata_page,campaign_retention
from cliplard.storage import database


class MetadataWorkflowTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.data=self.root/"db"
        self.file=self.root/"fixture.json"
        self.filters=MetadataFilter(include=("interview",))
        self.write([("one","Interview one"),("one","Duplicate"),("two","Advertisement"),("three","Interview three")])
        with database(self.data) as conn:
            self.a=create_campaign(conn,"Alpha").id
            self.b=create_campaign(conn,"Beta").id
            set_paused(conn,self.a,False)
            set_paused(conn,self.b,False)

    def write(self,items):
        self.file.write_text(json.dumps({"items":[{"id":i,"snippet":{"channelId":"creator",
            "title":title,"description":"private description"}} for i,title in items]}),encoding="utf-8")

    def preview(self,conn,cid=None,**kwargs):
        return preview_import(conn,cid or self.a,"youtube",self.file,self.filters,**kwargs)

    def apply(self,conn,plan,cid=None,now=20,**kwargs):
        return apply_import(conn,cid or self.a,"youtube",self.file,self.filters,
                            revision=plan["revision"],now=now,**kwargs)

    def test_preview_counts_read_only_and_apply(self):
        with database(self.data) as conn:
            p=self.preview(conn)
            self.assertEqual(p["counts"],{"parsed":4,"examined":4,"outside_limit":0,"duplicate_in_input":1,
                "filtered_out":1,"matched":2,"new_records":2,"existing_records":0,
                "new_campaign_links":2,"existing_campaign_links":0})
            self.assertEqual(metadata_page(conn,self.a)["total"],0)
            self.assertEqual(self.apply(conn,p)["matched"],2)
            self.assertEqual(metadata_page(conn,self.a)["total"],2)
            self.assertEqual(metadata_page(conn,self.b)["total"],0)
            next_plan=self.preview(conn)
            self.assertEqual(next_plan["counts"]["existing_records"],2)
            self.assertEqual(next_plan["counts"]["existing_campaign_links"],2)
            self.assertEqual(next_plan["counts"]["new_campaign_links"],0)

    def test_stale_input_or_database_rejected(self):
        with database(self.data) as conn:
            p=self.preview(conn)
            self.write([("one","Interview revised")])
            with self.assertRaises(ValueError):
                self.apply(conn,p)
            p=self.preview(conn)
            import_metadata(conn,self.b,FixtureMetadataProvider((VideoMetadata("youtube","one","creator","Changed"),)),
                            MetadataFilter(),now=15)
            conn.commit()
            with self.assertRaises(ValueError):
                self.apply(conn,p)
            self.assertEqual(metadata_page(conn,self.a)["total"],0)

    def test_campaign_pause_scope_and_limit(self):
        with database(self.data) as conn:
            p=self.preview(conn,limit=2)
            self.assertEqual(p["counts"]["outside_limit"],2)
            self.assertEqual(p["counts"]["matched"],1)
            with self.assertRaises(ValueError):
                self.apply(conn,p,cid=self.b,limit=2)
            with self.assertRaises(ValueError):
                self.apply(conn,p)
            set_paused(conn,self.a,True)
            conn.commit()
            p=self.preview(conn,limit=2)
            self.assertTrue(p["paused"])
            with self.assertRaises(ValueError):
                self.apply(conn,p,limit=2)

    def test_bounded_file_and_filters(self):
        with database(self.data) as conn:
            with self.assertRaises(ValueError):
                self.preview(conn,limit=1001)
            with self.assertRaises(ValueError):
                preview_import(conn,self.a,"youtube",self.file,MetadataFilter(include=("a"*101,)))
            self.write([("one","x"*4097)])
            with self.assertRaises(ValueError):
                self.preview(conn)
            self.file.write_bytes(b"x"*(2*1024*1024+1))
            with self.assertRaises(ValueError):
                self.preview(conn)

    def test_rss_metadata_only(self):
        self.file.write_text('<rss><channel><item><guid>episode</guid><title>Interview</title>'
                             '<enclosure type="video/mp4" url="https://example.invalid/private"/></item></channel></rss>',
                             encoding="utf-8")
        with database(self.data) as conn:
            p=preview_import(conn,self.a,"rss",self.file,self.filters,feed_id="feed")
            apply_import(conn,self.a,"rss",self.file,self.filters,feed_id="feed",revision=p["revision"],now=20)
            result=metadata_page(conn,self.a,provider="rss")
            self.assertEqual(result["total"],1)
            self.assertNotIn("example.invalid",json.dumps(result))
            self.assertEqual(result["items"][0]["rights_status"],"unverified")
            self.assertFalse(result["publishing_enabled"])

    def test_paginated_listing_and_filters(self):
        self.write([(str(i),"Interview "+str(i)+"x"*400) for i in range(30)])
        with database(self.data) as conn:
            self.apply(conn,self.preview(conn))
            first=metadata_page(conn,self.a,provider="youtube",creator="creator")
            second=metadata_page(conn,self.a,page=100)
            self.assertEqual(first["total"],30)
            self.assertEqual(len(first["items"]),25)
            self.assertEqual(len(second["items"]),5)
            self.assertEqual(second["page"],1)
            self.assertTrue(first["items"][0]["title_truncated"])
            self.assertNotIn("private description",json.dumps(first))
            self.assertEqual(metadata_page(conn,self.a,provider="rss")["total"],0)
            self.assertEqual(metadata_page(conn,self.a,creator="missing")["total"],0)
            self.assertEqual(metadata_page(conn,self.a,search="missing")["total"],0)

    def test_shared_retention_is_preview_only(self):
        with database(self.data) as conn:
            self.apply(conn,self.preview(conn))
            self.apply(conn,self.preview(conn,self.b),self.b,now=21)
            r=campaign_retention(conn,self.a,before=22)
            self.assertEqual(r["providers"],[{"provider":"youtube","stale_links":2,"shared_records":2}])
            self.assertEqual(r["deleted"],0)
            self.assertEqual(campaign_retention(conn,self.a,before=21)["stale_links"],0)
            self.assertEqual(metadata_page(conn,self.a)["total"],2)
            self.assertEqual(metadata_page(conn,self.b)["total"],2)

    def test_cli_roundtrip(self):
        from cliplard.__main__ import main
        from contextlib import redirect_stdout,redirect_stderr
        from io import StringIO
        def call(*args):
            out=StringIO()
            with redirect_stdout(out),redirect_stderr(StringIO()):
                code=main(["--data-dir",str(self.data),*args])
            self.assertEqual(code,0)
            return json.loads(out.getvalue())
        args=(self.a,"youtube",str(self.file),"--include","interview")
        p=call("metadata-preview",*args)
        self.assertEqual(call("metadata-apply",*args,"--revision",p["revision"])["matched"],2)
        self.assertEqual(call("metadata-page",self.a)["total"],2)
        self.assertEqual(call("metadata-campaign-retention-preview",self.a,"--before","0")["deleted"],0)

    def test_desktop_metadata_library_scoped_inventory_and_retention(self):
        from cliplard.desktop_metadata_library import report
        records=tuple(VideoMetadata("youtube",f"v{i:02}", "creator","Interview "+"x"*400,"private description",5)
                      for i in range(30))
        with database(self.data) as conn:
            import_metadata(conn,self.a,FixtureMetadataProvider(records),MetadataFilter(),now=20)
            import_metadata(conn,self.b,FixtureMetadataProvider((records[0],)),MetadataFilter(),now=21)
            import_metadata(conn,self.a,FixtureMetadataProvider((VideoMetadata("twitch","v00","other","Stream"),)),
                            MetadataFilter(),now=22)
            set_paused(conn,self.a,True)
        req={"mode":"inventory","campaign_id":self.a,"provider":"all","page":0,"creator":"","search":""}
        def read(**changes):
            return report(self.data,json.dumps({**req,**changes}),clock=lambda:30)
        db=self.data/"cliplard.sqlite3"
        before=db.read_bytes()
        first=read()
        data=first["data"]
        self.assertEqual((data["total"],data["page"],len(data["items"])),(31,0,25))
        self.assertEqual([(x["provider"],x["source_id"]) for x in data["items"][:3]],
                         [("twitch","v00"),("youtube","v00"),("youtube","v01")])
        self.assertTrue(data["items"][1]["title_truncated"])
        self.assertEqual(len(data["items"][1]["title"]),300)
        self.assertEqual(read(page=40000)["data"]["page"],1)
        self.assertEqual(len(read(page=40000)["data"]["items"]),6)
        self.assertEqual(read(provider="youtube",creator="creator")["data"]["total"],30)
        self.assertEqual(read(search="INTERVIEW")["data"]["total"],30)
        self.assertEqual(read(search="v00")["data"]["total"],2)
        self.assertEqual(read(campaign_id=self.b)["data"]["total"],1)
        self.assertEqual(read(provider="rss")["data"]["total"],0)
        self.assertNotIn("private description",json.dumps(first))
        self.assertFalse(first["permission_granted"])
        self.assertTrue(first["read_only"])
        self.assertFalse(first["deletion_performed"])
        retention={"mode":"retention","campaign_id":self.a,"provider":"all","before":22}
        result=report(self.data,json.dumps(retention),clock=lambda:30)
        self.assertEqual(result["data"],{"providers":[{"provider":"youtube","stale_links":30,"shared_records":1}],
                                         "stale_links":30,"shared_records":1,"deleted":0})
        self.assertEqual(report(self.data,json.dumps({**retention,"before":21}),clock=lambda:30)["data"]["stale_links"],29)
        self.assertEqual(report(self.data,json.dumps({**retention,"provider":"twitch"}),clock=lambda:30)["data"]["stale_links"],0)
        self.assertEqual(db.read_bytes(),before)

    def test_desktop_metadata_library_rejects_invalid_and_truncated_identities(self):
        from cliplard.desktop_metadata_library import report
        req={"mode":"inventory","campaign_id":self.a,"provider":"all","page":0,"creator":"","search":""}
        for changes in ({"page":True},{"page":40001},{"creator":"x"*513},{"search":"\x00"},
                        {"provider":"unsupported"},{"campaign_id":"f"*32},{"confirmed":True}):
            with self.assertRaises(ValueError):
                report(self.data,json.dumps({**req,**changes}),clock=lambda:30)
        with self.assertRaises(ValueError):
            report(self.data,json.dumps({"mode":"retention","campaign_id":self.a,"provider":"all","before":31}),clock=lambda:30)
        missing=self.root/"missing-library"
        with self.assertRaises(OSError):
            report(missing,json.dumps(req),clock=lambda:30)
        self.assertFalse(missing.exists())
        with database(self.data) as conn:
            import_metadata(conn,self.a,FixtureMetadataProvider((VideoMetadata("youtube","x"*513,"creator","Title"),)),
                            MetadataFilter(),now=10)
            conn.commit()
            self.assertEqual(len(metadata_page(conn,self.a)["items"][0]["source_id"]),512)
        with self.assertRaises(ValueError):
            report(self.data,json.dumps(req),clock=lambda:30)

    def test_desktop_metadata_library_cli_and_bounded_projection(self):
        from cliplard.__main__ import main
        from cliplard.desktop_metadata_library import report
        from unittest.mock import patch
        from contextlib import redirect_stdout
        from io import BytesIO,StringIO
        req={"mode":"inventory","campaign_id":self.a,"provider":"all","page":0,"creator":"","search":""}
        with database(self.data) as conn:
            import_metadata(conn,self.a,FixtureMetadataProvider((VideoMetadata("youtube","v","creator","Title"),)),
                            MetadataFilter(),now=10)
        with patch("cliplard.__main__.sys.stdin") as stdin,redirect_stdout(StringIO()) as out:
            stdin.buffer=BytesIO(json.dumps(req).encode())
            self.assertEqual(main(["--data-dir",str(self.data),"desktop-metadata-library"]),0)
        self.assertEqual(json.loads(out.getvalue())["data"]["total"],1)
        with patch("cliplard.desktop_metadata_library.MAX_RESPONSE",1):
            with self.assertRaises(ValueError):
                report(self.data,json.dumps(req),clock=lambda:30)
