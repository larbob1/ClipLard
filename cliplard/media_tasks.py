"""Explicit durable media tasks; trusted executables are supplied at execution."""
import hashlib
import json
from pathlib import Path
import time
from uuid import uuid4

from .campaigns import get_campaign
from .clip_candidates import load_approved_candidate
from .crop_plans import read_plan
from .eligibility import local_processing_eligibility
from .media_slots import running_count,ResourceDeferred
from .processing_input import _permission
from .render_profiles import SOURCE,get_profile,NVENC_FALLBACK,PROFILES
from .clip_library import _row as clip_row,_integrity
from .clip_candidates import _row as candidate_row,_check_candidate
from .resources import admission
from .settings import read_settings
from . import worker_runtime
from .renderer import render_candidate
from .transcript_pipeline import transcribe_local

_COLUMNS=("id","campaign_id","kind","request_json","request_sha256","state",
          "priority","attempts","created_at","slot_id","result_id")


def _encode(value):
    return json.dumps(value,sort_keys=True,separators=(",",":"),allow_nan=False)


def _digest(value):
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _get(conn,task_id):
    row=conn.execute("SELECT * FROM media_tasks WHERE id=?",(task_id,)).fetchone()
    if row is None:
        raise ValueError("Unknown media task")
    return dict(zip(_COLUMNS,row))


def _public(row):
    return {k:v for k,v in row.items() if k not in ("request_json","slot_id")}


def _decode_request(row):
    raw=row["request_json"]
    if not isinstance(raw,str) or len(raw)>32768 or _digest(raw)!=row["request_sha256"]:
        raise ValueError("Task request integrity failed")
    try:
        data=json.loads(raw)
    except (ValueError,RecursionError) as exc:
        raise ValueError("Invalid task request JSON") from exc
    if (not isinstance(data,dict) or data.get("campaign_id")!=row["campaign_id"]
            or data.get("kind")!=row["kind"]):
        raise ValueError("Task scope changed")
    return data


def request(conn,task_id):
    return _decode_request(_get(conn,task_id))


def _insert(conn,data,priority,now):
    if type(priority) is not int or not 0<=priority<=100:
        raise ValueError("Invalid priority")
    payload=_encode(data)
    if len(payload)>32768:
        raise ValueError("Oversized media task")
    digest=_digest(payload)
    old=conn.execute("""SELECT id FROM media_tasks WHERE request_sha256=?
        AND state IN ('queued','running','review_required')""",(digest,)).fetchone()
    if old:
        return _public(_get(conn,old[0]))
    identifier=uuid4().hex
    conn.execute("""INSERT INTO media_tasks(id,campaign_id,kind,request_json,request_sha256,
        state,priority,created_at) VALUES (?,?,?,?,?,'queued',?,?)""",
        (identifier,data["campaign_id"],data["kind"],payload,digest,priority,now))
    return _public(_get(conn,identifier))


def _permission_digest(permission):
    return _digest(_encode(permission))


def enqueue_transcribe(conn,campaign_id,path,*,seconds=600,device="cpu",priority=50,clock=time.time):
    if conn.in_transaction or type(seconds) is not int or not 1<=seconds<=600 or device not in ("cpu","cuda"):
        raise ValueError("Invalid transcription task")
    path=Path(path).expanduser().resolve(strict=True)
    with conn:
        conn.execute("BEGIN IMMEDIATE")
        return _enqueue_transcribe_locked(conn,campaign_id,path,seconds=seconds,device=device,
                                          priority=priority,clock=clock)


def _enqueue_transcribe_locked(conn,campaign_id,path,*,seconds=600,device="cpu",priority=50,clock=time.time):
    if not conn.in_transaction or type(seconds) is not int or not 1<=seconds<=600 or device not in ("cpu","cuda"):
        raise ValueError("Invalid transcription request")
    if get_campaign(conn,campaign_id).paused or local_processing_eligibility(
            conn,campaign_id,path,now=int(clock()))!="eligible":
        raise ValueError("Source not eligible")
    permission=_permission(conn,campaign_id,path)
    return _insert(conn,{"kind":"transcribe","campaign_id":campaign_id,"path":str(path),
        "permission_sha256":_permission_digest(permission),"seconds":seconds,"device":device},
        priority,int(clock()))


