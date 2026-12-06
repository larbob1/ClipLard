import struct
import tempfile
from pathlib import Path
import unittest
import zlib

from cliplard.migrations import SCHEMA_VERSION
from cliplard.branding import save,load,compile_preview,read_logo,_png_info
from cliplard.campaigns import create_campaign
from cliplard.captions import Cue
from cliplard.storage import database


def png(w=4,h=2,color=b"\xff\x00\x00",*,extra=b"",raw=None):
    def chunk(kind,data):
        return struct.pack(">I",len(data))+kind+data+struct.pack(">I",zlib.crc32(kind+data)&0xffffffff)
    return (b"\x89PNG\r\n\x1a\n"+chunk(b"IHDR",struct.pack(">IIBBBBB",w,h,8,2,0,0,0))+
            extra+chunk(b"IDAT",zlib.compress(raw if raw is not None else (b"\0"+color*w)*h))+
            chunk(b"IEND",b""))


class BrandingTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name).resolve()
        self.data=self.root/"db"
        self.logo=self.root/"logo.png"
        self.logo.write_bytes(png())
        with database(self.data) as conn:
            self.cid=create_campaign(conn,"Brand").id
            self.other=create_campaign(conn,"Other").id

    def save(self,conn,**options):
        return save(conn,self.cid,**({"name":"Example","font":"sans","color":"#12AB34",
            "caption_style":"outline","clock":lambda:20}|options))

    def preview(self,conn,ref):
        return compile_preview(conn,self.cid,ref["template_id"],ref["revision"],ref["sha256"],
                               (Cue(0,1000,"Example"),),duration_ms=1000)

    def test_persistence_and_trusted_style(self):
        with database(self.data) as conn:
            ref=self.save(conn,font="mono")
        with database(self.data) as conn:
            config=load(conn,self.cid,ref["template_id"],ref["revision"],ref["sha256"])
            self.assertEqual(config["schema_version"],1)
            p=self.preview(conn,ref)
            self.assertIn(b"Style: Default,DejaVu Sans Mono,64,&H0034AB12,&H0034AB12",p["ass"])
            self.assertIn(b"Example",p["ass"])
            self.assertTrue(p["simulated"])
            self.assertIsNone(p["logo_png"])

    def test_logo_confirmation_and_fixed_geometry(self):
        self.logo.write_bytes(png(300,150))
        with database(self.data) as conn:
            with self.assertRaises(ValueError):
                self.save(conn,logo_path=self.logo)
            ref=self.save(conn,logo_path=self.logo,logo_confirmed=True)
            p=self.preview(conn,ref)
            self.assertEqual(p["logo_png"],self.logo.read_bytes())
            self.assertEqual(p["logo_geometry"],{"x":96,"y":160,"width":144,"height":72})
            self.assertNotIn(str(self.logo),str(ref))

    def test_changed_logo_fails_closed_and_can_be_replaced(self):
        with database(self.data) as conn:
            ref=self.save(conn,logo_path=self.logo,logo_confirmed=True)
            self.logo.write_bytes(png(color=b"\x00\x00\xff"))
            with self.assertRaises(ValueError):
                self.preview(conn,ref)
            newer=self.save(conn,template_id=ref["template_id"],expected_revision=1)
            self.assertIsNone(self.preview(conn,newer)["logo_png"])

    def test_revision_scope_and_stale_save(self):
        with database(self.data) as conn:
            ref=self.save(conn)
            newer=self.save(conn,template_id=ref["template_id"],expected_revision=1,color="#FFFFFF")
            with self.assertRaises(ValueError):
                self.preview(conn,ref)
            with self.assertRaises(ValueError):
                self.save(conn,template_id=ref["template_id"],expected_revision=1)
            with self.assertRaises(ValueError):
                load(conn,self.other,newer["template_id"],2,newer["sha256"])
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM branding_templates").fetchone()[0],2)

    def test_invalid_presets_and_paths(self):
        with database(self.data) as conn:
            for bad in ({"font":"x,1"},{"color":"#abcdef"},{"color":"#FFFFFF\n"},
                        {"caption_style":"raw"},{"name":"x\nStyle:"},{"logo_path":Path("logo.png"),"logo_confirmed":True}):
                with self.subTest(bad=bad),self.assertRaises(ValueError):
                    self.save(conn,**bad)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM branding_templates").fetchone()[0],0)

    def test_png_subset_validation(self):
        self.assertEqual(_png_info(png()),(4,2))
        for payload in (b"not PNG",png()[:-1],png()+b"trailing",png(1025,1),
                        png(raw=b"\x05"+b"\0"*12+b"\0"*13),
                        png(raw=b"\0"*1000)):
            with self.subTest(length=len(payload)),self.assertRaises(ValueError):
                _png_info(payload)
        self.logo.write_bytes(b"not PNG")
        with self.assertRaises(ValueError):
            read_logo(self.logo)

    def test_tampered_revision_and_schema26_upgrade(self):
        with database(self.data) as conn:
            conn.execute("DROP TABLE local_write_recovery")
            conn.execute("DROP TABLE long_window_execution_observations")
            conn.execute("DROP TABLE advisory_caption_generation")
            conn.execute("DROP TABLE advisory_caption_revisions")
            conn.execute("DROP INDEX advisory_draft_campaign_identity")
            conn.execute("DROP TABLE advisory_edit_drafts")
            conn.execute("DROP TABLE advisory_clip_lineage")
            conn.execute("DROP INDEX long_run_campaign_identity")
            conn.execute("DROP TABLE long_window_attempt_evidence")
            conn.execute("DROP TABLE IF EXISTS media_runtime_attempts")
            conn.execute("DROP TABLE synthetic_daily_metrics")
            conn.execute("DROP TABLE translation_revisions")
            conn.execute("DROP TABLE metadata_revisions")
            conn.execute("DROP TABLE mock_publication_attempts")
            conn.execute("DROP TABLE mock_publication_slots")
            conn.execute("DROP TABLE publication_drafts")
            conn.execute("DROP TABLE mock_accounts")
            conn.execute("DROP TABLE activity_events")
            conn.execute("DROP TABLE scheduler_campaign_schedules")
            conn.execute("DROP TABLE scheduler_state")
            conn.execute("DROP TABLE branding_templates")
            conn.execute("DROP TABLE IF EXISTS synthetic_learning_revisions")
            conn.execute("PRAGMA user_version=26")
        with database(self.data) as conn:
            self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0],SCHEMA_VERSION)
            ref=self.save(conn)
            conn.execute("UPDATE branding_templates SET payload_json='{}'")
            conn.commit()
            with self.assertRaises(ValueError):
                self.preview(conn,ref)

    def test_desktop_branding_inventory_is_scoped_latest_and_asset_free(self):
        import json
        from unittest.mock import patch
        from cliplard.desktop_branding_inventory import report
        with database(self.data) as conn:
            first=self.save(conn,logo_path=self.logo,logo_confirmed=True)
            newer=self.save(conn,template_id=first["template_id"],expected_revision=1,
                            name="Updated",logo_path=self.logo,logo_confirmed=True)
            save(conn,self.other,name="Other",font="serif",color="#FFFFFF",caption_style="box",clock=lambda:20)
        self.logo.unlink()
        req={"campaign_id":self.cid,"page":0}
        db=self.data/"cliplard.sqlite3"
        before=db.read_bytes()
        with patch("cliplard.branding.read_logo",side_effect=AssertionError("No asset reads")):
            result=report(self.data,json.dumps(req),clock=lambda:21)
        self.assertEqual(result["total"],1)
        item=result["items"][0]
        self.assertEqual((item["revision"],item["sha256"],item["name"]),(2,newer["sha256"],"Updated"))
        self.assertEqual((item["logo"]["width"],item["logo"]["height"]),(4,2))
        self.assertNotIn(str(self.logo),json.dumps(result))
        self.assertNotIn("path",item["logo"])
        self.assertFalse(result["logo_bytes_checked"])
        self.assertFalse(result["revision_written"])
        self.assertEqual(db.read_bytes(),before)

    def test_desktop_branding_inventory_pages_cli_and_scope(self):
        import json
        from unittest.mock import patch
        from contextlib import redirect_stdout
        from io import BytesIO,StringIO
        from cliplard.__main__ import main
        from cliplard.desktop_branding_inventory import report
        req={"campaign_id":self.cid,"page":0}
        self.assertEqual(report(self.data,json.dumps(req),clock=lambda:20)["items"],[])
        with database(self.data) as conn:
            refs=[self.save(conn,name="Template "+str(i)) for i in range(27)]
        first=report(self.data,json.dumps(req),clock=lambda:20)
        last=report(self.data,json.dumps({**req,"page":40000}),clock=lambda:20)
        self.assertEqual((first["total"],len(first["items"]),last["page"],len(last["items"])),(27,25,1,2))
        self.assertEqual([i["template_id"] for i in first["items"]+last["items"]],sorted(r["template_id"] for r in refs))
        for changes in ({"campaign_id":"0"*32},{"page":True},{"page":40001},{"extra":True}):
            with self.subTest(changes=changes),self.assertRaises(ValueError):
                report(self.data,json.dumps({**req,**changes}),clock=lambda:20)
        with patch("cliplard.__main__.sys.stdin") as stdin,redirect_stdout(StringIO()) as out:
            stdin.buffer=BytesIO(json.dumps(req).encode())
            self.assertEqual(main(["--data-dir",str(self.data),"desktop-branding-inventory"]),0)
            self.assertEqual(json.loads(out.getvalue())["total"],27)
        missing=self.root/"missing"
        with self.assertRaises((OSError,ValueError)):
            report(missing,json.dumps(req),clock=lambda:20)
        self.assertFalse(missing.exists())

    def test_desktop_branding_inventory_rejects_corrupt_head(self):
        import json
        from cliplard.crop_plans import _payload,_digest
        from cliplard.desktop_branding_inventory import report
        with database(self.data) as conn:
            self.save(conn)
            raw=conn.execute("SELECT payload_json FROM branding_templates").fetchone()[0]
            data=json.loads(raw)
            data["font"]="untrusted"
            bad=_payload(data)
            conn.execute("UPDATE branding_templates SET payload_json=?,payload_sha256=?",(bad,_digest(bad)))
            conn.commit()
        with self.assertRaises(ValueError):
            report(self.data,json.dumps({"campaign_id":self.cid,"page":0}),clock=lambda:20)

    def test_desktop_branding_prepare_confirmed_append_and_rollback(self):
        import json
        from unittest.mock import patch
        from cliplard.desktop_branding_editor import report
        from cliplard.crop_plans import _payload,_digest
        req={"mode":"prepare","campaign_id":self.cid,"template_id":"a"*32,
             "expected_revision":0,"expected_head_sha256":None,"name":"Local style",
             "font":"mono","color":"#ABCDEF","caption_style":"box"}
        def call(r,now=20):
            return report(self.data,json.dumps(r),clock=lambda:now)
        db=self.data/"cliplard.sqlite3"
        before=db.read_bytes()
        prep=call(req)
        self.assertEqual(prep,call(req))
        self.assertIsNone(prep["head"])
        self.assertEqual(prep["plan"]["payload_sha256"],_digest(_payload(prep["plan"]["config"])))
        self.assertEqual(prep["plan"]["plan_sha256"],_digest(_payload({k:v for k,v in prep["plan"].items() if k!="plan_sha256"})))
        self.assertEqual(db.read_bytes(),before)
        save_req={**req,"mode":"save","confirmed":True,"plan_sha256":prep["plan"]["plan_sha256"]}
        for changes in ({"confirmed":False},{"name":"Changed"},{"plan_sha256":"0"*64}):
            with self.assertRaises(ValueError):
                call({**save_req,**changes})
        with patch("cliplard.desktop_branding_editor.MAX_RESPONSE",1):
            with self.assertRaises(ValueError):
                call(save_req)
        self.assertEqual(db.read_bytes(),before)
        saved=call(save_req)
        self.assertEqual(saved["head"]["template_id"],req["template_id"])
        self.assertEqual(saved["head"]["revision"],1)
        self.assertTrue(saved["revision_written"])
        self.assertFalse(saved["logo_changed"])
        with self.assertRaises(ValueError):
            call(save_req)
        second={**req,"expected_revision":1,"expected_head_sha256":saved["head"]["sha256"],"color":"#112233"}
        p2=call(second,21)
        s2=call({**second,"mode":"save","confirmed":True,"plan_sha256":p2["plan"]["plan_sha256"]},21)
        self.assertEqual(s2["previous_head"],saved["head"])
        self.assertEqual(s2["head"]["revision"],2)
        with database(self.data) as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM branding_templates").fetchone()[0],2)
            self.assertEqual(load(conn,self.cid,req["template_id"],2,s2["head"]["sha256"])["color"],"#112233")
            self.assertIn(b"&H00332211",self.preview(conn,s2["head"])["ass"])
        self.assertEqual(self.logo.read_bytes(),png())

    def test_desktop_branding_rejects_logo_heads_and_stale_or_invalid_scope(self):
        import json
        from unittest.mock import patch
        from cliplard.desktop_branding_editor import report
        with database(self.data) as conn:
            first=self.save(conn,logo_path=self.logo,logo_confirmed=True)
            plain=self.save(conn)
        req={"mode":"prepare","campaign_id":self.cid,"template_id":first["template_id"],
             "expected_revision":1,"expected_head_sha256":first["sha256"],"name":"Changed",
             "font":"sans","color":"#FFFFFF","caption_style":"outline"}
        self.logo.unlink()
        db=self.data/"cliplard.sqlite3"
        before=db.read_bytes()
        with patch("cliplard.branding.read_logo",side_effect=AssertionError("No logo reads")):
            with self.assertRaisesRegex(ValueError,"Logo-bearing"):
                report(self.data,json.dumps(req),clock=lambda:20)
            scoped={**req,"template_id":plain["template_id"],"expected_head_sha256":plain["sha256"]}
            for changes in ({"campaign_id":self.other},{"expected_head_sha256":"0"*64},
                            {"expected_revision":True},{"font":"external"},{"name":"bad\nname"},
                            {"color":"#abcdef"},{"caption_style":"raw"},{"logo_path":str(self.logo)},
                            {"logo":None}):
                with self.subTest(changes=changes),self.assertRaises(ValueError):
                    report(self.data,json.dumps({**scoped,**changes}),clock=lambda:20)
        self.assertEqual(db.read_bytes(),before)

    def test_desktop_branding_editor_cli_missing_database_and_conflicting_new_identity(self):
        import json
        from unittest.mock import patch
        from contextlib import redirect_stdout
        from io import BytesIO,StringIO
        from cliplard.__main__ import main
        from cliplard.desktop_branding_editor import report
        req={"mode":"prepare","campaign_id":self.cid,"template_id":"b"*32,
             "expected_revision":0,"expected_head_sha256":None,"name":"New",
             "font":"serif","color":"#FFFFFF","caption_style":"word-pop"}
        with patch("cliplard.__main__.sys.stdin") as stdin,redirect_stdout(StringIO()) as out:
            stdin.buffer=BytesIO(json.dumps(req).encode())
            self.assertEqual(main(["--data-dir",str(self.data),"desktop-branding-editor"]),0)
            self.assertEqual(json.loads(out.getvalue())["plan"]["next_revision"],1)
        missing=self.root/"missing-brand"
        with self.assertRaises((OSError,ValueError)):
            report(missing,json.dumps(req),clock=lambda:20)
        self.assertFalse(missing.exists())
        plan=report(self.data,json.dumps(req),clock=lambda:20)["plan"]
        rival={**req,"name":"Rival"}
        rival_plan=report(self.data,json.dumps(rival),clock=lambda:20)["plan"]
        report(self.data,json.dumps({**rival,"mode":"save","confirmed":True,"plan_sha256":rival_plan["plan_sha256"]}),clock=lambda:20)
        with self.assertRaises(ValueError):
            report(self.data,json.dumps({**req,"mode":"save","confirmed":True,"plan_sha256":plan["plan_sha256"]}),clock=lambda:20)

    def test_desktop_branding_recovery_exact_historical_revision_without_assets(self):
        import json
        from unittest.mock import patch
        from cliplard.desktop_branding_editor import report as edit
        from cliplard.desktop_branding_recovery import report
        req={"mode":"prepare","campaign_id":self.cid,"template_id":"c"*32,
             "expected_revision":0,"expected_head_sha256":None,"name":"PRIVATE_BRAND",
             "font":"mono","color":"#ABCDEF","caption_style":"box"}
        plan=edit(self.data,json.dumps(req),clock=lambda:20)["plan"]
        ref={"campaign_id":self.cid,"template_id":req["template_id"],"revision":1,
             "sha256":plan["payload_sha256"],"plan_sha256":plan["plan_sha256"]}
        def observe(changes=None):
            return report(self.data,json.dumps({**ref,**(changes or {})}),clock=lambda:22)
        self.assertEqual(observe()["status"],"absent")
        self.assertFalse(observe()["absence_proves_failure"])
        edit(self.data,json.dumps({**req,"mode":"save","confirmed":True,
             "plan_sha256":plan["plan_sha256"]}),clock=lambda:20)
        self.assertEqual(observe()["status"],"matching")
        with database(self.data) as conn:
            later=self.save(conn,template_id=req["template_id"],expected_revision=1,
                            logo_path=self.logo,logo_confirmed=True,clock=lambda:21)
        self.logo.unlink()
        db=self.data/"cliplard.sqlite3"
        before=db.read_bytes()
        with patch("cliplard.branding.read_logo",side_effect=AssertionError("No asset reads")):
            result=observe()
            self.assertEqual(result["status"],"matching")
            self.assertEqual(result["target"]["revision"],1)
            self.assertFalse(result["target"]["logo_present"])
            self.assertEqual(result["head"]["sha256"],later["sha256"])
            self.assertTrue(result["head"]["logo_present"])
            self.assertFalse(result["write_attempt_verified"])
            self.assertNotIn("PRIVATE_BRAND",json.dumps(result))
            self.assertNotIn(str(self.logo),json.dumps(result))
            self.assertEqual(observe({"sha256":"0"*64})["status"],"conflicting")
            self.assertEqual(observe({"revision":2,"sha256":later["sha256"]})["status"],"conflicting")
            self.assertEqual(observe({"revision":3})["status"],"absent")
            self.assertEqual(observe({"campaign_id":self.other})["status"],"absent")
            self.assertEqual(observe({"plan_sha256":"f"*64})["status"],"matching")
        self.assertEqual(db.read_bytes(),before)

    def test_desktop_branding_recovery_rejects_bad_scope_reference_and_corruption(self):
        import json
        from cliplard.desktop_branding_recovery import report
        with database(self.data) as conn:
            first=self.save(conn)
            self.save(conn,template_id=first["template_id"],expected_revision=1)
        ref={"campaign_id":self.cid,"template_id":first["template_id"],"revision":1,
             "sha256":first["sha256"],"plan_sha256":"a"*64}
        for changes in ({"campaign_id":"0"*32},{"template_id":"bad"},{"revision":True},
                        {"revision":0},{"revision":10001},{"sha256":"bad"},{"plan_sha256":None},{"extra":True}):
            with self.subTest(changes=changes),self.assertRaises(ValueError):
                report(self.data,json.dumps({**ref,**changes}),clock=lambda:20)
        with database(self.data) as conn:
            conn.execute("UPDATE branding_templates SET payload_json='{}' WHERE revision=2")
            conn.commit()
        with self.assertRaises(ValueError):
            report(self.data,json.dumps(ref),clock=lambda:20)
        missing=self.root/"missing-brand-recovery"
        with self.assertRaises((OSError,ValueError)):
            report(missing,json.dumps(ref),clock=lambda:20)
        self.assertFalse(missing.exists())

    def test_desktop_branding_recovery_cli(self):
        import json
        from unittest.mock import patch
        from contextlib import redirect_stdout
        from io import BytesIO,StringIO
        from cliplard.__main__ import main
        with database(self.data) as conn:
            saved=self.save(conn)
        ref={"campaign_id":self.cid,"template_id":saved["template_id"],"revision":1,
             "sha256":saved["sha256"],"plan_sha256":"a"*64}
        with patch("cliplard.__main__.sys.stdin") as stdin,redirect_stdout(StringIO()) as out:
            stdin.buffer=BytesIO(json.dumps(ref).encode())
            self.assertEqual(main(["--data-dir",str(self.data),"desktop-branding-recovery"]),0)
            result=json.loads(out.getvalue())
        self.assertEqual(result["status"],"matching")
        self.assertTrue(result["read_only"])
        self.assertFalse(result["revision_written"])
