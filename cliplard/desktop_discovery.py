"""Desktop management of explicitly registered local discovery folders."""
import hashlib
import json
from pathlib import Path
import re
import sqlite3

from .campaigns import get_campaign
from .campaign_discovery import add_source,get_source,enable_source,_terms

PAGE_SIZE=25
MAX_INPUT=16384


def _id(value):
    if not isinstance(value,str) or not re.fullmatch(r"[0-9a-f]{32}",value):
        raise ValueError("Invalid identifier")
    return value


def _revision(source):
    return hashlib.sha256(json.dumps(source.to_dict(),sort_keys=True,separators=(",",":")).encode()).hexdigest()


def _scoped(conn,campaign_id,source_id):
    get_campaign(conn,_id(campaign_id))
    source=get_source(conn,_id(source_id))
    if source.campaign_id!=campaign_id:
        raise ValueError("Unknown campaign source")
    return source


def list_folders(conn,campaign_id,*,page=0):
    if conn.in_transaction or type(page) is not int or not 0<=page<=40000:
        raise ValueError("Invalid folder page")
    with conn:
        conn.execute("BEGIN")
        campaign=get_campaign(conn,_id(campaign_id))
        total=conn.execute("SELECT COUNT(*) FROM campaign_sources WHERE campaign_id=?",(campaign_id,)).fetchone()[0]
        page=min(page,max(0,(total-1)//PAGE_SIZE))
        items=[]
        for identifier,folder,enabled in conn.execute("""SELECT id,folder,enabled FROM campaign_sources
                WHERE campaign_id=? ORDER BY id LIMIT ? OFFSET ?""",(campaign_id,PAGE_SIZE,page*PAGE_SIZE)):
            items.append({"id":identifier,"name":(Path(folder).name or Path(folder).anchor)[:255],
                          "enabled":bool(enabled)})
        return {"schema_version":1,"campaign_id":campaign_id,"campaign_paused":campaign.paused,
                "page":page,"page_size":PAGE_SIZE,"total":total,"items":items,"publishing_enabled":False}


def _detail(source):
    result={**source.to_dict(),"revision":_revision(source),"publishing_enabled":False}
    if len(json.dumps(result).encode("ascii"))>60000:
        raise ValueError("Source detail exceeds desktop response limit")
    return result


def folder_detail(conn,campaign_id,source_id):
    return _detail(_scoped(conn,campaign_id,source_id))


def _keywords(values):
    terms=_terms(values)
    if any(len(v)>100 or any(ord(ch)<32 or ord(ch)==127 or 0xD800<=ord(ch)<=0xDFFF for ch in v)
           for v in terms):
        raise ValueError("Invalid keyword")
    return terms


def _folder(value):
    if (not isinstance(value,str) or len(value)>4096 or not value or
            any(ord(ch)<32 or 0xD800<=ord(ch)<=0xDFFF for ch in value)):
        raise ValueError("Invalid folder")
    folder=Path(value)
    if not folder.is_absolute():
        raise ValueError("An absolute folder path is required")
    canonical=folder.resolve(strict=True)
    if not canonical.is_dir() or canonical==canonical.parent:
        raise ValueError("Select an existing dedicated folder, not a filesystem root")
    return canonical


def save_folder(conn,payload):
    if conn.in_transaction or not isinstance(payload,str) or len(payload.encode("utf-8"))>MAX_INPUT:
        raise ValueError("Invalid folder request")
    try:
        data=json.loads(payload)
    except (ValueError,RecursionError) as exc:
        raise ValueError("Invalid folder request") from exc
    base={"action","campaign_id","confirmed"}
    fields={"add":base|{"folder","include","exclude"},
            "edit":base|{"id","revision","include","exclude"},
            "state":base|{"id","revision","enabled"}}
    if not isinstance(data,dict) or data.get("confirmed") is not True:
        raise ValueError("Explicit confirmation required")
    action=data.get("action")
    if not isinstance(action,str) or action not in fields or set(data)!=fields[action]:
        raise ValueError("Unsupported folder request")
    cid=_id(data["campaign_id"])
    with conn:
        conn.execute("BEGIN IMMEDIATE")
        get_campaign(conn,cid)
        if action=="add":
            folder=_folder(data["folder"])
            try:
                result=add_source(conn,cid,folder,_keywords(data["include"]),_keywords(data["exclude"]))
            except sqlite3.IntegrityError as exc:
                raise ValueError("Folder already registered") from exc
        else:
            source=_scoped(conn,cid,data["id"])
            if data["revision"]!=_revision(source):
                raise ValueError("Source changed; reload")
            if action=="edit":
                if source.enabled or conn.execute("""SELECT 1 FROM jobs WHERE source_id=?
                        AND state IN ('queued','running')""",(source.id,)).fetchone():
                    raise ValueError("Disable source and resolve active discovery jobs before editing")
                include,exclude=_keywords(data["include"]),_keywords(data["exclude"])
                conn.execute("UPDATE campaign_sources SET include_json=?,exclude_json=? WHERE id=?",
                             (json.dumps(include),json.dumps(exclude),source.id))
                result=get_source(conn,source.id)
            else:
                enabled=data["enabled"]
                if type(enabled) is not bool:
                    raise ValueError("Invalid source state")
                if enabled and str(_folder(source.folder))!=source.folder:
                    raise ValueError("Registered folder changed")
                result=enable_source(conn,source.id,enabled)
        return _detail(result)