def enqueue_render(conn,campaign_id,candidate_id,destination,*,profile=SOURCE,
                   crop_plan_id=None,allow_cpu_fallback=False,priority=50,caption_revision=None,caption_revision_sha256=None,clock=time.time):
    if conn.in_transaction or type(allow_cpu_fallback) is not bool:
        raise ValueError("Invalid render task")
    row=load_approved_candidate(conn,campaign_id,candidate_id,clock=clock)
    with conn:
        conn.execute("BEGIN IMMEDIATE")
        return _enqueue_render_locked(conn,campaign_id,row,destination,profile=profile,
            crop_plan_id=crop_plan_id,allow_cpu_fallback=allow_cpu_fallback,priority=priority,
            caption_revision=caption_revision,caption_revision_sha256=caption_revision_sha256,clock=clock)


def _enqueue_render_locked(conn,campaign_id,row,destination,*,profile=SOURCE,
                          crop_plan_id=None,allow_cpu_fallback=False,priority=50,caption_revision=None,caption_revision_sha256=None,clock=time.time):
    if not conn.in_transaction:
        raise ValueError("Render enqueue requires writer transaction")
    candidate_id=row["id"]
    layout=get_profile(profile)
    if layout.dynamic!=(crop_plan_id is not None) or (allow_cpu_fallback and layout.encoder!="h264_nvenc"):
        raise ValueError("Invalid render profile options")
    destination=Path(destination).expanduser()
    if not destination.is_absolute() or destination.suffix.lower()!=".mp4":
        raise ValueError("Expected absolute MP4 destination")
    destination=destination.parent.resolve(strict=True)/destination.name
    # Existing candidate loader requires an idle connection; compare the
    # original validated row under lock, then execution revalidates fully.
    from .clip_candidates import _row,_check_candidate
    if _row(conn,campaign_id,candidate_id)!=row:
        raise ValueError("Candidate changed")
    _check_candidate(conn,campaign_id,row,clock=clock)
    if destination.exists() or destination.is_symlink() or conn.execute(
            "SELECT 1 FROM rendered_clips WHERE path=? AND state IN ('prepared','exported')",
            (str(destination),)).fetchone():
        raise ValueError("Destination unavailable")
    path=conn.execute("SELECT path FROM transcripts WHERE id=?",(row["transcript_id"],)).fetchone()[0]
    permission=_permission(conn,campaign_id,path)
    plan_digest=read_plan(conn,campaign_id,row,crop_plan_id)[0] if crop_plan_id is not None else None
    data={"kind":"render","campaign_id":campaign_id,"candidate":row,
          "permission_sha256":_permission_digest(permission),"destination":str(destination),
          "profile":profile,"crop_plan_id":crop_plan_id,"crop_plan_sha256":plan_digest,
          "allow_cpu_fallback":allow_cpu_fallback}
    if (caption_revision is None)!=(caption_revision_sha256 is None):
        raise ValueError("Exact caption revision required")
    if caption_revision is not None:
        from .caption_editor import approved_payload
        approved_payload(conn,campaign_id,candidate_id,caption_revision,caption_revision_sha256,
                         style=layout.caption_style,clock=clock)
        data.update(caption_revision=caption_revision,caption_revision_sha256=caption_revision_sha256)
    # Prevent different active requests from reserving the same destination.
    for (raw,) in conn.execute("""SELECT request_json FROM media_tasks
            WHERE kind='render' AND state IN ('queued','running','review_required')"""):
        other=json.loads(raw)
        if other["destination"]==str(destination) and other!=data:
            raise ValueError("Destination reserved by media task")
    return _insert(conn,data,priority,int(clock()))


