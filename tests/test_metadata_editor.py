import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from cliplard.migrations import SCHEMA_VERSION
from cliplard.campaigns import create_campaign,set_paused
from cliplard.clip_candidates import generate_candidates,review_candidate,_row
from cliplard.clip_library import record_prepared,mark_export
from cliplard.eligibility import record_local_permission,revoke_local_permission
from cliplard.media_tools import MediaInfo
from cliplard.storage import database,register_candidate
from cliplard.transcription import Transcript,Segment
from cliplard.metadata_editor import suggest,open_editor,save,approve


class MetadataEditorTests(unittest.TestCase):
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



    def read(self,conn,platform="youtube"):
        return open_editor(conn,self.cid,self.candidate,platform,clock=self.clock)

    def edit(self,conn,metadata,*,origin="manual",platform="youtube",revision=None,base=None):
        current=self.read(conn,platform)
        return save(conn,self.cid,self.candidate,platform,json.dumps({"origin":origin,"metadata":metadata}),
                    expected_revision=revision if revision is not None else (current["current"]["revision"] if current["current"] else 0),
                    expected_base_sha256=base if base is not None else current["base_sha256"],clock=self.clock)

    def review(self,conn,revision,*,confirmed=True):
        return approve(conn,self.cid,self.candidate,"youtube",revision["revision"],revision["sha256"],
                       confirmed=confirmed,clock=self.clock)

    def test_exact_cue_suggestion_read_only(self):
        with database(self.data) as conn:
            before=conn.total_changes
            result=suggest(conn,self.cid,self.candidate,"youtube",clock=self.clock)
            self.assertEqual(result["metadata"],{"title":"Example.","description":"Example.","hashtags":[]})
            self.assertTrue(result["requires_review"])
            self.assertEqual(conn.total_changes,before)
            self.assertIsNone(self.read(conn)["current"])

    def test_fixture_refuses_unsupported_claim_and_no_complete_cue(self):
        with database(self.data) as conn:
            with self.assertRaises(ValueError):
                self.edit(conn,{"title":"Unverified claim","description":"","hashtags":[]},origin="extractive_fixture_v1")
            with patch("cliplard.metadata_editor.build_cues",return_value=()):
                result=suggest(conn,self.cid,self.candidate,"youtube",clock=self.clock)
                self.assertIsNone(result["metadata"])
                self.assertEqual(result["reason"],"no_supported_cue")

    def test_manual_revision_persistence_and_review(self):
        with database(self.data) as conn:
            first=self.edit(conn,{"title":"Manual title","description":"A draft","hashtags":["#Example"]})
            self.assertFalse(first["extractive_match"])
            self.assertFalse(first["approved"])
            with self.assertRaises(ValueError):
                self.review(conn,first,confirmed=False)
            approved=self.review(conn,first)
            self.assertTrue(approved["approved"])
        with database(self.data) as conn:
            self.assertEqual(self.read(conn)["current"],approved)
            second=self.edit(conn,{"title":"New draft","description":"","hashtags":[]})
            self.assertEqual(second["revision"],2)
            self.assertFalse(second["approved"])
            with self.assertRaises(ValueError):
                self.review(conn,first)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM metadata_revisions").fetchone()[0],2)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM publication_drafts").fetchone()[0],0)

    def test_hashtag_validation_and_fixture_grounding(self):
        with database(self.data) as conn:
            for tags in (["#test","#TEST"],["two words"],["#"],["#"+"x"*41],["#a-b"],["#x"]*11):
                with self.subTest(tags=tags),self.assertRaises(ValueError):
                    self.edit(conn,{"title":"Example.","description":"","hashtags":tags})
            with self.assertRaises(ValueError):
                self.edit(conn,{"title":"Example.","description":"","hashtags":["#Absent"]},origin="extractive_fixture_v1")
            good=self.edit(conn,{"title":"Example.","description":"","hashtags":["#Example"]},origin="extractive_fixture_v1")
            self.assertTrue(good["extractive_match"])
            self.assertTrue(self.review(conn,good)["approved"])

    def test_stale_revision_base_and_platform_scope(self):
        with database(self.data) as conn:
            value={"title":"Example.","description":"","hashtags":[]}
            first=self.edit(conn,value)
            for options in ({"revision":0},{"base":"0"*64}):
                with self.assertRaises(ValueError):
                    self.edit(conn,value,**options)
            self.assertIsNone(self.read(conn,"tiktok")["current"])
            self.assertEqual(self.edit(conn,value,platform="tiktok")["revision"],1)
            other=create_campaign(conn,"Other").id
            conn.commit()
            with self.assertRaises(ValueError):
                open_editor(conn,other,self.candidate,"youtube",clock=self.clock)
            self.assertEqual(self.read(conn)["current"],first)

    def test_revoked_permission_blocks_read_and_review(self):
        with database(self.data) as conn:
            revision=self.edit(conn,{"title":"Example.","description":"","hashtags":[]})
            revoke_local_permission(conn,self.cid,self.source)
            conn.commit()
            with self.assertRaises(ValueError):
                self.read(conn)
            with self.assertRaises(ValueError):
                self.review(conn,revision)

    def test_tampered_revision_rejected(self):
        with database(self.data) as conn:
            revision=self.edit(conn,{"title":"Example.","description":"","hashtags":[]})
            conn.execute("UPDATE metadata_revisions SET payload_json='{}'")
            conn.commit()
            with self.assertRaises(ValueError):
                self.read(conn)
            with self.assertRaises(ValueError):
                self.review(conn,revision)

    def test_schema34_upgrade(self):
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
            conn.execute("DROP TABLE IF EXISTS synthetic_learning_revisions")
            conn.execute("PRAGMA user_version=34")
        with database(self.data) as conn:
            self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0],SCHEMA_VERSION)
            self.assertIsNone(self.read(conn)["current"])

    def draft_review_inputs(self,conn):
        from cliplard.mock_accounts import change
        from cliplard.publication_drafts import create
        account=change(conn,json.dumps({"action":"create","platform":"youtube","confirmed":True}),clock=lambda:16)
        account=change(conn,json.dumps({"action":"authorize","id":account["id"],"revision":account["revision"],"confirmed":True}),clock=lambda:17)
        draft=create(conn,json.dumps({"campaign_id":self.cid,"clip_id":self.clip,"account_id":account["id"],
              "metadata":{"title":"Example.","description":"Original draft"},"confirmed":True}),clock=self.clock)
        ref=self.edit(conn,{"title":"Example.","description":"Reviewed description","hashtags":["#Example"]})
        self.review(conn,ref)
        return draft,{"draft_sha256":draft["payload_sha256"],"metadata_revision":ref["revision"],"metadata_sha256":ref["sha256"]}

    def test_desktop_draft_reference_lookup_and_review_route(self):
        from cliplard.desktop_draft_review import references,report
        from cliplard import translation
        with database(self.data) as conn:
            draft,options=self.draft_review_inputs(conn)
            current=translation.open_editor(conn,self.cid,self.clip,"es",clock=self.clock)
            saved=translation.save(conn,self.cid,self.clip,"es",json.dumps({"origin":"fixture_v1","texts":["Ejemplo."]}),
                expected_revision=0,expected_base_sha256=current["base_sha256"],clock=self.clock)
            translation.approve(conn,self.cid,self.clip,"es",saved["revision"],saved["sha256"],confirmed=True,clock=self.clock)
            ref_request={"mode":"references","campaign_id":self.cid,"draft_id":draft["id"],"options":{}}
            before=conn.total_changes
            with (patch("cliplard.publication_drafts._decode",side_effect=AssertionError("no payload decode")),
                  patch("cliplard.publication_drafts._provenance",side_effect=AssertionError("no media check")),
                  patch("cliplard.mock_accounts.detail",side_effect=AssertionError("no account check"))):
                result=references(conn,self.cid,draft["id"],clock=self.clock)
                self.assertEqual(result,report(self.data,json.dumps(ref_request),clock=self.clock))
            self.assertEqual(result["metadata"]["sha256"],options["metadata_sha256"])
            self.assertEqual(result["translations"],[{"target_language":"es","revision":saved["revision"],
                "sha256":saved["sha256"],"created_at":20,"approved_at":20}])
            self.assertEqual(result["draft_sha256"],draft["payload_sha256"])
            self.assertEqual(result["candidate_id"],self.candidate)
            self.assertEqual(conn.total_changes,before)
            for key in ("payload_integrity_checked","local_eligibility_checked","account_readiness_checked",
                        "publication_permission_verified","publishing_enabled"):
                self.assertIs(result[key],False)
            request={**ref_request,"mode":"review","options":{**options,"target_language":"es",
                "translation_revision":saved["revision"],"translation_sha256":saved["sha256"]}}
            checked=report(self.data,json.dumps(request),clock=self.clock)
            self.assertTrue(checked["title_matches"])
            self.assertEqual(checked["translation"]["cue_count"],1)
            self.assertFalse(checked["draft_written"])
            for invalid in ({**ref_request,"options":{"extra":True}},
                            {**request,"options":options},{**ref_request,"campaign_id":"bad"}):
                with self.assertRaises(ValueError):
                    report(self.data,json.dumps(invalid),clock=self.clock)
            other=create_campaign(conn,"Other").id
            conn.commit()
            with self.assertRaises(ValueError):
                references(conn,other,draft["id"],clock=self.clock)
            newer=self.edit(conn,{"title":"New title","description":"","hashtags":[]})
            self.assertIsNone(references(conn,self.cid,draft["id"],clock=self.clock)["metadata"]["approved_at"])
            self.assertEqual(references(conn,self.cid,draft["id"],clock=self.clock)["metadata"]["sha256"],newer["sha256"])
            with self.assertRaises(ValueError):
                report(self.data,json.dumps(request),clock=self.clock)
        missing=self.root/"missing"
        with self.assertRaises(OSError):
            report(missing,json.dumps(ref_request),clock=self.clock)
        self.assertFalse(missing.exists())

    def test_desktop_draft_reference_language_bound(self):
        from cliplard.desktop_draft_review import references,MAX_LANGUAGES
        with database(self.data) as conn:
            draft,_=self.draft_review_inputs(conn)
            for i in range(MAX_LANGUAGES+1):
                lang="a"+chr(97+i)
                conn.execute("INSERT INTO translation_revisions VALUES (?,?,?,?,?,?,?)",
                    (self.clip,lang,1,"{}","a"*64,20,None))
            conn.commit()
            result=references(conn,self.cid,draft["id"],clock=self.clock)
            self.assertTrue(result["translations_truncated"])
            self.assertEqual(len(result["translations"]),MAX_LANGUAGES)
            self.assertTrue(all(item["approved_at"] is None for item in result["translations"]))
            self.assertEqual([item["target_language"] for item in result["translations"]],
                             ["a"+chr(97+i) for i in range(MAX_LANGUAGES)])
            conn.execute("UPDATE translation_revisions SET payload_sha256=? WHERE clip_id=? AND target_language='aa'",
                ("!"*64,self.clip))
            conn.commit()
            with self.assertRaises(ValueError):
                references(conn,self.cid,draft["id"],clock=self.clock)

    def test_draft_review_preserves_immutable_draft_and_separate_hashtags(self):
        from cliplard.draft_review import preview
        with database(self.data) as conn:
            draft,ref=self.draft_review_inputs(conn)
            before=conn.total_changes
            with patch("subprocess.Popen",side_effect=AssertionError("no subprocess")), \
                 patch("socket.create_connection",side_effect=AssertionError("no platform")):
                result=preview(conn,self.cid,draft["id"],clock=self.clock,**ref)
                self.assertEqual(result,preview(conn,self.cid,draft["id"],clock=self.clock,**ref))
            self.assertTrue(result["title_matches"])
            self.assertFalse(result["description_matches"])
            self.assertEqual(result["reviewed_hashtags"],["#Example"])
            self.assertFalse(result["hashtags_applied"])
            self.assertFalse(result["publishing_enabled"])
            self.assertEqual(conn.total_changes,before)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM publication_drafts").fetchone()[0],1)
            self.assertNotIn(str(self.root),json.dumps(result))

    def test_draft_review_exact_translation_and_stale_revision(self):
        from cliplard.draft_review import preview
        from cliplard import translation
        with database(self.data) as conn:
            draft,ref=self.draft_review_inputs(conn)
            current=translation.open_editor(conn,self.cid,self.clip,"es",clock=self.clock)
            saved=translation.save(conn,self.cid,self.clip,"es",json.dumps({"origin":"fixture_v1","texts":["Ejemplo."]}),
                expected_revision=0,expected_base_sha256=current["base_sha256"],clock=self.clock)
            translation.approve(conn,self.cid,self.clip,"es",saved["revision"],saved["sha256"],confirmed=True,clock=self.clock)
            options={**ref,"target_language":"es","translation_revision":saved["revision"],"translation_sha256":saved["sha256"]}
            result=preview(conn,self.cid,draft["id"],clock=self.clock,**options)
            self.assertEqual(result["translation"]["cue_count"],1)
            self.assertNotIn("Ejemplo.",json.dumps(result))
            self.assertTrue(result["translation_is_subtitles_only"])
            translation.save(conn,self.cid,self.clip,"es",json.dumps({"origin":"manual","texts":["Un ejemplo."]}),
                expected_revision=saved["revision"],expected_base_sha256=current["base_sha256"],clock=self.clock)
            with self.assertRaises(ValueError):
                preview(conn,self.cid,draft["id"],clock=self.clock,**options)

    def test_draft_review_rejects_unapproved_and_changed_export(self):
        from cliplard.draft_review import preview
        with database(self.data) as conn:
            draft,ref=self.draft_review_inputs(conn)
            newer=self.edit(conn,{"title":"New","description":"","hashtags":[]})
            with self.assertRaises(ValueError):
                preview(conn,self.cid,draft["id"],clock=self.clock,**ref)
            with self.assertRaises(ValueError):
                preview(conn,self.cid,draft["id"],clock=self.clock,**{
                    **ref,"metadata_revision":newer["revision"],"metadata_sha256":newer["sha256"]})
            self.review(conn,newer)
            self.output.write_bytes(b"changed")
            with self.assertRaises(ValueError):
                preview(conn,self.cid,draft["id"],clock=self.clock,**{
                    **ref,"metadata_revision":newer["revision"],"metadata_sha256":newer["sha256"]})

    def test_desktop_metadata_open_and_prepare_are_read_only(self):
        from cliplard.desktop_metadata_editor import report
        selection={"mode":"open","campaign_id":self.cid,"candidate_id":self.candidate,"platform":"youtube"}
        path=self.data/"cliplard.sqlite3"
        before=path.read_bytes()
        opened=report(self.data,json.dumps(selection),clock=self.clock)
        self.assertIsNone(opened["current"])
        self.assertIsNone(opened["plan"])
        request={**selection,"mode":"prepare","expected_revision":0,
                 "expected_base_sha256":opened["base_sha256"],"expected_head_sha256":None,
                 "metadata":{"title":"Local edit","description":"Reviewed","hashtags":["#Example"]}}
        prepared=report(self.data,json.dumps(request),clock=self.clock)
        plan=prepared["plan"]
        self.assertEqual(plan["next_revision"],1)
        self.assertEqual(plan["origin"],"manual")
        self.assertFalse(prepared["revision_written"])
        self.assertFalse(prepared["approval_written"])
        self.assertFalse(prepared["publishing_enabled"])
        self.assertEqual(path.read_bytes(),before)
        self.assertEqual(report(self.data,json.dumps(request),clock=lambda:21)["plan"],plan)
        self.assertNotEqual(report(self.data,json.dumps({**request,"metadata":{**request["metadata"],"title":"Different"}}),clock=self.clock)["plan"]["plan_sha256"],plan["plan_sha256"])
        with database(self.data) as conn:
            saved=self.edit(conn,request["metadata"])
        self.assertEqual(saved["sha256"],plan["payload_sha256"])
        with self.assertRaises(ValueError):
            report(self.data,json.dumps(request),clock=self.clock)
        opened=report(self.data,json.dumps(selection),clock=self.clock)
        self.assertEqual(opened["current"]["revision"],1)
        next_request={**request,"expected_revision":1,"expected_head_sha256":saved["sha256"]}
        prior=report(self.data,json.dumps(next_request),clock=self.clock)["plan"]
        with database(self.data) as conn:
            self.review(conn,saved)
        after=report(self.data,json.dumps(next_request),clock=self.clock)["plan"]
        self.assertNotEqual(prior["plan_sha256"],after["plan_sha256"])
        self.assertEqual(after["expected_head_approved_at"],20)

    def test_desktop_metadata_request_scope_and_revocation(self):
        from cliplard.desktop_metadata_editor import report
        selection={"mode":"open","campaign_id":self.cid,"candidate_id":self.candidate,"platform":"youtube"}
        missing=self.root/"absent-metadata"
        for changed in ({"mode":"save"},{"platform":"unknown"},{"candidate_id":"bad"},{"confirmed":True}):
            with self.assertRaises(ValueError):
                report(missing,json.dumps({**selection,**changed}),clock=self.clock)
        with self.assertRaises(OSError):
            report(missing,json.dumps(selection),clock=self.clock)
        self.assertFalse(missing.exists())
        with self.assertRaises(ValueError):
            report(self.data,json.dumps({**selection,"campaign_id":"0"*32}),clock=self.clock)
        with database(self.data) as conn:
            self.edit(conn,{"title":"Example.","description":"","hashtags":[]})
            conn.execute("UPDATE metadata_revisions SET payload_json='{}'")
            conn.commit()
        with self.assertRaises(ValueError):
            report(self.data,json.dumps(selection),clock=self.clock)
        with database(self.data) as conn:
            conn.execute("DELETE FROM metadata_revisions")
            revoke_local_permission(conn,self.cid,self.source)
            conn.commit()
        with self.assertRaises(ValueError):
            report(self.data,json.dumps(selection),clock=self.clock)

    def test_desktop_metadata_confirmed_save_and_separate_approval(self):
        from cliplard.desktop_metadata_editor import report
        selection={"mode":"open","campaign_id":self.cid,"candidate_id":self.candidate,"platform":"youtube"}
        opened=report(self.data,json.dumps(selection),clock=self.clock)
        prep={**selection,"mode":"prepare","expected_revision":0,
              "expected_base_sha256":opened["base_sha256"],"expected_head_sha256":None,
              "metadata":{"title":"Manual title","description":"Local revision","hashtags":["#Example"]}}
        plan=report(self.data,json.dumps(prep),clock=self.clock)["plan"]
        request={**prep,"mode":"save","confirmed":True,"plan_sha256":plan["plan_sha256"]}
        with database(self.data) as conn:
            draft,_=self.draft_review_inputs(conn)
            # The fixture creates a metadata revision as well as a publication draft.
            # Retain that revision: the earlier zero-head plan must now be rejected.
        with self.assertRaises(ValueError):
            report(self.data,json.dumps(request),clock=self.clock)
        opened=report(self.data,json.dumps(selection),clock=self.clock)
        prep.update(expected_revision=opened["current"]["revision"],
                    expected_head_sha256=opened["current"]["sha256"])
        plan=report(self.data,json.dumps(prep),clock=self.clock)["plan"]
        request={**prep,"mode":"save","confirmed":True,"plan_sha256":plan["plan_sha256"]}
        path=self.data/"cliplard.sqlite3"
        before=path.read_bytes()
        for changed in ({"confirmed":False},{"confirmed":1},{"plan_sha256":"0"*64},
                        {"metadata":{**prep["metadata"],"title":"Changed"}},
                        {"expected_base_sha256":"0"*64},{"expected_head_sha256":"0"*64}):
            with self.assertRaises(ValueError):
                report(self.data,json.dumps({**request,**changed}),clock=self.clock)
        self.assertEqual(path.read_bytes(),before)
        saved=report(self.data,json.dumps(request),clock=lambda:21)
        self.assertTrue(saved["revision_written"])
        self.assertFalse(saved["approval_written"])
        self.assertFalse(saved["current"]["approved"])
        self.assertEqual(saved["current"]["sha256"],plan["payload_sha256"])
        self.assertEqual(saved["plan"],plan)
        self.assertEqual(saved["current"]["created_at"],21)
        with self.assertRaises(ValueError):
            report(self.data,json.dumps(request),clock=lambda:22)
        approval={**selection,"mode":"approve","confirmed":True,"expected_revision":saved["current"]["revision"],
                  "expected_base_sha256":saved["base_sha256"],"expected_head_sha256":saved["current"]["sha256"]}
        for changed in ({"confirmed":False},{"expected_revision":1},{"expected_head_sha256":"0"*64},
                        {"expected_base_sha256":"0"*64},{"platform":"tiktok"}):
            with self.assertRaises(ValueError):
                report(self.data,json.dumps({**approval,**changed}),clock=lambda:22)
        approved=report(self.data,json.dumps(approval),clock=lambda:22)
        self.assertTrue(approved["approval_written"])
        self.assertFalse(approved["revision_written"])
        self.assertTrue(approved["current"]["approved"])
        self.assertEqual(approved["current"]["approved_at"],22)
        self.assertEqual(approved["current"]["sha256"],saved["current"]["sha256"])
        self.assertFalse(approved["draft_written"])
        self.assertFalse(approved["publishing_enabled"])
        with self.assertRaises(ValueError):
            report(self.data,json.dumps(approval),clock=lambda:23)
        with database(self.data) as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM metadata_revisions").fetchone()[0],2)
            self.assertEqual(conn.execute("SELECT payload_sha256 FROM publication_drafts WHERE id=?",
                (draft["id"],)).fetchone()[0],draft["payload_sha256"])

    def test_desktop_metadata_write_fences_approval_change_and_revocation(self):
        from cliplard.desktop_metadata_editor import report
        selection={"mode":"open","campaign_id":self.cid,"candidate_id":self.candidate,"platform":"youtube"}
        with database(self.data) as conn:
            first=self.edit(conn,{"title":"Example.","description":"","hashtags":[]})
        opened=report(self.data,json.dumps(selection),clock=self.clock)
        prep={**selection,"mode":"prepare","expected_revision":1,
              "expected_base_sha256":opened["base_sha256"],"expected_head_sha256":first["sha256"],
              "metadata":{"title":"Next","description":"","hashtags":[]}}
        plan=report(self.data,json.dumps(prep),clock=self.clock)["plan"]
        request={**prep,"mode":"save","confirmed":True,"plan_sha256":plan["plan_sha256"]}
        with database(self.data) as conn:
            self.review(conn,first)
        with self.assertRaises(ValueError):
            report(self.data,json.dumps(request),clock=lambda:21)
        plan=report(self.data,json.dumps(prep),clock=lambda:21)["plan"]
        request["plan_sha256"]=plan["plan_sha256"]
        saved=report(self.data,json.dumps(request),clock=lambda:21)["current"]
        approval={**selection,"mode":"approve","confirmed":True,"expected_revision":2,
                  "expected_base_sha256":opened["base_sha256"],"expected_head_sha256":saved["sha256"]}
        with database(self.data) as conn:
            revoke_local_permission(conn,self.cid,self.source)
            conn.commit()
        with self.assertRaises(ValueError):
            report(self.data,json.dumps(approval),clock=lambda:22)
        with database(self.data) as conn:
            self.assertIsNone(conn.execute("SELECT approved_at FROM metadata_revisions WHERE revision=2").fetchone()[0])
        missing=self.root/"missing-confirmed-metadata"
        with self.assertRaises(OSError):
            report(missing,json.dumps(request),clock=lambda:22)
        self.assertFalse(missing.exists())

    def test_desktop_metadata_bounded_history_and_suggestions(self):
        from cliplard.desktop_metadata_editor import report
        selection={"mode":"open","campaign_id":self.cid,"candidate_id":self.candidate,"platform":"youtube"}
        with database(self.data) as conn:
            for i in range(7):
                self.edit(conn,{"title":"Revision "+str(i+1),"description":"","hashtags":[]})
        opened=report(self.data,json.dumps(selection),clock=self.clock)
        browse={**selection,"expected_revision":7,"expected_base_sha256":opened["base_sha256"],
                "expected_head_sha256":opened["current"]["sha256"]}
        path=self.data/"cliplard.sqlite3"
        before=path.read_bytes()
        first=report(self.data,json.dumps({**browse,"mode":"history","page":0}),clock=self.clock)
        self.assertEqual(first["history"]["total"],7)
        self.assertEqual(first["history"]["page_size"],5)
        self.assertEqual([v["revision"] for v in first["history"]["items"]],[7,6,5,4,3])
        last=report(self.data,json.dumps({**browse,"mode":"history","page":199}),clock=self.clock)
        self.assertEqual(last["history"]["page"],1)
        self.assertEqual([v["revision"] for v in last["history"]["items"]],[2,1])
        self.assertIsNone(last["suggestion"])
        suggestion=report(self.data,json.dumps({**browse,"mode":"suggest"}),clock=self.clock)
        self.assertIsNone(suggestion["history"])
        self.assertEqual(suggestion["suggestion"]["metadata"],{"title":"Example.","description":"Example.","hashtags":[]})
        self.assertTrue(suggestion["suggestion"]["requires_review"])
        self.assertFalse(suggestion["revision_written"])
        self.assertFalse(suggestion["approval_written"])
        self.assertEqual(path.read_bytes(),before)
        with patch("cliplard.metadata_editor.build_cues",return_value=()):
            self.assertEqual(report(self.data,json.dumps({**browse,"mode":"suggest"}),clock=self.clock)["suggestion"]["reason"],"no_supported_cue")
        for changed in ({"page":200},{"page":True},{"expected_revision":6},{"expected_head_sha256":"0"*64},
                        {"expected_base_sha256":"0"*64},{"confirmed":True}):
            with self.assertRaises(ValueError):
                report(self.data,json.dumps({**browse,"mode":"history","page":0,**changed}),clock=self.clock)
        with database(self.data) as conn:
            conn.execute("UPDATE metadata_revisions SET payload_json='{}' WHERE revision=1")
            conn.commit()
        with self.assertRaises(ValueError):
            report(self.data,json.dumps({**browse,"mode":"history","page":1}),clock=self.clock)

    def test_desktop_metadata_empty_history_and_stale_browse(self):
        from cliplard.desktop_metadata_editor import report
        selection={"mode":"open","campaign_id":self.cid,"candidate_id":self.candidate,"platform":"youtube"}
        opened=report(self.data,json.dumps(selection),clock=self.clock)
        browse={**selection,"expected_revision":0,"expected_base_sha256":opened["base_sha256"],
                "expected_head_sha256":None}
        result=report(self.data,json.dumps({**browse,"mode":"history","page":10}),clock=self.clock)
        self.assertEqual(result["history"],{"page":0,"page_size":5,"total":0,"items":[]})
        with database(self.data) as conn:
            self.edit(conn,{"title":"Example.","description":"","hashtags":[]})
        with self.assertRaises(ValueError):
            report(self.data,json.dumps({**browse,"mode":"suggest"}),clock=self.clock)
        with self.assertRaises(ValueError):
            report(self.data,json.dumps({**browse,"mode":"history","page":0}),clock=self.clock)

    def test_historical_metadata_recovery_survives_new_head_and_revocation(self):
        from cliplard.desktop_metadata_recovery import report
        with database(self.data) as conn:
            first=self.edit(conn,{"title":"Private fixture title","description":"Hidden fixture text","hashtags":["#Example"]})
            self.review(conn,first)
            second=self.edit(conn,{"title":"Later revision","description":"","hashtags":[]})
            revoke_local_permission(conn,self.cid,self.source)
            conn.commit()
        self.source.unlink()
        reference={"mode":"approve","campaign_id":self.cid,"candidate_id":self.candidate,"platform":"youtube",
                   "revision":first["revision"],"sha256":first["sha256"],"base_sha256":first["base_sha256"]}
        path=self.data/"cliplard.sqlite3"
        before=path.read_bytes()
        with patch("cliplard.metadata_editor._context",side_effect=AssertionError("no current eligibility")):
            result=report(self.data,json.dumps(reference),clock=self.clock)
        self.assertEqual(result["status"],"matching")
        self.assertEqual(result["approval_status"],"recorded_approved")
        self.assertEqual(result["head"]["sha256"],second["sha256"])
        self.assertEqual(result["target"]["revision"],1)
        self.assertFalse(result["write_attempt_verified"])
        self.assertFalse(result["current_eligibility_checked"])
        self.assertNotIn("Private fixture title",json.dumps(result))
        self.assertNotIn("Hidden fixture text",json.dumps(result))
        self.assertEqual(path.read_bytes(),before)
        conflict=report(self.data,json.dumps({**reference,"sha256":"0"*64}),clock=self.clock)
        self.assertEqual((conflict["status"],conflict["approval_status"]),("conflicting","unknown"))
        absent=report(self.data,json.dumps({**reference,"revision":3}),clock=self.clock)
        self.assertEqual(absent["status"],"absent")
        self.assertFalse(absent["absence_proves_failure"])
        other=report(self.data,json.dumps({**reference,"platform":"tiktok"}),clock=self.clock)
        self.assertEqual((other["status"],other["head"]),("absent",None))

    def test_historical_metadata_recovery_rejects_malformed_records_and_scope(self):
        from cliplard.desktop_metadata_recovery import report
        with database(self.data) as conn:
            first=self.edit(conn,{"title":"Fixture","description":"","hashtags":[]})
            other=create_campaign(conn,"Other").id
            conn.commit()
        reference={"mode":"save","campaign_id":self.cid,"candidate_id":self.candidate,"platform":"youtube",
                   "revision":1,"sha256":first["sha256"],"base_sha256":first["base_sha256"]}
        self.assertEqual(report(self.data,json.dumps(reference),clock=self.clock)["approval_status"],"recorded_unapproved")
        for changed in ({"campaign_id":other},{"revision":True},{"platform":[]},{"mode":"open"},{"sha256":"bad"},{"path":"fixture"}):
            with self.subTest(changed=changed),self.assertRaises(ValueError):
                report(self.data,json.dumps({**reference,**changed}),clock=self.clock)
        with self.assertRaises(ValueError):
            report(self.data,json.dumps(reference),clock=lambda:19)
        missing=self.root/"missing-metadata-recovery"
        with self.assertRaises(OSError):
            report(missing,json.dumps(reference),clock=self.clock)
        self.assertFalse(missing.exists())
        with database(self.data) as conn:
            raw,digest=conn.execute("SELECT payload_json,payload_sha256 FROM metadata_revisions").fetchone()
            duplicate=raw.replace('"schema_version":1','"schema_version":1,"schema_version":1')
            self.assertNotEqual(duplicate,raw)
            data=json.loads(raw)
            malformed=[duplicate,raw+" ",raw.replace('"schema_version":1','"schema_version":true')]
            for changed in ({"base_sha256":None},{"base_sha256":[]},{"metadata":None},{"schema_version":1.0},
                            {"origin":{}},{"metadata":{"title":"Fixture","description":"","hashtags":[None]}}):
                malformed.append(json.dumps({**data,**changed},sort_keys=True,separators=(",",":"),ensure_ascii=True))
            for bad in malformed:
                conn.execute("UPDATE metadata_revisions SET payload_json=?,payload_sha256=?",
                             (bad,hashlib.sha256(bad.encode()).hexdigest()))
                conn.commit()
                with self.assertRaises(ValueError):
                    report(self.data,json.dumps(reference),clock=self.clock)
            conn.execute("UPDATE metadata_revisions SET payload_json=?,payload_sha256=?",(raw,digest))
            conn.commit()
        self.assertEqual(report(self.data,json.dumps(reference),clock=self.clock)["status"],"matching")

    def test_metadata_decoder_rejects_noncanonical_schema_and_base_types(self):
        from cliplard.metadata_editor import _decode
        payload={"schema_version":1,"base_sha256":"a"*64,"origin":"manual",
                 "metadata":{"title":"Fixture","description":"","hashtags":[]}}
        for changed in ({"schema_version":True},{"schema_version":1.0},{"base_sha256":None},
                        {"base_sha256":[]},{"base_sha256":42}):
            raw=json.dumps({**payload,**changed},sort_keys=True,separators=(",",":"))
            row=(1,raw,hashlib.sha256(raw.encode()).hexdigest(),20,None)
            with self.subTest(changed=changed),self.assertRaises(ValueError):
                _decode(row,"youtube")

    def test_historical_metadata_recovery_rejects_regressed_head_chronology(self):
        from cliplard.desktop_metadata_recovery import report
        with database(self.data) as conn:
            first=self.edit(conn,{"title":"First","description":"","hashtags":[]})
            self.review(conn,first)
            self.edit(conn,{"title":"Second","description":"","hashtags":[]})
            conn.execute("UPDATE metadata_revisions SET approved_at=21 WHERE revision=1")
            conn.commit()
        ref={"mode":"approve","campaign_id":self.cid,"candidate_id":self.candidate,"platform":"youtube",
             "revision":1,"sha256":first["sha256"],"base_sha256":first["base_sha256"]}
        with self.assertRaises(ValueError):
            report(self.data,json.dumps(ref),clock=lambda:22)

    def test_persistent_metadata_acknowledgement_requires_fresh_exact_evidence(self):
        from cliplard import local_write_recovery as journal
        with database(self.data) as conn:
            first=self.edit(conn,{"title":"Private fixture","description":"","hashtags":[]})
            ref={"mode":"approve","campaign_id":self.cid,"candidate_id":self.candidate,"platform":"youtube",
                 "revision":1,"sha256":first["sha256"],"base_sha256":first["base_sha256"]}
            initial=journal.inspect(conn)
            admitted=journal.admit(conn,"metadata",ref,expected_generation=initial["metadata"]["generation"],admitted_at=20)
            review=journal.review_intent(conn,"metadata",now=20)
            self.assertEqual(review["observation"]["approval_status"],"recorded_unapproved")
            self.assertNotIn("Private fixture",json.dumps(review))
            args={"generation":admitted["generation"],"reviewed_at":20,"review_sha256":review["review_sha256"],
                  "confirmed":True,"now":21}
            for change in ({"confirmed":1},{"generation":"0"*32},{"now":19},{"now":321},{"review_sha256":"0"*64}):
                with self.subTest(change=change),self.assertRaises(ValueError):
                    journal.acknowledge_intent(conn,"metadata",**{**args,**change})
            self.assertEqual(journal.inspect(conn)["metadata"],admitted)
            with self.assertRaisesRegex(ValueError,"Local recovery slot unavailable"):
                self.review(conn,first)
            # Deliberate fixture-only SQL drift, not an application writer.
            # Keep journal phase fixed to isolate the evidence digest check.
            with conn:
                conn.execute("UPDATE metadata_revisions SET approved_at=20 WHERE candidate_id=? AND platform=? AND revision=1",
                             (self.candidate,"youtube"))
            with self.assertRaises(ValueError):
                journal.acknowledge_intent(conn,"metadata",**args)
            self.assertEqual(journal.inspect(conn)["metadata"],admitted)
            review=journal.review_intent(conn,"metadata",now=21)
            self.assertEqual(review["observation"]["approval_status"],"recorded_approved")
            result=journal.acknowledge_intent(conn,"metadata",**{**args,"reviewed_at":21,"review_sha256":review["review_sha256"],"now":22})
            self.assertTrue(result["acknowledged"])
            self.assertFalse(result["write_attempt_verified"])
            self.assertFalse(result["retry_authorized"])
            self.assertNotEqual(result["generation"],admitted["generation"])
            self.assertEqual(journal.inspect(conn)["metadata"]["phase"],"idle")
            self.assertEqual(journal.inspect(conn)["subtitle"],initial["subtitle"])
            with self.assertRaises(ValueError),journal.fenced_database_write(conn,"metadata",ref,
                generation=admitted["generation"],admitted_at=20):
                self.fail("Acknowledged delayed writer entered body")

    def test_persistent_metadata_acknowledgement_rejects_phase_drift(self):
        from cliplard import local_write_recovery as journal
        with database(self.data) as conn:
            base=self.read(conn)["base_sha256"]
            ref={"mode":"save","campaign_id":self.cid,"candidate_id":self.candidate,"platform":"youtube",
                 "revision":1,"sha256":"c"*64,"base_sha256":base}
            admitted=journal.admit(conn,"metadata",ref,expected_generation=journal.inspect(conn)["metadata"]["generation"],admitted_at=20)
            review=journal.review_intent(conn,"metadata",now=20)
            self.assertEqual(review["observation"]["status"],"absent")
            with journal.fenced_database_write(conn,"metadata",ref,generation=admitted["generation"],admitted_at=20):
                pass
            args={"generation":admitted["generation"],"reviewed_at":20,"review_sha256":review["review_sha256"],"confirmed":True,"now":21}
            with self.assertRaises(ValueError):
                journal.acknowledge_intent(conn,"metadata",**args)
            self.assertEqual(journal.inspect(conn)["metadata"]["phase"],"spent")
            fresh=journal.review_intent(conn,"metadata",now=21)
            self.assertFalse(fresh["observation"]["absence_proves_failure"])
            journal.acknowledge_intent(conn,"metadata",**{**args,"reviewed_at":21,"review_sha256":fresh["review_sha256"]})
            self.assertEqual(journal.inspect(conn)["metadata"]["phase"],"idle")

    def test_persistent_acknowledgement_wins_claim_body_gap(self):
        from contextlib import closing
        import sqlite3
        from cliplard import local_write_recovery as journal
        with database(self.data) as conn:
            base=self.read(conn)["base_sha256"]
            ref={"mode":"save","campaign_id":self.cid,"candidate_id":self.candidate,"platform":"youtube",
                 "revision":1,"sha256":"c"*64,"base_sha256":base}
            admitted=journal.admit(conn,"metadata",ref,expected_generation=journal.inspect(conn)["metadata"]["generation"],admitted_at=20)
        path=self.data/"cliplard.sqlite3"
        receipts=[]
        def acknowledge_in_gap():
            with closing(sqlite3.connect(path,timeout=0)) as reviewer:
                observed=journal.review_intent(reviewer,"metadata",now=21)
                self.assertEqual(observed["phase"],"spent")
                self.assertEqual(observed["observation"]["status"],"absent")
                receipts.append(journal.acknowledge_intent(reviewer,"metadata",
                    generation=observed["generation"],reviewed_at=21,
                    review_sha256=observed["review_sha256"],confirmed=True,now=21))
        class GapConnection(sqlite3.Connection):
            begins=0
            def execute(self,sql,parameters=()):
                if sql=="BEGIN IMMEDIATE":
                    self.begins+=1
                    if self.begins==2:
                        acknowledge_in_gap()
                return super().execute(sql,parameters)
        with closing(sqlite3.connect(path,factory=GapConnection)) as writer:
            with self.assertRaisesRegex(ValueError,"fence changed"):
                with journal.fenced_database_write(writer,"metadata",ref,generation=admitted["generation"],admitted_at=20):
                    self.fail("Acknowledged writer entered body")
            self.assertEqual(writer.begins,2)
            self.assertFalse(writer.in_transaction)
            self.assertEqual(len(receipts),1)
            self.assertTrue(receipts[0]["acknowledged"])
            self.assertEqual(journal.inspect(writer)["metadata"]["phase"],"idle")
            self.assertEqual(writer.execute("SELECT COUNT(*) FROM metadata_revisions").fetchone()[0],0)

    def test_persistent_acknowledgement_serializes_with_active_writer_and_rejects_reuse(self):
        from contextlib import closing
        import sqlite3
        from cliplard import local_write_recovery as journal
        with database(self.data) as conn:
            base=self.read(conn)["base_sha256"]
            ref={"mode":"save","campaign_id":self.cid,"candidate_id":self.candidate,"platform":"youtube",
                 "revision":1,"sha256":"c"*64,"base_sha256":base}
            admitted=journal.admit(conn,"metadata",ref,expected_generation=journal.inspect(conn)["metadata"]["generation"],admitted_at=20)
        path=self.data/"cliplard.sqlite3"
        with closing(sqlite3.connect(path,timeout=0)) as writer,closing(sqlite3.connect(path,timeout=0)) as reviewer:
            with journal.fenced_database_write(writer,"metadata",ref,generation=admitted["generation"],admitted_at=20):
                observed=journal.review_intent(reviewer,"metadata",now=21)
                self.assertEqual(observed["phase"],"spent")
                args={"generation":observed["generation"],"reviewed_at":21,"review_sha256":observed["review_sha256"],
                      "confirmed":True,"now":21}
                with self.assertRaises(sqlite3.OperationalError):
                    journal.acknowledge_intent(reviewer,"metadata",**args)
                self.assertFalse(reviewer.in_transaction)
            receipt=journal.acknowledge_intent(reviewer,"metadata",**args)
            self.assertEqual(journal.inspect(writer)["metadata"]["phase"],"idle")
            with self.assertRaises(ValueError):
                journal.acknowledge_intent(writer,"metadata",**args)
            second=journal.admit(writer,"metadata",ref,expected_generation=receipt["generation"],admitted_at=22)
            with self.assertRaises(ValueError):
                journal.acknowledge_intent(reviewer,"metadata",**{**args,"now":23})
            self.assertEqual(journal.inspect(reviewer)["metadata"],second)

    def test_local_journal_command_inventory_review_and_confirmed_acknowledgement(self):
        from contextlib import redirect_stdout,redirect_stderr
        from io import StringIO,BytesIO
        from cliplard.__main__ import main
        from cliplard import local_write_recovery as journal
        from cliplard.desktop_journal_recovery import report
        with database(self.data) as conn:
            base=self.read(conn)["base_sha256"]
            ref={"mode":"save","campaign_id":self.cid,"candidate_id":self.candidate,"platform":"youtube",
                 "revision":1,"sha256":"c"*64,"base_sha256":base}
            admitted=journal.admit(conn,"metadata",ref,expected_generation=journal.inspect(conn)["metadata"]["generation"],admitted_at=20)
        path=self.data/"cliplard.sqlite3"
        before=path.read_bytes()
        def command(request,expected=0):
            with patch("cliplard.__main__.sys.stdin") as stdin,patch("cliplard.desktop_journal_recovery.time.time",return_value=21),redirect_stdout(StringIO()) as out,redirect_stderr(StringIO()) as err:
                stdin.buffer=BytesIO(json.dumps(request).encode())
                self.assertEqual(main(["--data-dir",str(self.data),"desktop-journal-recovery"]),expected)
                return json.loads(out.getvalue()) if expected==0 else out.getvalue()+err.getvalue()
        inventory=command({"mode":"inventory"})
        self.assertEqual(inventory["result"]["inventory"],{"metadata":1,"subtitle":0,"draft":0,"reservation":0,"timeline":0,"caption":0})
        self.assertFalse(inventory["result"]["complete_inventory_checked"])
        self.assertNotIn(admitted["generation"],json.dumps(inventory))
        review=command({"mode":"review","kind":"metadata"})["result"]
        self.assertEqual(review["observation"]["status"],"absent")
        self.assertEqual(path.read_bytes(),before)
        args={"mode":"acknowledge","kind":"metadata","generation":review["generation"],
              "reviewed_at":21,"review_sha256":review["review_sha256"],"confirmed":True}
        for changed in ({"confirmed":1},{"now":21},{"review_sha256":"0"*64},{"kind":"draft"}):
            command({**args,**changed},expected=1)
        self.assertEqual(path.read_bytes(),before)
        receipt=command(args)
        self.assertFalse(receipt["read_only"])
        self.assertFalse(receipt["retry_authorized"])
        self.assertTrue(receipt["result"]["acknowledged"])
        command(args,expected=1)
        with database(self.data) as conn:
            self.assertEqual(journal.inspect(conn)["metadata"]["phase"],"idle")
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM metadata_revisions").fetchone()[0],0)

    def test_local_journal_command_rejects_unavailable_and_malformed_inventory(self):
        from cliplard.desktop_journal_recovery import report
        missing=self.root/"missing-journal"
        with self.assertRaises(OSError):
            report(missing,'{"mode":"inventory"}')
        self.assertFalse(missing.exists())
        for raw in ('{"mode":"inventory","mode":"review"}','{"mode":"inventory","kind":"metadata"}',
                    '{"mode":"review","kind":"draft"}','{"mode":"inventory","padding":"'+("x"*1024)+'"}'):
            with self.subTest(raw=raw[:60]),self.assertRaises(ValueError):
                report(self.data,raw)
        with database(self.data) as conn:
            conn.execute("DELETE FROM local_write_recovery WHERE kind='subtitle'")
        before=(self.data/"cliplard.sqlite3").read_bytes()
        with self.assertRaises(ValueError):
            report(self.data,'{"mode":"inventory"}')
        self.assertEqual((self.data/"cliplard.sqlite3").read_bytes(),before)

    def test_local_journal_acknowledgement_clock_sampled_after_lock(self):
        from cliplard import local_write_recovery as journal
        with database(self.data) as conn:
            base=self.read(conn)["base_sha256"]
            ref={"mode":"save","campaign_id":self.cid,"candidate_id":self.candidate,"platform":"youtube",
                 "revision":1,"sha256":"c"*64,"base_sha256":base}
            admitted=journal.admit(conn,"metadata",ref,expected_generation=journal.inspect(conn)["metadata"]["generation"],admitted_at=20)
            review=journal.review_intent(conn,"metadata",now=20)
            def expired_clock():
                self.assertTrue(conn.in_transaction)
                return 321
            with self.assertRaisesRegex(ValueError,"expired"):
                journal.acknowledge_intent(conn,"metadata",generation=admitted["generation"],reviewed_at=20,
                    review_sha256=review["review_sha256"],confirmed=True,clock=expired_clock)
            self.assertEqual(journal.inspect(conn)["metadata"],admitted)

    def test_staged_journal_metadata_preparation_matches_confirmed_writes(self):
        from cliplard import desktop_write_admission as admission,local_write_recovery as journal
        from cliplard.desktop_metadata_editor import report
        scope={"campaign_id":self.cid,"candidate_id":self.candidate,"platform":"youtube"}
        opened=report(self.data,json.dumps({**scope,"mode":"open"}),clock=self.clock)
        expected={"expected_revision":0,"expected_base_sha256":opened["base_sha256"],"expected_head_sha256":None}
        request={**scope,**expected,**{"metadata":{"title":"Private fixture title","description":"Example.","hashtags":[]}},"mode":"prepare"}
        prepared=report(self.data,json.dumps(request),clock=self.clock)
        save_request={**request,"mode":"save","confirmed":True,"plan_sha256":prepared["plan"]["plan_sha256"]}
        with database(self.data) as conn:
            before=journal.inspect(conn)
            changes=conn.total_changes
            result=admission.prepare(conn,"metadata",json.dumps(save_request),now=20)
            ref=result["reference"]
            self.assertEqual(ref,{**scope,"mode":"save","revision":1,"sha256":prepared["plan"]["payload_sha256"],"base_sha256":opened["base_sha256"]})
            self.assertEqual(result["expected_generation"],before["metadata"]["generation"])
            self.assertNotIn("Private fixture",json.dumps(result))
            for changed in ({"confirmed":False},{"plan_sha256":"0"*64},{"expected_base_sha256":"0"*64},{"mode":"prepare"}):
                with self.subTest(changed=changed),self.assertRaises(ValueError):
                    admission.prepare(conn,"metadata",json.dumps({**save_request,**changed}),now=20)
            self.assertEqual(conn.total_changes,changes)
            self.assertEqual(journal.inspect(conn),before)
            self.assertFalse(conn.in_transaction)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM metadata_revisions").fetchone()[0],0)
        saved=report(self.data,json.dumps(save_request),clock=self.clock)["current"]
        self.assertEqual((saved["revision"],saved["sha256"],saved["base_sha256"]),(ref["revision"],ref["sha256"],ref["base_sha256"]))
        approval={**scope,"mode":"approve","confirmed":True,"expected_revision":saved["revision"],
                  "expected_head_sha256":saved["sha256"],"expected_base_sha256":saved["base_sha256"]}
        with database(self.data) as conn:
            with self.assertRaises(ValueError):
                admission.prepare(conn,"metadata",json.dumps(save_request),now=20)
            result=admission.prepare(conn,"metadata",json.dumps(approval),now=20)
            self.assertEqual(result["reference"],{**ref,"mode":"approve"})
            self.assertIsNone(conn.execute("SELECT approved_at FROM metadata_revisions").fetchone()[0])
            admitted=journal.admit(conn,"metadata",result["reference"],expected_generation=result["expected_generation"],admitted_at=20)
            with self.assertRaises(ValueError):
                admission.prepare(conn,"metadata",json.dumps(approval),now=20)
            self.assertEqual(journal.inspect(conn)["metadata"],admitted)

    def test_unresolved_metadata_intent_blocks_ordinary_desktop_and_legacy_writers(self):
        from cliplard import local_write_recovery as journal
        from cliplard.desktop_metadata_editor import report
        scope={"campaign_id":self.cid,"candidate_id":self.candidate,"platform":"youtube"}
        with database(self.data) as conn:
            first=self.edit(conn,{"title":"First fixture","description":"","hashtags":[]})
            ref={**scope,"mode":"approve","revision":first["revision"],"sha256":first["sha256"],
                 "base_sha256":self.read(conn)["base_sha256"]}
            initial=journal.inspect(conn)
            admitted=journal.admit(conn,"metadata",ref,expected_generation=initial["metadata"]["generation"],admitted_at=20)
        approval={**scope,"mode":"approve","confirmed":True,"expected_revision":ref["revision"],
                  "expected_base_sha256":ref["base_sha256"],"expected_head_sha256":ref["sha256"]}
        request={**scope,"mode":"prepare","expected_revision":ref["revision"],
                 "expected_base_sha256":ref["base_sha256"],"expected_head_sha256":ref["sha256"],**{"metadata":{"title":"Second fixture","description":"","hashtags":[]}}}
        prepared=report(self.data,json.dumps(request),clock=self.clock)
        save_request={**request,"mode":"save","confirmed":True,"plan_sha256":prepared["plan"]["plan_sha256"]}
        for phase in ("ready","spent"):
            for payload in (approval,save_request):
                with self.assertRaisesRegex(ValueError,"Local recovery slot unavailable"):
                    report(self.data,json.dumps(payload),clock=self.clock)
            with database(self.data) as conn:
                for call in (lambda:self.edit(conn,{"title":"Second fixture","description":"","hashtags":[]}),lambda:self.review(conn,first)):
                    with self.assertRaisesRegex(ValueError,"Local recovery slot unavailable"):
                        call()
                    self.assertFalse(conn.in_transaction)
                self.assertEqual(conn.execute("SELECT revision,approved_at FROM metadata_revisions").fetchall(),[(1,None)])
                self.assertEqual(journal.inspect(conn)["metadata"]["phase"],phase)
                with conn:
                    conn.execute("BEGIN IMMEDIATE")
                    journal.require_idle_writer_locked(conn,"subtitle")
                if phase=="ready":
                    with journal.fenced_database_write(conn,"metadata",ref,generation=admitted["generation"],admitted_at=20):
                        pass
        with database(self.data) as conn:
            review=journal.review_intent(conn,"metadata",now=20)
            journal.acknowledge_intent(conn,"metadata",generation=review["generation"],reviewed_at=20,
                review_sha256=review["review_sha256"],confirmed=True,now=20)
        self.assertTrue(report(self.data,json.dumps(approval),clock=self.clock)["current"]["approved"])
        with database(self.data) as conn:
            # Even an unrelated malformed slot blocks the ordinary writer.
            conn.execute("DELETE FROM local_write_recovery WHERE kind=?",("subtitle",))
            conn.commit()
            with self.assertRaisesRegex(ValueError,"Incomplete local recovery inventory"):
                self.edit(conn,{"title":"Second fixture","description":"","hashtags":[]})
            self.assertFalse(conn.in_transaction)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM metadata_revisions").fetchone()[0],1)

    def test_staged_fenced_metadata_writes_revalidate_and_bound_receipts(self):
        from unittest.mock import patch
        from cliplard import desktop_write_admission as admission,local_write_recovery as journal
        from cliplard.desktop_metadata_editor import report
        scope={"campaign_id":self.cid,"candidate_id":self.candidate,"platform":"youtube"}
        opened=report(self.data,json.dumps({**scope,"mode":"open"}),clock=self.clock)
        prep={**scope,"mode":"prepare","expected_revision":0,
              "expected_head_sha256":None,"expected_base_sha256":opened["base_sha256"],**{"metadata":{"title":"First fixture","description":"","hashtags":[]}}}
        def confirmed(p):
            plan=report(self.data,json.dumps(p),clock=self.clock)["plan"]
            return {**p,"mode":"save","confirmed":True,"plan_sha256":plan["plan_sha256"]}
        request=confirmed(prep)
        different=confirmed({**prep,**{"metadata":{"title":"Different fixture","description":"","hashtags":[]}}})
        with database(self.data) as conn:
            def admit(r):
                p=admission.prepare(conn,"metadata",json.dumps(r),now=20)
                return journal.admit(conn,"metadata",p["reference"],expected_generation=p["expected_generation"],admitted_at=20)
            def run(record,r):
                return admission.execute_admitted(conn,"metadata",json.dumps(r),reference=record["reference"],
                    generation=record["generation"],admitted_at=record["admitted_at"],clock=self.clock)
            def clear():
                review=journal.review_intent(conn,"metadata",now=20)
                journal.acknowledge_intent(conn,"metadata",generation=review["generation"],reviewed_at=20,
                    review_sha256=review["review_sha256"],confirmed=True,now=20)
            record=admit(request)
            with self.assertRaisesRegex(ValueError,"Admitted write reference changed"):
                run(record,different)
            self.assertEqual(journal.inspect(conn)["metadata"]["phase"],"spent")
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM metadata_revisions").fetchone()[0],0)
            with self.assertRaises(ValueError):
                run(record,request)
            clear()
            record=admit(request)
            with patch("cliplard.desktop_write_admission.MAX_RECEIPT",1):
                with self.assertRaisesRegex(ValueError,"receipt too large"):
                    run(record,request)
            self.assertEqual(journal.inspect(conn)["metadata"]["phase"],"spent")
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM metadata_revisions").fetchone()[0],0)
            clear()
            record=admit(request)
            saved=run(record,request)
            self.assertTrue(saved["revision_written"])
            self.assertEqual(saved["current"]["sha256"],record["reference"]["sha256"])
            self.assertEqual(journal.inspect(conn)["metadata"]["phase"],"spent")
            clear()
            approval={**scope,"mode":"approve","confirmed":True,"expected_revision":1,
                      "expected_head_sha256":saved["current"]["sha256"],"expected_base_sha256":saved["base_sha256"]}
            record=admit(approval)
            with patch("cliplard.desktop_write_admission.MAX_RECEIPT",1):
                with self.assertRaisesRegex(ValueError,"receipt too large"):
                    run(record,approval)
            self.assertIsNone(conn.execute("SELECT approved_at FROM metadata_revisions").fetchone()[0])
            clear()
            record=admit(approval)
            self.assertTrue(run(record,approval)["approval_written"])
            self.assertEqual(conn.execute("SELECT revision,approved_at FROM metadata_revisions").fetchall(),[(1,20)])
            self.assertEqual(journal.inspect(conn)["metadata"]["phase"],"spent")
            clear()

    def test_desktop_metadata_cli_durable_admission_and_explicit_review(self):
        from contextlib import redirect_stdout,redirect_stderr
        from io import StringIO,BytesIO
        from cliplard.__main__ import main
        from cliplard import local_write_recovery as journal
        scope={"campaign_id":self.cid,"candidate_id":self.candidate,"platform":"youtube"}
        def call(command,request,expected=0):
            with patch("cliplard.__main__.sys.stdin") as stdin,redirect_stdout(StringIO()) as out,redirect_stderr(StringIO()):
                stdin.buffer=BytesIO(json.dumps(request).encode())
                self.assertEqual(main(["--data-dir",str(self.data),command]),expected)
                return json.loads(out.getvalue()) if expected==0 else None
        def editor(request,expected=0):
            return call("desktop-metadata-editor",request,expected)
        def clear(expected_status):
            inventory=call("desktop-journal-recovery",{"mode":"inventory"})
            self.assertEqual(inventory["result"]["inventory"],{"metadata":1,"subtitle":0,"draft":0,"reservation":0,"timeline":0,"caption":0})
            review=call("desktop-journal-recovery",{"mode":"review","kind":"metadata"})["result"]
            self.assertEqual(review["observation"]["status"],expected_status)
            self.assertNotIn("Private fixture title",json.dumps(review))
            call("desktop-journal-recovery",{"mode":"acknowledge","kind":"metadata",
                 "generation":review["generation"],"reviewed_at":review["observation"]["observed_at"],
                 "review_sha256":review["review_sha256"],"confirmed":True})
            return review
        opened=editor({**scope,"mode":"open"})
        prepared={**scope,"mode":"prepare","expected_revision":0,"expected_head_sha256":None,
                  "expected_base_sha256":opened["base_sha256"],
                  "metadata":{"title":"Private fixture title","description":"","hashtags":[]}}
        plan=editor(prepared)["plan"]
        request={**prepared,"mode":"save","confirmed":True,"plan_sha256":plan["plan_sha256"]}
        editor({**request,"plan_sha256":"0"*64},1)
        with database(self.data) as conn:
            self.assertEqual(journal.inspect(conn)["metadata"]["phase"],"idle")
        # Inject a failure between committed admission and body entry.
        with patch("cliplard.desktop_write_admission.execute_admitted",side_effect=ValueError("fixture interruption")):
            editor(request,1)
        with database(self.data) as conn:
            self.assertEqual(journal.inspect(conn)["metadata"]["phase"],"ready")
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM metadata_revisions").fetchone()[0],0)
        editor(request,1)
        self.assertEqual(clear("absent")["phase"],"ready")
        saved=editor(request)["current"]
        approval={**scope,"mode":"approve","confirmed":True,"expected_revision":1,
                  "expected_head_sha256":saved["sha256"],"expected_base_sha256":opened["base_sha256"]}
        editor(approval,1)
        observed=clear("matching")
        self.assertEqual(observed["phase"],"spent")
        self.assertEqual(observed["observation"]["approval_status"],"recorded_unapproved")
        self.assertTrue(editor(approval)["current"]["approved"])
        self.assertEqual(clear("matching")["observation"]["approval_status"],"recorded_approved")
        with database(self.data) as conn:
            self.assertEqual(journal.inspect(conn)["metadata"]["phase"],"idle")
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM metadata_revisions").fetchone()[0],1)

    def test_fresh_metadata_admission_serializes_preparation_and_retains_failure(self):
        from contextlib import closing
        import sqlite3
        from unittest.mock import patch
        from cliplard import desktop_write_admission as admission,local_write_recovery as journal
        from cliplard.desktop_metadata_editor import report
        scope={"campaign_id":self.cid,"candidate_id":self.candidate,"platform":"youtube"}
        opened=report(self.data,json.dumps({**scope,"mode":"open"}),clock=self.clock)
        prep={**scope,"mode":"prepare","expected_revision":0,"expected_head_sha256":None,
              "expected_base_sha256":opened["base_sha256"],**{"metadata":{"title":"Atomic fixture","description":"","hashtags":[]}}}
        request={**prep,"mode":"save","confirmed":True,
                 "plan_sha256":report(self.data,json.dumps(prep),clock=self.clock)["plan"]["plan_sha256"]}
        path=self.data/"cliplard.sqlite3"
        with closing(sqlite3.connect(path,timeout=0)) as other,database(self.data) as conn:
            before=journal.inspect(conn)
            samples=[]
            def locked_clock():
                self.assertTrue(conn.in_transaction)
                with self.assertRaises(sqlite3.OperationalError):
                    other.execute("BEGIN IMMEDIATE")
                self.assertFalse(other.in_transaction)
                samples.append(20)
                return 20
            # A backwards clock before admission commits no intent.
            times=iter((20,19))
            with self.assertRaisesRegex(ValueError,"clock regressed"):
                admission._admit_fresh(conn,"metadata",json.dumps(request),clock=lambda:next(times))
            self.assertEqual(journal.inspect(conn),before)
            self.assertFalse(conn.in_transaction)
            record=admission._admit_fresh(conn,"metadata",json.dumps(request),clock=locked_clock)
            self.assertEqual(samples,[20,20])
            self.assertFalse(conn.in_transaction)
            self.assertEqual(journal.inspect(other)["metadata"],record)
            # Another process cannot admit the same confirmed request.
            with self.assertRaisesRegex(ValueError,"Local recovery slot unavailable"):
                admission._admit_fresh(other,"metadata",json.dumps(request),clock=self.clock)
            self.assertEqual(journal.inspect(other)["metadata"],record)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM metadata_revisions").fetchone()[0],0)
            # Revoke eligibility after admission but before the body.
            revoke_local_permission(conn,self.cid,self.source)
            conn.commit()
            with self.assertRaises(ValueError):
                admission.execute_admitted(other,"metadata",json.dumps(request),reference=record["reference"],
                    generation=record["generation"],admitted_at=record["admitted_at"],clock=self.clock)
            self.assertEqual(journal.inspect(conn)["metadata"]["phase"],"spent")
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM metadata_revisions").fetchone()[0],0)
            review=journal.review_intent(conn,"metadata",now=20)
            self.assertEqual(review["observation"]["status"],"absent")
            self.assertFalse(review["observation"]["absence_proves_failure"])
            journal.acknowledge_intent(conn,"metadata",generation=review["generation"],reviewed_at=20,
                review_sha256=review["review_sha256"],confirmed=True,now=20)
            self.assertEqual(journal.inspect(other)["metadata"]["phase"],"idle")
            # Clearing recovery never grants eligibility.
            with self.assertRaises(ValueError):
                admission._admit_fresh(other,"metadata",json.dumps(request),clock=self.clock)
            self.assertEqual(journal.inspect(other)["metadata"]["phase"],"idle")
