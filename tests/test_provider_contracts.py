import json
import tempfile
from pathlib import Path
import unittest
from types import SimpleNamespace

from cliplard.provider_contracts import capabilities,parse_metadata_document,ProviderError
from cliplard.metadata_workflow import preview_import,apply_import,metadata_page,_file_identity
from cliplard.metadata import MetadataFilter
from cliplard.campaigns import create_campaign,set_paused
from cliplard.storage import database
from cliplard.metadata_parsers import MAX_BYTES


class ProviderContractTests(unittest.TestCase):
    def fixture(self):
        return json.dumps({"data":[{"id":"video-1","user_id":"creator-1","title":"Fixture interview",
            "description":"Synthetic description","duration":"1h2m3s",
            "url":"https://example.invalid/private","thumbnail_url":"https://example.invalid/thumb"}],
            "pagination":{"cursor":"private-cursor"}}).encode()

    def test_capabilities_local_only(self):
        result=capabilities()
        self.assertEqual({p["provider"] for p in result["providers"]},{"youtube","rss","twitch"})
        for p in result["providers"]:
            self.assertTrue(p["offline_import"])
            for field in ("live_discovery","media_acquisition","rights_grant","publishing"):
                self.assertFalse(p[field])

    def test_twitch_normalized_without_urls(self):
        entry=parse_metadata_document("twitch",self.fixture())[0]
        self.assertEqual(entry.identity,("twitch","video-1"))
        self.assertEqual(entry.creator_id,"creator-1")
        self.assertEqual(entry.duration_seconds,3723)
        self.assertEqual(entry.rights_status,"unverified")
        self.assertNotIn("example.invalid",repr(entry))
        self.assertNotIn("private-cursor",repr(entry))

    def test_provider_error_codes(self):
        for provider,payload,feed,code in (
            ("unknown",b"{}",None,"unsupported_provider"),
            ("rss",b"{}",None,"invalid_options"),
            ("twitch",b"{}","feed","invalid_options"),
            ("twitch",b"\xff",None,"invalid_encoding"),
            ("twitch",b"{}",None,"invalid_document"),
            ("youtube",b"x"*(MAX_BYTES+1),None,"document_too_large"),
            ("rss",b"<!DOCTYPE rss><rss/>","feed","invalid_document"),
            ("twitch",b'{"data":[{}]}',None,"invalid_document")):
            with self.subTest(code=code),self.assertRaises(ProviderError) as caught:
                parse_metadata_document(provider,payload,feed_id=feed)
            self.assertEqual(caught.exception.code,code)
            self.assertEqual(str(caught.exception),code)

    def test_twitch_unknown_duration(self):
        payload=json.loads(self.fixture())
        payload["data"][0]["duration"]="unknown"
        self.assertIsNone(parse_metadata_document("twitch",json.dumps(payload).encode())[0].duration_seconds)

    def test_rss_video_enclosures_and_feed_scope(self):
        data=b'''<rss xmlns:itunes="http://www.itunes.com/dtds/podcast-1.0.dtd"><channel>
        <item><guid>episode</guid><title>Video</title><itunes:duration>12:34</itunes:duration>
        <enclosure type="audio/mpeg" url="https://example.invalid/audio"/>
        <enclosure type="VIDEO/MP4" url="https://example.invalid/video"/></item>
        <item><guid>audio</guid><title>Audio only</title><enclosure type="audio/mpeg" url="x"/></item>
        <item><title>Missing GUID</title><enclosure type="video/mp4" url="x"/></item>
        <item><guid>missing-url</guid><title>No URL</title><enclosure type="video/mp4"/></item>
        </channel></rss>'''
        a=parse_metadata_document("rss",data,feed_id="feed-a")
        b=parse_metadata_document("rss",data,feed_id="feed-b")
        self.assertEqual(len(a),1)
        self.assertEqual(a[0].duration_seconds,754)
        self.assertNotEqual(a[0].identity,b[0].identity)
        self.assertNotIn("example.invalid",repr(a))

    def test_stat_comparison_ignores_cross_handle_mode_and_ctime(self):
        common=dict(st_dev=1,st_ino=2,st_size=3,st_mtime_ns=4)
        a=SimpleNamespace(**common,st_mode=1,st_ctime_ns=5)
        b=SimpleNamespace(**common,st_mode=2,st_ctime_ns=6)
        self.assertEqual(_file_identity(a),_file_identity(b))
        b.st_mtime_ns=7
        self.assertNotEqual(_file_identity(a),_file_identity(b))

    def test_twitch_preview_apply_and_campaign_filter(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            fixture=root/"fixture.json"
            fixture.write_bytes(self.fixture())
            with database(root/"db") as conn:
                cid=create_campaign(conn,"Fixture").id
                set_paused(conn,cid,False)
                conn.commit()
                p=preview_import(conn,cid,"twitch",fixture,MetadataFilter())
                result=apply_import(conn,cid,"twitch",fixture,MetadataFilter(),revision=p["revision"],now=10)
                self.assertEqual(result["matched"],1)
                self.assertEqual(metadata_page(conn,cid,provider="twitch")["total"],1)
                self.assertEqual(metadata_page(conn,cid,provider="youtube")["total"],0)

    def test_cli_capabilities_and_sanitized_error(self):
        from cliplard.__main__ import main
        from contextlib import redirect_stdout,redirect_stderr
        from io import StringIO
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            with database(root/"db") as conn:
                cid=create_campaign(conn,"Example").id
            fixture=root/"invalid.json"
            fixture.write_text('{"private-credential":"not-a-video"}',encoding="utf-8")
            def call(*args):
                out=StringIO()
                with redirect_stdout(out),redirect_stderr(StringIO()):
                    result=main(["--data-dir",str(root/"db"),*args])
                return result,out.getvalue()
            code,out=call("metadata-capabilities")
            self.assertEqual(code,0)
            self.assertEqual(len(json.loads(out)["providers"]),3)
            code,out=call("metadata-preview",cid,"twitch",str(fixture))
            self.assertEqual(code,1)
            self.assertEqual(json.loads(out)["error"],"invalid_document")
            self.assertNotIn("private-credential",out)
