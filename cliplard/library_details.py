"""Scoped export details and explicit repeat render requests.

Historical metadata is not proof of file integrity or current permission.
Re-rendering uses the original candidate, never an existing output or draft.
"""
from pathlib import Path
import time

from .clip_library import _row as export_row, _COLUMNS as EXPORT_COLUMNS, verify_clip, caption_link
from .clip_candidates import _row as candidate_row
from .campaigns import get_campaign
from .crop_plans import _digest,_payload,_hex,read_plan
from .timeline_editor import _base
from .media_tasks import _enqueue_render_locked
from .render_profiles import get_profile

PAGE_SIZE=25
MAX_VERIFY=20


def _public(row):
    fields=("id","candidate_id","size_bytes","duration_seconds","width","height",
            "profile","created_at","state","reviewed_at","reconciled_at",
            "caption_sha256","crop_plan_sha256","output_sha256")
    return {**{k:row[k] for k in fields},"filename":Path(row["path"]).name[:255]}


def _revision(row,base):
    return _digest(_payload({"export":row,"base_sha256":base}))


def detail(conn,campaign_id,clip_id,*,clock=time.time):
    if conn.in_transaction:
        raise ValueError("Library detail requires idle connection")
    with conn:
        conn.execute("BEGIN")
        export=export_row(conn,campaign_id,clip_id)
        candidate=candidate_row(conn,campaign_id,export["candidate_id"])
        transcript=conn.execute("""SELECT id,path,provider,model,audio_ms,created_at FROM transcripts
            WHERE campaign_id=? AND id=?""",(campaign_id,candidate["transcript_id"])).fetchone()
        revision=None
        # Historical or stale exports cannot yield a repeat-render reference.
        # Avoid expensive source verification when recorded state already blocks it.
        keys=("source_sha256","transcript_sha256","reviewed_at")
        if (export["state"]=="exported" and candidate["state"]=="approved"
                and all(candidate[k]==export[k] for k in keys)):
            try:
                current,base=_base(conn,campaign_id,candidate["id"],clock)
                if all(current[k]==export[k] for k in keys):
                    revision=_revision(export,base)
            except (OSError,ValueError):
                pass
        return {"campaign_id":campaign_id,"export":_public(export),
                "candidate":{k:candidate[k] for k in
                    ("id","state","start_ms","end_ms","score","reviewed_at","transcript_id")},
                "source":{"filename":Path(transcript[1]).name[:255],"transcript_id":transcript[0],
                          "provider":transcript[2],"model":transcript[3],"audio_ms":transcript[4]},
                "caption_revision":caption_link(conn,export),
                "integrity":"not_checked","rerender_revision":revision,"publishing_enabled":False}


