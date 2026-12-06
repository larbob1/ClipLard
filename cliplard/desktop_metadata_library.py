"""Read-only scoped external metadata inventory and retention previews."""
import json
import time

from . import publication_inspection,metadata_workflow
from .desktop_validation import parse_request,safe_text
from .publication_drafts import _id
from .provider_contracts import PROVIDERS
from .scheduler_config import _epoch

MAX_INPUT=8192
MAX_RESPONSE=60000
MAX_PAGE=40000
MAX_COUNT=2**53-1
_FIELDS={"mode","campaign_id","provider"}


def _request(raw):
    r=parse_request(raw,MAX_INPUT)
    if not isinstance(r,dict) or r.get("mode") not in ("inventory","retention"):
        raise ValueError("Invalid metadata library selection")
    page=r["mode"]=="inventory"
    if set(r)!=_FIELDS|({"page","creator","search"} if page else {"before"}):
        raise ValueError("Invalid metadata library fields")
    _id(r["campaign_id"])
    if r["provider"] not in ("all",*PROVIDERS):
        raise ValueError("Invalid metadata library provider")
    if page:
        if (type(r["page"]) is not int or not 0<=r["page"]<=MAX_PAGE
                or not safe_text(r["creator"],512) or not safe_text(r["search"],100)):
            raise ValueError("Invalid metadata inventory filters")
    else:
        _epoch(r["before"])
    return r


def _count(v):
    if type(v) is not int or not 0<=v<=MAX_COUNT:
        raise ValueError("Invalid recorded metadata count")
    return v


def _inventory(conn,r):
    result=metadata_workflow.metadata_page(conn,r["campaign_id"],page=r["page"],provider=r["provider"],
        creator=r["creator"],search=r["search"],exact_identities=True)
    total=_count(result["total"])
    page=result["page"]
    page_size=metadata_workflow.PAGE_SIZE
    if page!=min(r["page"],max(0,(total-1)//page_size)) or len(result["items"])!=min(page_size,max(0,total-page*page_size)):
        raise ValueError("Inconsistent metadata inventory")
    seen=set()
    for row in result["items"]:
        provider=row["provider"]
        if (provider not in PROVIDERS or r["provider"]!="all" and provider!=r["provider"]
                or not safe_text(row["source_id"],512) or not row["source_id"].strip()
                or not safe_text(row["creator_id"],512) or not row["creator_id"].strip()
                or r["creator"] and row["creator_id"]!=r["creator"]
                or not safe_text(row["title"],300) or not row["title"].strip()
                or type(row["title_truncated"]) is not bool
                or row["title_truncated"] and len(row["title"])!=300
                or row["rights_status"]!="unverified"):
            raise ValueError("Unsupported recorded metadata display fields")
        duration=row["duration_seconds"]
        if duration is not None and (type(duration) is not int or not 0<=duration<=metadata_workflow.MAX_DURATION):
            raise ValueError("Invalid recorded metadata duration")
        first,last=row["first_seen"],row["last_seen"]
        if type(first) is not int or type(last) is not int or not 0<=first<=last<=4102444800:
            raise ValueError("Invalid recorded metadata time")
        identity=(provider,row["source_id"])
        if identity in seen:
            raise ValueError("Duplicate metadata identity")
        seen.add(identity)
    return {"page":page,"page_size":page_size,"total":total,
            "page_limit":MAX_PAGE,"browsing_limited":total>(MAX_PAGE+1)*page_size,
            "items":result["items"]}


def _retention(conn,r):
    result=metadata_workflow.campaign_retention(conn,r["campaign_id"],before=r["before"],provider=r["provider"])
    items=result["providers"]
    seen=set()
    for row in items:
        p=row["provider"]
        if p not in PROVIDERS or r["provider"]!="all" and p!=r["provider"] or p in seen:
            raise ValueError("Invalid retention provider")
        seen.add(p)
        if not 1<=_count(row["stale_links"]) or _count(row["shared_records"])>row["stale_links"]:
            raise ValueError("Invalid retention counts")
    total=_count(result["stale_links"])
    shared=_count(sum(row["shared_records"] for row in items))
    if total!=sum(row["stale_links"] for row in items) or result["deleted"]!=0:
        raise ValueError("Inconsistent retention preview")
    return {"providers":items,"stale_links":total,"shared_records":shared,"deleted":0}


def report(data_dir,raw,*,clock=time.time):
    r=_request(raw)
    now=_epoch(int(clock()))
    if r["mode"]=="retention" and r["before"]>now:
        raise ValueError("Retention cutoff must not be in the future")
    with publication_inspection.database(data_dir) as conn:
        # Existing helpers own their snapshot transactions.
        data=_inventory(conn,r) if r["mode"]=="inventory" else _retention(conn,r)
        result={"schema_version":1,"selection":r,"observed_at":now,"data":data,
                "read_only":True,"recorded_only":True,"shared_metadata":True,
                "metadata_written":False,"deletion_performed":False,"network_contacted":False,
                "media_acquired":False,"permission_granted":False,"publishing_enabled":False}
        if len(json.dumps(result).encode("ascii"))+1>MAX_RESPONSE:
            raise ValueError("Metadata library response too large; narrow filters")
        return result
