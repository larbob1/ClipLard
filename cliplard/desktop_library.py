"""Bounded local desktop media library. Lists never certify file eligibility."""
import hashlib
import json
from pathlib import Path
import re
import time

from .clip_candidates import _row, _check_candidate, review_candidate
from .clip_library import verify_clip

PAGE_SIZE=25
VIEWS=("sources","candidates","exports")
STATES={"sources":("all","unverified","recorded","expired","revoked"),
        "candidates":("all","pending","approved","rejected"),
        "exports":("all","prepared","exported","failed")}


def _id(value):
    if not isinstance(value,str) or not re.fullmatch(r"[0-9a-f]{32}",value):
        raise ValueError("Invalid library identifier")
    return value


def _revision(row):
    return hashlib.sha256(json.dumps(row,sort_keys=True,separators=(",",":"),
                                    allow_nan=False).encode()).hexdigest()


def _filename(path):
    return Path(path).name[:255]


def library_page(conn,*,view,page=0,state="all",search="",clock=time.time):
    if (conn.in_transaction or view not in VIEWS or type(page) is not int or not 0<=page<=40000
            or state not in STATES[view] or not isinstance(search,str) or len(search)>100
            or any(ord(c)<32 for c in search)):
        raise ValueError("Invalid library filters")
    now=int(clock())
    if view=="sources":
        # Date-based records only. The actual file may have changed or vanished.
        query="""SELECT cc.campaign_id,c.name AS campaign_name,v.path,v.size_bytes,
            CASE WHEN v.rights_status='revoked' OR p.revoked=1 THEN 'revoked'
                WHEN p.path IS NULL OR p.recorded_at>? THEN 'unverified'
                WHEN p.expires_at IS NOT NULL AND p.expires_at<=? THEN 'expired'
                ELSE 'recorded' END AS state
            FROM campaign_candidates cc JOIN campaigns c ON c.id=cc.campaign_id
            JOIN source_videos v ON v.path=cc.path LEFT JOIN local_permissions p
            ON p.campaign_id=cc.campaign_id AND p.path=cc.path"""
        args=(now,now)
        order="campaign_name,campaign_id,path"
    elif view=="candidates":
        query="""SELECT k.id,t.campaign_id,c.name AS campaign_name,t.path,k.state,k.start_ms,k.end_ms,
            k.score,k.created_at,k.reviewed_at FROM clip_candidates k
            JOIN transcripts t ON t.id=k.transcript_id JOIN campaigns c ON c.id=t.campaign_id"""
        args=()
        order="created_at DESC,id"
    else:
        query="""SELECT r.id,t.campaign_id,c.name AS campaign_name,r.path,r.state,r.size_bytes,
            r.duration_seconds,r.width,r.height,r.profile,r.created_at FROM rendered_clips r
            JOIN clip_candidates k ON k.id=r.candidate_id JOIN transcripts t ON t.id=k.transcript_id
            JOIN campaigns c ON c.id=t.campaign_id"""
        args=()
        order="created_at DESC,id"
    where=""" FROM ("""+query+""") AS library WHERE (?='all' OR state=?)
        AND (?='' OR instr(lower(campaign_name),lower(?))>0 OR campaign_id=?
        OR instr(lower(path),lower(?))>0)"""
    args=(*args,state,state,search,search,search,search)
    with conn:
        conn.execute("BEGIN")
        total=conn.execute("SELECT COUNT(*)"+where,args).fetchone()[0]
        page=min(page,max(0,(total-1)//PAGE_SIZE))
        cursor=conn.execute("SELECT *"+where+" ORDER BY "+order+" LIMIT ? OFFSET ?",
                            (*args,PAGE_SIZE,page*PAGE_SIZE))
        fields=[description[0] for description in cursor.description]
        rows=[]
        for raw in cursor:
            row=dict(zip(fields,raw))
            path=row.pop("path")
            row["filename"]=_filename(path)
            if view=="sources":
                row["id"]=hashlib.sha256((row["campaign_id"]+"\0"+path).encode()).hexdigest()
            if view=="candidates":
                row["revision"]=_revision(_row(conn,row["campaign_id"],row["id"]))
            rows.append(row)
    return {"schema_version":1,"view":view,"page":page,"page_size":PAGE_SIZE,
            "total":total,"items":rows,"publishing_enabled":False}


def candidate_preview(conn,campaign_id,candidate_id,*,clock=time.time):
    if conn.in_transaction:
        raise ValueError("Preview requires idle connection")
    row=_row(conn,_id(campaign_id),_id(candidate_id))
    stored=_check_candidate(conn,campaign_id,row,clock=clock)
    text=" ".join(s.text for s in stored.transcript.segments
                  if s.start_ms>=row["start_ms"] and s.end_ms<=row["end_ms"])
    if _row(conn,campaign_id,candidate_id)!=row:
        raise ValueError("Candidate changed")
    return {"id":candidate_id,"revision":_revision(row),"excerpt":text[:4000],
            "truncated":len(text)>4000,"publishing_enabled":False}


def desktop_review(conn,campaign_id,candidate_id,decision,revision,*,confirmed,clock=time.time):
    if (conn.in_transaction or confirmed is not True or decision not in ("approved","rejected")
            or not isinstance(revision,str) or not re.fullmatch(r"[0-9a-f]{64}",revision)):
        raise ValueError("Explicit review confirmation required")
    row=_row(conn,_id(campaign_id),_id(candidate_id))
    if _revision(row)!=revision or row["state"]==decision:
        raise ValueError("Review changed; refresh before acting")
    with conn:
        result=review_candidate(conn,campaign_id,candidate_id,decision,clock=clock,expected_row=row)
    return {"id":result["id"],"state":result["state"],"publishing_enabled":False}


def desktop_verify(conn,campaign_id,clip_id,*,clock=time.time):
    return verify_clip(conn,_id(campaign_id),_id(clip_id),clock=clock)
