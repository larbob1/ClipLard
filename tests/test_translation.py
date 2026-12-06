import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from cliplard.migrations import SCHEMA_VERSION
from cliplard.campaigns import create_campaign,set_paused
from cliplard.clip_candidates import generate_candidates,review_candidate,_row
from cliplard.clip_library import record_prepared,mark_export
from cliplard.eligibility import record_local_permission,revoke_local_permission
from cliplard.media_tools import MediaInfo
from cliplard.storage import database,register_candidate
from cliplard.transcription import Transcript,Segment
from cliplard.translation import open_editor,save,approve,export as export_translation,language,FixtureTranslator


class TranslationTests(unittest.TestCase):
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



    def read(self,conn,target="es"):
        return open_editor(conn,self.cid,self.clip,target,clock=self.clock)

    def edit(self,conn,texts=None,origin="fixture_v1",target="es",revision=None,base=None):
        current=self.read(conn,target)
        return save(conn,self.cid,self.clip,target,json.dumps({"origin":origin,"texts":texts if texts is not None else current["fixture_texts"]}),
                    expected_revision=revision if revision is not None else (current["current"]["revision"] if current["current"] else 0),
                    expected_base_sha256=base if base is not None else current["base_sha256"],clock=self.clock)

    def review(self,conn,ref,confirmed=True):
        return approve(conn,self.cid,self.clip,"es",ref["revision"],ref["sha256"],confirmed=confirmed,clock=self.clock)

    def write(self,conn,ref,path,confirmed=True):
        return export_translation(conn,self.cid,self.clip,"es",ref["revision"],ref["sha256"],path,confirmed=confirmed,clock=self.clock)

    def test_language_tags_and_exact_fixtures(self):
        self.assertEqual(language("pt-BR"),"pt-BR")
        for tag in ("EN","en-us","und","zxx","en_US","",None):
            with self.assertRaises(ValueError):
                language(tag)
        self.assertEqual(FixtureTranslator().translate("en","fr",("Example.",)),("Exemple.",))
        with self.assertRaises(ValueError):
            FixtureTranslator().translate("en","es",("Unsupported phrase.",))
        with database(self.data) as conn:
            self.assertIsNone(self.read(conn,"de")["fixture_texts"])
            with self.assertRaises(ValueError):
                self.read(conn,"en-US")

    def test_read_only_and_preserved_cue_timing(self):
        with database(self.data) as conn:
            before=conn.total_changes
            source=self.read(conn)
            self.assertEqual(source["fixture_texts"],["Ejemplo."])
            self.assertEqual(conn.total_changes,before)
            self.edit(conn)
            current=self.read(conn)["current"]
            self.assertEqual(current["cues"],[{**source["source_cues"][0],"text":"Ejemplo."}])
            self.assertFalse(current["approved"])

    def test_revision_persistence_and_review(self):
        with database(self.data) as conn:
            first=self.edit(conn)
            with self.assertRaises(ValueError):
                self.review(conn,first,confirmed=False)
            self.review(conn,first)
        with database(self.data) as conn:
            self.assertTrue(self.read(conn)["current"]["approved"])
            second=self.edit(conn,["Un ejemplo."],origin="manual")
            self.assertEqual(second["revision"],2)
            self.assertFalse(self.read(conn)["current"]["approved"])
            with self.assertRaises(ValueError):
                self.review(conn,first)
            self.assertIsNone(self.read(conn,"fr")["current"])

    def test_validation_and_conflicting_edit(self):
        with database(self.data) as conn:
            for texts,origin in (([],"manual"),(["x","y"],"manual"),([""],"manual"),
                                (["x\nx"],"manual"),(["x"*501],"manual"),(["wrong"],"fixture_v1")):
                with self.subTest(texts=texts,origin=origin),self.assertRaises(ValueError):
                    self.edit(conn,texts,origin=origin)
            self.edit(conn)
            for options in ({"revision":0},{"base":"0"*64}):
                with self.assertRaises(ValueError):
                    self.edit(conn,**options)

    def test_srt_vtt_export_review_and_no_overwrite(self):
        with database(self.data) as conn:
            ref=self.edit(conn,["Ejemplo & prueba <tag>."],origin="manual")
            srt=self.root/"es.srt"
            vtt=self.root/"es.vtt"
            with self.assertRaises(ValueError):
                self.write(conn,ref,srt)
            self.review(conn,ref)
            with self.assertRaises(ValueError):
                self.write(conn,ref,srt,confirmed=False)
            result=self.write(conn,ref,srt)
            self.assertEqual(result["sha256"],hashlib.sha256(srt.read_bytes()).hexdigest())
            self.assertIn("00:00:00,000 --> 00:00:04,000",srt.read_text())
            result=self.write(conn,ref,vtt)
            self.assertTrue(vtt.read_text().startswith("WEBVTT\n\n"))
            self.assertIn("00:00:00.000 --> 00:00:04.000",vtt.read_text())
            self.assertIn("&amp;",vtt.read_text())
            self.assertNotIn("<tag>",vtt.read_text())
            self.assertFalse(result["publishing_enabled"])
            original=srt.read_bytes()
            with self.assertRaises(FileExistsError):
                self.write(conn,ref,srt)
            self.assertEqual(srt.read_bytes(),original)

    def test_changed_export_and_revoked_permission(self):
        with database(self.data) as conn:
            ref=self.review(conn,self.edit(conn))
            path=self.root/"es.srt"
            self.output.write_bytes(b"changed")
            with self.assertRaises(ValueError):
                self.write(conn,ref,path)
            self.output.write_bytes(b"export bytes")
            revoke_local_permission(conn,self.cid,self.source)
            conn.commit()
            with self.assertRaises(ValueError):
                self.write(conn,ref,path)
            self.assertFalse(path.exists())

    def test_tampering_and_scope_rejected(self):
        with database(self.data) as conn:
            ref=self.edit(conn)
            other=create_campaign(conn,"Other").id
            conn.commit()
            with self.assertRaises(ValueError):
                open_editor(conn,other,self.clip,"es",clock=self.clock)
            conn.execute("UPDATE translation_revisions SET payload_json='{}'")
            conn.commit()
            with self.assertRaises(ValueError):
                self.read(conn)
            with self.assertRaises(ValueError):
                self.review(conn,ref)

    def test_schema35_upgrade(self):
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
            conn.execute("DROP TABLE IF EXISTS synthetic_learning_revisions")
            conn.execute("PRAGMA user_version=35")
        with database(self.data) as conn:
            self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0],SCHEMA_VERSION)
            self.assertIsNone(self.read(conn)["current"])

    def test_desktop_subtitle_read_only_prepare_preserves_timing(self):
        from cliplard.desktop_subtitle_editor import report
        selection={"mode":"open","campaign_id":self.cid,"clip_id":self.clip,"target_language":"es"}
        path=self.data/"cliplard.sqlite3"
        before=path.read_bytes()
        opened=report(self.data,json.dumps(selection),clock=self.clock)
        self.assertIsNone(opened["current"])
        self.assertEqual(opened["source_cues"],[{"start_ms":0,"end_ms":4000,"text":"Example."}])
        self.assertEqual(opened["fixture_texts"],["Ejemplo."])
        prep={**selection,"mode":"prepare","expected_revision":0,
              "expected_base_sha256":opened["base_sha256"],"expected_head_sha256":None,
              "texts":["Un ejemplo."]}
        result=report(self.data,json.dumps(prep),clock=self.clock)
        plan=result["plan"]
        self.assertEqual(plan["cue_count"],1)
        self.assertEqual(plan["duration_ms"],4000)
        self.assertEqual(plan["next_revision"],1)
        self.assertTrue(result["timing_preserved"])
        self.assertFalse(result["revision_written"])
        self.assertFalse(result["approval_written"])
        self.assertFalse(result["sidecar_written"])
        self.assertFalse(result["translation_accuracy_verified"])
        self.assertEqual(path.read_bytes(),before)
        self.assertEqual(report(self.data,json.dumps(prep),clock=lambda:21)["plan"],plan)
        with database(self.data) as conn:
            saved=self.edit(conn,prep["texts"],origin="manual")
        self.assertEqual(saved["sha256"],plan["payload_sha256"])
        with self.assertRaises(ValueError):
            report(self.data,json.dumps(prep),clock=self.clock)
        current=report(self.data,json.dumps(selection),clock=self.clock)
        self.assertEqual(current["current"]["texts"],prep["texts"])
        prep.update(expected_revision=1,expected_head_sha256=saved["sha256"])
        prior=report(self.data,json.dumps(prep),clock=self.clock)["plan"]
        with database(self.data) as conn:
            self.review(conn,saved)
        after=report(self.data,json.dumps(prep),clock=self.clock)["plan"]
        self.assertNotEqual(prior["plan_sha256"],after["plan_sha256"])
        self.assertEqual(after["expected_head_approved_at"],20)

    def test_desktop_subtitle_invalid_scope_and_bounds(self):
        from cliplard.desktop_subtitle_editor import report,_bounded
        selection={"mode":"open","campaign_id":self.cid,"clip_id":self.clip,"target_language":"es"}
        missing=self.root/"missing-subtitles"
        for change in ({"mode":"save"},{"target_language":"EN"},{"clip_id":"bad"},{"confirmed":True}):
            with self.assertRaises(ValueError):
                report(missing,json.dumps({**selection,**change}),clock=self.clock)
        with self.assertRaises(OSError):
            report(missing,json.dumps(selection),clock=self.clock)
        self.assertFalse(missing.exists())
        opened=report(self.data,json.dumps(selection),clock=self.clock)
        prep={**selection,"mode":"prepare","expected_revision":0,
              "expected_base_sha256":opened["base_sha256"],"expected_head_sha256":None,
              "texts":["Ejemplo."]}
        for change in ({"texts":[]},{"texts":["x","y"]},{"texts":["x"*501]},
                       {"texts":["x\ny"]},{"expected_head_sha256":"0"*64},{"expected_revision":True},
                       {"expected_base_sha256":"0"*64},{"target_language":"en-US"}):
            with self.assertRaises(ValueError):
                report(self.data,json.dumps({**prep,**change}),clock=self.clock)
        with self.assertRaises(ValueError):
            _bounded({"text":"😀"*10000})
        with database(self.data) as conn:
            self.edit(conn)
            conn.execute("UPDATE translation_revisions SET payload_json='{}'")
            conn.commit()
        with self.assertRaises(ValueError):
            report(self.data,json.dumps(selection),clock=self.clock)
        self.output.write_bytes(b"changed")
        with self.assertRaises(ValueError):
            report(self.data,json.dumps(selection),clock=self.clock)

    def test_desktop_subtitle_confirmed_save_and_approval(self):
        from cliplard.desktop_subtitle_editor import report
        selection={"mode":"open","campaign_id":self.cid,"clip_id":self.clip,"target_language":"es"}
        opened=report(self.data,json.dumps(selection),clock=self.clock)
        prep={**selection,"mode":"prepare","expected_revision":0,
              "expected_base_sha256":opened["base_sha256"],"expected_head_sha256":None,
              "texts":["Un ejemplo."]}
        plan=report(self.data,json.dumps(prep),clock=self.clock)["plan"]
        request={**prep,"mode":"save","confirmed":True,"plan_sha256":plan["plan_sha256"]}
        path=self.data/"cliplard.sqlite3"
        before=path.read_bytes()
        for changes in ({"confirmed":False},{"confirmed":1},{"plan_sha256":"0"*64},
                        {"texts":["Changed"]},{"expected_revision":1},{"expected_base_sha256":"0"*64}):
            with self.assertRaises(ValueError):
                report(self.data,json.dumps({**request,**changes}),clock=self.clock)
        self.assertEqual(path.read_bytes(),before)
        saved=report(self.data,json.dumps(request),clock=lambda:21)
        self.assertTrue(saved["revision_written"])
        self.assertFalse(saved["approval_written"])
        self.assertFalse(saved["current"]["approved"])
        self.assertEqual(saved["current"]["sha256"],plan["payload_sha256"])
        self.assertEqual(saved["plan"],plan)
        self.assertEqual(saved["source_cues"],opened["source_cues"])
        self.assertEqual(saved["current"]["created_at"],21)
        with self.assertRaises(ValueError):
            report(self.data,json.dumps(request),clock=lambda:22)
        approval={**selection,"mode":"approve","confirmed":True,
                  "expected_revision":1,"expected_base_sha256":saved["base_sha256"],
                  "expected_head_sha256":saved["current"]["sha256"]}
        for changes in ({"confirmed":False},{"expected_revision":0},{"expected_head_sha256":"0"*64},
                        {"expected_base_sha256":"0"*64},{"target_language":"fr"}):
            with self.assertRaises(ValueError):
                report(self.data,json.dumps({**approval,**changes}),clock=lambda:22)
        approved=report(self.data,json.dumps(approval),clock=lambda:22)
        self.assertTrue(approved["approval_written"])
        self.assertFalse(approved["revision_written"])
        self.assertEqual(approved["current"]["approved_at"],22)
        self.assertTrue(approved["current"]["approved"])
        self.assertEqual(approved["current"]["sha256"],saved["current"]["sha256"])
        self.assertEqual(approved["source_cues"],opened["source_cues"])
        self.assertFalse(approved["sidecar_written"])
        self.assertFalse(approved["publishing_enabled"])
        with self.assertRaises(ValueError):
            report(self.data,json.dumps(approval),clock=lambda:23)
        with database(self.data) as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM translation_revisions").fetchone()[0],1)
            self.assertEqual(self.read(conn)["current"]["cues"],[{**opened["source_cues"][0],"text":"Un ejemplo."}])

    def test_desktop_subtitle_write_receipt_rollback_and_stale_plan(self):
        from unittest.mock import patch
        from cliplard.desktop_subtitle_editor import report
        selection={"mode":"open","campaign_id":self.cid,"clip_id":self.clip,"target_language":"es"}
        with database(self.data) as conn:
            first=self.edit(conn)
        opened=report(self.data,json.dumps(selection),clock=self.clock)
        prep={**selection,"mode":"prepare","expected_revision":1,
              "expected_base_sha256":opened["base_sha256"],"expected_head_sha256":first["sha256"],
              "texts":["Next revision."]}
        plan=report(self.data,json.dumps(prep),clock=self.clock)["plan"]
        request={**prep,"mode":"save","confirmed":True,"plan_sha256":plan["plan_sha256"]}
        with database(self.data) as conn:
            self.review(conn,first)
        with self.assertRaises(ValueError):
            report(self.data,json.dumps(request),clock=lambda:21)
        request["plan_sha256"]=report(self.data,json.dumps(prep),clock=lambda:21)["plan"]["plan_sha256"]
        with patch("cliplard.desktop_subtitle_editor.MAX_RESPONSE",1):
            with self.assertRaises(ValueError):
                report(self.data,json.dumps(request),clock=lambda:21)
        with database(self.data) as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM translation_revisions").fetchone()[0],1)
        saved=report(self.data,json.dumps(request),clock=lambda:21)
        approval={**selection,"mode":"approve","confirmed":True,"expected_revision":2,
                  "expected_base_sha256":saved["base_sha256"],"expected_head_sha256":saved["current"]["sha256"]}
        with patch("cliplard.desktop_subtitle_editor.MAX_RESPONSE",1):
            with self.assertRaises(ValueError):
                report(self.data,json.dumps(approval),clock=lambda:22)
        with database(self.data) as conn:
            self.assertIsNone(conn.execute("SELECT approved_at FROM translation_revisions WHERE revision=2").fetchone()[0])
        self.output.write_bytes(b"changed")
        with self.assertRaises(ValueError):
            report(self.data,json.dumps(approval),clock=lambda:22)
        self.output.write_bytes(b"export bytes")
        with database(self.data) as conn:
            revoke_local_permission(conn,self.cid,self.source)
            conn.commit()
        with self.assertRaises(ValueError):
            report(self.data,json.dumps(approval),clock=lambda:22)
        missing=self.root/"missing-confirmed-subtitles"
        with self.assertRaises(OSError):
            report(missing,json.dumps(request),clock=lambda:22)
        self.assertFalse(missing.exists())

    def test_desktop_subtitle_cli_valid_roundtrip(self):
        import contextlib
        import io
        from unittest.mock import patch
        from cliplard.__main__ import main
        selection={"mode":"open","campaign_id":self.cid,"clip_id":self.clip,"target_language":"es"}
        def call(request,command="desktop-subtitle-editor",expected=0):
            with patch("cliplard.__main__.sys.stdin") as stdin,contextlib.redirect_stdout(io.StringIO()) as out,contextlib.redirect_stderr(io.StringIO()):
                stdin.buffer=io.BytesIO(json.dumps(request).encode())
                self.assertEqual(main(["--data-dir",str(self.data),command]),expected)
            return json.loads(out.getvalue()) if expected==0 else None
        def clear(approval_status):
            result=call({"mode":"inventory"},"desktop-journal-recovery")["result"]
            self.assertEqual(result["inventory"],{"metadata":0,"subtitle":1,"draft":0,"reservation":0,"timeline":0,"caption":0})
            review=call({"mode":"review","kind":"subtitle"},"desktop-journal-recovery")["result"]
            self.assertEqual(review["phase"],"spent")
            self.assertEqual(review["observation"]["status"],"matching")
            self.assertEqual(review["observation"]["approval_status"],approval_status)
            call({"mode":"acknowledge","kind":"subtitle","generation":review["generation"],
                  "reviewed_at":review["observation"]["observed_at"],
                  "review_sha256":review["review_sha256"],"confirmed":True},"desktop-journal-recovery")
        opened=call(selection)
        prepared={**selection,"mode":"prepare","expected_revision":0,
                  "expected_base_sha256":opened["base_sha256"],"expected_head_sha256":None,"texts":["Ejemplo."]}
        plan=call(prepared)["plan"]
        saved=call({**prepared,"mode":"save","confirmed":True,"plan_sha256":plan["plan_sha256"]})
        self.assertTrue(saved["revision_written"])
        approval={**selection,"mode":"approve","expected_revision":1,"confirmed":True,
                  "expected_base_sha256":opened["base_sha256"],"expected_head_sha256":saved["current"]["sha256"]}
        call(approval,expected=1)
        clear("recorded_unapproved")
        approved=call(approval)
        self.assertTrue(approved["approval_written"])
        self.assertTrue(approved["current"]["approved"])
        self.assertFalse(approved["sidecar_written"])
        clear("recorded_approved")

    def test_desktop_transcript_quality_scoped_read_only(self):
        import contextlib
        import io
        from unittest.mock import patch
        from cliplard.__main__ import main
        from cliplard.desktop_transcript_quality import report
        identifier="a"*32
        with database(self.data) as conn:
            conn.execute("""INSERT INTO transcripts SELECT ?,campaign_id,path,source_sha256,provider,model,
                simulated,audio_ms,created_at,payload_json FROM transcripts WHERE id='t'""",(identifier,))
            conn.commit()
        request={"mode":"transcript","campaign_id":self.cid,"record_id":identifier}
        path=self.data/"cliplard.sqlite3"
        before=path.read_bytes()
        result=report(self.data,json.dumps(request),clock=self.clock)
        self.assertEqual(result["quality"]["audio_ms"],6000)
        self.assertEqual(result["quality"]["segment_coverage_ms"],4000)
        self.assertEqual(result["quality"]["largest_untranscribed_gap_ms"],1000)
        self.assertEqual(result["quality"]["review_counts"]["missing_word_timing"],1)
        self.assertFalse(result["speech_accuracy_verified"])
        self.assertFalse(result["silence_verified"])
        self.assertIsNone(result["journal_sha256"])
        self.assertNotIn("Example.",json.dumps(result))
        self.assertNotIn(str(self.source),json.dumps(result))
        with patch("cliplard.__main__.sys.stdin") as stdin,contextlib.redirect_stdout(io.StringIO()) as out:
            stdin.buffer=io.BytesIO(json.dumps(request).encode())
            self.assertEqual(main(["--data-dir",str(self.data),"desktop-transcript-quality"]),0)
        self.assertEqual(json.loads(out.getvalue())["record_id"],identifier)
        self.assertEqual(path.read_bytes(),before)
        for changed in ({"campaign_id":"b"*32},{"record_id":"bad"},{"mode":"unknown"},{"confirmed":True}):
            with self.assertRaises(ValueError):
                report(self.data,json.dumps({**request,**changed}),clock=self.clock)
        with database(self.data) as conn:
            revoke_local_permission(conn,self.cid,self.source)
            conn.commit()
        with self.assertRaises(ValueError):
            report(self.data,json.dumps(request),clock=self.clock)
        missing=self.root/"missing-quality"
        with self.assertRaises(OSError):
            report(missing,json.dumps(request),clock=self.clock)
        self.assertFalse(missing.exists())

    def test_desktop_transcript_inventory_metadata_only_pagination(self):
        import contextlib
        import io
        from unittest.mock import patch
        from cliplard.__main__ import main
        from cliplard.desktop_transcript_inventory import report
        with database(self.data) as conn:
            # Existing fixture setup uses a legacy short ID; replace the
            # inventory-visible records with valid UUID-shaped identities.
            conn.execute("UPDATE transcripts SET simulated=1 WHERE id='t'")
            for i in range(27):
                conn.execute("""INSERT INTO transcripts SELECT ?,campaign_id,path,source_sha256,provider,model,
                    0,audio_ms,created_at,? FROM transcripts WHERE id='t'""",
                    (f"{i+1:032x}","PRIVATE-UNPARSED-PAYLOAD"))
            conn.commit()
        req={"mode":"transcript","campaign_id":self.cid,"page":0}
        before=(self.data/"cliplard.sqlite3").read_bytes()
        first=report(self.data,json.dumps(req),clock=self.clock)
        self.assertEqual(first["total"],27)
        self.assertEqual(len(first["items"]),25)
        self.assertEqual(first["items"][0]["id"],f"{1:032x}")
        self.assertFalse(first["record_eligibility_checked"])
        self.assertFalse(first["payload_integrity_checked"])
        self.assertNotIn("PRIVATE-UNPARSED-PAYLOAD",json.dumps(first))
        self.assertNotIn(str(self.source),json.dumps(first))
        last=report(self.data,json.dumps({**req,"page":399}),clock=self.clock)
        self.assertEqual(last["page"],1)
        self.assertEqual(len(last["items"]),2)
        self.assertEqual(last["items"][1]["id"],f"{27:032x}")
        for changes in ({"page":400},{"page":True},{"mode":"other"},{"campaign_id":"b"*32},{"extra":1}):
            with self.assertRaises(ValueError):
                report(self.data,json.dumps({**req,**changes}),clock=self.clock)
        with patch("cliplard.__main__.sys.stdin") as stdin,contextlib.redirect_stdout(io.StringIO()) as out:
            stdin.buffer=io.BytesIO(json.dumps(req).encode())
            self.assertEqual(main(["--data-dir",str(self.data),"desktop-transcript-inventory"]),0)
        self.assertEqual(json.loads(out.getvalue())["total"],27)
        self.assertEqual((self.data/"cliplard.sqlite3").read_bytes(),before)
        missing=self.root/"missing-inventory"
        with self.assertRaises(OSError):
            report(missing,json.dumps(req),clock=self.clock)
        self.assertFalse(missing.exists())

    def test_desktop_long_inventory_recorded_window_completeness(self):
        from cliplard.desktop_transcript_inventory import report
        complete="a"*32
        incomplete="b"*32
        with database(self.data) as conn:
            for identifier in (complete,incomplete):
                conn.execute("""INSERT INTO long_transcription_runs VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (identifier,self.cid,str(self.source),"c"*64,"fixture","synthetic","d"*64,1,"cpu",6000,3000,0,15))
            for identifier,index,state in ((complete,0,"completed"),(complete,1,"completed"),
                                            (incomplete,0,"completed"),(incomplete,1,"queued")):
                conn.execute("""INSERT INTO long_transcription_windows(run_id,window_index,state,attempts,payload_json,payload_sha256)
                    VALUES (?,?,?,?,?,?)""",(identifier,index,state,1,"not parsed" if state=="completed" else None,
                                               "e"*64 if state=="completed" else None))
            conn.commit()
        req={"mode":"long_run","campaign_id":self.cid,"page":0}
        result=report(self.data,json.dumps(req),clock=self.clock)
        self.assertEqual(result["total"],1)
        self.assertEqual(result["items"],[{"id":complete,"duration_ms":6000,"created_at":15,
                                         "simulated":True,"recorded_completed_windows":2}])
        self.assertFalse(result["media_integrity_checked"])
        with database(self.data) as conn:
            conn.execute("DELETE FROM long_transcription_windows WHERE run_id=? AND window_index=1",(complete,))
            conn.commit()
        with self.assertRaises(ValueError):
            report(self.data,json.dumps(req),clock=self.clock)

    def test_desktop_sidecar_exact_preparation_srt_vtt_and_legacy_export_parity(self):
        from cliplard.desktop_subtitle_sidecar import report
        from cliplard.publication_drafts import _digest,_json
        from unittest.mock import patch
        with database(self.data) as conn:
            base=self.read(conn)["base_sha256"]
            ref=self.edit(conn,[" Café\u2003 & <tag> {x} 😀 --> "],origin="manual")
            self.review(conn,ref)
        req={"campaign_id":self.cid,"clip_id":self.clip,"target_language":"es",
             "revision":ref["revision"],"translation_sha256":ref["sha256"],"source_sha256":base,
             "approved_at":20,"format":"srt"}
        db=self.data/"cliplard.sqlite3"
        before=db.read_bytes()
        expected={
            "srt":"1\n00:00:00,000 --> 00:00:04,000\nCafé & ＜tag＞ ｛x｝ 😀 --＞\n\n".encode("utf-8"),
            "vtt":"WEBVTT\n\n00:00:00.000 --> 00:00:04.000\nCafé &amp; ＜tag＞ ｛x｝ 😀 --＞\n\n".encode("utf-8")}
        for fmt in expected:
            with self.subTest(format=fmt):
                selection={**req,"format":fmt}
                with patch("os.link",side_effect=AssertionError("No writes")),patch("tempfile.TemporaryDirectory",side_effect=AssertionError("No staging")):
                    result=report(self.data,json.dumps(selection),clock=self.clock)
                p=result["plan"]
                self.assertEqual(p["payload_sha256"],hashlib.sha256(expected[fmt]).hexdigest())
                self.assertEqual(p["size_bytes"],len(expected[fmt]))
                self.assertEqual(p["plan_sha256"],_digest(_json({k:v for k,v in p.items() if k!="plan_sha256"})))
                self.assertEqual(p["cue_count"],1)
                self.assertFalse(result["sidecar_written"])
                self.assertFalse(result["publishing_enabled"])
                path=self.root/("expected."+fmt)
                with database(self.data) as conn:
                    receipt=self.write(conn,ref,path)
                self.assertEqual(path.read_bytes(),expected[fmt])
                self.assertEqual(receipt["sha256"],p["payload_sha256"])
        self.assertEqual(db.read_bytes(),before)

    def test_desktop_sidecar_rejects_unapproved_stale_and_changed_provenance(self):
        from cliplard.desktop_subtitle_sidecar import report
        with database(self.data) as conn:
            base=self.read(conn)["base_sha256"]
            ref=self.edit(conn)
        req={"campaign_id":self.cid,"clip_id":self.clip,"target_language":"es",
             "revision":ref["revision"],"translation_sha256":ref["sha256"],"source_sha256":base,
             "approved_at":20,"format":"vtt"}
        def call(r=req):
            return report(self.data,json.dumps(r),clock=self.clock)
        with self.assertRaises(ValueError):
            call()
        with database(self.data) as conn:
            self.review(conn,ref)
        self.assertTrue(call()["approval_checked"])
        for changes in ({"revision":True},{"approved_at":False},{"approved_at":19},
                        {"translation_sha256":"0"*64},{"source_sha256":"0"*64},
                        {"format":"ass"},{"target_language":"fr"},{"campaign_id":"0"*32},
                        {"destination":str(self.root/"private.vtt")}):
            with self.subTest(changes=changes),self.assertRaises(ValueError):
                call({**req,**changes})
        self.output.write_bytes(b"changed")
        with self.assertRaises(ValueError):
            call()
        self.output.write_bytes(b"export bytes")
        with database(self.data) as conn:
            self.edit(conn,["New"],origin="manual")
        with self.assertRaises(ValueError):
            call()
        with database(self.data) as conn:
            revoke_local_permission(conn,self.cid,self.source)
            conn.commit()
        with self.assertRaises(ValueError):
            call()
        self.assertEqual(list(self.root.glob("*.vtt")),[])

    def test_desktop_sidecar_cli_bounds_and_missing_database(self):
        from cliplard.desktop_subtitle_sidecar import report
        from cliplard.__main__ import main
        from unittest.mock import patch
        from contextlib import redirect_stdout
        from io import BytesIO,StringIO
        with database(self.data) as conn:
            base=self.read(conn)["base_sha256"]
            ref=self.edit(conn)
            self.review(conn,ref)
        req={"campaign_id":self.cid,"clip_id":self.clip,"target_language":"es",
             "revision":ref["revision"],"translation_sha256":ref["sha256"],"source_sha256":base,
             "approved_at":20,"format":"srt"}
        with patch("cliplard.__main__.sys.stdin") as stdin,redirect_stdout(StringIO()) as out:
            stdin.buffer=BytesIO(json.dumps(req).encode())
            self.assertEqual(main(["--data-dir",str(self.data),"desktop-subtitle-sidecar"]),0)
            self.assertTrue(json.loads(out.getvalue())["read_only"])
        with patch("cliplard.desktop_subtitle_sidecar.MAX_RESPONSE",1):
            with self.assertRaises(ValueError):
                report(self.data,json.dumps(req),clock=self.clock)
        missing=self.root/"missing-sidecar"
        with self.assertRaises((OSError,ValueError)):
            report(missing,json.dumps(req),clock=self.clock)
        self.assertFalse(missing.exists())

    def _managed_sidecar_selection(self,fmt="srt"):
        from cliplard.desktop_subtitle_sidecar import report
        with database(self.data) as conn:
            base=self.read(conn)["base_sha256"]
            ref=self.edit(conn,["Ejemplo & café 😀"],origin="manual")
            self.review(conn,ref)
        req={"campaign_id":self.cid,"clip_id":self.clip,"target_language":"es",
             "revision":ref["revision"],"translation_sha256":ref["sha256"],"source_sha256":base,
             "approved_at":20,"format":fmt}
        plan=report(self.data,json.dumps(req),clock=self.clock)["plan"]
        return req,plan

    def test_desktop_managed_sidecar_confirmed_exact_bytes_and_no_overwrite(self):
        from cliplard.desktop_subtitle_export import report,DIRECTORY
        from cliplard.desktop_subtitle_sidecar import report as prepare
        from unittest.mock import patch
        req,plan=self._managed_sidecar_selection()
        db=self.data/"cliplard.sqlite3"
        before=db.read_bytes()
        directory=self.data/DIRECTORY
        exact={**req,"confirmed":True,"plan_sha256":plan["plan_sha256"]}
        for bad in ({"confirmed":False},{"plan_sha256":"0"*64},{"destination":str(self.root/"bad.srt")},{"format":"vtt"}):
            with self.subTest(bad=bad),self.assertRaises(ValueError):
                report(self.data,json.dumps({**exact,**bad}),clock=self.clock)
        with patch("cliplard.desktop_subtitle_export.MAX_RESPONSE",1):
            with self.assertRaises(ValueError):
                report(self.data,json.dumps(exact),clock=self.clock)
        self.assertFalse(directory.exists())
        for fmt in ("srt","vtt"):
            selection={**req,"format":fmt}
            plan=prepare(self.data,json.dumps(selection),clock=self.clock)["plan"]
            confirmed={**selection,"confirmed":True,"plan_sha256":plan["plan_sha256"]}
            result=report(self.data,json.dumps(confirmed),clock=self.clock)
            name=result["destination"]["filename"]
            path=directory/name
            self.assertEqual(path.suffix,"."+fmt)
            self.assertEqual(result["payload_sha256"],hashlib.sha256(path.read_bytes()).hexdigest())
            self.assertEqual(result["size_bytes"],len(path.read_bytes()))
            self.assertEqual(result["payload_sha256"],plan["payload_sha256"])
            self.assertTrue(result["non_overwriting"])
            self.assertFalse(result["publishing_enabled"])
            self.assertNotIn(str(self.data),json.dumps(result))
            original=path.read_bytes()
            with self.assertRaises(FileExistsError):
                report(self.data,json.dumps(confirmed),clock=self.clock)
            self.assertEqual(path.read_bytes(),original)
        self.assertEqual(len(list(directory.iterdir())),2)
        self.assertEqual(list(self.data.glob(".cliplard-sidecar-*")),[])
        self.assertEqual(db.read_bytes(),before)

    def test_desktop_managed_sidecar_rejects_stale_and_link_failure(self):
        from cliplard.desktop_subtitle_export import report,DIRECTORY
        from unittest.mock import patch
        req,plan=self._managed_sidecar_selection("vtt")
        confirmed={**req,"confirmed":True,"plan_sha256":plan["plan_sha256"]}
        directory=self.data/DIRECTORY
        with patch("os.link",side_effect=OSError("Hard links unavailable")):
            with self.assertRaises(OSError):
                report(self.data,json.dumps(confirmed),clock=self.clock)
        self.assertEqual(list(directory.iterdir()),[])
        self.assertEqual(list(self.data.glob(".cliplard-sidecar-*")),[])
        self.output.write_bytes(b"changed")
        with self.assertRaises(ValueError):
            report(self.data,json.dumps(confirmed),clock=self.clock)
        self.output.write_bytes(b"export bytes")
        with database(self.data) as conn:
            revoke_local_permission(conn,self.cid,self.source)
            conn.commit()
        with self.assertRaises(ValueError):
            report(self.data,json.dumps(confirmed),clock=self.clock)
        self.assertEqual(list(directory.iterdir()),[])

    def test_desktop_managed_sidecar_refuses_redirected_destination_and_cli(self):
        from cliplard.desktop_subtitle_export import report,DIRECTORY
        from cliplard.__main__ import main
        from unittest.mock import patch
        from contextlib import redirect_stdout
        from io import BytesIO,StringIO
        req,plan=self._managed_sidecar_selection()
        confirmed={**req,"confirmed":True,"plan_sha256":plan["plan_sha256"]}
        directory=self.data/DIRECTORY
        directory.write_bytes(b"not a directory")
        with self.assertRaises(ValueError):
            report(self.data,json.dumps(confirmed),clock=self.clock)
        self.assertEqual(directory.read_bytes(),b"not a directory")
        directory.unlink()
        outside=self.root/"outside"
        outside.mkdir()
        try:
            directory.symlink_to(outside,target_is_directory=True)
        except (OSError,NotImplementedError):
            pass
        else:
            with self.assertRaises(ValueError):
                report(self.data,json.dumps(confirmed),clock=self.clock)
            self.assertEqual(list(outside.iterdir()),[])
            directory.unlink()
        with patch("cliplard.__main__.sys.stdin") as stdin,redirect_stdout(StringIO()) as out:
            stdin.buffer=BytesIO(json.dumps(confirmed).encode())
            self.assertEqual(main(["--data-dir",str(self.data),"desktop-subtitle-export"]),0)
            receipt=json.loads(out.getvalue())
        self.assertTrue(receipt["sidecar_written"])
        self.assertTrue((directory/receipt["destination"]["filename"]).is_file())

    def _managed_recovery_reference(self,fmt="srt"):
        req,plan=self._managed_sidecar_selection(fmt)
        return {"selection":req,"plan_sha256":plan["plan_sha256"],
                "payload_sha256":plan["payload_sha256"],"size_bytes":plan["size_bytes"],
                "cue_count":plan["cue_count"],"prepared_at":20}

    def test_desktop_subtitle_recovery_absent_matching_conflicting_without_database(self):
        from cliplard.desktop_subtitle_recovery import report
        from cliplard.desktop_subtitle_export import report as export,DIRECTORY
        from unittest.mock import patch
        ref=self._managed_recovery_reference()
        directory=self.data/DIRECTORY
        def inspect():
            return report(self.data,json.dumps(ref),clock=self.clock)
        self.assertEqual(inspect()["status"],"absent")
        self.assertFalse(directory.exists())
        receipt=export(self.data,json.dumps({**ref["selection"],"confirmed":True,
                       "plan_sha256":ref["plan_sha256"]}),clock=self.clock)
        path=directory/receipt["destination"]["filename"]
        original=path.read_bytes()
        with database(self.data) as conn:
            revoke_local_permission(conn,self.cid,self.source)
            conn.commit()
        self.output.unlink()
        db=self.data/"cliplard.sqlite3"
        before=db.read_bytes()
        with patch("sqlite3.connect",side_effect=AssertionError("No database access")),patch("os.link",side_effect=AssertionError("No writes")):
            observed=inspect()
            self.assertEqual(observed["status"],"matching")
            self.assertTrue(observed["file_bytes_checked"])
            self.assertEqual(observed["file"],{"size_bytes":len(original),"sha256":hashlib.sha256(original).hexdigest()})
            self.assertFalse(observed["write_attempt_verified"])
            self.assertFalse(observed["approval_checked"])
            self.assertFalse(observed["publishing_enabled"])
            self.assertNotIn(str(self.data),json.dumps(observed))
            self.assertNotIn("Ejemplo",json.dumps(observed))
            path.write_bytes(b"x"*len(original))
            self.assertEqual(inspect()["status"],"conflicting")
            path.write_bytes(b"")
            self.assertEqual(inspect()["file"]["size_bytes"],0)
            self.assertEqual(inspect()["status"],"conflicting")
            path.unlink()
            missing=inspect()
            self.assertEqual(missing["status"],"absent")
            self.assertFalse(missing["file_bytes_checked"])
            self.assertFalse(missing["absence_proves_failure"])
        self.assertEqual(db.read_bytes(),before)
        self.assertEqual(list(directory.iterdir()),[])

    def test_desktop_subtitle_recovery_rejects_unsafe_files_and_reference(self):
        from cliplard.desktop_subtitle_recovery import report
        from cliplard.desktop_subtitle_export import DIRECTORY,filename
        from cliplard.captions import MAX_BYTES
        from unittest.mock import patch
        import os
        ref=self._managed_recovery_reference("vtt")
        def inspect(r=ref):
            return report(self.data,json.dumps(r),clock=self.clock)
        for bad in ({"payload_sha256":"bad"},{"plan_sha256":"0"},{"size_bytes":True},
                    {"size_bytes":MAX_BYTES+1},{"cue_count":0},{"prepared_at":21},
                    {"selection":{**ref["selection"],"format":"../vtt"}},
                    {"destination":str(self.root/"private.vtt")}):
            with self.subTest(bad=bad),self.assertRaises(ValueError):
                inspect({**ref,**bad})
        directory=self.data/DIRECTORY
        directory.mkdir()
        path=directory/filename(ref["selection"],ref["plan_sha256"])
        path.mkdir()
        with self.assertRaises(ValueError):
            inspect()
        path.rmdir()
        path.write_bytes(b"x"*(MAX_BYTES+1))
        with patch("os.open",side_effect=AssertionError("Oversized file must not open")):
            with self.assertRaises(ValueError):
                inspect()
        path.unlink()
        outside=self.root/"outside.txt"
        outside.write_bytes(b"private")
        try:
            path.symlink_to(outside)
        except (OSError,NotImplementedError):
            pass
        else:
            with self.assertRaises(ValueError):
                inspect()
            path.unlink()
        os.link(outside,path)
        with self.assertRaises(ValueError):
            inspect()
        path.unlink()
        self.assertEqual(outside.read_bytes(),b"private")
        directory.rmdir()
        outside_dir=self.root/"outside-dir"
        outside_dir.mkdir()
        try:
            directory.symlink_to(outside_dir,target_is_directory=True)
        except (OSError,NotImplementedError):
            pass
        else:
            with self.assertRaises(ValueError):
                inspect()
            self.assertEqual(list(outside_dir.iterdir()),[])
            directory.unlink()

    def test_desktop_subtitle_recovery_cli_and_no_initialization(self):
        from cliplard.desktop_subtitle_recovery import report
        from cliplard.__main__ import main
        from unittest.mock import patch
        from contextlib import redirect_stdout
        from io import BytesIO,StringIO
        ref=self._managed_recovery_reference()
        with patch("cliplard.__main__.sys.stdin") as stdin,redirect_stdout(StringIO()) as out:
            stdin.buffer=BytesIO(json.dumps(ref).encode())
            self.assertEqual(main(["--data-dir",str(self.data),"desktop-subtitle-recovery"]),0)
            result=json.loads(out.getvalue())
        self.assertTrue(result["read_only"])
        self.assertEqual(result["status"],"absent")
        missing=self.root/"missing-recovery"
        with self.assertRaises((OSError,ValueError)):
            report(missing,json.dumps(ref),clock=self.clock)
        self.assertFalse(missing.exists())

    def test_shared_subtitle_canonical_byte_parity(self):
        from cliplard.captions import Cue,encode_srt
        from cliplard.translation import _translated,encode_vtt
        from cliplard.desktop_subtitle_editor import _texts
        golden=json.loads((Path(__file__).parent/"fixtures"/"subtitle_parity_v1.json").read_text(encoding="utf-8"))
        self.assertEqual(golden["schema_version"],1)
        for case in golden["cases"]:
            with self.subTest(case=case["id"]):
                source=tuple(Cue(**cue) for cue in case["source"])
                encode_srt(source,duration_ms=case["duration_ms"])
                translated=_translated(source,_texts(case["texts"]))
                for encoder,key in ((encode_srt,"srt"),(encode_vtt,"vtt")):
                    payload=encoder(translated,duration_ms=case["duration_ms"])
                    expected=case[key].encode("utf-8")
                    self.assertEqual(payload,expected)
                    self.assertEqual(hashlib.sha256(payload).digest(),hashlib.sha256(expected).digest())
        for text in golden["invalid_texts"]:
            with self.subTest(text=repr(text)),self.assertRaises(ValueError):
                _texts([text])
        self.assertEqual(_texts(["\U0001f600"*500]),["\U0001f600"*500])
        with self.assertRaises(ValueError):
            _texts(["\U0001f600"*501])

    def test_historical_translation_recovery_survives_supersession_and_missing_media(self):
        from unittest.mock import patch
        from cliplard.desktop_translation_recovery import report
        with database(self.data) as conn:
            base=self.read(conn)["base_sha256"]
            first=self.edit(conn,["Private fixture translation"],origin="manual")
            self.review(conn,first)
            second=self.edit(conn,["Later fixture"],origin="manual")
            revoke_local_permission(conn,self.cid,self.source)
            conn.commit()
        self.source.unlink()
        self.output.unlink()
        ref={"mode":"approve","campaign_id":self.cid,"clip_id":self.clip,"target_language":"es",
             "revision":1,"sha256":first["sha256"],"base_sha256":base}
        path=self.data/"cliplard.sqlite3"
        before=path.read_bytes()
        with patch("cliplard.translation._source",side_effect=AssertionError("no current source")):
            result=report(self.data,json.dumps(ref),clock=self.clock)
        self.assertEqual((result["status"],result["approval_status"]),("matching","recorded_approved"))
        self.assertEqual(result["head"]["sha256"],second["sha256"])
        self.assertEqual(result["target"]["revision"],1)
        self.assertEqual(result["export_state"],"exported")
        for flag in ("texts_disclosed","source_bytes_checked","export_bytes_checked","current_eligibility_checked",
                     "cue_alignment_checked","write_attempt_verified","absence_proves_failure","publishing_enabled"):
            self.assertIs(result[flag],False)
        self.assertNotIn("Private fixture translation",json.dumps(result))
        self.assertEqual(path.read_bytes(),before)
        conflict=report(self.data,json.dumps({**ref,"base_sha256":"0"*64}),clock=self.clock)
        self.assertEqual((conflict["status"],conflict["approval_status"]),("conflicting","unknown"))
        absent=report(self.data,json.dumps({**ref,"revision":3}),clock=self.clock)
        self.assertEqual(absent["status"],"absent")
        other=report(self.data,json.dumps({**ref,"target_language":"fr"}),clock=self.clock)
        self.assertEqual((other["status"],other["head"]),("absent",None))

    def test_historical_translation_recovery_validates_scope_and_stored_text_shape(self):
        from cliplard.desktop_translation_recovery import report
        with database(self.data) as conn:
            base=self.read(conn)["base_sha256"]
            first=self.edit(conn)
            other=create_campaign(conn,"Other").id
            conn.commit()
        ref={"mode":"save","campaign_id":self.cid,"clip_id":self.clip,"target_language":"es",
             "revision":1,"sha256":first["sha256"],"base_sha256":base}
        self.assertEqual(report(self.data,json.dumps(ref),clock=self.clock)["approval_status"],"recorded_unapproved")
        for changed in ({"campaign_id":other},{"clip_id":"0"*32},{"revision":True},{"mode":"open"},
                        {"target_language":"EN"},{"sha256":"x"},{"path":"fixture"}):
            with self.subTest(changed=changed),self.assertRaises(ValueError):
                report(self.data,json.dumps({**ref,**changed}),clock=self.clock)
        with self.assertRaises(ValueError):
            report(self.data,json.dumps(ref),clock=lambda:19)
        missing=self.root/"missing-translation-recovery"
        with self.assertRaises(OSError):
            report(missing,json.dumps(ref),clock=self.clock)
        self.assertFalse(missing.exists())
        with database(self.data) as conn:
            raw,digest=conn.execute("SELECT payload_json,payload_sha256 FROM translation_revisions").fetchone()
            data=json.loads(raw)
            malformed=[raw+" ",raw.replace('"schema_version":1','"schema_version":1,"schema_version":1')]
            for changed in ({"texts":[]},{"texts":["x"*501]},{"texts":[""]},{"source_language":"es"},{"schema_version":True}):
                malformed.append(json.dumps({**data,**changed},sort_keys=True,separators=(",",":"),ensure_ascii=True))
            for bad in malformed:
                conn.execute("UPDATE translation_revisions SET payload_json=?,payload_sha256=?",
                             (bad,hashlib.sha256(bad.encode()).hexdigest()))
                conn.commit()
                with self.assertRaises(ValueError):
                    report(self.data,json.dumps(ref),clock=self.clock)
            conn.execute("UPDATE translation_revisions SET payload_json=?,payload_sha256=?",(raw,digest))
            conn.commit()
        self.assertEqual(report(self.data,json.dumps(ref),clock=self.clock)["status"],"matching")

    def test_historical_translation_recovery_rejects_regressed_head_chronology(self):
        from cliplard.desktop_translation_recovery import report
        with database(self.data) as conn:
            base=self.read(conn)["base_sha256"]
            first=self.edit(conn)
            self.review(conn,first)
            self.edit(conn,["Second fixture"],origin="manual")
            conn.execute("UPDATE translation_revisions SET approved_at=21 WHERE revision=1")
            conn.commit()
        ref={"mode":"approve","campaign_id":self.cid,"clip_id":self.clip,"target_language":"es",
             "revision":1,"sha256":first["sha256"],"base_sha256":base}
        with self.assertRaises(ValueError):
            report(self.data,json.dumps(ref),clock=lambda:22)

    def test_persistent_translation_acknowledgement_uses_recorded_only_evidence(self):
        from unittest.mock import patch
        from cliplard import local_write_recovery as journal
        with database(self.data) as conn:
            base=self.read(conn)["base_sha256"]
            first=self.edit(conn,["Private translation fixture"],origin="manual")
            ref={"mode":"save","campaign_id":self.cid,"clip_id":self.clip,"target_language":"es",
                 "revision":1,"sha256":first["sha256"],"base_sha256":base}
            admitted=journal.admit(conn,"subtitle",ref,expected_generation=journal.inspect(conn)["subtitle"]["generation"],admitted_at=20)
            self.source.unlink()
            self.output.unlink()
            with patch("cliplard.translation._source",side_effect=AssertionError("no source access")):
                review=journal.review_intent(conn,"subtitle",now=20)
                self.assertEqual(review["observation"]["status"],"matching")
                self.assertNotIn("Private translation fixture",json.dumps(review))
                args={"generation":admitted["generation"],"reviewed_at":20,"review_sha256":review["review_sha256"],"confirmed":True,"now":21}
                raw,digest=conn.execute("SELECT payload_json,payload_sha256 FROM translation_revisions").fetchone()
                conn.execute("UPDATE translation_revisions SET payload_json=payload_json||' '")
                conn.commit()
                with self.assertRaises(ValueError):
                    journal.acknowledge_intent(conn,"subtitle",**args)
                self.assertEqual(journal.inspect(conn)["subtitle"],admitted)
                conn.execute("UPDATE translation_revisions SET payload_json=?,payload_sha256=?",(raw,digest))
                conn.commit()
                result=journal.acknowledge_intent(conn,"subtitle",**args)
                self.assertFalse(result["publishing_enabled"])
                self.assertEqual(journal.inspect(conn)["subtitle"]["phase"],"idle")
                self.assertEqual(conn.execute("SELECT payload_json,payload_sha256 FROM translation_revisions").fetchone(),(raw,digest))

    def test_staged_journal_subtitle_preparation_matches_confirmed_writes(self):
        from cliplard import desktop_write_admission as admission,local_write_recovery as journal
        from cliplard.desktop_subtitle_editor import report
        scope={"campaign_id":self.cid,"clip_id":self.clip,"target_language":"es"}
        opened=report(self.data,json.dumps({**scope,"mode":"open"}),clock=self.clock)
        expected={"expected_revision":0,"expected_base_sha256":opened["base_sha256"],"expected_head_sha256":None}
        request={**scope,**expected,**{"texts":["Private fixture translation"]},"mode":"prepare"}
        prepared=report(self.data,json.dumps(request),clock=self.clock)
        save_request={**request,"mode":"save","confirmed":True,"plan_sha256":prepared["plan"]["plan_sha256"]}
        with database(self.data) as conn:
            before=journal.inspect(conn)
            changes=conn.total_changes
            result=admission.prepare(conn,"subtitle",json.dumps(save_request),now=20)
            ref=result["reference"]
            self.assertEqual(ref,{**scope,"mode":"save","revision":1,"sha256":prepared["plan"]["payload_sha256"],"base_sha256":opened["base_sha256"]})
            self.assertEqual(result["expected_generation"],before["subtitle"]["generation"])
            self.assertNotIn("Private fixture",json.dumps(result))
            for changed in ({"confirmed":False},{"plan_sha256":"0"*64},{"expected_base_sha256":"0"*64},{"mode":"prepare"}):
                with self.subTest(changed=changed),self.assertRaises(ValueError):
                    admission.prepare(conn,"subtitle",json.dumps({**save_request,**changed}),now=20)
            self.assertEqual(conn.total_changes,changes)
            self.assertEqual(journal.inspect(conn),before)
            self.assertFalse(conn.in_transaction)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM translation_revisions").fetchone()[0],0)
        saved=report(self.data,json.dumps(save_request),clock=self.clock)["current"]
        self.assertEqual((saved["revision"],saved["sha256"],saved["base_sha256"]),(ref["revision"],ref["sha256"],ref["base_sha256"]))
        approval={**scope,"mode":"approve","confirmed":True,"expected_revision":saved["revision"],
                  "expected_head_sha256":saved["sha256"],"expected_base_sha256":saved["base_sha256"]}
        with database(self.data) as conn:
            with self.assertRaises(ValueError):
                admission.prepare(conn,"subtitle",json.dumps(save_request),now=20)
            result=admission.prepare(conn,"subtitle",json.dumps(approval),now=20)
            self.assertEqual(result["reference"],{**ref,"mode":"approve"})
            self.assertIsNone(conn.execute("SELECT approved_at FROM translation_revisions").fetchone()[0])
            admitted=journal.admit(conn,"subtitle",result["reference"],expected_generation=result["expected_generation"],admitted_at=20)
            with self.assertRaises(ValueError):
                admission.prepare(conn,"subtitle",json.dumps(approval),now=20)
            self.assertEqual(journal.inspect(conn)["subtitle"],admitted)

    def test_unresolved_subtitle_intent_blocks_ordinary_desktop_and_legacy_writers(self):
        from cliplard import local_write_recovery as journal
        from cliplard.desktop_subtitle_editor import report
        scope={"campaign_id":self.cid,"clip_id":self.clip,"target_language":"es"}
        with database(self.data) as conn:
            first=self.edit(conn)
            ref={**scope,"mode":"approve","revision":first["revision"],"sha256":first["sha256"],
                 "base_sha256":self.read(conn)["base_sha256"]}
            initial=journal.inspect(conn)
            admitted=journal.admit(conn,"subtitle",ref,expected_generation=initial["subtitle"]["generation"],admitted_at=20)
        approval={**scope,"mode":"approve","confirmed":True,"expected_revision":ref["revision"],
                  "expected_base_sha256":ref["base_sha256"],"expected_head_sha256":ref["sha256"]}
        request={**scope,"mode":"prepare","expected_revision":ref["revision"],
                 "expected_base_sha256":ref["base_sha256"],"expected_head_sha256":ref["sha256"],**{"texts":["Second fixture"]}}
        prepared=report(self.data,json.dumps(request),clock=self.clock)
        save_request={**request,"mode":"save","confirmed":True,"plan_sha256":prepared["plan"]["plan_sha256"]}
        for phase in ("ready","spent"):
            for payload in (approval,save_request):
                with self.assertRaisesRegex(ValueError,"Local recovery slot unavailable"):
                    report(self.data,json.dumps(payload),clock=self.clock)
            with database(self.data) as conn:
                for call in (lambda:self.edit(conn,["Second fixture"],origin="manual"),lambda:self.review(conn,first)):
                    with self.assertRaisesRegex(ValueError,"Local recovery slot unavailable"):
                        call()
                    self.assertFalse(conn.in_transaction)
                self.assertEqual(conn.execute("SELECT revision,approved_at FROM translation_revisions").fetchall(),[(1,None)])
                self.assertEqual(journal.inspect(conn)["subtitle"]["phase"],phase)
                with conn:
                    conn.execute("BEGIN IMMEDIATE")
                    journal.require_idle_writer_locked(conn,"metadata")
                if phase=="ready":
                    with journal.fenced_database_write(conn,"subtitle",ref,generation=admitted["generation"],admitted_at=20):
                        pass
        with database(self.data) as conn:
            review=journal.review_intent(conn,"subtitle",now=20)
            journal.acknowledge_intent(conn,"subtitle",generation=review["generation"],reviewed_at=20,
                review_sha256=review["review_sha256"],confirmed=True,now=20)
        self.assertTrue(report(self.data,json.dumps(approval),clock=self.clock)["current"]["approved"])
        with database(self.data) as conn:
            # Even an unrelated malformed slot blocks the ordinary writer.
            conn.execute("DELETE FROM local_write_recovery WHERE kind=?",("metadata",))
            conn.commit()
            with self.assertRaisesRegex(ValueError,"Incomplete local recovery inventory"):
                self.edit(conn,["Second fixture"],origin="manual")
            self.assertFalse(conn.in_transaction)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM translation_revisions").fetchone()[0],1)

    def test_staged_fenced_subtitle_writes_revalidate_and_bound_receipts(self):
        from unittest.mock import patch
        from cliplard import desktop_write_admission as admission,local_write_recovery as journal
        from cliplard.desktop_subtitle_editor import report
        scope={"campaign_id":self.cid,"clip_id":self.clip,"target_language":"es"}
        opened=report(self.data,json.dumps({**scope,"mode":"open"}),clock=self.clock)
        prep={**scope,"mode":"prepare","expected_revision":0,
              "expected_head_sha256":None,"expected_base_sha256":opened["base_sha256"],**{"texts":["First fixture"]}}
        def confirmed(p):
            plan=report(self.data,json.dumps(p),clock=self.clock)["plan"]
            return {**p,"mode":"save","confirmed":True,"plan_sha256":plan["plan_sha256"]}
        request=confirmed(prep)
        different=confirmed({**prep,**{"texts":["Different fixture"]}})
        with database(self.data) as conn:
            def admit(r):
                p=admission.prepare(conn,"subtitle",json.dumps(r),now=20)
                return journal.admit(conn,"subtitle",p["reference"],expected_generation=p["expected_generation"],admitted_at=20)
            def run(record,r):
                return admission.execute_admitted(conn,"subtitle",json.dumps(r),reference=record["reference"],
                    generation=record["generation"],admitted_at=record["admitted_at"],clock=self.clock)
            def clear():
                review=journal.review_intent(conn,"subtitle",now=20)
                journal.acknowledge_intent(conn,"subtitle",generation=review["generation"],reviewed_at=20,
                    review_sha256=review["review_sha256"],confirmed=True,now=20)
            record=admit(request)
            with self.assertRaisesRegex(ValueError,"Admitted write reference changed"):
                run(record,different)
            self.assertEqual(journal.inspect(conn)["subtitle"]["phase"],"spent")
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM translation_revisions").fetchone()[0],0)
            with self.assertRaises(ValueError):
                run(record,request)
            clear()
            record=admit(request)
            with patch("cliplard.desktop_write_admission.MAX_RECEIPT",1):
                with self.assertRaisesRegex(ValueError,"receipt too large"):
                    run(record,request)
            self.assertEqual(journal.inspect(conn)["subtitle"]["phase"],"spent")
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM translation_revisions").fetchone()[0],0)
            clear()
            record=admit(request)
            saved=run(record,request)
            self.assertTrue(saved["revision_written"])
            self.assertEqual(saved["current"]["sha256"],record["reference"]["sha256"])
            self.assertEqual(journal.inspect(conn)["subtitle"]["phase"],"spent")
            clear()
            approval={**scope,"mode":"approve","confirmed":True,"expected_revision":1,
                      "expected_head_sha256":saved["current"]["sha256"],"expected_base_sha256":saved["base_sha256"]}
            record=admit(approval)
            with patch("cliplard.desktop_write_admission.MAX_RECEIPT",1):
                with self.assertRaisesRegex(ValueError,"receipt too large"):
                    run(record,approval)
            self.assertIsNone(conn.execute("SELECT approved_at FROM translation_revisions").fetchone()[0])
            clear()
            record=admit(approval)
            self.assertTrue(run(record,approval)["approval_written"])
            self.assertEqual(conn.execute("SELECT revision,approved_at FROM translation_revisions").fetchall(),[(1,20)])
            self.assertEqual(journal.inspect(conn)["subtitle"]["phase"],"spent")
            clear()

    def test_fresh_subtitle_admission_serializes_preparation_and_retains_failure(self):
        from contextlib import closing
        import sqlite3
        from unittest.mock import patch
        from cliplard import desktop_write_admission as admission,local_write_recovery as journal
        from cliplard.desktop_subtitle_editor import report
        scope={"campaign_id":self.cid,"clip_id":self.clip,"target_language":"es"}
        opened=report(self.data,json.dumps({**scope,"mode":"open"}),clock=self.clock)
        prep={**scope,"mode":"prepare","expected_revision":0,"expected_head_sha256":None,
              "expected_base_sha256":opened["base_sha256"],**{"texts":["Atomic fixture"]}}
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
                admission._admit_fresh(conn,"subtitle",json.dumps(request),clock=lambda:next(times))
            self.assertEqual(journal.inspect(conn),before)
            self.assertFalse(conn.in_transaction)
            record=admission._admit_fresh(conn,"subtitle",json.dumps(request),clock=locked_clock)
            self.assertEqual(samples,[20,20])
            self.assertFalse(conn.in_transaction)
            self.assertEqual(journal.inspect(other)["subtitle"],record)
            # Another process cannot admit the same confirmed request.
            with self.assertRaisesRegex(ValueError,"Local recovery slot unavailable"):
                admission._admit_fresh(other,"subtitle",json.dumps(request),clock=self.clock)
            self.assertEqual(journal.inspect(other)["subtitle"],record)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM translation_revisions").fetchone()[0],0)
            # Revoke eligibility after admission but before the body.
            revoke_local_permission(conn,self.cid,self.source)
            conn.commit()
            with self.assertRaises(ValueError):
                admission.execute_admitted(other,"subtitle",json.dumps(request),reference=record["reference"],
                    generation=record["generation"],admitted_at=record["admitted_at"],clock=self.clock)
            self.assertEqual(journal.inspect(conn)["subtitle"]["phase"],"spent")
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM translation_revisions").fetchone()[0],0)
            review=journal.review_intent(conn,"subtitle",now=20)
            self.assertEqual(review["observation"]["status"],"absent")
            self.assertFalse(review["observation"]["absence_proves_failure"])
            journal.acknowledge_intent(conn,"subtitle",generation=review["generation"],reviewed_at=20,
                review_sha256=review["review_sha256"],confirmed=True,now=20)
            self.assertEqual(journal.inspect(other)["subtitle"]["phase"],"idle")
            # Clearing recovery never grants eligibility.
            with self.assertRaises(ValueError):
                admission._admit_fresh(other,"subtitle",json.dumps(request),clock=self.clock)
            self.assertEqual(journal.inspect(other)["subtitle"]["phase"],"idle")