def list_tasks(conn,campaign_id):
    get_campaign(conn,campaign_id)
    return [_public(dict(zip(_COLUMNS,row))) for row in conn.execute(
        "SELECT * FROM media_tasks WHERE campaign_id=? ORDER BY priority DESC,created_at,id LIMIT 200",
        (campaign_id,))]


def _automatic_dynamic_policy_matches(conn,task_id,data):
    """Fence queued automatic work if a dynamic render policy changes."""
    current=conn.execute("""SELECT p.profile,p.folder,p.allow_cpu_fallback,
        g.model_sha256,g.interval_ms
        FROM render_runs r JOIN render_policies p ON p.campaign_id=?
        LEFT JOIN crop_generation_policies g ON g.campaign_id=p.campaign_id AND g.enabled=1
        WHERE r.task_id=?""",(data["campaign_id"],task_id)).fetchone()
    if current is None:
        return True  # Manual tasks and disabled/missing policies use existing gates.
    profile,folder,fallback,model_sha256,interval_ms=current
    if not (get_profile(profile).dynamic or get_profile(data["profile"]).dynamic):
        return True
    if not (profile==data["profile"] and Path(data["destination"]).parent==Path(folder)
            and bool(fallback)==data["allow_cpu_fallback"]):
        return False
    if model_sha256 is not None and get_profile(profile).dynamic:
        try:
            row=candidate_row(conn,data["campaign_id"],data["candidate"]["id"])
            digest,plan=read_plan(conn,data["campaign_id"],row,data["crop_plan_id"])
            return (digest==data["crop_plan_sha256"] and
                    (model_sha256,interval_ms)==(plan["model_sha256"],plan["interval_ms"]))
        except (ValueError,OSError):
            return False
    return True


_SELECTION_WINDOW=200
_MAX_SELECTION_WINDOWS=4


def _reject_request_hint(condition):
    """Wrap internal negative SQL predicates in the same guarded scope check.

    Only fixed developer-authored fragments may be passed here. All hint
    values remain bound parameters. A rejected hint is not authorization.
    """
    return """ AND CASE WHEN typeof(t.request_json)='text'
        AND length(t.request_json)<=32768 AND json_valid(t.request_json)
        THEN CASE WHEN json_extract(t.request_json,'$.campaign_id')=t.campaign_id
            AND json_extract(t.request_json,'$.kind')=t.kind
            AND ("""+condition+""") THEN 0 ELSE 1 END ELSE 1 END=1"""