def lineage(conn,campaign_id,candidate_id,*,page=0):
    if conn.in_transaction or type(page) is not int or not 0<=page<=40000:
        raise ValueError("Invalid lineage page")
    with conn:
        conn.execute("BEGIN")
        candidate_row(conn,campaign_id,candidate_id)
        total=conn.execute("SELECT COUNT(*) FROM rendered_clips WHERE candidate_id=?",
                           (candidate_id,)).fetchone()[0]
        page=min(page,max(0,(total-1)//PAGE_SIZE))
        # The candidate scope was verified in this same read transaction.
        # Fetch the bounded page in one query instead of one lookup per export.
        rows=conn.execute("""SELECT r.* FROM rendered_clips r
            JOIN clip_candidates c ON c.id=r.candidate_id
            JOIN transcripts t ON t.id=c.transcript_id
            WHERE r.candidate_id=? AND t.campaign_id=?
            ORDER BY r.created_at DESC,r.id LIMIT ? OFFSET ?""",
            (candidate_id,campaign_id,PAGE_SIZE,page*PAGE_SIZE)).fetchall()
        return {"candidate_id":candidate_id,"page":page,"page_size":PAGE_SIZE,"total":total,
                "exports":[_public(dict(zip(EXPORT_COLUMNS,row))) for row in rows],
                "integrity":"not_checked","publishing_enabled":False}


def integrity_summary(conn,campaign_id,clip_ids,*,clock=time.time):
    if (conn.in_transaction or not isinstance(clip_ids,(tuple,list)) or not 1<=len(clip_ids)<=MAX_VERIFY
            or any(not isinstance(i,str) or not 1<=len(i)<=128 for i in clip_ids)
            or len(set(clip_ids))!=len(clip_ids)):
        raise ValueError("Expected unique bounded export identifiers")
    get_campaign(conn,campaign_id)
    for identifier in clip_ids:
        export_row(conn,campaign_id,identifier)  # Reject mixed scope before hashing.
    counts={k:0 for k in ("verified","changed","missing","unavailable","not_checked")}
    results=[]
    for identifier in clip_ids:
        result=verify_clip(conn,campaign_id,identifier,clock=clock)
        counts[result["integrity"]]+=1
        results.append(result)
    return {"checked":len(results),"counts":counts,"results":results,
            "local_processing_eligible":sum(r["local_processing_eligible"] for r in results),
            "publishing_enabled":False}


def queue_rerender(conn,campaign_id,clip_id,destination,*,expected_revision,confirmed=False,
                   profile=None,crop_plan_id=None,allow_cpu_fallback=False,caption_revision=None,
                   caption_revision_sha256=None,clock=time.time):
    if (conn.in_transaction or confirmed is not True or not _hex(expected_revision)
            or type(allow_cpu_fallback) is not bool):
        raise ValueError("Explicit re-render confirmation and revision required")
    destination=Path(destination).expanduser()
    if not destination.is_absolute() or destination.suffix.lower()!=".mp4":
        raise ValueError("Expected absolute MP4 destination")
    destination=destination.parent.resolve(strict=True)/destination.name
    with conn:
        conn.execute("BEGIN IMMEDIATE")
        export=export_row(conn,campaign_id,clip_id)
        row,base=_base(conn,campaign_id,export["candidate_id"],clock)
        if (export["state"]!="exported" or _revision(export,base)!=expected_revision or
                any(row[k]!=export[k] for k in ("source_sha256","transcript_sha256","reviewed_at"))):
            raise ValueError("Export or approval changed; refresh before requesting")
        if destination.exists() or destination.is_symlink() or conn.execute(
                "SELECT 1 FROM rendered_clips WHERE path=?",(str(destination),)).fetchone():
            raise ValueError("Choose a new destination; historical paths are reserved")
        if profile is None:
            profile=export["profile"]
        layout=get_profile(profile)
        if layout.dynamic and crop_plan_id is None:
            # Reuse the exact prior plan only if it remains valid, never a silent substitute.
            if not export["crop_plan_sha256"]:
                raise ValueError("Explicit crop plan required")
            match=conn.execute("SELECT id FROM crop_plans WHERE candidate_id=? AND sha256=?",
                               (row["id"],export["crop_plan_sha256"])).fetchone()
            if match is None:
                raise ValueError("Original crop plan unavailable")
            crop_plan_id=match[0]
            if read_plan(conn,campaign_id,row,crop_plan_id)[0]!=export["crop_plan_sha256"]:
                raise ValueError("Original crop plan changed")
        linked=caption_link(conn,export)
        if linked is not None and caption_revision is None:
            raise ValueError("Explicit current approved caption revision required for repeat render")
        task=_enqueue_render_locked(conn,campaign_id,row,destination,profile=profile,
                     crop_plan_id=crop_plan_id,allow_cpu_fallback=allow_cpu_fallback,
                     caption_revision=caption_revision,caption_revision_sha256=caption_revision_sha256,clock=clock)
        return {"task":task,"source_export_id":clip_id,"candidate_id":row["id"],
                "publishing_enabled":False}
