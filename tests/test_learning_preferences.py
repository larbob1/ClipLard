import json
from pathlib import Path
import tempfile
import unittest

from cliplard.campaigns import create_campaign
from cliplard.storage import database
from cliplard.learning_preferences import status, preview, apply, reset
from cliplard.migrations import SCHEMA_VERSION


def fixture(completed=90):
    def batch(prefix):
        return [dict(clip_id=f"{prefix}c{i}",source_group=f"{prefix}s{i}",
                     heuristic=10,semantic=90,views=100,completed_views=completed)
                for i in range(10)]
    return json.dumps({"training":batch("a"),"holdout":batch("b"),"simulated":True})


class LearningPreferencesTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        with database(self.root) as conn:
            self.cid=create_campaign(conn,"A").id
            self.other=create_campaign(conn,"B").id

    def accept(self,conn,payload=None):
        raw=fixture() if payload is None else payload
        p=preview(conn,self.cid,raw)
        return apply(conn,self.cid,raw,expected_revision=p["revision"],
                     expected_sha256=p["proposal_sha256"],confirmed=True,clock=lambda:10)

    def test_apply_reset_and_reopen(self):
        with database(self.root) as conn:
            self.assertEqual(status(conn,self.cid)["semantic"],40)
            self.assertEqual(self.accept(conn)["semantic"],45)
        with database(self.root) as conn:
            s=status(conn,self.cid)
            self.assertEqual(s["revision"],1)
            self.assertFalse(s["production_enabled"])
            self.assertEqual(reset(conn,self.cid,expected_revision=1,confirmed=True,
                                   clock=lambda:11)["semantic"],40)
            self.assertEqual([r["action"] for r in status(conn,self.cid)["history"]],["apply","reset"])

    def test_stale_revision_and_replay(self):
        with database(self.root) as conn:
            p=preview(conn,self.cid,fixture())
            self.accept(conn)
            with self.assertRaises(ValueError):
                apply(conn,self.cid,fixture(),expected_revision=0,
                      expected_sha256=p["proposal_sha256"],confirmed=True)
            self.assertEqual(status(conn,self.cid)["revision"],1)

    def test_campaign_and_fixture_binding(self):
        with database(self.root) as conn:
            p=preview(conn,self.cid,fixture())
            for cid,raw in ((self.other,fixture()),(self.cid,fixture(95))):
                with self.assertRaises(ValueError):
                    apply(conn,cid,raw,expected_revision=0,
                          expected_sha256=p["proposal_sha256"],confirmed=True)
                self.assertEqual(status(conn,cid)["revision"],0)

    def test_rejected_proposal_and_confirmation(self):
        with database(self.root) as conn:
            for raw,confirm in ((fixture(42),True),(fixture(),False)):
                p=preview(conn,self.cid,raw)
                with self.assertRaises(ValueError):
                    apply(conn,self.cid,raw,expected_revision=0,
                          expected_sha256=p["proposal_sha256"],confirmed=confirm)
            with self.assertRaises(ValueError):
                reset(conn,self.cid,expected_revision=0)
            self.assertEqual(status(conn,self.cid)["history"],[])

    def test_clock_and_corrupt_history(self):
        with database(self.root) as conn:
            self.accept(conn)
            with self.assertRaises(ValueError):
                reset(conn,self.cid,expected_revision=1,confirmed=True,clock=lambda:9)
            conn.execute("UPDATE synthetic_learning_revisions SET evidence_json='{}'")
            conn.commit()
            with self.assertRaises(ValueError):
                status(conn,self.cid)

    def test_preview_read_only_and_canonical(self):
        with database(self.root) as conn:
            data=json.loads(fixture())
            a=preview(conn,self.cid,fixture())
            data["training"].reverse()
            b=preview(conn,self.cid,json.dumps(data))
            self.assertEqual(a["proposal_sha256"],b["proposal_sha256"])
            self.assertEqual(status(conn,self.cid)["revision"],0)

    def test_upgrade_from_37_preserves_campaigns(self):
        with database(self.root) as conn:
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
            conn.execute("DROP TABLE synthetic_learning_revisions")
            conn.execute("PRAGMA user_version=37")
            conn.commit()
        with database(self.root) as conn:
            self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0],SCHEMA_VERSION)
            self.assertEqual(status(conn,self.cid)["revision"],0)

    def test_input_bounds_and_unknown_campaign(self):
        with database(self.root) as conn:
            for raw in ("x"*131073,"{}",json.dumps({"training":[],"holdout":[],"simulated":True})):
                with self.assertRaises(ValueError):
                    preview(conn,self.cid,raw)
            with self.assertRaises(ValueError):
                status(conn,"f"*32)

    def test_desktop_learning_inventory_scope_history_and_paging(self):
        from cliplard.desktop_learning_inventory import report
        from cliplard.publication_drafts import _digest,_json
        with database(self.root) as conn:
            self.accept(conn)
            for i in range(1,27):
                reset(conn,self.cid,expected_revision=i,confirmed=True,clock=lambda:11)
        db=self.root/"cliplard.sqlite3"
        before=db.read_bytes()
        def observe(cid=self.cid,page=0):
            return report(self.root,json.dumps({"campaign_id":cid,"page":page}),clock=lambda:20)
        first=observe()
        self.assertEqual((first["revision"],first["semantic"],first["heuristic"]),(27,40,60))
        self.assertEqual(first["total"],27)
        self.assertEqual([v["revision"] for v in first["items"]],list(range(27,2,-1)))
        self.assertEqual([v["revision"] for v in observe(page=1)["items"]],[2,1])
        self.assertEqual(observe(page=1)["items"][1]["semantic"],45)
        self.assertEqual(first["items"][0]["evidence_sha256"],_digest(_json({})))
        self.assertEqual(observe(page=2)["items"],[])
        self.assertEqual(observe(self.other)["revision"],0)
        self.assertEqual(observe(self.other)["items"],[])
        self.assertFalse(first["production_enabled"])
        self.assertFalse(first["revision_written"])
        self.assertFalse(first["evidence_payloads_disclosed"])
        self.assertNotIn("training",json.dumps(first))
        self.assertEqual(db.read_bytes(),before)

    def test_desktop_learning_inventory_rejects_bad_requests_and_history(self):
        from cliplard.desktop_learning_inventory import report
        req={"campaign_id":self.cid,"page":0}
        for bad in ({"page":True},{"page":-1},{"page":40},{"campaign_id":"f"*32},{"extra":True}):
            with self.subTest(bad=bad),self.assertRaises(ValueError):
                report(self.root,json.dumps({**req,**bad}),clock=lambda:20)
        with database(self.root) as conn:
            self.accept(conn)
        with self.assertRaises(ValueError):
            report(self.root,json.dumps(req),clock=lambda:9)
        with database(self.root) as conn:
            conn.execute("UPDATE synthetic_learning_revisions SET evidence_sha256=?",("0"*64,))
            conn.commit()
        with self.assertRaises(ValueError):
            report(self.root,json.dumps(req),clock=lambda:20)
        missing=self.root/"missing-learning"
        with self.assertRaises((OSError,ValueError)):
            report(missing,json.dumps(req),clock=lambda:20)
        self.assertFalse(missing.exists())

    def test_desktop_learning_inventory_cli(self):
        from cliplard.__main__ import main
        from unittest.mock import patch
        from contextlib import redirect_stdout
        from io import BytesIO,StringIO
        req={"campaign_id":self.cid,"page":0}
        with patch("cliplard.__main__.sys.stdin") as stdin,redirect_stdout(StringIO()) as out:
            stdin.buffer=BytesIO(json.dumps(req).encode())
            self.assertEqual(main(["--data-dir",str(self.root),"desktop-learning-inventory"]),0)
            result=json.loads(out.getvalue())
        self.assertTrue(result["simulated"])
        self.assertTrue(result["read_only"])
        self.assertEqual(result["semantic"],40)
        self.assertFalse(result["proposal_executed"])

    def test_desktop_learning_proposal_fixed_cases_and_exact_losses(self):
        from cliplard.desktop_learning_proposal import report,fixture_payload,FIXTURES
        from cliplard.publication_drafts import _digest,_json
        db=self.root/"cliplard.sqlite3"
        before=db.read_bytes()
        expected={
            "semantic_gain_v1":("review_proposal",45,230400000,193600000,230400000,193600000),
            "heuristic_gain_v1":("review_proposal",35,102400000,78400000,102400000,78400000),
            "flat_scores_v1":("no_training_gain",35,160000000,160000000,None,None),
            "holdout_conflict_v1":("holdout_rejected",45,230400000,193600000,102400000,129600000),
            "insufficient_samples_v1":("insufficient_samples",None,None,None,None,None)}
        for fid in FIXTURES:
            with self.subTest(fixture=fid):
                req={"campaign_id":self.cid,"expected_revision":0,"expected_semantic":40,"fixture_id":fid}
                observed=report(self.root,json.dumps(req),clock=lambda:20)
                p=observed["evidence"]["report"]
                kind,candidate,train_before,train_after,test_before,test_after=expected[fid]
                self.assertEqual((p["status"],p["evaluated_semantic"]),(kind,candidate))
                self.assertEqual(p["training_loss"],None if train_before is None else {"baseline_sum":train_before,"candidate_sum":train_after})
                self.assertEqual(p["holdout_loss"],None if test_before is None else {"baseline_sum":test_before,"candidate_sum":test_after})
                self.assertEqual(p["proposed_semantic"],candidate if kind=="review_proposal" else None)
                self.assertEqual(observed["can_review_apply"],kind=="review_proposal")
                self.assertEqual(observed["evidence_sha256"],_digest(_json(observed["evidence"])))
                self.assertEqual(observed["proposal_sha256"],_digest(_json({"campaign_id":self.cid,"revision":0,"evidence":observed["evidence"]})))
                with database(self.root) as conn:
                    legacy=preview(conn,self.cid,fixture_payload(fid))
                self.assertEqual(observed["proposal_sha256"],legacy["proposal_sha256"])
                self.assertEqual(observed["evidence"],legacy["evidence"])
                self.assertFalse(observed["production_enabled"])
                self.assertFalse(observed["live_metrics_used"])
                self.assertFalse(observed["fixture_rows_disclosed"])
                self.assertFalse(observed["revision_written"])
                self.assertNotIn("source_group",json.dumps(observed))
        self.assertEqual(db.read_bytes(),before)

    def test_desktop_learning_proposal_revision_campaign_and_input_fences(self):
        from cliplard.desktop_learning_proposal import report
        from unittest.mock import patch
        req={"campaign_id":self.cid,"expected_revision":0,"expected_semantic":40,"fixture_id":"semantic_gain_v1"}
        def inspect(r=req,now=20):
            return report(self.root,json.dumps(r),clock=lambda:now)
        first=inspect()
        other=inspect({**req,"campaign_id":self.other})
        self.assertNotEqual(first["proposal_sha256"],other["proposal_sha256"])
        self.assertEqual(first["evidence_sha256"],other["evidence_sha256"])
        for bad in ({"expected_revision":True},{"expected_revision":1001},{"expected_semantic":41},
                    {"expected_semantic":45},{"fixture_id":"arbitrary"},{"fixture_id":[]},
                    {"campaign_id":"f"*32},{"training":[]},{"confirmed":True},{"path":"fixture.json"}):
            with self.subTest(bad=bad),self.assertRaises(ValueError):
                inspect({**req,**bad})
        with patch("cliplard.desktop_learning_proposal.MAX_RESPONSE",1):
            with self.assertRaises(ValueError):
                inspect()
        with database(self.root) as conn:
            self.accept(conn)
        with self.assertRaises(ValueError):
            inspect()
        updated={**req,"expected_revision":1,"expected_semantic":45}
        with self.assertRaises(ValueError):
            inspect(updated,now=9)
        new=inspect(updated)
        self.assertEqual(new["evidence"]["report"]["proposed_semantic"],50)
        self.assertNotEqual(new["proposal_sha256"],first["proposal_sha256"])
        with database(self.root) as conn:
            self.assertEqual(status(conn,self.cid)["revision"],1)
            self.assertEqual(status(conn,self.other)["revision"],0)

    def test_desktop_learning_proposal_cli_and_missing_db(self):
        from cliplard.desktop_learning_proposal import report
        from cliplard.__main__ import main
        from unittest.mock import patch
        from contextlib import redirect_stdout
        from io import BytesIO,StringIO
        req={"campaign_id":self.cid,"expected_revision":0,"expected_semantic":40,"fixture_id":"holdout_conflict_v1"}
        with patch("cliplard.__main__.sys.stdin") as stdin,redirect_stdout(StringIO()) as out:
            stdin.buffer=BytesIO(json.dumps(req).encode())
            self.assertEqual(main(["--data-dir",str(self.root),"desktop-learning-proposal"]),0)
            result=json.loads(out.getvalue())
        self.assertEqual(result["evidence"]["report"]["status"],"holdout_rejected")
        self.assertFalse(result["can_review_apply"])
        missing=self.root/"missing-proposal"
        with self.assertRaises((OSError,ValueError)):
            report(missing,json.dumps(req),clock=lambda:20)
        self.assertFalse(missing.exists())

    def _desktop_learning_apply_request(self,fixture_id="semantic_gain_v1"):
        from cliplard.desktop_learning_proposal import report
        req={"campaign_id":self.cid,"expected_revision":0,"expected_semantic":40,"fixture_id":fixture_id}
        p=report(self.root,json.dumps(req),clock=lambda:20)
        return {**req,"mode":"apply","confirmed":True,"proposal_sha256":p["proposal_sha256"],
                "evidence_sha256":p["evidence_sha256"]}

    def test_desktop_learning_confirmed_apply_and_reset_exact_receipts(self):
        from cliplard.desktop_learning_change import report
        from cliplard.publication_drafts import _json,_digest
        req=self._desktop_learning_apply_request()
        def change(r,now=20):
            return report(self.root,json.dumps(r),clock=lambda:now)
        receipt=change(req)
        self.assertIsNone(receipt["previous_head"])
        self.assertEqual(receipt["head"]["semantic"],45)
        self.assertEqual(receipt["head"]["revision"],1)
        self.assertEqual(receipt["head"]["evidence_sha256"],req["evidence_sha256"])
        self.assertTrue(receipt["revision_written"])
        self.assertFalse(receipt["production_enabled"])
        for bad in (req,{**req,"campaign_id":self.other}):
            with self.assertRaises(ValueError):
                change(bad)
        reset_req={"mode":"prepare_reset","campaign_id":self.cid,"expected_revision":1,"expected_semantic":45}
        prepared=change(reset_req,21)
        self.assertTrue(prepared["read_only"])
        self.assertEqual(prepared["head"],receipt["head"])
        self.assertEqual(prepared["head"],prepared["previous_head"])
        plan=prepared["plan"]
        self.assertEqual(plan["plan_sha256"],_digest(_json({k:v for k,v in plan.items() if k!="plan_sha256"})))
        confirmed={**reset_req,"mode":"reset","confirmed":True,"plan_sha256":plan["plan_sha256"]}
        for bad in ({"confirmed":False},{"plan_sha256":"0"*64},{"expected_semantic":40},{"campaign_id":self.other}):
            with self.assertRaises(ValueError):
                change({**confirmed,**bad},21)
        result=change(confirmed,21)
        self.assertEqual(result["previous_head"],receipt["head"])
        self.assertEqual(result["head"]["revision"],2)
        self.assertEqual(result["head"]["semantic"],40)
        self.assertEqual(result["head"]["action"],"reset")
        self.assertEqual(result["head"]["evidence_sha256"],_digest(_json({})))
        with database(self.root) as conn:
            self.assertEqual(status(conn,self.cid)["revision"],2)
            self.assertEqual(status(conn,self.other)["revision"],0)

    def test_desktop_learning_change_rejects_bad_proposals_and_rolls_back(self):
        from cliplard.desktop_learning_change import report
        from unittest.mock import patch
        req=self._desktop_learning_apply_request()
        def change(r,now=20):
            return report(self.root,json.dumps(r),clock=lambda:now)
        for bad in ({"confirmed":False},{"proposal_sha256":"0"*64},{"evidence_sha256":"0"*64},
                    {"expected_revision":True},{"expected_revision":1000},{"expected_semantic":45},
                    {"fixture_id":"heuristic_gain_v1"},{"training":[]},{"path":"private.json"}):
            with self.subTest(bad=bad),self.assertRaises(ValueError):
                change({**req,**bad})
        for fixture_id in ("flat_scores_v1","holdout_conflict_v1","insufficient_samples_v1"):
            with self.assertRaises(ValueError):
                change(self._desktop_learning_apply_request(fixture_id))
        with patch("cliplard.desktop_learning_change.MAX_RESPONSE",1):
            with self.assertRaises(ValueError):
                change(req)
        with database(self.root) as conn:
            self.assertEqual(status(conn,self.cid)["history"],[])
        change(req)
        reset_req={"mode":"prepare_reset","campaign_id":self.cid,"expected_revision":1,"expected_semantic":45}
        with self.assertRaises(ValueError):
            change(reset_req,19)
        p=change(reset_req)
        with patch("cliplard.desktop_learning_change.MAX_RESPONSE",1):
            with self.assertRaises(ValueError):
                change({**reset_req,"mode":"reset","confirmed":True,"plan_sha256":p["plan"]["plan_sha256"]})
        with database(self.root) as conn:
            self.assertEqual(status(conn,self.cid)["revision"],1)
            self.assertEqual(status(conn,self.cid)["semantic"],45)

    def test_desktop_learning_change_cli_and_missing_db(self):
        from cliplard.desktop_learning_change import report
        from cliplard.__main__ import main
        from unittest.mock import patch
        from contextlib import redirect_stdout
        from io import BytesIO,StringIO
        req={"mode":"prepare_reset","campaign_id":self.cid,"expected_revision":0,"expected_semantic":40}
        with patch("cliplard.__main__.sys.stdin") as stdin,redirect_stdout(StringIO()) as out:
            stdin.buffer=BytesIO(json.dumps(req).encode())
            self.assertEqual(main(["--data-dir",str(self.root),"desktop-learning-change"]),0)
            result=json.loads(out.getvalue())
        self.assertTrue(result["read_only"])
        self.assertFalse(result["revision_written"])
        self.assertIsNone(result["head"])
        missing=self.root/"missing-change"
        with self.assertRaises((OSError,ValueError)):
            report(missing,json.dumps(req),clock=lambda:20)
        self.assertFalse(missing.exists())

    def _learning_recovery_reference(self):
        req=self._desktop_learning_apply_request()
        return {"campaign_id":self.cid,"revision":1,"semantic":45,"action":"apply",
                "evidence_sha256":req["evidence_sha256"],"review_sha256":req["proposal_sha256"],
                "reviewed_at":20,"previous_head":None},req

    def test_desktop_learning_recovery_historical_matching_and_conflicts(self):
        from cliplard.desktop_learning_recovery import report
        from cliplard.desktop_learning_change import report as change
        ref,req=self._learning_recovery_reference()
        def observe(r=ref,now=30):
            return report(self.root,json.dumps(r),clock=lambda:now)
        missing=observe()
        self.assertEqual(missing["status"],"absent")
        self.assertTrue(missing["previous_matches"])
        self.assertIsNone(missing["head"])
        first=change(self.root,json.dumps(req),clock=lambda:21)
        prepared=change(self.root,json.dumps({"mode":"prepare_reset","campaign_id":self.cid,
                        "expected_revision":1,"expected_semantic":45}),clock=lambda:22)
        second_ref={"campaign_id":self.cid,"revision":2,"semantic":40,"action":"reset",
                    "evidence_sha256":prepared["plan"]["evidence_sha256"],
                    "review_sha256":prepared["plan"]["plan_sha256"],"reviewed_at":22,
                    "previous_head":first["head"]}
        self.assertEqual(observe(second_ref)["status"],"absent")
        second=change(self.root,json.dumps({**prepared["selection"],"mode":"reset","confirmed":True,
                       "plan_sha256":prepared["plan"]["plan_sha256"]}),clock=lambda:23)
        db=self.root/"cliplard.sqlite3"
        before=db.read_bytes()
        result=observe()
        self.assertEqual(result["status"],"matching")
        self.assertEqual(result["target"],first["head"])
        self.assertEqual(result["head"],second["head"])
        self.assertEqual(observe(second_ref)["status"],"matching")
        self.assertEqual(observe({**ref,"evidence_sha256":"1"*64})["status"],"conflicting")
        self.assertEqual(observe({**ref,"reviewed_at":22})["status"],"conflicting")
        self.assertEqual(observe({**ref,"campaign_id":self.other})["status"],"absent")
        altered={**second_ref,"previous_head":{**first["head"],"evidence_sha256":"1"*64}}
        conflict=observe(altered)
        self.assertFalse(conflict["previous_matches"])
        self.assertEqual(conflict["status"],"conflicting")
        # Review token is an echoed caller reference, not persisted attribution.
        self.assertEqual(observe({**ref,"review_sha256":"2"*64})["status"],"matching")
        for flag in ("review_digest_persisted","write_attempt_verified","absence_proves_failure",
                     "revision_written","production_enabled","evidence_payloads_disclosed"):
            self.assertFalse(result[flag])
        self.assertNotIn("fixture_sha256",json.dumps(result))
        self.assertEqual(db.read_bytes(),before)

    def test_desktop_learning_recovery_invalid_reference_and_corrupt_history(self):
        from cliplard.desktop_learning_recovery import report
        ref,req=self._learning_recovery_reference()
        def observe(r=ref,now=30):
            return report(self.root,json.dumps(r),clock=lambda:now)
        for bad in ({"revision":True},{"revision":0},{"revision":1001},{"semantic":50},
                    {"semantic":True},{"action":"reset"},{"evidence_sha256":"bad"},
                    {"review_sha256":"bad"},{"reviewed_at":True},{"previous_head":{}},
                    {"campaign_id":"f"*32},{"confirmed":True}):
            with self.subTest(bad=bad),self.assertRaises(ValueError):
                observe({**ref,**bad})
        with self.assertRaises(ValueError):
            observe(now=19)
        from cliplard.desktop_learning_change import report as change
        change(self.root,json.dumps(req),clock=lambda:21)
        with self.assertRaises(ValueError):
            observe(now=20)
        with database(self.root) as conn:
            conn.execute("UPDATE synthetic_learning_revisions SET evidence_sha256=?",("0"*64,))
            conn.commit()
        with self.assertRaises(ValueError):
            observe()

    def test_desktop_learning_recovery_cli_no_write_or_initialization(self):
        from cliplard.desktop_learning_recovery import report
        from cliplard.__main__ import main
        from unittest.mock import patch
        from contextlib import redirect_stdout
        from io import BytesIO,StringIO
        ref,_=self._learning_recovery_reference()
        with patch("cliplard.__main__.sys.stdin") as stdin,redirect_stdout(StringIO()) as out:
            stdin.buffer=BytesIO(json.dumps(ref).encode())
            self.assertEqual(main(["--data-dir",str(self.root),"desktop-learning-recovery"]),0)
            result=json.loads(out.getvalue())
        self.assertTrue(result["read_only"])
        self.assertEqual(result["status"],"absent")
        self.assertFalse(result["absence_proves_failure"])
        missing=self.root/"missing-recovery"
        with self.assertRaises((OSError,ValueError)):
            report(missing,json.dumps(ref),clock=lambda:30)
        self.assertFalse(missing.exists())

    def test_learning_history_rejects_noncanonical_and_semantically_invalid_evidence(self):
        from cliplard.publication_drafts import _json,_digest
        from cliplard.desktop_learning_inventory import report as inventory
        from cliplard.desktop_learning_proposal import report as proposal
        from cliplard.desktop_learning_recovery import report as recovery
        from cliplard.desktop_learning_change import report as change
        ref,req=self._learning_recovery_reference()
        change(self.root,json.dumps(req),clock=lambda:21)
        with database(self.root) as conn:
            original=conn.execute("SELECT evidence_json FROM synthetic_learning_revisions WHERE campaign_id=?",(self.cid,)).fetchone()[0]
        def mutate(**updates):
            e=json.loads(original)
            e["report"].update(updates)
            return _json(e)
        invalid=[json.dumps(json.loads(original),indent=1),
                 '{"fixture_sha256":"'+("f"*64)+'",'+original[1:],
                 mutate(training_count=True),mutate(holdout_count=9),
                 mutate(schema_version=True),mutate(evaluated_semantic=40),
                 mutate(minimum_mean_squared_gain=0),mutate(training_loss={"baseline_sum":1,"candidate_sum":0}),
                 mutate(holdout_loss={"baseline_sum":1000000001,"candidate_sum":0}),
                 mutate(holdout_loss={"baseline_sum":1000000,"candidate_sum":True}),
                 mutate(extra="unexpected"),mutate(baseline_semantic=40.0),
                 mutate(training_loss={"baseline_sum":float("nan"),"candidate_sum":0})]
        for raw in invalid:
            with self.subTest(raw=raw[:120]):
                with database(self.root) as conn:
                    conn.execute("UPDATE synthetic_learning_revisions SET evidence_json=?,evidence_sha256=? WHERE campaign_id=?",
                                 (raw,_digest(raw),self.cid))
                    conn.commit()
                    with self.assertRaises(ValueError):
                        status(conn,self.cid)
                calls=((inventory,{"campaign_id":self.cid,"page":0}),
                       (proposal,{"campaign_id":self.cid,"expected_revision":1,"expected_semantic":45,"fixture_id":"semantic_gain_v1"}),
                       (recovery,ref),
                       (change,{"mode":"prepare_reset","campaign_id":self.cid,"expected_revision":1,"expected_semantic":45}))
                for fn,request in calls:
                    with self.assertRaises(ValueError):
                        fn(self.root,json.dumps(request),clock=lambda:30)
        with database(self.root) as conn:
            conn.execute("UPDATE synthetic_learning_revisions SET evidence_json=?,evidence_sha256=? WHERE campaign_id=?",
                         (original,_digest(original),self.cid))
            conn.commit()
            self.assertEqual(status(conn,self.cid)["revision"],1)
        observed=inventory(self.root,json.dumps({"campaign_id":self.cid,"page":0}),clock=lambda:30)
        self.assertEqual(observed["items"][0]["evidence_sha256"],_digest(original))
        self.assertEqual(recovery(self.root,json.dumps(ref),clock=lambda:30)["status"],"matching")

    def test_shared_learning_golden_fingerprints(self):
        from cliplard import learning_preferences as learning
        from cliplard.desktop_learning_proposal import FIXTURES,fixture_payload
        from cliplard.desktop_learning_change import _reset_plan,_request
        from cliplard.publication_drafts import _json,_digest
        golden=json.loads((Path(__file__).parent/"fixtures"/"learning_parity_v1.json").read_text(encoding="utf-8"))
        self.assertEqual(golden["schema_version"],1)
        self.assertEqual(golden["baselines"],list(range(0,101,5)))
        self.assertEqual(golden["proposal_revisions"],[999,1000])
        self.assertEqual(golden["reset_revision"],999)
        self.assertEqual(set(golden["scenario_sha256"]),set(FIXTURES))
        cid=golden["campaign_id"]
        for fid in FIXTURES:
            records=[]
            parts,digest=learning._fixtures(fixture_payload(fid))
            for base in golden["baselines"]:
                for revision in golden["proposal_revisions"]:
                    state={"campaign_id":cid,"revision":revision,"semantic":base,"heuristic":100-base}
                    p=learning._preview(state,parts,digest)
                    evidence=p["evidence"]
                    records.append({"baseline":base,"revision":revision,"evidence":evidence,
                                    "evidence_sha256":_digest(_json(evidence)),
                                    "proposal_sha256":p["proposal_sha256"],
                                    "can_review_apply":revision<learning.MAX_REVISIONS and evidence["report"]["status"]=="review_proposal"})
            with self.subTest(fixture=fid):
                self.assertEqual(len(records),42)
                self.assertEqual(_digest(_json(records)),golden["scenario_sha256"][fid])
        plans=[]
        for base in golden["baselines"]:
            rev=golden["reset_revision"]
            r={"mode":"prepare_reset","campaign_id":cid,"expected_revision":rev,"expected_semantic":base}
            self.assertEqual(_request(_json(r)),r)
            plans.append(_reset_plan({"campaign_id":cid,"revision":rev,"semantic":base}))
            with self.assertRaises(ValueError):
                _request(_json({**r,"expected_revision":1000}))
        self.assertEqual(_digest(_json(plans)),golden["reset_sha256"])
