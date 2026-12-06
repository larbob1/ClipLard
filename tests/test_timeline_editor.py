import json
from pathlib import Path
import tempfile
import unittest

from cliplard.migrations import SCHEMA_VERSION
from cliplard.campaigns import create_campaign,set_paused
from cliplard.clip_candidates import generate_candidates,review_candidate,_row
from cliplard.crop_plans import _payload,_digest
from cliplard.eligibility import record_local_permission,revoke_local_permission
from cliplard.storage import database,register_candidate
from cliplard.timeline_editor import open_editor,save_edit,history
from cliplard.transcription import Transcript,Segment


class TimelineTests(unittest.TestCase):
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
            t=Transcript("en",6000,(Segment(1000,5000,"Example."),))
            conn.execute("INSERT INTO transcripts VALUES (?,?,?,?,?,?,?,?,?,?)",
                ("t",self.cid,str(self.source),sha,"fixture-test","test",0,6000,11,json.dumps(t.to_dict())))
        with database(self.data) as conn:
            self.candidate=generate_candidates(conn,self.cid,"t",clock=lambda:12,
                min_ms=1000,max_ms=6000,target_ms=4000)[0]["id"]
        with database(self.data) as conn:
            review_candidate(conn,self.cid,self.candidate,"approved",clock=lambda:13)

    def open(self,conn):
        return open_editor(conn,self.cid,self.candidate,clock=self.clock)

    def save(self,conn,session,decision):
        return save_edit(conn,self.cid,self.candidate,decision,
                         expected_revision=session["revision"],
                         expected_base_sha256=session["base_sha256"],clock=self.clock)

    def crop(self,conn):
        row=_row(conn,self.cid,self.candidate)
        plan={"candidate_id":self.candidate,"source_sha256":row["source_sha256"],
              "transcript_sha256":row["transcript_sha256"],"reviewed_at":row["reviewed_at"],
              "method":"cascade-crop-preview-v1","model_sha256":"a"*64,
              "interval_ms":2000,"source_width":1920,"source_height":1080,
              "duration_ms":4000,"sample_count":2,"samples_with_subject":2,
              "points":[{"time_ms":t,"x":662,"y":12,"width":594,"height":1056} for t in (0,2000)]}
        raw=_payload(plan)
        digest=_digest(raw)
        conn.execute("INSERT INTO crop_plans VALUES (?,?,?,?,?)",
                     ("plan",self.candidate,digest,raw,15))
        conn.commit()
        return digest


    def test_recorded_reference_heads_and_scope(self):
        from cliplard.clip_revision_references import preview,report
        from cliplard.caption_editor import open_editor as open_caption,save as save_caption,approve
        from unittest.mock import patch
        with database(self.data) as conn:
            empty=preview(conn,self.cid,self.candidate,clock=self.clock)
            self.assertIsNone(empty["timeline"])
            self.assertIsNone(empty["caption"])
            first=self.save(conn,self.open(conn),self.open(conn)["decision"])
            second=self.save(conn,first,{**first["decision"],"start_ms":1500})
            caption=open_caption(conn,self.cid,self.candidate,clock=self.clock)
            saved=save_caption(conn,self.cid,self.candidate,caption["cues"],mode=caption["mode"],
                expected_revision=caption["revision"],expected_base_sha256=caption["base_sha256"],clock=self.clock)
            approve(conn,self.cid,self.candidate,saved["revision"],saved["sha256"],confirmed=True,clock=self.clock)
            other=create_campaign(conn,"Other").id
            conn.commit()
            before=conn.total_changes
            with (patch("cliplard.timeline_editor._base",side_effect=AssertionError("no eligibility")),
                  patch("subprocess.Popen",side_effect=AssertionError("no native execution"))):
                observed=preview(conn,self.cid,self.candidate,clock=self.clock)
                self.assertEqual(observed,report(self.data,self.cid,self.candidate,clock=self.clock))
            self.assertEqual(observed["timeline"]["revision"],2)
            self.assertEqual(observed["timeline"]["sha256"],second["revision_sha256"])
            self.assertEqual(observed["caption"]["sha256"],saved["sha256"])
            self.assertEqual(observed["caption"]["approved_at"],20)
            for key in ("payload_integrity_checked","current_eligibility_checked","source_bytes_checked",
                        "rendering_enabled","launch_authorized","publishing_enabled"):
                self.assertIs(observed[key],False)
            self.assertEqual(conn.total_changes,before)
            with self.assertRaises(ValueError):
                preview(conn,other,self.candidate,clock=self.clock)
            # A later unapproved draft must not silently fall back to an older approved revision.
            later=save_caption(conn,self.cid,self.candidate,caption["cues"],mode=caption["mode"],
                expected_revision=saved["revision"],expected_base_sha256=caption["base_sha256"],clock=self.clock)
            head=preview(conn,self.cid,self.candidate,clock=self.clock)["caption"]
            self.assertEqual(head["sha256"],later["sha256"])
            self.assertIsNone(head["approved_at"])

    def test_reference_lookup_branding_heads_and_bounded_scope(self):
        from cliplard.clip_revision_references import preview,MAX_BRANDING_REFERENCES
        from cliplard.branding import save
        from unittest.mock import patch
        options={"name":"Fixture","font":"sans","color":"#FFFFFF","caption_style":"outline","clock":self.clock}
        with database(self.data) as conn:
            first=save(conn,self.cid,**options)
            latest=save(conn,self.cid,template_id=first["template_id"],expected_revision=1,**options)
            other=create_campaign(conn,"Other").id
            conn.commit()
            unrelated=save(conn,other,**options)
            observed=preview(conn,self.cid,self.candidate,clock=self.clock)
            self.assertEqual(observed["schema_version"],2)
            self.assertEqual(observed["branding"],[{**latest,"created_at":20}])
            self.assertFalse(observed["branding_truncated"])
            self.assertNotIn(unrelated["template_id"],str(observed["branding"]))
            # No payload or logo inspection, including a now-corrupt payload.
            conn.execute("UPDATE branding_templates SET payload_json='{}' WHERE campaign_id=?",(self.cid,))
            for i in range(MAX_BRANDING_REFERENCES+1):
                conn.execute("INSERT INTO branding_templates VALUES (?,?,?,?,?,?)",
                    (self.cid,format(i,"032x"),1,"{}","a"*64,20))
            conn.commit()
            before=conn.total_changes
            with patch("cliplard.branding.read_logo",side_effect=AssertionError("no logo read")):
                bounded=preview(conn,self.cid,self.candidate,clock=self.clock)
            self.assertTrue(bounded["branding_truncated"])
            self.assertEqual(len(bounded["branding"]),MAX_BRANDING_REFERENCES)
            ids=[v["template_id"] for v in bounded["branding"]]
            self.assertEqual(ids,sorted(set(ids)))
            self.assertEqual(conn.total_changes,before)
            conn.execute("UPDATE branding_templates SET payload_sha256=? WHERE campaign_id=? AND template_id=?",
                ("!"*64,self.cid,"0"*32))
            conn.commit()
            with self.assertRaises(ValueError):
                preview(conn,self.cid,self.candidate,clock=self.clock)

    def test_reference_lookup_does_not_verify_payload_or_open_media(self):
        from cliplard.clip_revision_references import preview
        with database(self.data) as conn:
            s=self.open(conn)
            saved=self.save(conn,s,s["decision"])
            conn.execute("UPDATE timeline_revisions SET payload_json='{}'")
            conn.commit()
            self.source.unlink()
            value=preview(conn,self.cid,self.candidate,clock=self.clock)
            self.assertEqual(value["timeline"]["sha256"],saved["revision_sha256"])
            self.assertFalse(value["payload_integrity_checked"])
            with self.assertRaises(ValueError):
                preview(conn,self.cid,self.candidate,clock=lambda:19)

    def test_reference_lookup_desktop_route_is_strict_and_noncreating(self):
        from cliplard.desktop_clip_review import report
        request={"mode":"references","campaign_id":self.cid,"target_id":self.candidate,"options":{}}
        value=report(self.data,json.dumps(request),clock=self.clock)
        self.assertTrue(value["read_only"])
        for changed in ({**request,"options":{"verify_bytes":True}},
                        {**request,"target_id":"invalid"},{**request,"extra":True}):
            with self.assertRaises(ValueError):
                report(self.data,json.dumps(changed),clock=self.clock)
        missing=self.data.parent/"missing"
        with self.assertRaises(OSError):
            report(missing,json.dumps(request),clock=self.clock)
        self.assertFalse(missing.exists())

    def test_non_destructive_revision_history_and_reopen(self):
        with database(self.data) as conn:
            before=_row(conn,self.cid,self.candidate)
            session=self.open(conn)
            self.assertEqual(session["status"],"new")
            first=self.save(conn,session,{**session["decision"],"start_ms":1500})
            second=self.save(conn,first,{**first["decision"],"end_ms":4000})
            self.assertEqual(second["revision"],2)
            self.assertEqual(self.open(conn),second)
            self.assertEqual([r["revision"] for r in history(conn,self.cid,self.candidate)],[2,1])
            self.assertEqual(_row(conn,self.cid,self.candidate),before)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM rendered_clips").fetchone()[0],0)
        self.assertEqual(self.source.read_bytes(),b"synthetic")
        with database(self.data) as conn:
            self.assertEqual(self.open(conn),second)

    def test_stale_concurrent_save_rejected(self):
        with database(self.data) as conn:
            session=self.open(conn)
        with database(self.data) as conn:
            first=self.save(conn,session,session["decision"])
        with database(self.data) as conn:
            with self.assertRaisesRegex(ValueError,"refresh"):
                self.save(conn,session,session["decision"])
            self.assertEqual(self.open(conn),first)

    def test_trim_bounds_and_types(self):
        with database(self.data) as conn:
            s=self.open(conn)
            for changes in ({"start_ms":999},{"end_ms":5001},{"start_ms":4500},
                            {"start_ms":True},{"start_ms":1000.0},{"keyframes":[{"time_ms":0,"x":0,"y":0}]}):
                with self.subTest(changes=changes),self.assertRaises(ValueError):
                    self.save(conn,s,{**s["decision"],**changes})
            self.assertEqual(history(conn,self.cid,self.candidate),[])

    def test_crop_keyframe_bounds_and_order(self):
        with database(self.data) as conn:
            digest=self.crop(conn)
            s=self.open(conn)
            frames=[{"time_ms":0,"x":0,"y":0},{"time_ms":2999,"x":1326,"y":24}]
            valid={**s["decision"],"start_ms":2000,"crop_plan_id":"plan",
                   "crop_plan_sha256":digest,"keyframes":frames}
            for bad in ([{"time_ms":1,"x":0,"y":0}],
                        [{"time_ms":0,"x":1,"y":0}],
                        [{"time_ms":0,"x":1328,"y":0}],
                        [{"time_ms":0,"x":0,"y":26}],
                        frames+[{"time_ms":3000,"x":0,"y":0}],
                        frames+[{"time_ms":2999,"x":0,"y":0}]):
                with self.assertRaises(ValueError):
                    self.save(conn,s,{**valid,"keyframes":bad})
            self.assertEqual(self.save(conn,s,valid)["decision"],valid)

    def test_crop_plan_tampering_marks_draft_stale(self):
        with database(self.data) as conn:
            digest=self.crop(conn)
            s=self.open(conn)
            decision={**s["decision"],"crop_plan_id":"plan","crop_plan_sha256":digest,
                      "keyframes":[{"time_ms":0,"x":0,"y":0}]}
            first=self.save(conn,s,decision)
            conn.execute("UPDATE crop_plans SET payload_json='{}'")
            conn.commit()
            self.assertEqual(self.open(conn)["status"],"stale")
            with self.assertRaises(ValueError):
                self.save(conn,first,decision)

    def test_review_and_permission_changes_fence_edits(self):
        with database(self.data) as conn:
            s=self.open(conn)
            first=self.save(conn,s,s["decision"])
            review_candidate(conn,self.cid,self.candidate,"approved",clock=lambda:21)
            conn.commit()
            self.clock=lambda:22
            self.assertEqual(self.open(conn)["status"],"stale")
            with self.assertRaises(ValueError):
                self.save(conn,first,first["decision"])
            revoke_local_permission(conn,self.cid,self.source)
            conn.commit()
            with self.assertRaises(ValueError):
                self.open(conn)

    def test_tampered_revision_and_campaign_scope(self):
        with database(self.data) as conn:
            s=self.open(conn)
            self.save(conn,s,s["decision"])
            other=create_campaign(conn,"Other").id
            conn.execute("UPDATE timeline_revisions SET payload_json='{}'")
            conn.commit()
            with self.assertRaises(ValueError):
                self.open(conn)
            with self.assertRaises(ValueError):
                history(conn,other,self.candidate)

    def test_schema23_upgrade(self):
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
            conn.execute("DROP TABLE timeline_revisions")
            conn.execute("DROP TABLE IF EXISTS synthetic_learning_revisions")
            conn.execute("PRAGMA user_version=23")
        with database(self.data) as conn:
            self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0],SCHEMA_VERSION)
            self.assertEqual(self.open(conn)["revision"],0)

    def preflight(self,conn,session,profile="source-h264-aac-v1",**options):
        from cliplard.timeline_preflight import preview
        return preview(conn,self.cid,self.candidate,**{
            "revision":session["revision"],"revision_sha256":session["revision_sha256"],
            "profile":profile,"clock":self.clock,**options})

    def test_preflight_binds_trim_and_profile_without_rendering(self):
        from unittest.mock import patch
        with database(self.data) as conn:
            session=self.open(conn)
            saved=self.save(conn,session,{**session["decision"],"start_ms":1500,"end_ms":4500})
            before=conn.total_changes
            with patch("subprocess.Popen",side_effect=AssertionError("no native execution")):
                result=self.preflight(conn,saved)
                self.assertEqual(result,self.preflight(conn,saved))
                alternate=self.preflight(conn,saved,"vertical-pad-h264-aac-v1")
            self.assertEqual(result["duration_ms"],3000)
            self.assertEqual((result["start_ms"],result["end_ms"]),(1500,4500))
            self.assertNotEqual(result["review_sha256"],alternate["review_sha256"])
            self.assertTrue(result["source_bytes_checked"])
            self.assertFalse(result["launch_authorized"])
            self.assertFalse(result["publishing_enabled"])
            self.assertEqual(conn.total_changes,before)
            for table in ("rendered_clips","media_tasks","media_slots"):
                self.assertEqual(conn.execute("SELECT COUNT(*) FROM "+table).fetchone()[0],0)

    def test_preflight_crop_and_profile_compatibility(self):
        with database(self.data) as conn:
            digest=self.crop(conn)
            session=self.open(conn)
            saved=self.save(conn,session,{**session["decision"],"start_ms":2000,
                "crop_plan_id":"plan","crop_plan_sha256":digest,
                "keyframes":[{"time_ms":0,"x":0,"y":0},{"time_ms":2999,"x":1326,"y":24}]})
            with self.assertRaises(ValueError):
                self.preflight(conn,saved)
            result=self.preflight(conn,saved,"vertical-subject-outline-h264-aac-v1")
            self.assertEqual(result["crop"]["time_basis"],"trim_relative_ms")
            self.assertEqual(result["crop"]["width"],594)
            self.assertIn("manual_keyframe_render_semantics_unverified",result["blockers"])
            self.assertIn("trim_relative_caption_compatibility_unverified",result["blockers"])
            conn.execute("UPDATE crop_plans SET payload_json='{}'")
            conn.commit()
            with self.assertRaises(ValueError):
                self.preflight(conn,saved,"vertical-subject-outline-h264-aac-v1")

    def test_preflight_stale_revision_permission_and_scope(self):
        from cliplard.timeline_preflight import preview
        with database(self.data) as conn:
            session=self.open(conn)
            first=self.save(conn,session,session["decision"])
            second=self.save(conn,first,{**first["decision"],"start_ms":2000})
            with self.assertRaises(ValueError):
                self.preflight(conn,first)
            with self.assertRaises(ValueError):
                self.preflight(conn,second,revision_sha256="a"*64)
            other=create_campaign(conn,"Other").id
            conn.commit()
            with self.assertRaises(ValueError):
                preview(conn,other,self.candidate,revision=second["revision"],
                        revision_sha256=second["revision_sha256"],profile="source-h264-aac-v1",clock=self.clock)
            revoke_local_permission(conn,self.cid,self.source)
            conn.commit()
            with self.assertRaises(ValueError):
                self.preflight(conn,second)

    def test_preflight_cli_does_not_initialize_or_mutate(self):
        from cliplard.__main__ import main
        from contextlib import redirect_stdout,redirect_stderr
        from io import StringIO
        with database(self.data) as conn:
            session=self.open(conn)
            saved=self.save(conn,session,session["decision"])
        missing=self.data.parent/"absent"
        args=["timeline-render-preflight",self.cid,self.candidate,"--revision",str(saved["revision"]),
              "--revision-sha256",saved["revision_sha256"],"--profile","source-h264-aac-v1"]
        with redirect_stdout(StringIO()),redirect_stderr(StringIO()):
            self.assertEqual(main(["--data-dir",str(missing),*args]),1)
        self.assertFalse(missing.exists())
        before=(self.data/"cliplard.sqlite3").read_bytes()
        with redirect_stdout(StringIO()) as out,redirect_stderr(StringIO()):
            self.assertEqual(main(["--data-dir",str(self.data),*args]),0)
        result=json.loads(out.getvalue())
        self.assertFalse(result["rendering_enabled"])
        self.assertEqual((self.data/"cliplard.sqlite3").read_bytes(),before)

    def test_desktop_clip_review_exact_timeline_and_stale(self):
        from cliplard.desktop_clip_review import report
        with database(self.data) as conn:
            current=self.open(conn)
            saved=self.save(conn,current,current["decision"])
        path=self.data/"cliplard.sqlite3"
        before=path.read_bytes()
        req={"mode":"timeline","campaign_id":self.cid,"target_id":self.candidate,
             "options":{"revision":saved["revision"],"revision_sha256":saved["revision_sha256"],"profile":"source-h264-aac-v1"}}
        result=report(self.data,json.dumps(req),clock=self.clock)
        self.assertEqual(result["selection"],req)
        self.assertEqual(result["summary"]["duration_ms"],4000)
        self.assertFalse(result["launch_authorized"])
        self.assertEqual(path.read_bytes(),before)
        req["options"]["revision_sha256"]="a"*64
        with self.assertRaises(ValueError):
            report(self.data,json.dumps(req),clock=self.clock)

    def test_desktop_timeline_prepare_confirmed_save_and_crop(self):
        from cliplard.desktop_timeline_editor import report
        from unittest.mock import patch
        with database(self.data) as conn:
            crop=self.crop(conn)
            original=_row(conn,self.cid,self.candidate)
        req={"mode":"open","campaign_id":self.cid,"candidate_id":self.candidate}
        def call(r,now=20):
            return report(self.data,json.dumps(r),clock=lambda:now)
        path=self.data/"cliplard.sqlite3"
        before=path.read_bytes()
        opened=call(req)
        self.assertEqual(opened["status"],"new")
        self.assertIsNone(opened["head"])
        self.assertEqual(opened["crop_plans"][0]["sha256"],crop)
        decision={**opened["decision"],"start_ms":1500,"end_ms":4500,"crop_plan_id":"plan",
                  "crop_plan_sha256":crop,"keyframes":[{"time_ms":0,"x":0,"y":0},{"time_ms":2999,"x":1326,"y":24}]}
        prepare={**req,"mode":"prepare","expected_revision":0,"expected_head_sha256":None,
                 "expected_base_sha256":opened["base_sha256"],"decision":decision}
        prepared=call(prepare)
        self.assertEqual(prepared["plan"]["duration_ms"],3000)
        self.assertEqual(prepared["plan"]["geometry"]["width"],594)
        self.assertEqual(path.read_bytes(),before)
        save={**prepare,"mode":"save","confirmed":True,"plan_sha256":prepared["plan"]["plan_sha256"]}
        with self.assertRaises(ValueError):
            call({**save,"confirmed":False})
        with self.assertRaises(ValueError):
            call({**save,"plan_sha256":"0"*64})
        with patch("cliplard.desktop_timeline_editor.MAX_RESPONSE",1):
            with self.assertRaises(ValueError):
                call(save)
        self.assertEqual(path.read_bytes(),before)
        saved=call(save)
        self.assertEqual(saved["head"]["revision"],1)
        self.assertEqual(saved["head"]["sha256"],prepared["plan"]["payload_sha256"])
        self.assertEqual(saved["decision"],decision)
        self.assertTrue(saved["revision_written"])
        self.assertFalse(saved["media_rendered"])
        self.assertFalse(saved["approval_modified"])
        self.assertFalse(saved["launch_authorized"])
        self.assertFalse(saved["publishing_enabled"])
        self.assertEqual(call(req)["decision"],decision)
        with self.assertRaises(ValueError):
            call(save)
        with database(self.data) as conn:
            self.assertEqual(_row(conn,self.cid,self.candidate),original)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM rendered_clips").fetchone()[0],0)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM timeline_revisions").fetchone()[0],1)
        self.assertEqual(self.source.read_bytes(),b"synthetic")

    def test_desktop_timeline_stale_head_geometry_and_permission(self):
        from cliplard.desktop_timeline_editor import report
        req={"mode":"open","campaign_id":self.cid,"candidate_id":self.candidate}
        def call(r):
            return report(self.data,json.dumps(r),clock=self.clock)
        opened=call(req)
        prepare={**req,"mode":"prepare","expected_revision":0,"expected_head_sha256":None,
                 "expected_base_sha256":opened["base_sha256"],"decision":opened["decision"]}
        for changes in ({"start_ms":999},{"end_ms":5001},{"start_ms":4500},{"start_ms":True},
                        {"keyframes":[{"time_ms":0,"x":0,"y":0}]}):
            with self.assertRaises(ValueError):
                call({**prepare,"decision":{**prepare["decision"],**changes}})
        with database(self.data) as conn:
            saved=self.save(conn,self.open(conn),self.open(conn)["decision"])
        with self.assertRaises(ValueError):
            call(prepare)
        next_prepare={**prepare,"expected_revision":1,"expected_head_sha256":saved["revision_sha256"]}
        with self.assertRaises(ValueError):
            call({**next_prepare,"expected_head_sha256":"a"*64})
        self.assertEqual(call(next_prepare)["plan"]["next_revision"],2)
        with database(self.data) as conn:
            revoke_local_permission(conn,self.cid,self.source)
        with self.assertRaises(ValueError):
            call(req)

    def test_desktop_timeline_cli_and_missing_database(self):
        from cliplard.__main__ import main
        from cliplard.desktop_timeline_editor import report
        from unittest.mock import patch
        from contextlib import redirect_stdout
        from io import BytesIO,StringIO
        request={"mode":"open","campaign_id":self.cid,"candidate_id":self.candidate}
        with patch("cliplard.__main__.sys.stdin") as stdin,redirect_stdout(StringIO()) as out:
            stdin.buffer=BytesIO(json.dumps(request).encode())
            self.assertEqual(main(["--data-dir",str(self.data),"desktop-timeline-editor"]),0)
        value=json.loads(out.getvalue())
        self.assertTrue(value["read_only"])
        self.assertEqual(value["status"],"new")
        for changes in ({"candidate_id":"bad"},{"extra":True},{"mode":"save"},{"campaign_id":"a"*32}):
            with self.assertRaises(ValueError):
                report(self.data,json.dumps({**request,**changes}),clock=self.clock)
        missing=self.data.parent/"missing-editor"
        with self.assertRaises(OSError):
            report(missing,json.dumps(request),clock=self.clock)
        self.assertFalse(missing.exists())

    def test_desktop_timeline_recovery_exact_historical_revision(self):
        from cliplard.desktop_timeline_editor import report
        from cliplard.desktop_timeline_recovery import report as recover
        from unittest.mock import patch
        req={"mode":"open","campaign_id":self.cid,"candidate_id":self.candidate}
        opened=report(self.data,json.dumps(req),clock=self.clock)
        prepared={**req,"mode":"prepare","expected_revision":0,"expected_head_sha256":None,
                  "expected_base_sha256":opened["base_sha256"],"decision":opened["decision"]}
        plan=report(self.data,json.dumps(prepared),clock=self.clock)["plan"]
        ref={"campaign_id":self.cid,"candidate_id":self.candidate,"revision":1,
             "sha256":plan["payload_sha256"],"base_sha256":plan["base_sha256"],"plan_sha256":plan["plan_sha256"]}
        path=self.data/"cliplard.sqlite3"
        before=path.read_bytes()
        self.assertEqual(recover(self.data,json.dumps(ref),clock=self.clock)["status"],"absent")
        self.assertEqual(path.read_bytes(),before)
        save={**prepared,"mode":"save","confirmed":True,"plan_sha256":plan["plan_sha256"]}
        report(self.data,json.dumps(save),clock=self.clock)
        with database(self.data) as conn:
            opened2=self.open(conn)
            self.save(conn,opened2,{**opened2["decision"],"start_ms":1500})
            revoke_local_permission(conn,self.cid,self.source)
            set_paused(conn,self.cid,True)
        self.source.unlink()
        before=path.read_bytes()
        with patch("cliplard.timeline_editor._base",side_effect=AssertionError("no eligibility")):
            observed=recover(self.data,json.dumps(ref),clock=lambda:21)
        self.assertEqual(observed["status"],"matching")
        self.assertEqual(observed["target"]["revision"],1)
        self.assertEqual(observed["head"]["revision"],2)
        self.assertFalse(observed["save_attempt_verified"])
        self.assertFalse(observed["absence_proves_failure"])
        self.assertFalse(observed["current_eligibility_checked"])
        self.assertFalse(observed["source_bytes_checked"])
        self.assertNotIn("decision",json.dumps(observed))
        self.assertEqual(path.read_bytes(),before)
        self.assertEqual(recover(self.data,json.dumps({**ref,"sha256":"0"*64}),clock=lambda:21)["status"],"conflicting")
        self.assertEqual(recover(self.data,json.dumps({**ref,"revision":3}),clock=lambda:21)["status"],"absent")

    def test_desktop_timeline_recovery_cli_scope_bounds_and_corruption(self):
        from cliplard.desktop_timeline_recovery import report as recover
        from cliplard.__main__ import main
        from unittest.mock import patch
        from contextlib import redirect_stdout
        from io import BytesIO,StringIO
        with database(self.data) as conn:
            saved=self.save(conn,self.open(conn),self.open(conn)["decision"])
        ref={"campaign_id":self.cid,"candidate_id":self.candidate,"revision":1,
             "sha256":saved["revision_sha256"],"base_sha256":saved["base_sha256"],"plan_sha256":"a"*64}
        for changes in ({"revision":True},{"revision":10001},{"sha256":"bad"},{"extra":True},{"campaign_id":"b"*32}):
            with self.assertRaises(ValueError):
                recover(self.data,json.dumps({**ref,**changes}),clock=self.clock)
        with patch("cliplard.__main__.sys.stdin") as stdin,redirect_stdout(StringIO()) as out:
            stdin.buffer=BytesIO(json.dumps(ref).encode())
            self.assertEqual(main(["--data-dir",str(self.data),"desktop-timeline-recovery"]),0)
        self.assertEqual(json.loads(out.getvalue())["status"],"matching")
        with database(self.data) as conn:
            conn.execute("UPDATE timeline_revisions SET payload_json='{}'")
        with self.assertRaises(ValueError):
            recover(self.data,json.dumps(ref),clock=self.clock)
        missing=self.data.parent/"missing-recovery"
        with self.assertRaises(OSError):
            recover(missing,json.dumps(ref),clock=self.clock)
        self.assertFalse(missing.exists())

    def test_timeline_journal_observation_owns_no_transaction_and_checks_chronology(self):
        from cliplard.desktop_timeline_recovery import observe_locked,report
        from unittest.mock import patch
        with database(self.data) as conn:
            first=self.save(conn,self.open(conn),self.open(conn)["decision"])
            ref={"campaign_id":self.cid,"candidate_id":self.candidate,"revision":1,
                 "sha256":first["revision_sha256"],"base_sha256":first["base_sha256"],"plan_sha256":"a"*64}
            opened=self.open(conn)
            self.save(conn,opened,{**opened["decision"],"start_ms":1500})
            revoke_local_permission(conn,self.cid,self.source)
            conn.commit()
            self.source.unlink()
            expected=report(self.data,json.dumps(ref),clock=self.clock)
            with self.assertRaisesRegex(ValueError,"active transaction"):
                observe_locked(conn,ref,20)
            with patch("cliplard.timeline_editor._base",side_effect=AssertionError("no eligibility")):
                conn.execute("BEGIN IMMEDIATE")
                self.assertEqual(observe_locked(conn,ref,20),expected)
                self.assertEqual(observe_locked(conn,{**ref,"revision":3},20)["status"],"absent")
                self.assertEqual(observe_locked(conn,{**ref,"sha256":"0"*64},20)["status"],"conflicting")
                for invalid in (19,True,-1):
                    with self.assertRaises(ValueError):
                        observe_locked(conn,ref,invalid)
                    self.assertTrue(conn.in_transaction)
                conn.execute("UPDATE timeline_revisions SET created_at=19 WHERE candidate_id=? AND revision=2",(self.candidate,))
                with self.assertRaisesRegex(ValueError,"Inconsistent timeline recovery head"):
                    observe_locked(conn,ref,20)
                self.assertTrue(conn.in_transaction)
                conn.rollback()
            self.assertEqual(report(self.data,json.dumps(ref),clock=self.clock),expected)

    def test_staged_six_kind_timeline_review_and_ordinary_writer_exclusion(self):
        from cliplard import local_write_recovery as journal
        from cliplard.desktop_timeline_editor import report
        from unittest.mock import patch
        from contextlib import nullcontext
        request={"mode":"open","campaign_id":self.cid,"candidate_id":self.candidate}
        opened=report(self.data,json.dumps(request),clock=self.clock)
        prepared={**request,"mode":"prepare","expected_revision":0,"expected_head_sha256":None,
                  "expected_base_sha256":opened["base_sha256"],"decision":opened["decision"]}
        plan=report(self.data,json.dumps(prepared),clock=self.clock)["plan"]
        confirmed={**prepared,"mode":"save","confirmed":True,"plan_sha256":plan["plan_sha256"]}
        reference={"campaign_id":self.cid,"candidate_id":self.candidate,"revision":1,
                   "sha256":plan["payload_sha256"],"base_sha256":plan["base_sha256"],
                   "plan_sha256":plan["plan_sha256"]}
        with database(self.data) as conn:
            def admit():
                with conn:
                    conn.execute("BEGIN IMMEDIATE")
                    return journal._admit_locked(conn,"timeline",reference,
                        expected_generation=journal.read_locked(conn,six_kind=True)["timeline"]["generation"],
                        admitted_at=20,six_kind=True)
            def ack(review,now=20):
                return journal.acknowledge_intent(conn,"timeline",generation=review["generation"],
                    reviewed_at=review["observation"]["observed_at"],review_sha256=review["review_sha256"],
                    confirmed=True,now=now,six_kind=True)
            admit()
            with self.assertRaisesRegex(ValueError,"slot unavailable"):
                self.save(conn,self.open(conn),opened["decision"])
            with patch("cliplard.publication_inspection.confirmed_write_database",return_value=nullcontext(conn)):
                with self.assertRaisesRegex(ValueError,"slot unavailable"):
                    report(self.data,json.dumps(confirmed),clock=self.clock)
            self.assertFalse(conn.in_transaction)
            absent=journal.review_intent(conn,"timeline",now=20,six_kind=True)
            self.assertEqual(absent["observation"]["status"],"absent")
            self.assertFalse(ack(absent)["retry_authorized"])
            self.save(conn,self.open(conn),opened["decision"])
            admit()
            matching=journal.review_intent(conn,"timeline",now=20,six_kind=True)
            self.assertEqual(matching["observation"]["status"],"matching")
            self.assertFalse(matching["observation"]["save_attempt_verified"])
            with conn:
                conn.execute("UPDATE timeline_revisions SET created_at=21 WHERE candidate_id=? AND revision=1",(self.candidate,))
            with self.assertRaisesRegex(ValueError,"observation changed"):
                ack(matching,21)
            fresh=journal.review_intent(conn,"timeline",now=21,six_kind=True)
            self.assertTrue(ack(fresh,21)["acknowledged"])
            self.assertEqual(journal.inspect(conn,six_kind=True)["timeline"]["phase"],"idle")
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM timeline_revisions").fetchone()[0],1)

    def test_fenced_timeline_body_reference_rollback_and_receipt(self):
        from cliplard import desktop_timeline_editor as editor,local_write_recovery as journal
        from unittest.mock import patch
        request={"mode":"open","campaign_id":self.cid,"candidate_id":self.candidate}
        opened=editor.report(self.data,json.dumps(request),clock=self.clock)
        prepared={**request,"mode":"prepare","expected_revision":0,"expected_head_sha256":None,
                  "expected_base_sha256":opened["base_sha256"],"decision":opened["decision"]}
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
                self.assertEqual(conn.execute("SELECT COUNT(*) FROM timeline_revisions").fetchone()[0],0)
            def admit(ref):
                return journal.admit(conn,"timeline",ref,expected_generation=journal.inspect(conn)["timeline"]["generation"],admitted_at=20)
            def fence(record):
                return journal.fenced_database_write(conn,"timeline",record["reference"],
                    generation=record["generation"],admitted_at=20)
            def clear():
                review=journal.review_intent(conn,"timeline",now=20)
                journal.acknowledge_intent(conn,"timeline",generation=review["generation"],reviewed_at=20,
                    review_sha256=review["review_sha256"],confirmed=True,now=20)
            wrong=admit({**reference,"sha256":"0"*64})
            with self.assertRaisesRegex(ValueError,"admission reference changed"):
                with fence(wrong):
                    editor._report_locked(conn,request,20,expected_reference=wrong["reference"])
            self.assertEqual(journal.inspect(conn)["timeline"]["phase"],"spent")
            clear()
            record=admit(reference)
            with patch.object(editor,"MAX_RESPONSE",1):
                with self.assertRaisesRegex(ValueError,"response too large"):
                    with fence(record):
                        editor._report_locked(conn,request,20,expected_reference=reference)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM timeline_revisions").fetchone()[0],0)
            with self.assertRaises(ValueError),fence(record):
                self.fail("Spent authoring intent replayed")
            clear()
            record=admit(reference)
            with fence(record):
                result=editor._report_locked(conn,request,20,expected_reference=reference)
                self.assertTrue(result["revision_written"])
                self.assertFalse(result["publishing_enabled"])
                evidence=journal._review_locked(conn,"timeline",20)["observation"]
                self.assertEqual(evidence["status"],"matching")
                self.assertEqual(evidence["target"],evidence["head"])
                self.assertTrue(conn.in_transaction)
            self.assertEqual(journal.inspect(conn)["timeline"]["phase"],"spent")
            clear()
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM timeline_revisions").fetchone()[0],1)

    def test_atomic_timeline_admission_and_recorded_receipt(self):
        from cliplard import desktop_timeline_editor as editor,desktop_authoring_admission as admission
        from cliplard import local_write_recovery as journal
        from unittest.mock import patch
        request={"mode":"open","campaign_id":self.cid,"candidate_id":self.candidate}
        opened=editor.report(self.data,json.dumps(request),clock=self.clock)
        prepared={**request,"mode":"prepare","expected_revision":0,"expected_head_sha256":None,
                  "expected_base_sha256":opened["base_sha256"],"decision":opened["decision"]}
        plan=editor.report(self.data,json.dumps(prepared),clock=self.clock)["plan"]
        confirmed={**prepared,"mode":"save","confirmed":True,"plan_sha256":plan["plan_sha256"]}
        raw=json.dumps(confirmed)
        with database(self.data) as conn:
            before=journal.inspect(conn)
            def admit():
                return admission.admit_fresh(conn,"timeline",raw,clock=self.clock)
            def execute(record,clock=self.clock):
                return admission.execute_admitted(conn,"timeline",raw,reference=record["reference"],
                    generation=record["generation"],admitted_at=record["admitted_at"],clock=clock)
            def clear():
                review=journal.review_intent(conn,"timeline",now=20)
                receipt=journal.acknowledge_intent(conn,"timeline",generation=review["generation"],reviewed_at=20,
                    review_sha256=review["review_sha256"],confirmed=True,now=20)
                self.assertFalse(receipt["retry_authorized"])
            with self.assertRaises(ValueError):
                admission.admit_fresh(conn,"timeline",json.dumps(prepared),clock=self.clock)
            with self.assertRaises(ValueError):
                admission.admit_fresh(conn,"timeline",json.dumps({**confirmed,"plan_sha256":"0"*64}),clock=self.clock)
            times=iter((20,19))
            with self.assertRaisesRegex(ValueError,"clock regressed"):
                admission.admit_fresh(conn,"timeline",raw,clock=lambda:next(times))
            self.assertEqual(journal.inspect(conn),before)
            record=admit()
            with self.assertRaisesRegex(ValueError,"slot unavailable"):
                admit()
            with self.assertRaisesRegex(ValueError,"clock regressed"):
                execute(record,clock=lambda:19)
            self.assertEqual(journal.inspect(conn)["timeline"]["phase"],"spent")
            clear()
            record=admit()
            with patch.object(admission,"MAX_RECEIPT",1):
                with self.assertRaisesRegex(ValueError,"receipt too large"):
                    execute(record)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM timeline_revisions").fetchone()[0],0)
            clear()
            record=admit()
            actual=editor._report_locked
            def altered(*args,**kwargs):
                result=actual(*args,**kwargs)
                return {**result,"publishing_enabled":True}
            with patch.object(editor,"_report_locked",side_effect=altered):
                with self.assertRaisesRegex(ValueError,"receipt mismatch"):
                    execute(record)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM timeline_revisions").fetchone()[0],0)
            clear()
            record=admit()
            result=execute(record)
            self.assertTrue(result["revision_written"])
            self.assertFalse(result["publishing_enabled"])
            self.assertEqual(journal.inspect(conn)["timeline"]["phase"],"spent")
            with self.assertRaises(ValueError):
                execute(record)
            clear()
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM timeline_revisions").fetchone()[0],1)
