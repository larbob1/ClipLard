"""Bounded, previewable local metadata imports; no acquisition or rights grants."""
from dataclasses import asdict
import hashlib
import json
import os
from pathlib import Path
import re
import stat

from .campaigns import get_campaign
from .external_store import import_metadata
from .metadata import MetadataFilter,FixtureMetadataProvider,select_metadata
from .metadata_parsers import MAX_BYTES,MAX_ITEMS
from .provider_contracts import PROVIDERS,parse_metadata_document,ProviderError

PAGE_SIZE=25
MAX_DURATION=10**12


def _text(value,limit,*,required=False):
    if (not isinstance(value,str) or len(value)>limit or
            (required and not value.strip()) or any(ord(c)==0 or 0xD800<=ord(c)<=0xDFFF for c in value)):
        raise ValueError("Invalid metadata text")
    return value


def _timestamp(value):
    if type(value) is not int or not 0<=value<=2**53-1:
        raise ValueError("Invalid timestamp")
    return value


def _id(value):
    if not isinstance(value,str) or not re.fullmatch(r"[0-9a-f]{32}",value):
        raise ValueError("Invalid campaign ID")
    return value


def _file_identity(info):
    # Windows path and descriptor stat may report different mode/creation-time details.
    # Compare the same stable fields as the content-bound local permission reader.
    return info.st_dev,info.st_ino,info.st_size,info.st_mtime_ns


def _read_file(path):
    """Bound local reads and reject observable file replacement or mutation."""
    path=Path(path).expanduser().absolute()
    before=path.lstat()
    if not stat.S_ISREG(before.st_mode) or before.st_size>MAX_BYTES:
        raise ValueError("Expected bounded regular metadata file")
    flags=os.O_RDONLY|getattr(os,"O_BINARY",0)|getattr(os,"O_NOFOLLOW",0)|getattr(os,"O_NONBLOCK",0)
    fd=os.open(path,flags)
    with os.fdopen(fd,"rb") as stream:
        opened=os.fstat(stream.fileno())
        if not stat.S_ISREG(opened.st_mode) or _file_identity(opened)!=_file_identity(before):
            raise ValueError("Metadata file changed")
        payload=stream.read(MAX_BYTES+1)
        after=os.fstat(stream.fileno())
    current=path.lstat()
    if (not stat.S_ISREG(current.st_mode) or len(payload)>MAX_BYTES or len(payload)!=before.st_size or
            _file_identity(after)!=_file_identity(before) or
            _file_identity(current)!=_file_identity(before)):
        raise ValueError("Metadata file changed or exceeded limit")
    return payload


def _prepare(kind,path,filters,feed_id,limit):
    if kind not in PROVIDERS or not isinstance(filters,MetadataFilter) or type(limit) is not int or not 1<=limit<=MAX_ITEMS:
        raise ValueError("Invalid import request")
    for terms in (filters.include,filters.exclude):
        if len(terms)>50:
            raise ValueError("Too many keywords")
        for term in terms:
            _text(term,100,required=True)
    for creators in (filters.allowed_creators,filters.blocked_creators):
        if len(creators)>50:
            raise ValueError("Too many creator filters")
        for provider,creator in creators:
            _text(provider,50,required=True)
            _text(creator,512,required=True)
    for duration in (filters.min_duration,filters.max_duration):
        if duration is not None and duration>MAX_DURATION:
            raise ValueError("Duration limit exceeded")
    if kind=="rss":
        _text(feed_id,200,required=True)
    elif feed_id is not None:
        raise ValueError("Unexpected feed ID")
    payload=_read_file(path)
    entries=parse_metadata_document(kind,payload,feed_id=feed_id)
    for entry in entries:
        _text(entry.source_id,512,required=True)
        _text(entry.creator_id,512,required=True)
        _text(entry.title,4096,required=True)
        _text(entry.description,65536)
        if entry.duration_seconds is not None and entry.duration_seconds>MAX_DURATION:
            raise ValueError("Metadata duration exceeds limit")
    examined=entries[:limit]
    selected=tuple(select_metadata(FixtureMetadataProvider(entries),filters,limit=limit))
    unique=len({e.identity for e in examined})
    counts={"parsed":len(entries),"examined":len(examined),"outside_limit":len(entries)-len(examined),
            "duplicate_in_input":len(examined)-unique,"filtered_out":unique-len(selected),"matched":len(selected)}
    identity={"file_sha256":hashlib.sha256(payload).hexdigest(),"provider":kind,
              "feed_id":feed_id,"filters":asdict(filters),"limit":limit}
    return selected,counts,identity


def _plan(conn,campaign_id,selected,counts,identity):
    campaign=get_campaign(conn,campaign_id)
    counts=dict(counts,new_records=0,existing_records=0,new_campaign_links=0,existing_campaign_links=0)
    digest=hashlib.sha256()
    def bind(value):
        digest.update(json.dumps(value,sort_keys=True,separators=(",",":"),allow_nan=False).encode("utf-8"))
        digest.update(b"\n")
    bind({"campaign_id":campaign_id,"paused":campaign.paused,"request":identity})
    for entry in selected:
        previous=conn.execute("""SELECT creator_id,title,description,duration_seconds,first_seen,last_seen
            FROM external_metadata WHERE provider=? AND source_id=?""",entry.identity).fetchone()
        linked=conn.execute("""SELECT 1 FROM campaign_external_candidates
            WHERE campaign_id=? AND provider=? AND source_id=?""",(campaign_id,*entry.identity)).fetchone() is not None
        counts["existing_records" if previous is not None else "new_records"]+=1
        counts["existing_campaign_links" if linked else "new_campaign_links"]+=1
        bind([asdict(entry),previous,linked])
    return {"campaign_id":campaign_id,"paused":campaign.paused,"counts":counts,
            "revision":digest.hexdigest(),"rights_status":"unverified","publishing_enabled":False}