def _selection_routing(kind,device):
    """Build conservative negative routing predicates and bound parameters."""
    # Route known opposite-device requests out of the bounded candidate
    # window. JSON is an untrusted routing hint, not authorization or a
    # digest check. Malformed/unknown hints remain in the validation window.
    routing=""
    params=[]
    if device is not None:
        field="device" if kind=="transcribe" else "profile"
        opposite=("cuda" if device=="cpu" else "cpu",) if kind=="transcribe" else tuple(
            name for name,profile in PROFILES.items()
            if (profile.encoder=="h264_nvenc")!=(device=="cuda"))
        marks=",".join("?" for _ in opposite)
        routing=_reject_request_hint(f"""(SELECT COUNT(*) FROM json_each(t.request_json)
                     WHERE key IN ('campaign_id','kind',?))=3
                AND json_extract(t.request_json,?) IN ({marks})
                """)
        params.extend((field,"$."+field,*opposite))
    if kind=="render":
        # A recognized profile mismatch involving a dynamic layout can never
        # pass the existing automatic-policy check. Exclude only this narrow
        # hint before LIMIT, not folder equivalence or crop-plan validity.
        # Duplicate JSON keys can have different SQLite/Python semantics;
        # leave ambiguous, malformed and unknown hints for normal validation.
        routing+=_reject_request_hint("""(SELECT COUNT(*) FROM json_each(t.request_json)
                     WHERE key IN ('campaign_id','kind','profile'))=3
                AND json_extract(t.request_json,'$.profile') IN (SELECT value FROM json_each(?))
                AND EXISTS (SELECT 1 FROM render_runs rr JOIN render_policies rp
                    ON rp.campaign_id=t.campaign_id WHERE rr.task_id=t.id
                    AND rp.profile IN (SELECT value FROM json_each(?))
                    AND rp.profile!=json_extract(t.request_json,'$.profile')
                    AND (rp.profile IN (SELECT value FROM json_each(?))
                      OR json_extract(t.request_json,'$.profile') IN (SELECT value FROM json_each(?))))
                """)
        known=_encode(list(PROFILES))
        dynamic=_encode([name for name,profile in PROFILES.items() if profile.dynamic])
        params.extend((known,known,dynamic,dynamic))
        # When generation policy is enabled, a missing scoped plan or a
        # different recorded digest cannot pass the existing Python fence.
        # Known, unambiguous model/interval mismatches also cannot pass.
        # This is a negative routing hint only, never proof of plan integrity.
        routing+=_reject_request_hint("""(SELECT COUNT(*) FROM json_each(t.request_json)
                    WHERE key IN ('campaign_id','kind','profile','candidate',
                                  'crop_plan_id','crop_plan_sha256'))=6
                AND json_type(t.request_json,'$.candidate')='object'
                AND (SELECT COUNT(*) FROM json_each(t.request_json,'$.candidate')
                    WHERE key='id')=1
                AND json_type(t.request_json,'$.candidate.id')='text'
                AND json_type(t.request_json,'$.crop_plan_id')='text'
                AND json_type(t.request_json,'$.crop_plan_sha256')='text'
                AND json_extract(t.request_json,'$.profile') IN (SELECT value FROM json_each(?))
                AND EXISTS (SELECT 1 FROM render_runs rr JOIN render_policies rp
                    ON rp.campaign_id=t.campaign_id JOIN crop_generation_policies gp
                    ON gp.campaign_id=t.campaign_id WHERE rr.task_id=t.id
                    AND gp.enabled=1 AND rp.profile=json_extract(t.request_json,'$.profile'))
                AND NOT EXISTS (SELECT 1 FROM crop_plans p
                    JOIN clip_candidates cc ON cc.id=p.candidate_id
                    JOIN transcripts tr ON tr.id=cc.transcript_id
                    WHERE p.id=json_extract(t.request_json,'$.crop_plan_id')
                    AND p.candidate_id=json_extract(t.request_json,'$.candidate.id')
                    AND p.sha256=json_extract(t.request_json,'$.crop_plan_sha256')
                    AND tr.campaign_id=t.campaign_id
                    AND CASE WHEN typeof(p.payload_json)='text'
                        AND length(p.payload_json)<=65536 AND json_valid(p.payload_json)
                        THEN CASE WHEN json_type(p.payload_json,'$.model_sha256')='text'
                            AND length(json_extract(p.payload_json,'$.model_sha256'))=64
                            AND json_extract(p.payload_json,'$.model_sha256') NOT GLOB '*[^0-9a-f]*'
                            AND json_type(p.payload_json,'$.interval_ms')='integer'
                            AND json_extract(p.payload_json,'$.interval_ms') BETWEEN 2000 AND 10000
                            AND (SELECT COUNT(*) FROM json_each(p.payload_json)
                                WHERE key IN ('model_sha256','interval_ms'))=2
                            AND EXISTS (SELECT 1 FROM crop_generation_policies current
                                WHERE current.campaign_id=t.campaign_id AND current.enabled=1
                                AND (current.model_sha256!=json_extract(p.payload_json,'$.model_sha256')
                                  OR current.interval_ms!=json_extract(p.payload_json,'$.interval_ms')))
                            THEN 0 ELSE 1 END ELSE 1 END=1)
                """)
        params.append(dynamic)
    return routing,params


