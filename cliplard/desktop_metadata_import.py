"""Bounded local metadata-only import preview and confirmed apply; no network or permission grants."""
from dataclasses import asdict
import hashlib
import json
import os
import stat
import time

from . import publication_inspection,publication_drafts as drafts
from .campaigns import get_campaign
from .desktop_validation import parse_request,local_path,safe_text
from .metadata import MetadataFilter,FixtureMetadataProvider,select_metadata
from .external_store import import_metadata
from .metadata_parsers import MAX_BYTES
from .provider_contracts import parse_metadata_document,PROVIDERS
from .scheduler_config import _epoch

MAX_INPUT=16384
MAX_SELECTION=100
MAX_RESPONSE=60000
_FIELDS={"mode","campaign_id","provider","path","feed_id","include","exclude","limit"}


def _request(raw):
    r=parse_request(raw,MAX_INPUT)
    if not isinstance(r,dict) or r.get("mode") not in ("preview","apply"):
        raise ValueError("Invalid metadata import request")
    write=r["mode"]=="apply"
    if set(r)!=(_FIELDS|{"confirmed","plan_sha256"} if write else _FIELDS):
        raise ValueError("Invalid metadata import fields")
    if write and (r["confirmed"] is not True or not isinstance(r["plan_sha256"],str)
                  or len(r["plan_sha256"])!=64 or any(c not in "0123456789abcdef" for c in r["plan_sha256"])):
        raise ValueError("Explicit exact import confirmation required")
    drafts._id(r["campaign_id"])
    if r["provider"] not in PROVIDERS or type(r["limit"]) is not int or not 1<=r["limit"]<=MAX_SELECTION:
        raise ValueError("Invalid metadata import provider or limit")
    path=local_path(r["path"])
    if path.suffix.lower()!=(".xml" if r["provider"]=="rss" else ".json") and not (
            r["provider"]=="rss" and path.suffix.lower()==".rss"):
        raise ValueError("Select a supported metadata document extension")
    feed=r["feed_id"]
    if (r["provider"]=="rss" and (not safe_text(feed,200) or not feed.strip())
            or r["provider"]!="rss" and feed is not None):
        raise ValueError("Invalid feed identity")
    for key in ("include","exclude"):
        terms=r[key]
        if not isinstance(terms,list) or len(terms)>20 or any(not safe_text(t,100) or not t.strip() for t in terms):
            raise ValueError("Invalid metadata keywords")
    return r,path


def _signature(s):
    return (s.st_dev,s.st_ino,s.st_mode,s.st_size,s.st_mtime_ns,s.st_ctime_ns)


def _path_info(path):
    # Explicit file only, no symlink or reparse-point components. This is
    # best-effort pathname validation, not an OS-level filesystem sandbox.
    for component in (path,*path.parents):
        info=component.lstat()
        if stat.S_ISLNK(info.st_mode) or getattr(info,"st_file_attributes",0)&0x400:
            raise ValueError("Linked metadata path unsupported")
    if path.resolve(strict=True)!=path:
        raise ValueError("Noncanonical metadata path")
    info=path.lstat()
    if not stat.S_ISREG(info.st_mode) or getattr(info,"st_file_attributes",0)&0x400:
        raise ValueError("Invalid metadata file type")
    return info


def _identity(s):
    return (s.st_dev,s.st_ino)


