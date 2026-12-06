import json
from pathlib import Path
import tempfile
import unittest

from cliplard.migrations import SCHEMA_VERSION
from cliplard.campaigns import create_campaign,set_paused
from cliplard.clip_candidates import generate_candidates,review_candidate,_row
from cliplard.eligibility import record_local_permission,revoke_local_permission
from cliplard.storage import database,register_candidate
from cliplard.caption_editor import open_editor,save,approve,approved_payload
from cliplard.transcription import Transcript,Segment,Word


class CaptionEditorTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root=Path(tmp.name).resolve()
        self.data=root/"db"
        self.source=root/"source.mp4"
        self.source.write_bytes(b"synthetic")
        self.clock=lambda:20
        with database(self.data) as conn:
            self.cid=create_campaign(conn,"Timeline").id
            set_paused(conn,self.cid,False)
            register_candidate(conn,self.source)
            conn.execute("INSERT INTO campaign_candidates VALUES (?,?)",(self.cid,str(self.source)))
            record_local_permission(conn,self.cid,self.source,"Synthetic",now=10)
            sha=conn.execute("SELECT sha256 FROM local_permissions").fetchone()[0]
            t=Transcript("en",6000,(Segment(1000,5000,"Example words.",(Word(1000,2000,"Example"),Word(2000,5000,"words."))),))
            conn.execute("INSERT INTO transcripts VALUES (?,?,?,?,?,?,?,?,?,?)",
                ("t",self.cid,str(self.source),sha,"fixture-test","test",0,6000,11,json.dumps(t.to_dict())))
        with database(self.data) as conn:
            self.candidate=generate_candidates(conn,self.cid,"t",clock=lambda:12,
                min_ms=1000,max_ms=6000,target_ms=4000)[0]["id"]
        with database(self.data) as conn:
            review_candidate(conn,self.cid,self.candidate,"approved",clock=lambda:13)


    def open(self,conn,mode="segments"):
        return open_editor(conn,self.cid,self.candidate,mode=mode,clock=self.clock)

    def save(self,conn,session,cues=None):
        return save(conn,self.cid,self.candidate,session["cues"] if cues is None else cues,
                    mode=session["mode"],expected_revision=session["revision"],
                    expected_base_sha256=session["base_sha256"],clock=self.clock)

    def approve(self,conn,revision,confirmed=True):
        return approve(conn,self.cid,self.candidate,revision["revision"],revision["sha256"],
                       confirmed=confirmed,clock=self.clock)

    def compile(self,conn,revision):
        return approved_payload(conn,self.cid,self.candidate,revision["revision"],
                                revision["sha256"],style="outline",clock=self.clock)

    def test_word_and_segment_initialization(self):
        with database(self.data) as conn:
            self.assertEqual(self.open(conn)["cues"],[{"start_ms":0,"end_ms":4000,"text":"Example words."}])
            self.assertEqual(self.open(conn,"words")["cues"],
                             [{"start_ms":0,"end_ms":1000,"text":"Example"},
                              {"start_ms":1000,"end_ms":4000,"text":"words."}])

    def test_persist_correction_and_explicit_approval(self):
        with database(self.data) as conn:
            before=conn.execute("SELECT payload_json FROM transcripts").fetchone()[0]
            first=self.save(conn,self.open(conn),[{"start_ms":0,"end_ms":3000,"text":"Corrected."}])
            self.assertFalse(first["approved"])
            with self.assertRaises(ValueError):
                self.compile(conn,first)
            with self.assertRaises(ValueError):
                self.approve(conn,first,False)
            self.approve(conn,first)
            self.assertIn(b"Corrected.",self.compile(conn,first))
            self.assertEqual(before,conn.execute("SELECT payload_json FROM transcripts").fetchone()[0])
        with database(self.data) as conn:
            self.assertTrue(self.open(conn)["approved"])
            self.assertEqual(self.open(conn)["revision"],1)

    def test_timing_and_text_validation(self):
        with database(self.data) as conn:
            s=self.open(conn)
            a={"start_ms":0,"end_ms":2000,"text":"First"}
            for bad in ([],[a,{**a,"start_ms":1000}], [{**a,"end_ms":4001}],
                        [{**a,"start_ms":True}],[{**a,"text":"bad\nline"}],
                        [{**a,"text":" "}],[{**a,"text":"a"*501}]):
                with self.subTest(bad=bad),self.assertRaises(ValueError):
                    self.save(conn,s,bad)
            self.assertEqual(self.open(conn)["revision"],0)

    def test_new_revision_blocks_old_approved_payload_and_stale_save(self):
        with database(self.data) as conn:
            s=self.open(conn)
            first=self.save(conn,s)
            self.approve(conn,first)
            second=self.save(conn,self.open(conn))
            self.assertEqual(second["revision"],2)
            with self.assertRaises(ValueError):
                self.compile(conn,first)
            with self.assertRaises(ValueError):
                self.approve(conn,first)
            with self.assertRaises(ValueError):
                self.save(conn,s)
            self.assertFalse(self.open(conn)["approved"])

    def test_safe_ass_compilation(self):
        with database(self.data) as conn:
            first=self.save(conn,self.open(conn),[{"start_ms":0,"end_ms":3000,"text":r"{\pos(1,1)} hello"}])
            self.approve(conn,first)
            payload=self.compile(conn,first)
            self.assertNotIn(b"{\\pos",payload)
            self.assertIn(b"hello",payload)

    def test_review_and_permission_invalidate_revision(self):
        with database(self.data) as conn:
            first=self.save(conn,self.open(conn))
            self.approve(conn,first)
            review_candidate(conn,self.cid,self.candidate,"approved",clock=lambda:21)
            conn.commit()
            self.clock=lambda:22
            self.assertEqual(self.open(conn)["status"],"stale")
            with self.assertRaises(ValueError):
                self.compile(conn,first)
            revoke_local_permission(conn,self.cid,self.source)
            conn.commit()
            with self.assertRaises(ValueError):
                self.open(conn)

    def test_tampered_payload_fails_closed(self):
        with database(self.data) as conn:
            first=self.save(conn,self.open(conn))
            self.approve(conn,first)
            conn.execute("UPDATE caption_revisions SET payload_json='{}'")
            conn.commit()
            with self.assertRaises(ValueError):
                self.compile(conn,first)
            with self.assertRaises(ValueError):
                self.open(conn)

    def test_schema24_upgrade(self):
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
            conn.execute("DROP TABLE export_caption_revisions")
            conn.execute("DROP TABLE caption_revisions")
            conn.execute("DROP TABLE IF EXISTS synthetic_learning_revisions")
            conn.execute("PRAGMA user_version=24")
        with database(self.data) as conn:
            self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0],SCHEMA_VERSION)
            self.assertEqual(self.open(conn)["revision"],0)

    def approved_fixture(self,conn):
        rev=self.save(conn,self.open(conn),[{"start_ms":0,"end_ms":3000,"text":"Corrected caption."}])
        self.approve(conn,rev)
        return rev

    def queue(self,conn,rev,profile="vertical-crop-outline-h264-aac-v1"):
        from cliplard.media_tasks import enqueue_render
        return enqueue_render(conn,self.cid,self.candidate,self.source.parent/"out.mp4",
            profile=profile,caption_revision=rev["revision"],caption_revision_sha256=rev["sha256"],clock=self.clock)

    def test_caption_queue_pins_and_rejects_unapproved_or_incompatible(self):
        from cliplard.media_tasks import request,claim_task
        from cliplard.resources import Resources,GIB
        with database(self.data) as conn:
            rev=self.save(conn,self.open(conn))
            with self.assertRaises(ValueError):
                self.queue(conn,rev)
            self.approve(conn,rev)
            with self.assertRaises(ValueError):
                self.queue(conn,rev,profile="source-h264-aac-v1")
            task=self.queue(conn,rev)
            self.assertEqual(self.queue(conn,rev),task)
            self.assertEqual(request(conn,task["id"])["caption_revision_sha256"],rev["sha256"])
            self.save(conn,self.open(conn))
            with self.assertRaises(ValueError):
                claim_task(conn,task["id"],Resources(30*GIB,8*GIB,10),clock=self.clock)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM media_slots").fetchone()[0],0)

    def render_fixture(self,conn,rev,*,during_burn=None):
        from unittest.mock import patch
        from cliplard.renderer import render_candidate
        from cliplard.media_tools import MediaInfo
        tool=self.source.parent/"tool.exe"
        tool.touch()
        def base(tool,snapshot,output,start,end,**kwargs):
            output.write_bytes(b"base")
        def burn(tool,base,output,payload,**kwargs):
            self.assertIn(b"Corrected caption.",payload)
            if during_burn:
                during_burn()
            output.write_bytes(b"captioned")
        with patch("cliplard.renderer.probe_snapshot",return_value=MediaInfo(6,1920,1080,25,True)), \
             patch("cliplard.renderer.validate_output",return_value=MediaInfo(4,1080,1920,25,True)), \
             patch("cliplard.renderer._render",side_effect=base), \
             patch("cliplard.renderer._burn_captions",side_effect=burn), \
             patch("cliplard.renderer._run",return_value=b""):
            return render_candidate(conn,self.cid,self.candidate,self.source.parent/"out.mp4",tool,tool,
                profile="vertical-crop-outline-h264-aac-v1",caption_revision=rev["revision"],
                caption_revision_sha256=rev["sha256"],clock=self.clock)

    def test_render_binds_revision_and_sidecar_uses_historical_cues(self):
        from cliplard.clip_library import verify_clip
        from cliplard.captions import export_srt
        with database(self.data) as conn:
            rev=self.approved_fixture(conn)
            result=self.render_fixture(conn,rev)
            clip=result["clip_id"]
            self.assertEqual(conn.execute("SELECT candidate_id,revision,revision_sha256 FROM export_caption_revisions WHERE clip_id=?",(clip,)).fetchone(),
                             (self.candidate,rev["revision"],rev["sha256"]))
            self.save(conn,self.open(conn))
            self.assertTrue(verify_clip(conn,self.cid,clip,clock=self.clock)["local_processing_eligible"])
            path=self.source.parent/"captions.srt"
            export_srt(conn,self.cid,clip,path,clock=self.clock)
            self.assertIn(b"Corrected caption.",path.read_bytes())
            conn.execute("UPDATE caption_revisions SET payload_json='{}' WHERE revision=1")
            conn.commit()
            self.assertFalse(verify_clip(conn,self.cid,clip,clock=self.clock)["local_processing_eligible"])

    def test_edit_during_burn_blocks_export(self):
        with database(self.data) as conn:
            rev=self.approved_fixture(conn)
            def change():
                with database(self.data) as other:
                    self.save(other,self.open(other))
            with self.assertRaises(ValueError):
                self.render_fixture(conn,rev,during_burn=change)
            self.assertFalse((self.source.parent/"out.mp4").exists())
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM rendered_clips").fetchone()[0],0)

    def test_schema25_upgrade(self):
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
            conn.execute("DROP TABLE export_caption_revisions")
            conn.execute("DROP TABLE IF EXISTS synthetic_learning_revisions")
            conn.execute("PRAGMA user_version=25")
        with database(self.data) as conn:
            self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0],SCHEMA_VERSION)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM export_caption_revisions").fetchone()[0],0)

    def composition_inputs(self,conn,*,start=2000,end=4000,cues=None):
        from cliplard.timeline_editor import open_editor as open_timeline,save_edit
        session=open_timeline(conn,self.cid,self.candidate,clock=self.clock)
        timeline=save_edit(conn,self.cid,self.candidate,{**session["decision"],"start_ms":start,"end_ms":end},
                           expected_revision=session["revision"],expected_base_sha256=session["base_sha256"],clock=self.clock)
        caption=self.save(conn,self.open(conn),cues if cues is not None else [
            {"start_ms":0,"end_ms":1000,"text":"Before"},
            {"start_ms":1000,"end_ms":3000,"text":"PRIVATE_CAPTION"},
            {"start_ms":3000,"end_ms":4000,"text":"After"}])
        self.approve(conn,caption)
        return {"revision":timeline["revision"],"revision_sha256":timeline["revision_sha256"],
                "profile":"vertical-crop-outline-h264-aac-v1",
                "caption_revision":caption["revision"],"caption_sha256":caption["sha256"]}

    def composition(self,conn,options,**changes):
        from cliplard.composition_preflight import preview
        return preview(conn,self.cid,self.candidate,clock=self.clock,**{**options,**changes})

    def test_composition_rebases_whole_cues_without_export(self):
        from unittest.mock import patch
        with database(self.data) as conn:
            options=self.composition_inputs(conn)
            changes=conn.total_changes
            with patch("subprocess.Popen",side_effect=AssertionError("no native execution")):
                result=self.composition(conn,options)
                self.assertEqual(result,self.composition(conn,options))
            self.assertEqual(result["caption_timing"],[{"start_ms":0,"end_ms":2000}])
            self.assertEqual(result["excluded_cue_count"],2)
            self.assertEqual(result["included_cue_count"],1)
            self.assertNotIn("PRIVATE_CAPTION",json.dumps(result))
            self.assertFalse(result["launch_authorized"])
            self.assertEqual(conn.total_changes,changes)
            for table in ("rendered_clips","media_slots","media_tasks"):
                self.assertEqual(conn.execute("SELECT COUNT(*) FROM "+table).fetchone()[0],0)

    def test_composition_rejects_partial_or_rounded_away_cues(self):
        with database(self.data) as conn:
            options=self.composition_inputs(conn,start=2500)
            with self.assertRaisesRegex(ValueError,"intersects"):
                self.composition(conn,options)
            options=self.composition_inputs(conn,cues=[{"start_ms":1001,"end_ms":1009,"text":"Short"}])
            with self.assertRaisesRegex(ValueError,"too short"):
                self.composition(conn,options)

    def test_composition_branding_and_stale_assets(self):
        import struct,zlib
        from cliplard.branding import save as save_brand
        def png(color):
            def chunk(kind,data):
                return struct.pack(">I",len(data))+kind+data+struct.pack(">I",zlib.crc32(kind+data)&0xffffffff)
            return (b"\x89PNG\r\n\x1a\n"+chunk(b"IHDR",struct.pack(">IIBBBBB",1,1,8,2,0,0,0))
                    +chunk(b"IDAT",zlib.compress(b"\0"+color))+chunk(b"IEND",b""))
        logo=self.source.parent/"private-logo.png"
        logo.write_bytes(png(b"\xff\0\0"))
        with database(self.data) as conn:
            options=self.composition_inputs(conn)
            brand=save_brand(conn,self.cid,name="Local",font="sans",color="#FFFFFF",caption_style="outline",
                             logo_path=logo,logo_confirmed=True,clock=self.clock)
            ref={"template_id":brand["template_id"],"template_revision":brand["revision"],"template_sha256":brand["sha256"]}
            result=self.composition(conn,options,**ref)
            self.assertIsNotNone(result["branding"]["logo_sha256"])
            self.assertNotIn(str(logo),json.dumps(result))
            self.assertNotEqual(result["review_sha256"],self.composition(conn,options)["review_sha256"])
            with self.assertRaises(ValueError):
                self.composition(conn,options,**ref,profile="vertical-pad-box-h264-aac-v1")
            logo.write_bytes(png(b"\0\0\xff"))
            with self.assertRaises(ValueError):
                self.composition(conn,options,**ref)

    def test_composition_rejects_stale_caption_and_revocation(self):
        with database(self.data) as conn:
            options=self.composition_inputs(conn)
            new=self.save(conn,self.open(conn))
            with self.assertRaises(ValueError):
                self.composition(conn,options)
            self.approve(conn,new)
            current={**options,"caption_revision":new["revision"],"caption_sha256":new["sha256"]}
            revoke_local_permission(conn,self.cid,self.source)
            conn.commit()
            with self.assertRaises(ValueError):
                self.composition(conn,current)

    def test_desktop_composition_review_summary_only(self):
        from cliplard.desktop_clip_review import report
        with database(self.data) as conn:
            options=self.composition_inputs(conn)
        req={"mode":"composition","campaign_id":self.cid,"target_id":self.candidate,
             "options":{**options,"template_id":None,"template_revision":None,"template_sha256":None}}
        result=report(self.data,json.dumps(req),clock=self.clock)
        self.assertEqual(result["summary"]["included_cue_count"],1)
        self.assertNotIn("PRIVATE_CAPTION",json.dumps(result))
        self.assertNotIn("caption_timing",result["summary"])
        self.assertFalse(result["rendering_enabled"])

    def test_desktop_caption_prepare_save_and_separate_approval(self):
        from cliplard.desktop_caption_editor import report
        from unittest.mock import patch
        req={"mode":"open","campaign_id":self.cid,"candidate_id":self.candidate,"caption_mode":"words"}
        def call(r,now=20):
            return report(self.data,json.dumps(r),clock=lambda:now)
        db=self.data/"cliplard.sqlite3"
        before=db.read_bytes()
        opened=call(req)
        self.assertEqual(opened["status"],"new")
        self.assertEqual(len(opened["cues"]),2)
        self.assertIsNone(opened["head"])
        cues=[{"start_ms":0,"end_ms":3000,"text":"Corrected café."}]
        prep={**req,"mode":"prepare","expected_revision":0,"expected_head_sha256":None,
              "expected_base_sha256":opened["base_sha256"],"expected_approved_at":None,"cues":cues}
        planned=call(prep)["plan"]
        self.assertEqual(len(planned["preview"]["styles"]),4)
        self.assertTrue(all(s["status"]=="compiled" for s in planned["preview"]["styles"]))
        self.assertEqual(db.read_bytes(),before)
        save_req={**prep,"mode":"save","confirmed":True,"plan_sha256":planned["plan_sha256"]}
        for change in ({"confirmed":False},{"plan_sha256":"0"*64},{"cues":[{**cues[0],"text":"Changed"}]}):
            with self.assertRaises(ValueError):
                call({**save_req,**change})
        with patch("cliplard.desktop_caption_editor.MAX_RESPONSE",1):
            with self.assertRaises(ValueError):
                call(save_req)
        self.assertEqual(db.read_bytes(),before)
        saved=call(save_req)
        self.assertEqual(saved["head"]["sha256"],planned["payload_sha256"])
        self.assertIsNone(saved["head"]["approved_at"])
        self.assertEqual(saved["cues"],cues)
        self.assertTrue(saved["revision_written"])
        self.assertFalse(saved["style_saved"])
        self.assertFalse(saved["approval_written"])
        self.assertFalse(saved["media_rendered"])
        with self.assertRaises(ValueError):
            call(save_req)
        approve_req={k:v for k,v in prep.items() if k not in ("caption_mode","cues")}
        approve_req.update(mode="approve",confirmed=True,expected_revision=1,expected_head_sha256=saved["head"]["sha256"])
        after=db.read_bytes()
        with patch("cliplard.desktop_caption_editor.MAX_RESPONSE",1):
            with self.assertRaises(ValueError):
                call(approve_req,21)
        self.assertEqual(db.read_bytes(),after)
        approved=call(approve_req,21)
        self.assertTrue(approved["approval_written"])
        self.assertFalse(approved["revision_written"])
        self.assertEqual(approved["head"]["approved_at"],21)
        self.assertEqual(approved["head"]["sha256"],saved["head"]["sha256"])
        self.assertFalse(approved["publishing_enabled"])
        with self.assertRaises(ValueError):
            call(approve_req,22)
        with database(self.data) as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM caption_revisions").fetchone()[0],1)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM rendered_clips").fetchone()[0],0)
        self.assertEqual(self.source.read_bytes(),b"synthetic")

    def test_desktop_caption_bounds_style_diagnostics_and_stale_approval(self):
        from cliplard.desktop_caption_editor import report
        req={"mode":"open","campaign_id":self.cid,"candidate_id":self.candidate,"caption_mode":"segments"}
        opened=report(self.data,json.dumps(req),clock=self.clock)
        prep={**req,"mode":"prepare","expected_revision":0,"expected_head_sha256":None,
              "expected_base_sha256":opened["base_sha256"],"expected_approved_at":None,
              "cues":[{"start_ms":0,"end_ms":5,"text":"Short"},{"start_ms":10,"end_ms":3000,"text":"x"*500}]}
        plan=report(self.data,json.dumps(prep),clock=self.clock)["plan"]
        self.assertEqual(plan["preview"]["ass_rounding_dropped_cues"],1)
        self.assertTrue(all(s["status"]=="unavailable" for s in plan["preview"]["styles"]))
        for cues in ([],[{"start_ms":0,"end_ms":4001,"text":"Too far"}],
                     [{"start_ms":0,"end_ms":10,"text":"bad\nline"}],
                     [{"start_ms":i,"end_ms":i+1,"text":"x"} for i in range(101)]):
            with self.assertRaises(ValueError):
                report(self.data,json.dumps({**prep,"cues":cues}),clock=self.clock)
        with database(self.data) as conn:
            saved=self.save(conn,self.open(conn))
            review_candidate(conn,self.cid,self.candidate,"approved",clock=lambda:21)
            conn.commit()
        stale=report(self.data,json.dumps(req),clock=lambda:22)
        self.assertEqual(stale["status"],"stale")
        self.assertEqual(stale["head"]["sha256"],saved["sha256"])
        approve_req={"mode":"approve","campaign_id":self.cid,"candidate_id":self.candidate,
                     "expected_revision":1,"expected_head_sha256":saved["sha256"],
                     "expected_base_sha256":stale["base_sha256"],"expected_approved_at":None,"confirmed":True}
        with self.assertRaises(ValueError):
            report(self.data,json.dumps(approve_req),clock=lambda:22)
        with database(self.data) as conn:
            revoke_local_permission(conn,self.cid,self.source)
        with self.assertRaises(ValueError):
            report(self.data,json.dumps(req),clock=lambda:22)

    def test_desktop_caption_cli_and_missing_database(self):
        from cliplard.__main__ import main
        from cliplard.desktop_caption_editor import report
        from unittest.mock import patch
        from contextlib import redirect_stdout
        from io import BytesIO,StringIO
        req={"mode":"open","campaign_id":self.cid,"candidate_id":self.candidate,"caption_mode":"segments"}
        with patch("cliplard.__main__.sys.stdin") as stdin,redirect_stdout(StringIO()) as out:
            stdin.buffer=BytesIO(json.dumps(req).encode())
            self.assertEqual(main(["--data-dir",str(self.data),"desktop-caption-editor"]),0)
        self.assertTrue(json.loads(out.getvalue())["read_only"])
        missing=self.data.parent/"missing-caption"
        with self.assertRaises(OSError):
            report(missing,json.dumps(req),clock=self.clock)
        self.assertFalse(missing.exists())

    def test_desktop_caption_recovery_historical_after_revocation(self):
        from cliplard.desktop_caption_recovery import report
        from unittest.mock import patch
        with database(self.data) as conn:
            first=self.save(conn,self.open(conn),[{"start_ms":0,"end_ms":1000,"text":"PRIVATE_CAPTION"}])
            ref={"campaign_id":self.cid,"candidate_id":self.candidate,"operation":"save",
                 "revision":first["revision"],"sha256":first["sha256"],"base_sha256":first["base_sha256"],
                 "plan_sha256":"a"*64}
            self.assertEqual(report(self.data,json.dumps(ref),clock=self.clock)["approval_status"],"recorded_unapproved")
            self.approve(conn,first)
            second=self.save(conn,self.open(conn))
            revoke_local_permission(conn,self.cid,self.source)
            conn.commit()
        self.source.unlink()
        db=self.data/"cliplard.sqlite3"
        before=db.read_bytes()
        with patch("cliplard.caption_editor._base",side_effect=AssertionError("eligibility must not be checked")):
            result=report(self.data,json.dumps(ref),clock=self.clock)
            self.assertEqual(result["status"],"matching")
            self.assertEqual(result["approval_status"],"recorded_approved")
            self.assertEqual(result["head"]["revision"],second["revision"])
            self.assertEqual(result["target"]["revision"],first["revision"])
            self.assertFalse(result["write_attempt_verified"])
            self.assertFalse(result["current_eligibility_checked"])
            self.assertNotIn("PRIVATE_CAPTION",json.dumps(result))
            approval={**ref,"operation":"approve","plan_sha256":None}
            self.assertEqual(report(self.data,json.dumps(approval),clock=self.clock)["approval_status"],"recorded_approved")
            wrong=report(self.data,json.dumps({**ref,"sha256":"0"*64}),clock=self.clock)
            self.assertEqual((wrong["status"],wrong["approval_status"]),("conflicting","unknown"))
            missing=report(self.data,json.dumps({**ref,"revision":3}),clock=self.clock)
            self.assertEqual((missing["status"],missing["approval_status"]),("absent","unknown"))
            self.assertFalse(missing["absence_proves_failure"])
        self.assertEqual(db.read_bytes(),before)

    def test_desktop_caption_recovery_scope_and_integrity(self):
        from cliplard.desktop_caption_recovery import report
        from cliplard.__main__ import main
        from unittest.mock import patch
        from contextlib import redirect_stdout
        from io import BytesIO,StringIO
        with database(self.data) as conn:
            rev=self.save(conn,self.open(conn))
        ref={"campaign_id":self.cid,"candidate_id":self.candidate,"operation":"approve",
             "revision":rev["revision"],"sha256":rev["sha256"],"base_sha256":rev["base_sha256"],"plan_sha256":None}
        for changes in ({"campaign_id":"0"*32},{"revision":True},{"operation":"save"},
                        {"plan_sha256":"a"*64},{"extra":True},{"base_sha256":"bad"}):
            with self.subTest(changes=changes),self.assertRaises(ValueError):
                report(self.data,json.dumps({**ref,**changes}),clock=self.clock)
        with patch("cliplard.__main__.sys.stdin") as stdin,redirect_stdout(StringIO()) as out:
            stdin.buffer=BytesIO(json.dumps(ref).encode())
            self.assertEqual(main(["--data-dir",str(self.data),"desktop-caption-recovery"]),0)
            self.assertEqual(json.loads(out.getvalue())["status"],"matching")
        with database(self.data) as conn:
            conn.execute("UPDATE caption_revisions SET payload_json='{}'")
            conn.commit()
        with self.assertRaises(ValueError):
            report(self.data,json.dumps(ref),clock=self.clock)
        missing=self.data.parent/"missing-recovery"
        with self.assertRaises((OSError,ValueError)):
            report(missing,json.dumps(ref),clock=self.clock)
        self.assertFalse(missing.exists())

    def test_desktop_caption_recovery_accepts_larger_legacy_head(self):
        from cliplard.desktop_caption_recovery import report
        with database(self.data) as conn:
            first=self.save(conn,self.open(conn))
            many=[{"start_ms":i*10,"end_ms":i*10+10,"text":"x"} for i in range(101)]
            second=self.save(conn,self.open(conn),many)
        ref={"campaign_id":self.cid,"candidate_id":self.candidate,"operation":"save",
             "revision":first["revision"],"sha256":first["sha256"],"base_sha256":first["base_sha256"],"plan_sha256":"a"*64}
        result=report(self.data,json.dumps(ref),clock=self.clock)
        self.assertEqual(result["status"],"matching")
        self.assertEqual(result["head"]["sha256"],second["sha256"])

    def test_desktop_caption_srt_golden_unicode_and_composition_handoff(self):
        from cliplard.desktop_caption_editor import report as editor_report
        from cliplard.desktop_clip_review import report as clip_report
        from cliplard.timeline_editor import open_editor as open_timeline,save_edit
        from cliplard.captions import Cue,encode_srt
        from unittest.mock import patch
        import hashlib
        special=(Cue(1001,61002," \u00a0A\u2003<word> {x} 😀\u202f "),)
        golden="1\n00:00:01,001 --> 00:01:01,002\nA ＜word＞ ｛x｝ 😀\n\n".encode("utf-8")
        self.assertEqual(encode_srt(special,duration_ms=62000),golden)
        with database(self.data) as conn:
            timeline=open_timeline(conn,self.cid,self.candidate,clock=self.clock)
            saved_timeline=save_edit(conn,self.cid,self.candidate,
                {**timeline["decision"],"start_ms":2000,"end_ms":4000},
                expected_revision=timeline["revision"],expected_base_sha256=timeline["base_sha256"],clock=self.clock)
        req={"mode":"open","campaign_id":self.cid,"candidate_id":self.candidate,"caption_mode":"segments"}
        def edit(r):
            return editor_report(self.data,json.dumps(r),clock=self.clock)
        opened=edit(req)
        cues=[{"start_ms":0,"end_ms":1000,"text":"Before"},
              {"start_ms":1000,"end_ms":3000,"text":"PRIVATE_CAPTION"},
              {"start_ms":3000,"end_ms":4000,"text":"After"}]
        prepare={**req,"mode":"prepare","expected_revision":0,"expected_head_sha256":None,
                 "expected_base_sha256":opened["base_sha256"],"expected_approved_at":None,"cues":cues}
        plan=edit(prepare)["plan"]
        expected=("1\n00:00:00,000 --> 00:00:01,000\nBefore\n\n"
                  "2\n00:00:01,000 --> 00:00:03,000\nPRIVATE_CAPTION\n\n"
                  "3\n00:00:03,000 --> 00:00:04,000\nAfter\n\n").encode()
        self.assertEqual(plan["preview"]["srt_sha256"],hashlib.sha256(expected).hexdigest())
        self.assertEqual(plan["preview"]["srt_bytes"],len(expected))
        saved=edit({**prepare,"mode":"save","confirmed":True,"plan_sha256":plan["plan_sha256"]})
        options={"revision":saved_timeline["revision"],"revision_sha256":saved_timeline["revision_sha256"],
                 "profile":"vertical-crop-outline-h264-aac-v1","caption_revision":saved["head"]["revision"],
                 "caption_sha256":saved["head"]["sha256"],"template_id":None,"template_revision":None,"template_sha256":None}
        review={"mode":"composition","campaign_id":self.cid,"target_id":self.candidate,"options":options}
        def inspect():
            return clip_report(self.data,json.dumps(review),clock=self.clock)
        with self.assertRaises(ValueError):
            inspect()
        approval={k:v for k,v in prepare.items() if k not in ("caption_mode","cues")}
        edit({**approval,"mode":"approve","expected_revision":saved["head"]["revision"],
              "expected_head_sha256":saved["head"]["sha256"],"confirmed":True})
        db=self.data/"cliplard.sqlite3"
        before=db.read_bytes()
        with patch("subprocess.Popen",side_effect=AssertionError("native execution not permitted")):
            result=inspect()
        self.assertEqual(result["summary"]["included_cue_count"],1)
        self.assertEqual(result["summary"]["excluded_cue_count"],2)
        self.assertNotIn("PRIVATE_CAPTION",json.dumps(result))
        self.assertFalse(result["rendering_enabled"])
        self.assertEqual(db.read_bytes(),before)
        with database(self.data) as conn:
            self.save(conn,self.open(conn))
        with self.assertRaises(ValueError):
            inspect()

    def test_desktop_branding_editor_composition_exact_current_handoff(self):
        import hashlib
        from unittest.mock import patch
        from cliplard.desktop_branding_editor import report as brand_report
        from cliplard.desktop_clip_review import report as clip_report
        from cliplard.timeline_editor import open_editor as open_timeline,save_edit
        from cliplard.caption_styles import encode_ass
        from cliplard.captions import Cue
        with database(self.data) as conn:
            timeline=open_timeline(conn,self.cid,self.candidate,clock=self.clock)
            saved_timeline=save_edit(conn,self.cid,self.candidate,
                {**timeline["decision"],"start_ms":2000,"end_ms":4000},
                expected_revision=timeline["revision"],expected_base_sha256=timeline["base_sha256"],clock=self.clock)
            caption=self.save(conn,self.open(conn),[{"start_ms":1000,"end_ms":3000,"text":"PRIVATE_CAPTION"}])
            self.approve(conn,caption)
        req={"mode":"prepare","campaign_id":self.cid,"template_id":"a"*32,
             "expected_revision":0,"expected_head_sha256":None,"name":"PRIVATE_BRAND",
             "font":"mono","color":"#12AB34","caption_style":"outline"}
        def edit(r):
            return brand_report(self.data,json.dumps(r),clock=self.clock)
        def save_brand(r):
            p=edit(r)["plan"]
            return edit({**r,"mode":"save","confirmed":True,"plan_sha256":p["plan_sha256"]})["head"]
        head=save_brand(req)
        options={"revision":saved_timeline["revision"],"revision_sha256":saved_timeline["revision_sha256"],
                 "profile":"vertical-crop-outline-h264-aac-v1","caption_revision":caption["revision"],
                 "caption_sha256":caption["sha256"],"template_id":head["template_id"],
                 "template_revision":head["revision"],"template_sha256":head["sha256"]}
        review={"mode":"composition","campaign_id":self.cid,"target_id":self.candidate,"options":options}
        def inspect(opts):
            return clip_report(self.data,json.dumps({**review,"options":opts}),clock=self.clock)
        db=self.data/"cliplard.sqlite3"
        before=db.read_bytes()
        with patch("subprocess.Popen",side_effect=AssertionError("No native execution")),patch("cliplard.branding.read_logo",side_effect=AssertionError("No logo reads")):
            result=inspect(options)
            self.assertTrue(result["summary"]["branding_checked"])
            self.assertEqual(result["summary"]["included_cue_count"],1)
            plain=encode_ass((Cue(0,2000,"PRIVATE_CAPTION"),),duration_ms=2000,style="outline")
            lines=plain.decode("utf-8").splitlines(keepends=True)
            for i,line in enumerate(lines):
                if line.startswith("Style: Default,"):
                    fields=line.rstrip("\n").split(",")
                    fields[1]="DejaVu Sans Mono"
                    fields[3]=fields[4]="&H0034AB12"
                    lines[i]=",".join(fields)+"\n"
                    break
            # Independently derive the expected trusted style substitution while
            # preserving the encoder's existing line ending.
            expected="".join(lines).encode("utf-8")
            self.assertEqual(result["summary"]["caption_payload_sha256"],hashlib.sha256(expected).hexdigest())
            self.assertIn("branding_render_integration_pending",result["notes"])
            self.assertFalse(result["native_render_verified"])
            self.assertFalse(result["rendering_enabled"])
            self.assertNotIn("PRIVATE_CAPTION",json.dumps(result))
            self.assertNotIn("PRIVATE_BRAND",json.dumps(result))
            with self.assertRaises(ValueError):
                inspect({**options,"template_sha256":"0"*64})
        self.assertEqual(db.read_bytes(),before)
        changed=save_brand({**req,"expected_revision":1,"expected_head_sha256":head["sha256"],"caption_style":"box"})
        with self.assertRaises(ValueError):
            inspect(options)
        with self.assertRaisesRegex(ValueError,"style and profile mismatch"):
            inspect({**options,"template_revision":changed["revision"],"template_sha256":changed["sha256"]})

    def test_caption_journal_observation_owns_no_transaction_and_checks_approval_drift(self):
        from cliplard.desktop_caption_recovery import observe_locked,report
        from unittest.mock import patch
        with database(self.data) as conn:
            first=self.save(conn,self.open(conn),[{"start_ms":0,"end_ms":1000,"text":"PRIVATE_FIXTURE"}])
            ref={"campaign_id":self.cid,"candidate_id":self.candidate,"operation":"save",
                 "revision":first["revision"],"sha256":first["sha256"],"base_sha256":first["base_sha256"],
                 "plan_sha256":"a"*64}
            self.approve(conn,first)
            self.save(conn,self.open(conn))
            revoke_local_permission(conn,self.cid,self.source)
            conn.commit()
            self.source.unlink()
            expected=report(self.data,json.dumps(ref),clock=self.clock)
            with self.assertRaisesRegex(ValueError,"active transaction"):
                observe_locked(conn,ref,20)
            with patch("cliplard.caption_editor._base",side_effect=AssertionError("no eligibility")):
                conn.execute("BEGIN IMMEDIATE")
                result=observe_locked(conn,ref,20)
                self.assertEqual(result,expected)
                self.assertNotIn("PRIVATE_FIXTURE",json.dumps(result))
                self.assertEqual(result["approval_status"],"recorded_approved")
                self.assertEqual(observe_locked(conn,{**ref,"revision":3},20)["status"],"absent")
                self.assertEqual(observe_locked(conn,{**ref,"sha256":"0"*64},20)["approval_status"],"unknown")
                for invalid in (19,True,-1):
                    with self.assertRaises(ValueError):
                        observe_locked(conn,ref,invalid)
                    self.assertTrue(conn.in_transaction)
                conn.execute("UPDATE caption_revisions SET approved_at=21 WHERE candidate_id=? AND revision=1",(self.candidate,))
                with self.assertRaises(ValueError):
                    observe_locked(conn,ref,20)
                with self.assertRaisesRegex(ValueError,"Inconsistent recorded caption head"):
                    observe_locked(conn,ref,21)
                conn.execute("UPDATE caption_revisions SET approved_at=NULL WHERE candidate_id=? AND revision=1",(self.candidate,))
                self.assertEqual(observe_locked(conn,ref,20)["approval_status"],"recorded_unapproved")
                self.assertTrue(conn.in_transaction)
                conn.rollback()
            self.assertEqual(report(self.data,json.dumps(ref),clock=self.clock),expected)

    def test_staged_six_kind_caption_review_and_ordinary_writer_exclusion(self):
        from cliplard import local_write_recovery as journal
        from unittest.mock import patch
        from contextlib import nullcontext
        from cliplard.desktop_caption_editor import report
        with database(self.data) as conn:
            first=self.save(conn,self.open(conn))
            reference={"campaign_id":self.cid,"candidate_id":self.candidate,"operation":"approve",
                       "revision":first["revision"],"sha256":first["sha256"],
                       "base_sha256":first["base_sha256"],"plan_sha256":None}
            confirmed={"mode":"approve","campaign_id":self.cid,"candidate_id":self.candidate,
                       "expected_revision":first["revision"],"expected_head_sha256":first["sha256"],
                       "expected_base_sha256":first["base_sha256"],"expected_approved_at":None,
                       "confirmed":True}
            def admit():
                with conn:
                    conn.execute("BEGIN IMMEDIATE")
                    return journal._admit_locked(conn,"caption",reference,
                        expected_generation=journal.read_locked(conn,six_kind=True)["caption"]["generation"],
                        admitted_at=20,six_kind=True)
            def ack(review,now=20):
                return journal.acknowledge_intent(conn,"caption",generation=review["generation"],
                    reviewed_at=review["observation"]["observed_at"],review_sha256=review["review_sha256"],
                    confirmed=True,now=now,six_kind=True)
            admit()
            with self.assertRaisesRegex(ValueError,"slot unavailable"):
                self.approve(conn,first)
            with self.assertRaisesRegex(ValueError,"slot unavailable"):
                self.save(conn,self.open(conn))
            with patch("cliplard.publication_inspection.confirmed_write_database",return_value=nullcontext(conn)):
                with self.assertRaisesRegex(ValueError,"slot unavailable"):
                    report(self.data,json.dumps(confirmed),clock=self.clock)
            unapproved=journal.review_intent(conn,"caption",now=20,six_kind=True)
            self.assertEqual(unapproved["observation"]["approval_status"],"recorded_unapproved")
            self.assertFalse(unapproved["observation"]["write_attempt_verified"])
            self.assertFalse(ack(unapproved)["retry_authorized"])
            self.approve(conn,first)
            admit()
            approved=journal.review_intent(conn,"caption",now=20,six_kind=True)
            self.assertEqual(approved["observation"]["approval_status"],"recorded_approved")
            with conn:
                conn.execute("UPDATE caption_revisions SET approved_at=21 WHERE candidate_id=? AND revision=1",(self.candidate,))
            with self.assertRaisesRegex(ValueError,"observation changed"):
                ack(approved,21)
            fresh=journal.review_intent(conn,"caption",now=21,six_kind=True)
            self.assertTrue(ack(fresh,21)["acknowledged"])
            self.assertEqual(journal.inspect(conn,six_kind=True)["caption"]["phase"],"idle")
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM caption_revisions").fetchone()[0],1)

    def test_fenced_caption_body_reference_rollback_and_receipt(self):
        from cliplard import desktop_caption_editor as editor,local_write_recovery as journal
        from unittest.mock import patch
        request={"mode":"open","campaign_id":self.cid,"candidate_id":self.candidate,"caption_mode":"segments"}
        opened=editor.report(self.data,json.dumps(request),clock=self.clock)
        prepared={**request,"mode":"prepare","expected_revision":0,"expected_head_sha256":None,
                  "expected_approved_at":None,"expected_base_sha256":opened["base_sha256"],"cues":opened["cues"]}
        plan=editor.report(self.data,json.dumps(prepared),clock=self.clock)["plan"]
        request=editor._request(json.dumps({**prepared,"mode":"save","confirmed":True,"plan_sha256":plan["plan_sha256"]}))
        with database(self.data) as conn:
            with self.assertRaisesRegex(ValueError,"active transaction"):
                editor._write_reference(conn,request,20)
            with conn:
                conn.execute("BEGIN IMMEDIATE")
                reference=editor._write_reference(conn,request,20)
                self.assertEqual(reference["sha256"],plan["payload_sha256"])
                self.assertEqual(reference["revision"],1)
                self.assertEqual(conn.execute("SELECT COUNT(*) FROM caption_revisions").fetchone()[0],0)
            def admit(ref):
                return journal.admit(conn,"caption",ref,expected_generation=journal.inspect(conn)["caption"]["generation"],admitted_at=20)
            def fence(record):
                return journal.fenced_database_write(conn,"caption",record["reference"],
                    generation=record["generation"],admitted_at=20)
            def clear():
                review=journal.review_intent(conn,"caption",now=20)
                journal.acknowledge_intent(conn,"caption",generation=review["generation"],reviewed_at=20,
                    review_sha256=review["review_sha256"],confirmed=True,now=20)
            wrong=admit({**reference,"sha256":"0"*64})
            with self.assertRaisesRegex(ValueError,"admission reference changed"):
                with fence(wrong):
                    editor._report_locked(conn,request,20,expected_reference=wrong["reference"])
            self.assertEqual(journal.inspect(conn)["caption"]["phase"],"spent")
            clear()
            record=admit(reference)
            with patch.object(editor,"MAX_RESPONSE",1):
                with self.assertRaisesRegex(ValueError,"response too large"):
                    with fence(record):
                        editor._report_locked(conn,request,20,expected_reference=reference)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM caption_revisions").fetchone()[0],0)
            with self.assertRaises(ValueError),fence(record):
                self.fail("Spent authoring intent replayed")
            clear()
            record=admit(reference)
            with fence(record):
                result=editor._report_locked(conn,request,20,expected_reference=reference)
                self.assertTrue(result["revision_written"])
                self.assertFalse(result["publishing_enabled"])
                evidence=journal._review_locked(conn,"caption",20)["observation"]
                self.assertEqual(evidence["status"],"matching")
                self.assertEqual(evidence["target"],evidence["head"])
                self.assertTrue(conn.in_transaction)
            self.assertEqual(journal.inspect(conn)["caption"]["phase"],"spent")
            clear()
            approval=editor._request(json.dumps({"mode":"approve","campaign_id":self.cid,"candidate_id":self.candidate,
                "expected_revision":1,"expected_head_sha256":reference["sha256"],"expected_base_sha256":reference["base_sha256"],
                "expected_approved_at":None,"confirmed":True}))
            with conn:
                conn.execute("BEGIN IMMEDIATE")
                approved_ref=editor._write_reference(conn,approval,20)
                self.assertEqual(approved_ref["operation"],"approve")
                self.assertIsNone(approved_ref["plan_sha256"])
                self.assertIsNone(conn.execute("SELECT approved_at FROM caption_revisions").fetchone()[0])
            record=admit(approved_ref)
            with patch.object(editor,"MAX_RESPONSE",1):
                with self.assertRaisesRegex(ValueError,"response too large"):
                    with fence(record):
                        editor._report_locked(conn,approval,20,expected_reference=approved_ref)
            self.assertIsNone(conn.execute("SELECT approved_at FROM caption_revisions").fetchone()[0])
            clear()
            record=admit(approved_ref)
            with fence(record):
                result=editor._report_locked(conn,approval,20,expected_reference=approved_ref)
                self.assertTrue(result["approval_written"])
                self.assertEqual(journal._review_locked(conn,"caption",20)["observation"]["approval_status"],"recorded_approved")
            clear()
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM caption_revisions").fetchone()[0],1)

    def test_atomic_caption_admission_and_recorded_receipt(self):
        from cliplard import desktop_caption_editor as editor,desktop_authoring_admission as admission
        from cliplard import local_write_recovery as journal
        from unittest.mock import patch
        request={"mode":"open","campaign_id":self.cid,"candidate_id":self.candidate,"caption_mode":"segments"}
        opened=editor.report(self.data,json.dumps(request),clock=self.clock)
        prepared={**request,"mode":"prepare","expected_revision":0,"expected_head_sha256":None,
                  "expected_approved_at":None,"expected_base_sha256":opened["base_sha256"],"cues":opened["cues"]}
        plan=editor.report(self.data,json.dumps(prepared),clock=self.clock)["plan"]
        confirmed={**prepared,"mode":"save","confirmed":True,"plan_sha256":plan["plan_sha256"]}
        raw=json.dumps(confirmed)
        with database(self.data) as conn:
            before=journal.inspect(conn)
            def admit():
                return admission.admit_fresh(conn,"caption",raw,clock=self.clock)
            def execute(record,clock=self.clock):
                return admission.execute_admitted(conn,"caption",raw,reference=record["reference"],
                    generation=record["generation"],admitted_at=record["admitted_at"],clock=clock)
            def clear():
                review=journal.review_intent(conn,"caption",now=20)
                receipt=journal.acknowledge_intent(conn,"caption",generation=review["generation"],reviewed_at=20,
                    review_sha256=review["review_sha256"],confirmed=True,now=20)
                self.assertFalse(receipt["retry_authorized"])
            with self.assertRaises(ValueError):
                admission.admit_fresh(conn,"caption",json.dumps(prepared),clock=self.clock)
            with self.assertRaises(ValueError):
                admission.admit_fresh(conn,"caption",json.dumps({**confirmed,"plan_sha256":"0"*64}),clock=self.clock)
            times=iter((20,19))
            with self.assertRaisesRegex(ValueError,"clock regressed"):
                admission.admit_fresh(conn,"caption",raw,clock=lambda:next(times))
            self.assertEqual(journal.inspect(conn),before)
            record=admit()
            with self.assertRaisesRegex(ValueError,"slot unavailable"):
                admit()
            with self.assertRaisesRegex(ValueError,"clock regressed"):
                execute(record,clock=lambda:19)
            self.assertEqual(journal.inspect(conn)["caption"]["phase"],"spent")
            clear()
            record=admit()
            with patch.object(admission,"MAX_RECEIPT",1):
                with self.assertRaisesRegex(ValueError,"receipt too large"):
                    execute(record)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM caption_revisions").fetchone()[0],0)
            clear()
            record=admit()
            actual=editor._report_locked
            def altered(*args,**kwargs):
                result=actual(*args,**kwargs)
                return {**result,"publishing_enabled":True}
            with patch.object(editor,"_report_locked",side_effect=altered):
                with self.assertRaisesRegex(ValueError,"receipt mismatch"):
                    execute(record)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM caption_revisions").fetchone()[0],0)
            clear()
            record=admit()
            result=execute(record)
            self.assertTrue(result["revision_written"])
            self.assertFalse(result["publishing_enabled"])
            self.assertEqual(journal.inspect(conn)["caption"]["phase"],"spent")
            with self.assertRaises(ValueError):
                execute(record)
            clear()
            raw=json.dumps({"mode":"approve","campaign_id":self.cid,"candidate_id":self.candidate,
                "expected_revision":1,"expected_head_sha256":record["reference"]["sha256"],
                "expected_base_sha256":record["reference"]["base_sha256"],"expected_approved_at":None,"confirmed":True})
            approval=admit()
            with patch.object(admission,"MAX_RECEIPT",1):
                with self.assertRaisesRegex(ValueError,"receipt too large"):
                    execute(approval)
            self.assertIsNone(conn.execute("SELECT approved_at FROM caption_revisions").fetchone()[0])
            clear()
            approval=admit()
            result=execute(approval)
            self.assertTrue(result["approval_written"])
            self.assertFalse(result["revision_written"])
            self.assertEqual(result["head"]["approved_at"],20)
            clear()
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM caption_revisions").fetchone()[0],1)
