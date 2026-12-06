"""Non-destructive edit revisions; never modifies source, approval or exports."""
import json
import time

from .campaigns import get_campaign
from .clip_candidates import _row, _check_candidate
from .crop_plans import _payload, _digest, _hex, read_plan
from .processing_input import _permission
from .media_tasks import _permission_digest

MAX_REVISIONS=10000
MAX_KEYFRAMES=120
MAX_PAYLOAD=32768


def _base(conn,campaign_id,candidate_id,clock):
    if get_campaign(conn,campaign_id).paused:
        raise ValueError("Campaign paused")
    row=_row(conn,campaign_id,candidate_id)
    if row["state"]!="approved":
        raise ValueError("Candidate not approved")
    _check_candidate(conn,campaign_id,row,clock=clock)
    path=conn.execute("SELECT path FROM transcripts WHERE id=? AND campaign_id=?",
                      (row["transcript_id"],campaign_id)).fetchone()[0]
    permission=_permission(conn,campaign_id,path)
    if permission is None or permission[0]!=row["source_sha256"]:
        raise ValueError("Permission changed")
    token=_digest(_payload({"campaign_id":campaign_id,"candidate":row,
                            "permission_sha256":_permission_digest(permission)}))
    return row,token


def _default(row):
    return {"start_ms":row["start_ms"],"end_ms":row["end_ms"],
            "crop_plan_id":None,"crop_plan_sha256":None,"keyframes":[]}


def validate_decision(conn,campaign_id,row,decision):
    """Absolute source trim, trim-relative keyframes; no arbitrary filters."""
    if not isinstance(decision,dict) or set(decision)!=set(_default(row)):
        raise ValueError("Invalid edit fields")
    start,end=decision["start_ms"],decision["end_ms"]
    if (type(start) is not int or type(end) is not int or not
            row["start_ms"]<=start<=end-1000<=row["end_ms"]-1000):
        raise ValueError("Trim must remain within approved candidate")
    identifier,digest,frames=(decision[k] for k in ("crop_plan_id","crop_plan_sha256","keyframes"))
    if not isinstance(frames,list) or len(frames)>MAX_KEYFRAMES:
        raise ValueError("Invalid crop keyframes")
    if identifier is None:
        if digest is not None or frames:
            raise ValueError("Keyframes require verified base crop geometry")
        return decision
    if not isinstance(identifier,str) or not 1<=len(identifier)<=128 or not _hex(digest) or not frames:
        raise ValueError("Invalid base crop plan")
    actual,plan=read_plan(conn,campaign_id,row,identifier)
    if actual!=digest:
        raise ValueError("Base crop plan changed")
    width,height=plan["source_width"],plan["source_height"]
    cw,ch=plan["points"][0]["width"],plan["points"][0]["height"]
    previous=-1
    for frame in frames:
        if (not isinstance(frame,dict) or set(frame)!={"time_ms","x","y"}
                or any(type(v) is not int for v in frame.values())):
            raise ValueError("Invalid keyframe")
        t,x,y=frame["time_ms"],frame["x"],frame["y"]
        if not (previous<t<end-start and 0<=x<=width-cw and 0<=y<=height-ch
                and x%2==y%2==0):
            raise ValueError("Keyframe outside timeline or geometry")
        previous=t
    if frames[0]["time_ms"]!=0:
        raise ValueError("First keyframe must start at zero")
    return decision


def _head(conn,candidate_id):
    return conn.execute("""SELECT revision,payload_json,payload_sha256,created_at
        FROM timeline_revisions WHERE candidate_id=? ORDER BY revision DESC LIMIT 1""",
        (candidate_id,)).fetchone()