def _read_once(path,*,windows):
    before=_path_info(path)
    if not windows and not 0<before.st_size<=MAX_BYTES:
        raise ValueError("Invalid metadata file size")
    fd=os.open(path,os.O_RDONLY|getattr(os,"O_BINARY",0)|getattr(os,"O_NOFOLLOW",0)|getattr(os,"O_NONBLOCK",0))
    with os.fdopen(fd,"rb") as stream:
        opened=os.fstat(stream.fileno())
        if (not stat.S_ISREG(opened.st_mode) or not 0<opened.st_size<=MAX_BYTES
                or not opened.st_ino or _identity(opened)!=_identity(before)
                or not windows and _signature(opened)!=_signature(before)):
            raise ValueError("Metadata file changed or unsupported")
        data=stream.read(MAX_BYTES+1)
        after=os.fstat(stream.fileno())
        if len(data)!=opened.st_size or len(data)>MAX_BYTES or _signature(opened)!=_signature(after):
            raise ValueError("Metadata file changed")
        # Windows pathname stat metadata may lag the handle view after a
        # rewrite. Compare identities across APIs and timestamps on the
        # same handle; additionally verify bytes via an independent open.
        current=_path_info(path)
        if _identity(opened)!=_identity(current) or not windows and _signature(opened)!=_signature(current):
            raise ValueError("Metadata file changed")
    return data,_identity(opened)


def _read(path,*,windows=None):
    if windows is None:
        windows=os.name=="nt"
    data,identity=_read_once(path,windows=windows)
    if windows:
        verified,other=_read_once(path,windows=True)
        if identity!=other or data!=verified:
            raise ValueError("Metadata file changed")
    return data


def _entry(entry):
    # No URL following, HTML rendering or path disclosure. Descriptions remain
    # bound to the plan but are not included in desktop preview rows.
    for value,limit in ((entry.source_id,256),(entry.creator_id,256),(entry.title,500)):
        if not safe_text(value,limit) or not value.strip():
            raise ValueError("Invalid metadata display field")
    if (not isinstance(entry.description,str) or len(entry.description)>20000
            or any(ord(c)==0 or 0xD800<=ord(c)<=0xDFFF for c in entry.description)
            or entry.duration_seconds is not None and not 0<=entry.duration_seconds<=90000000000):
        raise ValueError("Invalid metadata content")
    return asdict(entry)


def _plan(conn,r,payload):
    campaign=get_campaign(conn,r["campaign_id"])
    if campaign.paused:
        raise ValueError("Campaign paused")
    entries=parse_metadata_document(r["provider"],payload,feed_id=r["feed_id"])
    examined=entries[:r["limit"]]
    # Validate every examined item including filtered or duplicate entries.
    for e in examined:
        _entry(e)
    filters=MetadataFilter(include=tuple(r["include"]),exclude=tuple(r["exclude"]))
    selected=tuple(select_metadata(FixtureMetadataProvider(entries),filters,limit=r["limit"]))
    duplicates=len(examined)-len({e.identity for e in examined})
    rows=[]
    for entry in selected:
        old=conn.execute("""SELECT creator_id,title,description,duration_seconds,first_seen,last_seen
            FROM external_metadata WHERE provider=? AND source_id=?""",entry.identity).fetchone()
        linked=conn.execute("""SELECT 1 FROM campaign_external_candidates
            WHERE campaign_id=? AND provider=? AND source_id=?""",(campaign.id,*entry.identity)).fetchone() is not None
        if linked and old is None:
            raise ValueError("Inconsistent recorded metadata association")
        if old is not None:
            if (type(old[4]) is not int or type(old[5]) is not int or not 0<=old[4]<=old[5]<=4102444800):
                raise ValueError("Invalid recorded metadata timestamps")
        entry_sha=drafts._digest(drafts._json(_entry(entry)))
        prior_sha=None if old is None else drafts._digest(drafts._json(list(old)))
        rows.append({"provider":entry.provider,"source_id":entry.source_id,"creator_id":entry.creator_id,
                     "title":entry.title,"duration_seconds":entry.duration_seconds,"entry_sha256":entry_sha,
                     "prior_sha256":prior_sha,"prior_first_seen":None if old is None else old[4],
                     "prior_last_seen":None if old is None else old[5],
                     "already_linked":linked,"rights_status":"unverified"})
    plan={"schema_version":1,"campaign_id":campaign.id,"campaign_mode":campaign.automation_mode,
          "provider":r["provider"],"feed_id":r["feed_id"],"include":r["include"],"exclude":r["exclude"],
          "limit":r["limit"],"path_sha256":drafts._digest(r["path"]),
          "file_sha256":hashlib.sha256(payload).hexdigest(),"file_bytes":len(payload),
          "existing_metadata_shared_across_campaigns":True,
          "parsed_count":len(entries),"examined_count":len(examined),"duplicate_count":duplicates,
          "filtered_count":len(examined)-duplicates-len(selected),"selected_count":len(selected),
          "new_metadata_count":sum(row["prior_sha256"] is None for row in rows),
          "existing_metadata_count":sum(row["prior_sha256"] is not None for row in rows),
          "new_link_count":sum(not row["already_linked"] for row in rows),"items":rows}
    return {**plan,"plan_sha256":drafts._digest(drafts._json(plan))},selected