def preview_import(conn,campaign_id,kind,path,filters,*,feed_id=None,limit=100):
    if conn.in_transaction:
        raise ValueError("Preview requires idle connection")
    _id(campaign_id)
    selected,counts,identity=_prepare(kind,path,filters,feed_id,limit)
    with conn:
        conn.execute("BEGIN")
        return _plan(conn,campaign_id,selected,counts,identity)


def apply_import(conn,campaign_id,kind,path,filters,*,revision,now,feed_id=None,limit=100):
    if conn.in_transaction or not isinstance(revision,str) or not re.fullmatch(r"[0-9a-f]{64}",revision):
        raise ValueError("Current preview revision required")
    _id(campaign_id)
    _timestamp(now)
    selected,counts,identity=_prepare(kind,path,filters,feed_id,limit)
    with conn:
        conn.execute("BEGIN IMMEDIATE")
        plan=_plan(conn,campaign_id,selected,counts,identity)
        if plan["paused"] or plan["revision"]!=revision:
            raise ValueError("Preview changed or campaign paused")
        matched=import_metadata(conn,campaign_id,FixtureMetadataProvider(selected),MetadataFilter(),
                                now=now,limit=max(1,len(selected)))
    return {"campaign_id":campaign_id,"matched":matched,"counts":plan["counts"],
            "rights_status":"unverified","publishing_enabled":False}


def metadata_page(conn,campaign_id,*,page=0,provider="all",creator="",search="",exact_identities=False):
    _id(campaign_id)
    if (conn.in_transaction or type(page) is not int or not 0<=page<=40000 or
            provider not in ("all",*PROVIDERS)):
        raise ValueError("Invalid metadata page")
    _text(creator,512)
    _text(search,100)
    where=""" FROM external_metadata m JOIN campaign_external_candidates c
        ON c.provider=m.provider AND c.source_id=m.source_id WHERE c.campaign_id=?
        AND (?='all' OR m.provider=?) AND (?='' OR m.creator_id=?)
        AND (?='' OR instr(lower(m.title),lower(?))>0 OR m.source_id=?)"""
    args=(campaign_id,provider,provider,creator,creator,search,search,search)
    with conn:
        conn.execute("BEGIN")
        get_campaign(conn,campaign_id)
        total=conn.execute("SELECT COUNT(*)"+where,args).fetchone()[0]
        page=min(page,max(0,(total-1)//PAGE_SIZE))
        # Desktop callers require exact identities; refuse oversized or
        # non-text records rather than silently presenting truncated IDs.
        identity_fields=("CASE WHEN typeof(m.source_id)='text' AND length(CAST(m.source_id AS BLOB))<=2048 THEN m.source_id END,"
                         "CASE WHEN typeof(m.creator_id)='text' AND length(CAST(m.creator_id AS BLOB))<=2048 THEN m.creator_id END"
                         if exact_identities else "substr(m.source_id,1,512),substr(m.creator_id,1,512)")
        rows=conn.execute("SELECT m.provider,"+identity_fields+""",
            substr(m.title,1,300),length(m.title)>300,m.duration_seconds,m.first_seen,m.last_seen"""+where+
            " ORDER BY m.last_seen DESC,m.provider,m.source_id LIMIT ? OFFSET ?",(*args,PAGE_SIZE,page*PAGE_SIZE))
        keys=("provider","source_id","creator_id","title","title_truncated","duration_seconds","first_seen","last_seen")
        items=[]
        for row in rows:
            item=dict(zip(keys,row),rights_status="unverified")
            item["title_truncated"]=bool(item["title_truncated"])
            items.append(item)
    return {"schema_version":1,"campaign_id":campaign_id,"page":page,"page_size":PAGE_SIZE,
            "total":total,"items":items,"publishing_enabled":False}


def campaign_retention(conn,campaign_id,*,before,provider="all"):
    _id(campaign_id)
    _timestamp(before)
    if conn.in_transaction or provider not in ("all",*PROVIDERS):
        raise ValueError("Invalid retention preview")
    with conn:
        conn.execute("BEGIN")
        get_campaign(conn,campaign_id)
        rows=conn.execute("""SELECT m.provider,COUNT(*),COALESCE(SUM(CASE WHEN EXISTS(
                SELECT 1 FROM campaign_external_candidates other
                WHERE other.provider=m.provider AND other.source_id=m.source_id AND other.campaign_id!=c.campaign_id)
                THEN 1 ELSE 0 END),0)
            FROM external_metadata m JOIN campaign_external_candidates c
            ON c.provider=m.provider AND c.source_id=m.source_id
            WHERE c.campaign_id=? AND m.last_seen<? AND (?='all' OR m.provider=?)
            GROUP BY m.provider ORDER BY m.provider""",(campaign_id,before,provider,provider))
        items=[{"provider":p,"stale_links":count,"shared_records":shared} for p,count,shared in rows]
    return {"campaign_id":campaign_id,"before":before,"providers":items,
            "stale_links":sum(i["stale_links"] for i in items),"deleted":0,"publishing_enabled":False}