def _decode(stored):
    revision,raw,digest,created=stored
    if not isinstance(raw,str) or len(raw)>MAX_PAYLOAD or _digest(raw)!=digest:
        raise ValueError("Timeline revision integrity failed")
    try:
        data=json.loads(raw)
    except (ValueError,TypeError,RecursionError) as exc:
        raise ValueError("Invalid timeline revision") from exc
    if (not isinstance(data,dict) or set(data)!={"base_sha256","decision"}
            or not _hex(data["base_sha256"]) or not isinstance(data["decision"],dict)):
        raise ValueError("Invalid timeline revision")
    return data


def open_editor(conn,campaign_id,candidate_id,*,clock=time.time):
    """Return current draft or stale status; no media or permission grant."""
    if conn.in_transaction:
        raise ValueError("Timeline editor requires idle connection")
    with conn:
        conn.execute("BEGIN")
        row,base=_base(conn,campaign_id,candidate_id,clock)
        stored=_head(conn,candidate_id)
        decision=_default(row)
        status="new"
        if stored is not None:
            data=_decode(stored)
            status="stale"
            if data["base_sha256"]==base:
                try:
                    decision=validate_decision(conn,campaign_id,row,data["decision"])
                    status="current"
                except ValueError:
                    pass
        return {"candidate_id":candidate_id,"revision":stored[0] if stored else 0,
                "revision_sha256":stored[2] if stored else None,"base_sha256":base,
                "status":status,"decision":decision,
                "rendering_enabled":False,"publishing_enabled":False}


def save_edit(conn,campaign_id,candidate_id,decision,*,expected_revision,
              expected_base_sha256,clock=time.time):
    if (conn.in_transaction or type(expected_revision) is not int or not
            0<=expected_revision<MAX_REVISIONS or not _hex(expected_base_sha256)):
        raise ValueError("Invalid timeline save precondition")
    with conn:
        conn.execute("BEGIN IMMEDIATE")
        from .local_write_recovery import require_authoring_writer_locked
        require_authoring_writer_locked(conn,"timeline")
        return _save_locked(conn,campaign_id,candidate_id,decision,expected_revision=expected_revision,
                            expected_base_sha256=expected_base_sha256,clock=clock)


def _save_locked(conn,campaign_id,candidate_id,decision,*,expected_revision,expected_base_sha256,clock):
    """Shared validated append under the caller-owned write transaction."""
    if not conn.in_transaction:
        raise ValueError("Timeline save requires active transaction")
    row,base=_base(conn,campaign_id,candidate_id,clock)
    stored=_head(conn,candidate_id)
    head=stored[0] if stored else 0
    if head!=expected_revision or base!=expected_base_sha256:
        raise ValueError("Timeline changed; refresh before saving")
    if stored:
        _decode(stored)
    validate_decision(conn,campaign_id,row,decision)
    payload=_payload({"base_sha256":base,"decision":decision})
    if len(payload)>MAX_PAYLOAD:
        raise ValueError("Oversized timeline revision")
    now=int(clock())
    if now<row["reviewed_at"] or (stored and now<stored[3]):
        raise ValueError("Invalid revision time")
    digest=_digest(payload)
    conn.execute("INSERT INTO timeline_revisions VALUES (?,?,?,?,?)",
                 (candidate_id,head+1,payload,digest,now))
    return {"candidate_id":candidate_id,"revision":head+1,"revision_sha256":digest,
            "base_sha256":base,"status":"current","decision":json.loads(payload)["decision"],
            "rendering_enabled":False,"publishing_enabled":False}


def history(conn,campaign_id,candidate_id,*,limit=100):
    """Historical metadata only, not a current eligibility determination."""
    if type(limit) is not int or not 1<=limit<=100:
        raise ValueError("Invalid revision history limit")
    _row(conn,campaign_id,candidate_id)
    return [{"revision":r,"sha256":sha,"created_at":created} for r,sha,created in conn.execute(
        """SELECT revision,payload_sha256,created_at FROM timeline_revisions
        WHERE candidate_id=? ORDER BY revision DESC LIMIT ?""",(candidate_id,limit))]