def _apply(conn,r,plan,selected,now):
    if plan["plan_sha256"]!=r["plan_sha256"] or not selected:
        raise ValueError("Import plan changed or empty; preview again")
    # The store updates globally shared provider metadata. Require a strictly
    # newer observation so identical same-second replays cannot reuse a plan.
    if any(row["prior_last_seen"] is not None and now<=row["prior_last_seen"] for row in plan["items"]):
        raise ValueError("Import observation must advance recorded metadata time")
    count=import_metadata(conn,r["campaign_id"],FixtureMetadataProvider(selected),
                          MetadataFilter(),now=now,limit=r["limit"])
    if count!=len(selected):
        raise ValueError("Unexpected import selection")
    applied=[]
    for entry,planned in zip(selected,plan["items"],strict=True):
        first=planned["prior_first_seen"] if planned["prior_first_seen"] is not None else now
        expected=(entry.creator_id,entry.title,entry.description,entry.duration_seconds,first,now)
        stored=conn.execute("""SELECT creator_id,title,description,duration_seconds,first_seen,last_seen
            FROM external_metadata WHERE provider=? AND source_id=?""",entry.identity).fetchone()
        linked=conn.execute("""SELECT 1 FROM campaign_external_candidates
            WHERE campaign_id=? AND provider=? AND source_id=?""",(r["campaign_id"],*entry.identity)).fetchone()
        if stored!=expected or linked is None:
            raise ValueError("Import receipt verification failed")
        applied.append({"provider":entry.provider,"source_id":entry.source_id,
                        "entry_sha256":planned["entry_sha256"],"stored_sha256":drafts._digest(drafts._json(list(stored))),
                        "first_seen":first,"last_seen":now,"created":planned["prior_sha256"] is None,
                        "link_created":not planned["already_linked"],"rights_status":"unverified"})
    return {"applied_count":count,"created_count":plan["new_metadata_count"],
            "updated_count":plan["existing_metadata_count"],"link_created_count":plan["new_link_count"],
            "items":applied}


def report(data_dir,raw,*,clock=time.time):
    r,path=_request(raw)
    now=_epoch(int(clock()))
    write=r["mode"]=="apply"
    opener=publication_inspection.confirmed_write_database if write else publication_inspection.database
    with opener(data_dir) as conn:
        with conn:
            conn.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            payload=_read(path)
            plan,selected=_plan(conn,r,payload)
            receipt=_apply(conn,r,plan,selected,now) if write else None
            result={"schema_version":1,"mode":r["mode"],"campaign_id":r["campaign_id"],
                    "observed_at":now,"plan":plan,"receipt":receipt,"read_only":not write,"metadata_written":write,
                    "source_registered":False,"media_acquired":False,"network_contacted":False,
                    "permission_granted":False,"publishing_enabled":False}
            # Check complete receipt before committing, including ASCII JSON
            # escapes and the newline emitted by the CLI.
            if len(json.dumps(result).encode("ascii"))+1>MAX_RESPONSE:
                raise ValueError("Metadata import response too large; reduce selection limit")
            return result
