"""Validated immutable crop plans, bound to reviewed source and transcript."""
import hashlib
import json
import time
from uuid import uuid4

from .clip_candidates import _row,_check_candidate,load_approved_candidate
from .subject_pipeline import METHOD,preview_crop

FIELDS=("candidate_id","source_sha256","transcript_sha256","reviewed_at","method",
        "model_sha256","interval_ms","source_width","source_height","duration_ms",
        "sample_count","samples_with_subject","points")


def _hex(value):
    return isinstance(value,str) and len(value)==64 and all(c in "0123456789abcdef" for c in value)


def validate_plan(plan,row):
    if not isinstance(plan,dict) or set(plan)!=set(FIELDS):
        raise ValueError("Invalid crop plan fields")
    if (plan["candidate_id"]!=row["id"] or row["state"]!="approved" or
        any(plan[k]!=row[k] for k in ("source_sha256","transcript_sha256","reviewed_at")) or
        plan["method"]!=METHOD or not _hex(plan["model_sha256"])):
        raise ValueError("Crop plan provenance changed")
    w,h,duration,interval,count,detected=(plan[k] for k in ("source_width","source_height",
        "duration_ms","interval_ms","sample_count","samples_with_subject"))
    if any(type(v) is not int for v in (w,h,duration,interval,count,detected)) or not (
        32<=w<=16384 and 32<=h<=16384 and 1000<=duration<=120000 and
        duration==row["end_ms"]-row["start_ms"] and 2000<=interval<=10000 and
        count==(duration+interval-1)//interval and 0<=detected<=count):
        raise ValueError("Invalid crop plan coverage")
    points=plan["points"]
    if not isinstance(points,list) or len(points)!=count or not 1<=count<=60:
        raise ValueError("Invalid crop points")
    scale=min(w//18,h//32)
    cw,ch=18*scale,32*scale
    for i,p in enumerate(points):
        if not isinstance(p,dict) or set(p)!={"time_ms","x","y","width","height"} or any(
                type(v) is not int for v in p.values()):
            raise ValueError("Invalid crop point")
        if not (p["time_ms"]==i*interval and p["width"]==cw and p["height"]==ch and
                0<=p["x"]<=w-cw and 0<=p["y"]<=h-ch and p["x"]%2==p["y"]%2==0):
            raise ValueError("Crop outside source bounds")
    return plan


def _payload(plan):
    return json.dumps(plan,sort_keys=True,separators=(",",":"),allow_nan=False)


def _digest(payload):
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def generate_plan(conn,campaign_id,candidate_id,ffmpeg,ffprobe,detector,*,interval_ms=2000,clock=time.time):
    before=load_approved_candidate(conn,campaign_id,candidate_id,clock=clock)
    preview=preview_crop(conn,campaign_id,candidate_id,ffmpeg,ffprobe,detector,
                        interval_ms=interval_ms,clock=clock)
    plan=validate_plan({k:preview[k] for k in FIELDS},before)
    payload=_payload(plan)
    digest=_digest(payload)
    with conn:
        conn.execute("BEGIN IMMEDIATE")
        current=_row(conn,campaign_id,candidate_id)
        if current!=before:
            raise ValueError("Candidate changed during planning")
        _check_candidate(conn,campaign_id,current,clock=clock)
        conn.execute("INSERT INTO crop_plans VALUES (?,?,?,?,?) ON CONFLICT(sha256) DO NOTHING",
                     (uuid4().hex,candidate_id,digest,payload,int(clock())))
        identifier=conn.execute("SELECT id FROM crop_plans WHERE sha256=?",(digest,)).fetchone()[0]
    return {"id":identifier,"sha256":digest,**plan}


def read_plan(conn,campaign_id,candidate,plan_id):
    stored=conn.execute("""SELECT p.sha256,p.payload_json FROM crop_plans p
        JOIN clip_candidates c ON c.id=p.candidate_id JOIN transcripts t ON t.id=c.transcript_id
        WHERE p.id=? AND p.candidate_id=? AND t.campaign_id=?""",
        (plan_id,candidate["id"],campaign_id)).fetchone()
    if stored is None:
        raise ValueError("Unknown crop plan")
    digest,payload=stored
    if not isinstance(payload,str) or len(payload)>65536 or _digest(payload)!=digest:
        raise ValueError("Crop plan integrity failed")
    try:
        plan=validate_plan(json.loads(payload),candidate)
    except (TypeError,ValueError,RecursionError) as exc:
        raise ValueError("Invalid stored crop plan") from exc
    return digest,plan


def verify_plan_digest(conn,campaign_id,candidate,digest):
    """Revalidate the exact persisted plan linked by an export journal."""
    if not _hex(digest):
        raise ValueError("Invalid crop plan digest")
    stored=conn.execute("SELECT id FROM crop_plans WHERE sha256=? AND candidate_id=?",
                        (digest,candidate["id"])).fetchone()
    if stored is None:
        raise ValueError("Missing crop plan provenance")
    actual,_=read_plan(conn,campaign_id,candidate,stored[0])
    if actual!=digest:
        raise ValueError("Crop plan provenance changed")


def list_plans(conn,campaign_id,candidate_id,*,include_invalid=False,clock=time.time):
    if type(include_invalid) is not bool:
        raise ValueError("Invalid listing option")
    row=load_approved_candidate(conn,campaign_id,candidate_id,clock=clock)
    result=[]
    for (identifier,) in conn.execute("SELECT id FROM crop_plans WHERE candidate_id=? ORDER BY created_at DESC,id LIMIT 100",
                                      (candidate_id,)):
        try:
            digest,plan=read_plan(conn,campaign_id,row,identifier)
        except ValueError:
            if not include_invalid:
                raise
            # Historical invalid entries expose no untrusted payload or digest.
            result.append({"id":identifier,"status":"invalid_or_stale"})
        else:
            result.append({"id":identifier,"sha256":digest,**plan})
    return result


def filtergraph(plan,row):
    """Numeric-only piecewise-linear interpolation on clip-relative video PTS."""
    validate_plan(plan,row)
    points=plan["points"]
    def axis(key):
        expression=str(points[0][key])
        for a,b in zip(points,points[1:]):
            delta=b[key]-a[key]
            if delta:
                expression+=f"+({delta})*clip((t-{a['time_ms']/1000:.3f})/{(b['time_ms']-a['time_ms'])/1000:.3f},0,1)"
        return f"2*floor(({expression})/2)"
    first=points[0]
    return (f"setpts=PTS-STARTPTS,setsar=1,crop={first['width']}:{first['height']}:"
            f"x='{axis('x')}':y='{axis('y')}',scale=1080:1920,setsar=1")