def select_task(conn,*,kind,device=None,campaign_id=None,automatic_only=False,scan_windows=1):
    """Select in priority order within an explicit finite candidate budget.

    The default remains 200 candidates. An explicit caller can examine up
    to four consecutive windows in the same ordered cursor, without saving
    a cursor that could skip newly eligible higher-priority tasks.
    """
    if (kind not in ("transcribe","render") or device not in (None,"cpu","cuda")
            or type(automatic_only) is not bool or type(scan_windows) is not int
            or not 1<=scan_windows<=_MAX_SELECTION_WINDOWS):
        raise ValueError("Invalid scheduler selection")
    if campaign_id is not None:
        get_campaign(conn,campaign_id)
    routing,hint_params=_selection_routing(kind,device)
    budget=_SELECTION_WINDOW*scan_windows
    params=[kind,campaign_id,campaign_id,int(automatic_only),*hint_params,budget]
    # Decode selected rows directly; claim reloads and validates current state.
    rows=conn.execute("""SELECT t.id,t.campaign_id,t.kind,t.request_json,t.request_sha256
        FROM media_tasks t JOIN campaigns c ON c.id=t.campaign_id
        WHERE t.state='queued' AND t.attempts<3 AND t.kind=? AND c.paused=0
        AND (? IS NULL OR t.campaign_id=?)
        AND (?=0 OR EXISTS (SELECT 1 FROM transcription_runs tr WHERE tr.task_id=t.id)
                 OR EXISTS (SELECT 1 FROM render_runs rr WHERE rr.task_id=t.id))
        AND NOT EXISTS (SELECT 1 FROM render_runs rr LEFT JOIN render_policies rp
            ON rp.campaign_id=t.campaign_id WHERE rr.task_id=t.id
            AND (COALESCE(rp.enabled,0)=0 OR c.automation_mode='manual'))
        AND NOT EXISTS (SELECT 1 FROM transcription_runs tr LEFT JOIN transcription_policies tp
            ON tp.campaign_id=t.campaign_id WHERE tr.task_id=t.id
            AND (COALESCE(tp.enabled,0)=0 OR c.automation_mode='manual'))
        """+routing+" ORDER BY t.priority DESC,t.created_at,t.id LIMIT ?",params)
    examined=0
    for identifier,cid,task_kind,raw,digest in rows:
        examined+=1
        data=_decode_request({"campaign_id":cid,"kind":task_kind,
                              "request_json":raw,"request_sha256":digest})
        if kind=="transcribe":
            if data.get("device") not in ("cpu","cuda"):
                raise ValueError("Invalid task device")
            if device is not None and data["device"]!=device:
                continue
        if kind=="render":
            profile=get_profile(data.get("profile"))
            try:
                matches=_automatic_dynamic_policy_matches(conn,identifier,data)
            except (KeyError,TypeError) as exc:
                raise ValueError("Invalid render task request") from exc
            if not matches:
                continue
            if device is not None and (profile.encoder=="h264_nvenc")!=(device=="cuda"):
                continue
        return {"task_id":identifier,"examined":examined,"limit_reached":False}
    return {"task_id":None,"examined":examined,"limit_reached":examined==budget}


def next_task(conn,*,kind,device=None,campaign_id=None,automatic_only=False):
    """Compatibility selection API; claim still rechecks atomically."""
    return select_task(conn,kind=kind,device=device,campaign_id=campaign_id,
                       automatic_only=automatic_only)["task_id"]


