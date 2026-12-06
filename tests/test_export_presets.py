import hashlib
import json
from dataclasses import asdict
from pathlib import Path
import tempfile
import unittest
import struct
import zlib

from cliplard.campaigns import create_campaign,set_paused
from cliplard.clip_candidates import generate_candidates,review_candidate,_row
from cliplard.clip_library import record_prepared,mark_export
from cliplard.eligibility import record_local_permission,revoke_local_permission
from cliplard.media_tools import MediaInfo
from cliplard.storage import database,register_candidate
from cliplard.transcription import Transcript,Segment
from cliplard.mock_accounts import change
from cliplard.publication_drafts import create
from cliplard.export_presets import default,parse,inventory,report


def png():
    def chunk(kind,data):
        return struct.pack(">I",len(data))+kind+data+struct.pack(">I",zlib.crc32(kind+data)&0xffffffff)
    return (b"\x89PNG\r\n\x1a\n"+chunk(b"IHDR",struct.pack(">IIBBBBB",4,2,8,2,0,0,0))
            +chunk(b"IDAT",zlib.compress((b"\0"+b"\xff\x00\x00"*4)*2))+chunk(b"IEND",b""))


class ExportPresetTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name).resolve()
        self.data=self.root/"db"
        self.source=self.root/"source.mp4"
        self.source.write_bytes(b"synthetic")
        self.output=self.root/"export.mp4"
        self.output.write_bytes(b"export bytes")
        self.clock=lambda:20
        with database(self.data) as conn:
            self.cid=create_campaign(conn,"Library").id
            set_paused(conn,self.cid,False)
            register_candidate(conn,self.source)
            conn.execute("INSERT INTO campaign_candidates VALUES (?,?)",(self.cid,str(self.source)))
            record_local_permission(conn,self.cid,self.source,"Synthetic",now=10)
            sha=conn.execute("SELECT sha256 FROM local_permissions").fetchone()[0]
            t=Transcript("en",6000,(Segment(1000,5000,"Example."),))
            conn.execute("INSERT INTO transcripts VALUES (?,?,?,?,?,?,?,?,?,?)",
                ("t",self.cid,str(self.source),sha,"fixture-test","test",0,6000,11,json.dumps(t.to_dict())))
        with database(self.data) as conn:
            self.candidate=generate_candidates(conn,self.cid,"t",clock=lambda:12,
                min_ms=1000,max_ms=6000,target_ms=4000)[0]["id"]
        with database(self.data) as conn:
            review_candidate(conn,self.cid,self.candidate,"approved",clock=lambda:13)
        with database(self.data) as conn:
            self.clip=self.export(conn,self.output,"exported")

    def export(self,conn,path,state):
        row=_row(conn,self.cid,self.candidate)
        payload=b"export bytes"
        identifier=record_prepared(conn,row,path,hashlib.sha256(payload).hexdigest(),len(payload),
                                   MediaInfo(4,320,180,25,True),now=15)
        if state!="prepared":
            mark_export(conn,identifier,state)
        conn.commit()
        return identifier


    def account(self,conn,platform="youtube"):
        a=change(conn,json.dumps({"action":"create","platform":platform,"confirmed":True}),clock=lambda:16)
        return change(conn,json.dumps({"action":"authorize","id":a["id"],"revision":a["revision"],"confirmed":True}),clock=lambda:17)

    def request(self,account,**overrides):
        return json.dumps({"campaign_id":self.cid,"clip_id":self.clip,"account_id":account["id"],
                           "metadata":{"title":"Example clip","description":"Offline fixture"},
                           "confirmed":True,**overrides})

    def draft(self,conn):
        return create(conn,self.request(self.account(conn)),clock=self.clock)


    def config(self,**changes):
        return json.dumps({**asdict(default("youtube")),**changes})

    def check(self,conn,draft,**kw):
        return report(conn,self.cid,draft["id"],clock=self.clock,**kw)

    def test_default_inventory_and_version_validation(self):
        result=inventory()
        self.assertEqual(len(result["presets"]),5)
        self.assertTrue(result["fixture_limits_only"])
        for change in ({"schema_version":True},{"schema_version":2},{"platform":"tiktok"},
                       {"aspect":"arbitrary"},{"min_duration_ms":60001},{"max_caption_chars":True},
                       {"max_title_chars":101},{"cover_required":1},{"extra":1}):
            with self.subTest(change=change),self.assertRaises(ValueError):
                parse("youtube",self.config(**change))

    def test_default_mismatch_and_custom_compatibility(self):
        with database(self.data) as conn:
            draft=self.draft(conn)
            result=self.check(conn,draft)
            self.assertEqual(result["reasons"],["aspect_mismatch"])
            self.assertFalse(result["native_media_probe"])
            self.assertFalse(result["publication_permission_verified"])
            self.assertEqual(result["caption_basis"],"proposed_transcript_cues")
            custom=self.check(conn,draft,preset_json=self.config(aspect="16:9"))
            self.assertTrue(custom["compatible_with_fixture"])
            self.assertNotEqual(custom["preset_sha256"],result["preset_sha256"])
            self.assertEqual(custom,self.check(conn,draft,preset_json=self.config(aspect="16:9")))

    def test_duration_metadata_and_caption_lengths(self):
        with database(self.data) as conn:
            draft=self.draft(conn)
            result=self.check(conn,draft,preset_json=self.config(aspect="16:9",min_duration_ms=5000,
                max_title_chars=3,max_description_chars=2,max_caption_chars=3))
            self.assertEqual(set(result["reasons"]),{"duration_outside_preset","title_too_long",
                "description_too_long","caption_too_long"})
            self.assertEqual(result["max_caption_chars"],8)

    def test_required_cover_and_explicit_validated_png(self):
        with database(self.data) as conn:
            draft=self.draft(conn)
            config=self.config(aspect="16:9",cover_required=True)
            self.assertEqual(self.check(conn,draft,preset_json=config)["reasons"],["cover_required"])
            path=self.root/"cover.png"
            path.write_bytes(png())
            with self.assertRaises(ValueError):
                self.check(conn,draft,preset_json=config,cover_path=path)
            result=self.check(conn,draft,preset_json=config,cover_path=path,cover_confirmed=True)
            self.assertTrue(result["compatible_with_fixture"])
            self.assertEqual(result["cover"]["width"],4)
            self.assertEqual(result["cover"]["sha256"],hashlib.sha256(path.read_bytes()).hexdigest())
            self.assertNotIn(str(self.root),json.dumps(result))
            path.write_bytes(b"invalid png")
            with self.assertRaises(ValueError):
                self.check(conn,draft,preset_json=config,cover_path=path,cover_confirmed=True)

    def test_changed_export_and_revoked_permission(self):
        with database(self.data) as conn:
            draft=self.draft(conn)
            self.output.write_bytes(b"changed")
            with self.assertRaises(ValueError):
                self.check(conn,draft)
            self.output.write_bytes(b"export bytes")
            revoke_local_permission(conn,self.cid,self.source)
            conn.commit()
            with self.assertRaises(ValueError):
                self.check(conn,draft)

    def test_cross_campaign_and_wrong_platform(self):
        with database(self.data) as conn:
            draft=self.draft(conn)
            other=create_campaign(conn,"Other").id
            conn.commit()
            with self.assertRaises(ValueError):
                report(conn,other,draft["id"],clock=self.clock)
            with self.assertRaises(ValueError):
                self.check(conn,draft,preset_json=json.dumps(asdict(default("tiktok"))))

    def test_cli_compatibility_is_noncreating_and_read_only(self):
        from contextlib import redirect_stdout,redirect_stderr
        from io import StringIO
        from unittest.mock import patch
        from cliplard.__main__ import main
        with database(self.data) as conn:
            draft=self.draft(conn)
        db=self.data/"cliplard.sqlite3"
        before=db.read_bytes()
        missing=self.root/"missing"
        args=["mock-export-compatibility",self.cid,draft["id"],"--preset-json",self.config(aspect="16:9")]
        with (patch("cliplard.__main__.database",side_effect=AssertionError("no writable opener")),
              patch("cliplard.activity.record",side_effect=AssertionError("no persistent diagnostics"))):
            with redirect_stdout(StringIO()) as out,redirect_stderr(StringIO()):
                self.assertEqual(main(["--data-dir",str(self.data),*args]),0)
            result=json.loads(out.getvalue())
            self.assertTrue(result["compatible_with_fixture"])
            self.assertFalse(result["publishing_enabled"])
            with redirect_stdout(StringIO()),redirect_stderr(StringIO()):
                self.assertEqual(main(["--data-dir",str(missing),*args]),1)
            self.output.write_bytes(b"changed")
            with redirect_stdout(StringIO()),redirect_stderr(StringIO()):
                self.assertEqual(main(["--data-dir",str(self.data),*args]),1)
        self.assertFalse(missing.exists())
        self.assertEqual(db.read_bytes(),before)

    def test_desktop_export_compatibility_binds_exact_draft_and_preset(self):
        from cliplard.desktop_export_compatibility import report as desktop
        from unittest.mock import patch
        with database(self.data) as conn:
            draft=self.draft(conn)
        request={"campaign_id":self.cid,"draft_id":draft["id"],"draft_sha256":draft["payload_sha256"],
                 "preset":json.loads(self.config(aspect="16:9"))}
        path=self.data/"cliplard.sqlite3"
        before=path.read_bytes()
        with (patch("cliplard.export_presets.read_logo",side_effect=AssertionError("no cover access")),
              patch("subprocess.Popen",side_effect=AssertionError("no native process")),
              patch("socket.create_connection",side_effect=AssertionError("no platform contact"))):
            result=desktop(self.data,json.dumps(request),clock=self.clock)
            self.assertTrue(result["report"]["compatible_with_fixture"])
            self.assertEqual(result["draft_sha256"],draft["payload_sha256"])
            self.assertEqual(result["report"]["preset"],request["preset"])
            self.assertTrue(result["read_only"])
            for key in ("cover_inspection_performed","draft_written","platform_contacted","publishing_enabled"):
                self.assertIs(result[key],False)
            cover_required={**request,"preset":{**request["preset"],"cover_required":True}}
            self.assertEqual(desktop(self.data,json.dumps(cover_required),clock=self.clock)["report"]["reasons"],["cover_required"])
            for invalid in ({**request,"draft_sha256":"0"*64},{**request,"campaign_id":"0"*32},
                            {**request,"cover_path":str(self.source)},
                            {**request,"preset":{**request["preset"],"schema_version":True}},
                            {**request,"preset":{**request["preset"],"platform":"tiktok"}},
                            {**request,"preset":{**request["preset"],"extra":True}}):
                with self.assertRaises(ValueError):
                    desktop(self.data,json.dumps(invalid),clock=self.clock)
        self.assertEqual(path.read_bytes(),before)
        missing=self.root/"missing"
        with self.assertRaises(OSError):
            desktop(missing,json.dumps(request),clock=self.clock)
        self.assertFalse(missing.exists())

    def test_desktop_export_compatibility_rejects_changed_payload_and_media(self):
        from cliplard.desktop_export_compatibility import report as desktop
        with database(self.data) as conn:
            draft=self.draft(conn)
        request={"campaign_id":self.cid,"draft_id":draft["id"],"draft_sha256":draft["payload_sha256"],
                 "preset":json.loads(self.config(aspect="16:9"))}
        self.output.write_bytes(b"changed")
        with self.assertRaises(ValueError):
            desktop(self.data,json.dumps(request),clock=self.clock)
        self.output.write_bytes(b"export bytes")
        with database(self.data) as conn:
            raw='{"description":"Different","title":"Changed"}'
            conn.execute("UPDATE publication_drafts SET payload_json=?,payload_sha256=? WHERE id=?",
                         (raw,hashlib.sha256(raw.encode()).hexdigest(),draft["id"]))
        with self.assertRaises(ValueError):
            desktop(self.data,json.dumps(request),clock=self.clock)

    def test_read_only_report_does_not_enqueue_or_mutate(self):
        with database(self.data) as conn:
            draft=self.draft(conn)
            before=conn.total_changes
            result=self.check(conn,draft)
            self.assertEqual(conn.total_changes,before)
            self.assertFalse(result["publishing_enabled"])
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM mock_publication_slots").fetchone()[0],0)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM mock_publication_attempts").fetchone()[0],0)
