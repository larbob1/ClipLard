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