def claim_task(conn,task_id,sample,*,clock=time.time,memory_estimate=None,max_gpu_temperature_c=None):
    if conn.in_transaction:
        raise ValueError("Claim requires idle connection")
    with conn:
        conn.execute("BEGIN IMMEDIATE")
        row=_get(conn,task_id)
        data=_decode_request(row)
        if row["state"]!="queued" or row["attempts"]>=3:
            raise ValueError("Task not claimable")
        campaign=get_campaign(conn,row["campaign_id"])
        if campaign.paused:
            raise ResourceDeferred(("campaign_paused",))
        if conn.execute("SELECT 1 FROM render_runs WHERE task_id=?",(task_id,)).fetchone():
            enabled=conn.execute("SELECT enabled FROM render_policies WHERE campaign_id=?",
                                 (row["campaign_id"],)).fetchone()
            if campaign.automation_mode=="manual" or not enabled or not enabled[0]:
                raise ResourceDeferred(("render_workflow_disabled",))
            if not _automatic_dynamic_policy_matches(conn,task_id,data):
                raise ResourceDeferred(("render_policy_changed",))
        if conn.execute("SELECT 1 FROM transcription_runs WHERE task_id=?",(task_id,)).fetchone():
            enabled=conn.execute("SELECT enabled FROM transcription_policies WHERE campaign_id=?",
                                 (row["campaign_id"],)).fetchone()
            if campaign.automation_mode=="manual" or not enabled or not enabled[0]:
                raise ResourceDeferred(("transcription_workflow_disabled",))
        if row["kind"]=="render" and "caption_revision" in data:
            from .caption_editor import approved_payload
            approved_payload(conn,row["campaign_id"],data["candidate"]["id"],data["caption_revision"],
                             data["caption_revision_sha256"],style=get_profile(data["profile"]).caption_style,clock=clock)
        if row["kind"]=="transcribe":
            if data.get("device") not in ("cpu","cuda"):
                raise ValueError("Invalid task device")
            gpu=data["device"]=="cuda"
        else:
            gpu=get_profile(data.get("profile")).encoder=="h264_nvenc"
        now=int(clock())
        check=admission(read_settings(conn),sample,running=running_count(conn,now),requires_gpu=gpu,
                        memory_estimate=memory_estimate,max_gpu_temperature_c=max_gpu_temperature_c)
        if not check["allowed"]:
            raise ResourceDeferred(check["reasons"])
        slot=uuid4().hex
        conn.execute("INSERT INTO media_slots VALUES (?,?,?)",(slot,row["kind"],now))
        conn.execute("UPDATE media_tasks SET state='running',attempts=attempts+1,slot_id=? WHERE id=?",
                     (slot,task_id))
        worker_runtime.start(conn,task_id,row["attempts"]+1,now)
    return slot


def _finish(conn,task_id,slot,state,result_id=None,*,elapsed=None,interrupted=False):
    if conn.execute("""UPDATE media_tasks SET state=?,slot_id=NULL,result_id=COALESCE(?,result_id)
        WHERE id=? AND state='running' AND slot_id=?""",(state,result_id,task_id,slot)).rowcount!=1:
        raise ValueError("Media task ownership changed")
    worker_runtime.finish(conn,task_id,_get(conn,task_id)["attempts"],
                          "interrupted" if interrupted else state,elapsed)
    conn.execute("DELETE FROM media_slots WHERE id=?",(slot,))


