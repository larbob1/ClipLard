from pathlib import Path
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from cliplard.storage import database,register_candidate
from cliplard.campaigns import create_campaign,set_paused
from cliplard.eligibility import record_local_permission,revoke_local_permission
from cliplard.media_tasks import enqueue_transcribe,list_tasks,claim_task,execute_task,change_task
from cliplard.media_slots import list_slots,ResourceDeferred,clear_stopped_slot
from cliplard.resources import Resources,GIB


class MediaTaskTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root=Path(tmp.name).resolve()
        self.data=root/"db"
        self.source=root/"source.mp4"
        self.source.write_bytes(b"synthetic")
        self.tool=root/"ffmpeg.exe"
        self.tool.touch()
        self.sample=Resources(30*GIB,8*GIB,10)
        self.provider=SimpleNamespace(simulated=False,config=SimpleNamespace(device="cpu"))
        with database(self.data) as conn:
            self.campaign=create_campaign(conn,"Tasks").id
            set_paused(conn,self.campaign,False)
            register_candidate(conn,self.source)
            conn.execute("INSERT INTO campaign_candidates VALUES (?,?)",(self.campaign,str(self.source)))
            record_local_permission(conn,self.campaign,self.source,"Synthetic",now=10)

    def enqueue(self,conn,seconds=60):
        return enqueue_transcribe(conn,self.campaign,self.source,seconds=seconds,clock=lambda:11)

    def test_dedup_and_persistence(self):
        with database(self.data) as conn:
            first=self.enqueue(conn)
            self.assertEqual(self.enqueue(conn),first)
        with database(self.data) as conn:
            self.assertEqual(list_tasks(conn,self.campaign),[first])

    def test_resource_denial_no_attempt(self):
        with database(self.data) as conn:
            task=self.enqueue(conn)
            with self.assertRaises(ResourceDeferred):
                claim_task(conn,task["id"],Resources(),clock=lambda:12)
            self.assertEqual(list_tasks(conn,self.campaign)[0]["attempts"],0)

    def test_claim_and_recovery_share_slot(self):
        with database(self.data) as conn:
            task=self.enqueue(conn)
            second=self.enqueue(conn,120)
            slot=claim_task(conn,task["id"],self.sample,clock=lambda:12)
        with database(self.data) as conn:
            with self.assertRaises(ResourceDeferred):
                claim_task(conn,second["id"],self.sample,clock=lambda:13)
            with self.assertRaises(ValueError):
                change_task(conn,task["id"],"recover-stopped")
            self.assertEqual(list_slots(conn)[0]["id"],slot)
            self.assertEqual(change_task(conn,task["id"],"recover-stopped",confirmed=True)["state"],"review_required")
            self.assertEqual(list_slots(conn),[])
            with self.assertRaises(ValueError):
                change_task(conn,task["id"],"retry")

    def test_successful_transcription_task(self):
        with database(self.data) as conn:
            task=self.enqueue(conn)
            with patch("cliplard.media_tasks.transcribe_local",return_value={"id":"synthetic-transcript"}) as call:
                result=execute_task(conn,task["id"],self.sample,self.tool,provider=self.provider,clock=lambda:12)
            self.assertEqual(result["state"],"completed")
            self.assertEqual(result["result_id"],"synthetic-transcript")
            self.assertIn("expected_permission",call.call_args.kwargs)
            self.assertEqual(list_slots(conn),[])

    def test_failed_transcription_retry_limit(self):
        with database(self.data) as conn:
            task=self.enqueue(conn)
            for i in range(3):
                with patch("cliplard.media_tasks.transcribe_local",side_effect=ValueError("fixture")):
                    result=execute_task(conn,task["id"],self.sample,self.tool,provider=self.provider,clock=lambda:12+i)
                self.assertEqual(result["state"],"failed")
                if i<2:
                    change_task(conn,task["id"],"retry")
            with self.assertRaises(ValueError):
                change_task(conn,task["id"],"retry")

    def test_revoked_permission_never_invokes_transcriber(self):
        with database(self.data) as conn:
            task=self.enqueue(conn)
            revoke_local_permission(conn,self.campaign,self.source)
        with database(self.data) as conn:
            with patch("cliplard.media_tasks.transcribe_local") as call:
                result=execute_task(conn,task["id"],self.sample,self.tool,provider=self.provider,clock=lambda:12)
            self.assertEqual(result["state"],"failed")
            call.assert_not_called()

    def test_interruption_leaves_running_reservation(self):
        with database(self.data) as conn:
            task=self.enqueue(conn)
            with patch("cliplard.media_tasks.transcribe_local",side_effect=KeyboardInterrupt):
                with self.assertRaises(KeyboardInterrupt):
                    execute_task(conn,task["id"],self.sample,self.tool,provider=self.provider,clock=lambda:12)
        with database(self.data) as conn:
            self.assertEqual(list_tasks(conn,self.campaign)[0]["state"],"running")
            self.assertEqual(len(list_slots(conn)),1)

    def test_cancel_and_pause(self):
        with database(self.data) as conn:
            task=self.enqueue(conn)
            self.assertEqual(change_task(conn,task["id"],"cancel")["state"],"cancelled")
            second=self.enqueue(conn)
            set_paused(conn,self.campaign,True)
        with database(self.data) as conn:
            with self.assertRaises(ResourceDeferred):
                claim_task(conn,second["id"],self.sample,clock=lambda:12)


    def test_priority_dispatch_skips_paused_and_device_mismatch(self):
        from cliplard.media_tasks import next_task
        with database(self.data) as conn:
            low=self.enqueue(conn)
            high=enqueue_transcribe(conn,self.campaign,self.source,seconds=120,priority=99,clock=lambda:11)
            enqueue_transcribe(conn,self.campaign,self.source,seconds=180,device="cuda",priority=100,clock=lambda:11)
            self.assertEqual(next_task(conn,kind="transcribe",device="cpu"),high["id"])
            change_task(conn,high["id"],"cancel")
            self.assertEqual(next_task(conn,kind="transcribe",device="cpu"),low["id"])
            set_paused(conn,self.campaign,True)
            self.assertIsNone(next_task(conn,kind="transcribe",device="cpu"))

    def test_interrupted_transcription_reconciliation(self):
        from cliplard.media_tasks import reconcile_task
        with database(self.data) as conn:
            task=self.enqueue(conn)
            slot=claim_task(conn,task["id"],self.sample,clock=lambda:12)
            with self.assertRaises(ValueError):
                clear_stopped_slot(conn,slot,confirmed=True)
            change_task(conn,task["id"],"recover-stopped",confirmed=True)
            with self.assertRaises(ValueError):
                reconcile_task(conn,task["id"],"complete",confirmed=True)
            with self.assertRaises(ValueError):
                reconcile_task(conn,task["id"],"abandon")
            statements=[]
            conn.set_trace_callback(statements.append)
            try:
                self.assertEqual(reconcile_task(conn,task["id"],"abandon",confirmed=True)["state"],"failed")
            finally:
                conn.set_trace_callback(None)
            # Initial validation and final public state only.
            self.assertEqual(sum(s.startswith("SELECT * FROM media_tasks WHERE id=") for s in statements),2)
            self.assertEqual(change_task(conn,task["id"],"retry")["state"],"queued")

    def test_runtime_success_and_retry_accounting(self):
        from cliplard.worker_runtime import report
        with database(self.data) as conn:
            task=self.enqueue(conn)
            with patch("cliplard.media_tasks.transcribe_local",side_effect=ValueError("fixture")):
                execute_task(conn,task["id"],self.sample,self.tool,provider=self.provider,
                             clock=lambda:12,monotonic_ns=iter([0,500000000]).__next__)
            change_task(conn,task["id"],"retry")
            with patch("cliplard.media_tasks.transcribe_local",return_value={"id":"synthetic"}):
                execute_task(conn,task["id"],self.sample,self.tool,provider=self.provider,
                             clock=lambda:13,monotonic_ns=iter([0,1500000000]).__next__)
        with database(self.data) as conn:
            item=report(conn,self.campaign,12,14)["by_kind"]["transcribe"]
            self.assertEqual(item["attempt_count"],2)
            self.assertEqual(item["known_count"],2)
            self.assertEqual(item["summed_task_ms"],2000)
            self.assertEqual(item["outcomes"]["failed"],1)
            self.assertEqual(item["outcomes"]["completed"],1)
            self.assertEqual(report(conn,self.campaign,13,14)["by_kind"]["transcribe"]["summed_task_ms"],1500)

    def test_runtime_interruption_unknown(self):
        from cliplard.worker_runtime import report
        with database(self.data) as conn:
            task=self.enqueue(conn)
            with patch("cliplard.media_tasks.transcribe_local",side_effect=KeyboardInterrupt):
                with self.assertRaises(KeyboardInterrupt):
                    execute_task(conn,task["id"],self.sample,self.tool,provider=self.provider,clock=lambda:12)
        with database(self.data) as conn:
            item=report(conn,self.campaign,0,20)["by_kind"]["transcribe"]
            self.assertEqual(item["outcomes"]["running"],1)
            self.assertIsNone(item["summed_task_ms"])
            change_task(conn,task["id"],"recover-stopped",confirmed=True)
            item=report(conn,self.campaign,0,20)["by_kind"]["transcribe"]
            self.assertEqual(item["outcomes"]["interrupted"],1)
            self.assertEqual(item["unknown_count"],1)
            self.assertIsNone(item["summed_task_ms"])

    def test_runtime_no_claim_on_denial(self):
        from cliplard.worker_runtime import report
        with database(self.data) as conn:
            task=self.enqueue(conn)
            with self.assertRaises(ResourceDeferred):
                claim_task(conn,task["id"],Resources(),clock=lambda:12)
            self.assertEqual(report(conn,self.campaign,0,20)["by_kind"]["transcribe"]["attempt_count"],0)

    def test_runtime_elapsed_validation(self):
        from cliplard.worker_runtime import elapsed_ms
        self.assertEqual(elapsed_ms(100,100),0)
        self.assertEqual(elapsed_ms(100,2500000),2)
        for start,end in ((4,3),(True,100),(-1,4),(0,604800001000000)):
            self.assertIsNone(elapsed_ms(start,end))

    def test_runtime_schema38_running_task_recovery(self):
        from cliplard.worker_runtime import report
        with database(self.data) as conn:
            task=self.enqueue(conn)
            claim_task(conn,task["id"],self.sample,clock=lambda:12)
            conn.execute("DROP TABLE local_write_recovery")
            conn.execute("DROP TABLE long_window_execution_observations")
            conn.execute("DROP TABLE advisory_caption_generation")
            conn.execute("DROP TABLE advisory_caption_revisions")
            conn.execute("DROP INDEX advisory_draft_campaign_identity")
            conn.execute("DROP TABLE advisory_edit_drafts")
            conn.execute("DROP TABLE advisory_clip_lineage")
            conn.execute("DROP INDEX long_run_campaign_identity")
            conn.execute("DROP TABLE long_window_attempt_evidence")
            conn.execute("DROP TABLE media_runtime_attempts")
            conn.execute("PRAGMA user_version=38")
            conn.commit()
        with database(self.data) as conn:
            change_task(conn,task["id"],"recover-stopped",confirmed=True)
            self.assertEqual(report(conn,self.campaign,0,20)["by_kind"]["transcribe"]["attempt_count"],0)
            self.assertEqual(list_slots(conn),[])

    def test_optional_clock_failure_preserves_transcription_outcome(self):
        from unittest.mock import Mock
        from cliplard.worker_runtime import report
        for i, (values, succeeds) in enumerate((
            ([OSError("start"),2000000],True),
            ([0,RuntimeError("finish")],True),
            ([OSError("start"),RuntimeError("finish")],False),
            ([0,RuntimeError("finish")],False),
            ([True,2000000],True),
            ([2000000,0],True),
        )):
            with self.subTest(case=i), database(self.data) as conn:
                task=self.enqueue(conn,seconds=60+i)
                clock=Mock(side_effect=values)
                outcome={"return_value":{"id":"synthetic"}} if succeeds else {"side_effect":ValueError("fixture")}
                with patch("cliplard.media_tasks.transcribe_local",**outcome) as work:
                    result=execute_task(conn,task["id"],self.sample,self.tool,provider=self.provider,
                                        clock=lambda:20+i,monotonic_ns=clock)
                work.assert_called_once()
                self.assertEqual(result["state"],"completed" if succeeds else "failed")
                self.assertEqual(clock.call_count,2)
                self.assertEqual(list_slots(conn),[])
                row=conn.execute("SELECT state,elapsed_ms FROM media_runtime_attempts WHERE task_id=?",
                                 (task["id"],)).fetchone()
                self.assertEqual(row,(result["state"],None))
        with database(self.data) as conn:
            item=report(conn,self.campaign,20,26)["by_kind"]["transcribe"]
            self.assertEqual(item["unknown_count"],6)
            self.assertEqual(item["outcomes"]["completed"],4)
            self.assertEqual(item["outcomes"]["failed"],2)
            self.assertIsNone(item["summed_task_ms"])

    def test_clock_interrupt_preserves_recovery_fence(self):
        from unittest.mock import Mock
        from cliplard.worker_runtime import report
        for i, values in enumerate(([KeyboardInterrupt()], [0,KeyboardInterrupt()])):
            with self.subTest(case=i):
                with database(self.data) as conn:
                    task=self.enqueue(conn,seconds=60+i)
                    with patch("cliplard.media_tasks.transcribe_local",return_value={"id":"synthetic"}) as work:
                        with self.assertRaises(KeyboardInterrupt):
                            execute_task(conn,task["id"],self.sample,self.tool,provider=self.provider,
                                         clock=lambda:20+i,monotonic_ns=Mock(side_effect=values))
                        self.assertEqual(work.call_count,i)
                with database(self.data) as conn:
                    self.assertEqual(len(list_slots(conn)),1)
                    self.assertEqual(conn.execute("SELECT state,elapsed_ms FROM media_runtime_attempts WHERE task_id=?",
                                                  (task["id"],)).fetchone(),("running",None))
                    change_task(conn,task["id"],"recover-stopped",confirmed=True)
                    self.assertEqual(list_slots(conn),[])
        with database(self.data) as conn:
            self.assertEqual(report(conn,self.campaign,20,22)["by_kind"]["transcribe"]["outcomes"]["interrupted"],2)

    def test_selection_decodes_bounded_cursor_without_per_task_queries(self):
        from cliplard.media_tasks import next_task,_encode,_digest,request
        with database(self.data) as conn:
            selected=self.enqueue(conn)
            template=request(conn,selected["id"])
            for i in range(199):
                raw=_encode({**template,"device":"cuda","seconds":i+1})
                conn.execute("""INSERT INTO media_tasks
                    (id,campaign_id,kind,request_json,request_sha256,state,priority,created_at)
                    VALUES (?,?,'transcribe',?,?,'queued',99,10)""",
                    (f"fixture-{i:03d}",self.campaign,raw,_digest(raw)))
            conn.commit()
            before=conn.total_changes
            statements=[]
            conn.set_trace_callback(statements.append)
            try:
                self.assertEqual(next_task(conn,kind="transcribe",device="cpu"),selected["id"])
            finally:
                conn.set_trace_callback(None)
            self.assertEqual(sum(s.lstrip().upper().startswith("SELECT") for s in statements),1)
            self.assertEqual(conn.total_changes,before)
            self.assertEqual(list_slots(conn),[])
            self.assertEqual(conn.execute("SELECT SUM(attempts) FROM media_tasks").fetchone()[0],0)
            # Opposite-device tasks no longer consume the 200-candidate window.
            raw=_encode({**template,"device":"cuda","seconds":200})
            conn.execute("""INSERT INTO media_tasks
                (id,campaign_id,kind,request_json,request_sha256,state,priority,created_at)
                VALUES ('extra',?,'transcribe',?,?,'queued',99,10)""",
                (self.campaign,raw,_digest(raw)))
            self.assertEqual(next_task(conn,kind="transcribe",device="cpu"),selected["id"])

    def test_selection_validates_digest_and_scope_without_claiming(self):
        from cliplard.media_tasks import next_task,request,_encode,_digest
        with database(self.data) as conn:
            task=self.enqueue(conn)
            original=request(conn,task["id"])
            for raw,digest,message in (
                    ("{}","0"*64,"Task request integrity failed"),
                    ("[]",_digest("[]"),"Task scope changed"),
                    (_encode({**original,"campaign_id":"f"*32}),
                     _digest(_encode({**original,"campaign_id":"f"*32})),"Task scope changed")):
                conn.execute("UPDATE media_tasks SET request_json=?,request_sha256=? WHERE id=?",
                             (raw,digest,task["id"]))
                conn.commit()
                with self.assertRaisesRegex(ValueError,message):
                    next_task(conn,kind="transcribe",device="cpu")
                with self.assertRaisesRegex(ValueError,message):
                    request(conn,task["id"])
                self.assertEqual(list_slots(conn),[])
                self.assertEqual(list_tasks(conn,self.campaign)[0]["attempts"],0)

    def test_render_device_routing_uses_fixed_profiles_and_retains_candidate_cap(self):
        from cliplard.media_tasks import next_task,_encode,_digest
        from cliplard.render_profiles import SOURCE,PROFILES
        with database(self.data) as conn:
            for device,profile in (("cpu",SOURCE),("cuda","source-nvenc-aac-v1")):
                opposite=tuple(name for name,p in PROFILES.items()
                               if (p.encoder=="h264_nvenc")!=(device=="cuda"))
                for i in range(205):
                    raw=_encode({"campaign_id":self.campaign,"kind":"render",
                                 "profile":opposite[i%len(opposite)],"fixture":i})
                    conn.execute("""INSERT INTO media_tasks
                        (id,campaign_id,kind,request_json,request_sha256,state,priority,created_at)
                        VALUES (?,?,'render',?,?,'queued',99,10)""",
                        (f"opposite-{i:03d}",self.campaign,raw,_digest(raw)))
                raw=_encode({"campaign_id":self.campaign,"kind":"render","profile":profile})
                conn.execute("""INSERT INTO media_tasks
                    (id,campaign_id,kind,request_json,request_sha256,state,priority,created_at)
                    VALUES ('selected',?,'render',?,?,'queued',1,11)""",
                    (self.campaign,raw,_digest(raw)))
                conn.commit()
                self.assertEqual(next_task(conn,kind="render",device=device),"selected")
                self.assertEqual(next_task(conn,kind="render"),"opposite-000")
                for i in range(201):
                    raw=_encode({"campaign_id":self.campaign,"kind":"render","profile":profile,"matching":i})
                    conn.execute("""INSERT INTO media_tasks
                        (id,campaign_id,kind,request_json,request_sha256,state,priority,created_at)
                        VALUES (?,?,'render',?,?,'queued',90,10)""",
                        (f"match-{i:03d}",self.campaign,raw,_digest(raw)))
                from cliplard.media_tasks import select_task
                with patch("cliplard.media_tasks._automatic_dynamic_policy_matches",return_value=False) as gate:
                    self.assertEqual(select_task(conn,kind="render",device=device),
                                     {"task_id":None,"examined":200,"limit_reached":True})
                    self.assertEqual(gate.call_count,200)
                self.assertEqual(list_slots(conn),[])
                conn.execute("DELETE FROM media_tasks")
                conn.commit()

    def test_routing_hint_never_replaces_selected_request_validation(self):
        from cliplard.media_tasks import next_task,request,_encode,_digest
        with database(self.data) as conn:
            task=self.enqueue(conn)
            original=request(conn,task["id"])
            for raw,digest,message in (
                    ("{","0"*64,"Task request integrity failed"),
                    (_encode({**original,"device":"cpu"}),"0"*64,"Task request integrity failed"),
                    (_encode({**original,"device":"unknown"}),
                     _digest(_encode({**original,"device":"unknown"})),"Invalid task device")):
                conn.execute("UPDATE media_tasks SET request_json=?,request_sha256=? WHERE id=?",
                             (raw,digest,task["id"]))
                conn.commit()
                with self.assertRaisesRegex(ValueError,message):
                    next_task(conn,kind="transcribe",device="cpu")
                self.assertEqual(list_slots(conn),[])
                self.assertEqual(list_tasks(conn,self.campaign)[0]["attempts"],0)

    def test_selection_distinguishes_empty_and_rejects_malformed_json(self):
        from cliplard.media_tasks import select_task,_digest,request
        with database(self.data) as conn:
            self.assertEqual(select_task(conn,kind="transcribe"),
                             {"task_id":None,"examined":0,"limit_reached":False})
            task=self.enqueue(conn)
            self.assertEqual(select_task(conn,kind="transcribe"),
                             {"task_id":task["id"],"examined":1,"limit_reached":False})
            for raw in ("{",):
                conn.execute("UPDATE media_tasks SET request_json=?,request_sha256=? WHERE id=?",
                             (raw,_digest(raw),task["id"]))
                conn.commit()
                with self.assertRaisesRegex(ValueError,"Invalid task request JSON"):
                    request(conn,task["id"])
                with self.assertRaisesRegex(ValueError,"Invalid task request JSON"):
                    select_task(conn,kind="transcribe")
                self.assertEqual(list_slots(conn),[])
                self.assertEqual(list_tasks(conn,self.campaign)[0]["attempts"],0)
            # Parser recursion limits vary across Python builds. Inject the
            # exception deterministically and separately test a wrong root type.
            raw="[]"
            conn.execute("UPDATE media_tasks SET request_json=?,request_sha256=? WHERE id=?",
                         (raw,_digest(raw),task["id"]))
            conn.commit()
            with self.assertRaisesRegex(ValueError,"Task scope changed"):
                request(conn,task["id"])
            with patch("cliplard.media_tasks.json.loads",side_effect=RecursionError("fixture")):
                with self.assertRaisesRegex(ValueError,"Invalid task request JSON"):
                    request(conn,task["id"])
                with self.assertRaisesRegex(ValueError,"Invalid task request JSON"):
                    select_task(conn,kind="transcribe")

    def test_ambiguous_device_routing_hints_are_not_silently_excluded(self):
        from cliplard.media_tasks import next_task,request,_encode,_digest
        with database(self.data) as conn:
            task=self.enqueue(conn)
            original=request(conn,task["id"])
            for key in ('"device"','"dev\\u0069ce"'):
                raw='{'+key+':"cuda",'+_encode(original)[1:]
                conn.execute("UPDATE media_tasks SET request_json=?,request_sha256=? WHERE id=?",
                             (raw,_digest(raw),task["id"]))
                conn.commit()
                self.assertEqual(request(conn,task["id"])["device"],"cpu")
                self.assertEqual(next_task(conn,kind="transcribe",device="cpu"),task["id"])
                conn.execute("UPDATE media_tasks SET request_sha256=? WHERE id=?",("0"*64,task["id"]))
                conn.commit()
                with self.assertRaisesRegex(ValueError,"Task request integrity failed"):
                    next_task(conn,kind="transcribe",device="cpu")
            self.assertEqual(list_slots(conn),[])

    def test_explicit_claim_rejects_invalid_device_without_consuming_attempt(self):
        from cliplard.media_tasks import request,_encode,_digest
        with database(self.data) as conn:
            task=self.enqueue(conn)
            original=request(conn,task["id"])
            for data in ({**original,"device":"unknown"},{k:v for k,v in original.items() if k!="device"}):
                raw=_encode(data)
                conn.execute("UPDATE media_tasks SET request_json=?,request_sha256=? WHERE id=?",
                             (raw,_digest(raw),task["id"]))
                conn.commit()
                before=conn.total_changes
                with self.assertRaisesRegex(ValueError,"Invalid task device"):
                    claim_task(conn,task["id"],self.sample,clock=lambda:12)
                self.assertEqual(list_slots(conn),[])
                self.assertEqual(list_tasks(conn,self.campaign)[0]["attempts"],0)
                self.assertEqual(conn.total_changes,before)
                self.assertFalse(conn.in_transaction)

    def test_explicit_bounded_continuation_retains_order_and_read_only_state(self):
        from cliplard.media_tasks import select_task,next_task,_encode,_digest
        from cliplard.render_profiles import SOURCE
        with database(self.data) as conn:
            for i in range(405):
                identifier=f"window-{i:03d}"
                raw=_encode({"campaign_id":self.campaign,"kind":"render",
                             "profile":SOURCE,"fixture":i})
                conn.execute("""INSERT INTO media_tasks
                    (id,campaign_id,kind,request_json,request_sha256,state,priority,created_at)
                    VALUES (?,?,'render',?,?,'queued',50,10)""",
                    (identifier,self.campaign,raw,_digest(raw)))
            conn.commit()
            before=conn.total_changes
            options={"kind":"render","device":"cpu"}
            def gate(connection,identifier,data):
                return identifier in ("window-205","window-404")
            with patch("cliplard.media_tasks._automatic_dynamic_policy_matches",side_effect=gate) as check:
                self.assertIsNone(next_task(conn,**options))
                self.assertEqual(check.call_count,200)
                check.reset_mock()
                self.assertEqual(select_task(conn,**options,scan_windows=2),
                                 {"task_id":"window-205","examined":206,"limit_reached":False})
                self.assertEqual(check.call_count,206)
                self.assertEqual([call.args[1] for call in check.call_args_list],
                                 [f"window-{i:03d}" for i in range(206)])
            with patch("cliplard.media_tasks._automatic_dynamic_policy_matches",return_value=False) as check:
                self.assertEqual(select_task(conn,**options,scan_windows=2),
                                 {"task_id":None,"examined":400,"limit_reached":True})
                self.assertEqual(check.call_count,400)
                check.reset_mock()
                self.assertEqual(select_task(conn,**options,scan_windows=4),
                                 {"task_id":None,"examined":405,"limit_reached":False})
                self.assertEqual(check.call_count,405)
            for bad in (0,5,True,1.5,"2",None):
                with self.assertRaises(ValueError):
                    select_task(conn,**options,scan_windows=bad)
            self.assertEqual(conn.total_changes,before)
            self.assertEqual(list_slots(conn),[])
            self.assertEqual(conn.execute("SELECT SUM(attempts) FROM media_tasks").fetchone()[0],0)

    def test_atomic_claim_reads_and_validates_task_once(self):
        with database(self.data) as conn:
            task=self.enqueue(conn)
            statements=[]
            conn.set_trace_callback(statements.append)
            try:
                slot=claim_task(conn,task["id"],self.sample,clock=lambda:12)
            finally:
                conn.set_trace_callback(None)
            task_reads=[sql for sql in statements if sql.lstrip().startswith("SELECT * FROM media_tasks WHERE id=")]
            self.assertEqual(len(task_reads),1)
            self.assertTrue(slot)
            self.assertEqual(list_tasks(conn,self.campaign)[0]["attempts"],1)
            self.assertFalse(conn.in_transaction)