def execute_task(conn,task_id,sample,ffmpeg,*,ffprobe=None,provider=None,clock=time.time,monotonic_ns=time.monotonic_ns):
    """Run one explicit task. No unattended retries after a possible export."""
    data=request(conn,task_id)
    if data["kind"]=="transcribe":
        if provider is None or getattr(provider,"simulated",True) is not False or getattr(
                getattr(provider,"config",None),"device",None)!=data["device"]:
            raise ValueError("Expected matching trusted local transcription provider")
    elif ffprobe is None:
        raise ValueError("FFprobe required")
    slot=claim_task(conn,task_id,sample,clock=clock)
    started=worker_runtime.read_monotonic(monotonic_ns)
    try:
        campaign=data["campaign_id"]
        if data["kind"]=="transcribe":
            path=Path(data["path"])
            permission=_permission(conn,campaign,path)
            if _permission_digest(permission)!=data["permission_sha256"]:
                raise ValueError("Queued permission changed")
            result=transcribe_local(conn,campaign,path,ffmpeg,provider,seconds=data["seconds"],
                                    expected_permission=permission,clock=clock)
            # Transcript insertion and task completion commit together.
            _finish(conn,task_id,slot,"completed",result["id"],
                    elapsed=worker_runtime.elapsed_ms(started,worker_runtime.read_monotonic(monotonic_ns)))
            conn.commit()
        else:
            row=load_approved_candidate(conn,campaign,data["candidate"]["id"],clock=clock)
            if row!=data["candidate"]:
                raise ValueError("Queued candidate changed")
            path=conn.execute("SELECT path FROM transcripts WHERE id=?",(row["transcript_id"],)).fetchone()[0]
            permission=_permission(conn,campaign,path)
            if _permission_digest(permission)!=data["permission_sha256"]:
                raise ValueError("Queued permission changed")
            if data["crop_plan_id"] is not None and read_plan(conn,campaign,row,data["crop_plan_id"])[0]!=data["crop_plan_sha256"]:
                raise ValueError("Queued crop plan changed")
            def bind_journal(connection,clip_id):
                if connection is not conn or not conn.in_transaction or conn.execute(
                        """UPDATE media_tasks SET result_id=? WHERE id=? AND state='running'
                        AND slot_id=? AND result_id IS NULL""",(clip_id,task_id,slot)).rowcount!=1:
                    raise ValueError("Task journal ownership changed")

            result=render_candidate(conn,campaign,row["id"],data["destination"],ffmpeg,ffprobe,
                profile=data["profile"],crop_plan_id=data["crop_plan_id"],allow_cpu_fallback=data["allow_cpu_fallback"],
                expected_candidate=row,expected_permission=permission,expected_crop_digest=data["crop_plan_sha256"],
                journal_callback=bind_journal,clock=clock,
                **({k:data[k] for k in ("caption_revision","caption_revision_sha256")} if "caption_revision" in data else {}))
            with conn:
                conn.execute("BEGIN IMMEDIATE")
                _finish(conn,task_id,slot,"completed",result["clip_id"],
                        elapsed=worker_runtime.elapsed_ms(started,worker_runtime.read_monotonic(monotonic_ns)))
        return _public(_get(conn,task_id))
    except Exception:
        conn.rollback()
        # Rendering may already have committed an export. Never retry it.
        with conn:
            conn.execute("BEGIN IMMEDIATE")
            _finish(conn,task_id,slot,"failed" if data["kind"]=="transcribe" else "review_required",
                    elapsed=worker_runtime.elapsed_ms(started,worker_runtime.read_monotonic(monotonic_ns)))
        return _public(_get(conn,task_id))
    # BaseException / process death leaves a durable reservation and running row.


def change_task(conn,task_id,action,*,confirmed=False,expected_attempts=None):
    if conn.in_transaction:
        raise ValueError("Task control requires idle connection")
    with conn:
        conn.execute("BEGIN IMMEDIATE")
        row=_get(conn,task_id)
        if expected_attempts is not None and (type(expected_attempts) is not int or row["attempts"]!=expected_attempts):
            raise ValueError("Task attempt changed; refresh before acting")
        if action=="cancel" and row["state"]=="queued":
            conn.execute("UPDATE media_tasks SET state='cancelled' WHERE id=?",(task_id,))
        elif action=="retry" and row["kind"]=="transcribe" and row["state"]=="failed" and row["attempts"]<3:
            if conn.execute("""SELECT 1 FROM media_tasks WHERE request_sha256=? AND id!=?
                    AND state IN ('queued','running','review_required')""",
                    (row["request_sha256"],task_id)).fetchone():
                raise ValueError("A matching active task exists")
            conn.execute("UPDATE media_tasks SET state='queued' WHERE id=?",(task_id,))
        elif action=="recover-stopped" and confirmed is True and row["state"]=="running":
            _finish(conn,task_id,row["slot_id"],"review_required",interrupted=True)
        else:
            raise ValueError("Task transition unavailable")
    return _public(_get(conn,task_id))


def reconcile_task(conn,task_id,decision,*,confirmed=False,clock=time.time):
    """Resolve reviewed tasks without creating, deleting or adopting unlinked files."""
    if confirmed is not True or conn.in_transaction or decision not in ("complete","abandon"):
        raise ValueError("Explicit stopped-worker confirmation required")
    with conn:
        conn.execute("BEGIN IMMEDIATE")
        task=_get(conn,task_id)
        data=request(conn,task_id)
        if task["state"]!="review_required":
            raise ValueError("Task is not awaiting review")
        if task["kind"]=="transcribe":
            # Transcript insertion and completion are atomic; interrupted tasks
            # have no committed result. A new attempt remains explicit.
            if decision!="abandon" or task["result_id"] is not None:
                raise ValueError("Cannot reconcile transcription result")
            state="failed"
        else:
            destination=Path(data["destination"])
            linked=clip_row(conn,task["campaign_id"],task["result_id"]) if task["result_id"] else None
            if decision=="complete":
                if linked is None or linked["state"]!="exported":
                    raise ValueError("A linked finalized export is required")
                original=data["candidate"]
                candidate=candidate_row(conn,task["campaign_id"],original["id"])
                allowed_profiles={data["profile"]}
                if data["allow_cpu_fallback"] and data["profile"] in NVENC_FALLBACK:
                    allowed_profiles.add(NVENC_FALLBACK[data["profile"]])
                if (candidate!=original or linked["path"]!=str(destination) or
                        linked["candidate_id"]!=original["id"] or
                        any(linked[k]!=original[k] for k in ("source_sha256","transcript_sha256","reviewed_at")) or
                        linked["profile"] not in allowed_profiles or linked["crop_plan_sha256"]!=data["crop_plan_sha256"]):
                    raise ValueError("Export provenance mismatch")
                _check_candidate(conn,task["campaign_id"],candidate,clock=clock)
                path=conn.execute("SELECT path FROM transcripts WHERE id=?",(candidate["transcript_id"],)).fetchone()[0]
                if _permission_digest(_permission(conn,task["campaign_id"],path))!=data["permission_sha256"]:
                    raise ValueError("Queued permission changed")
                if data["crop_plan_id"] is not None and read_plan(conn,task["campaign_id"],candidate,data["crop_plan_id"])[0]!=data["crop_plan_sha256"]:
                    raise ValueError("Queued crop plan changed")
                from .clip_library import caption_link,check_caption_link
                expected=(original["id"],data["caption_revision"],data["caption_revision_sha256"]) if "caption_revision" in data else None
                if caption_link(conn,linked)!=expected:
                    raise ValueError("Caption revision linkage mismatch")
                check_caption_link(conn,task["campaign_id"],linked,historical=True,clock=clock)
                if _integrity(linked)!="verified":
                    raise ValueError("Export integrity failed")
                state="completed"
            else:
                # Missing parent or unavailable filesystem is ambiguous.
                if destination.parent.resolve(strict=True)!=destination.parent:
                    raise ValueError("Destination parent changed")
                try:
                    destination.lstat()
                except FileNotFoundError:
                    pass
                else:
                    raise ValueError("Destination exists")
                if (linked is not None and linked["state"]!="failed") or conn.execute(
                        "SELECT 1 FROM rendered_clips WHERE path=? AND state IN ('prepared','exported')",
                        (str(destination),)).fetchone():
                    raise ValueError("Resolve export journal first")
                state="cancelled"
        conn.execute("UPDATE media_tasks SET state=? WHERE id=?",(state,task_id))
    return _public(_get(conn,task_id))
