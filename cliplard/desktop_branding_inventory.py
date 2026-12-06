"""Existing-only scoped branding head inventory; never open a logo asset."""
import json
import re
import time

from . import branding, publication_inspection
from .crop_plans import _hex,_digest,_payload
from .desktop_validation import parse_request,safe_text
from .publication_drafts import _id
from .scheduler_config import _epoch

MAX_INPUT=512
PAGE_SIZE=25
MAX_PAGE=40000
MAX_COUNT=2**53-1


def _request(raw):
    r=parse_request(raw,MAX_INPUT)
    if not isinstance(r,dict) or set(r)!={"campaign_id","page"}:
        raise ValueError("Invalid branding inventory fields")
    _id(r["campaign_id"])
    if type(r["page"]) is not int or not 0<=r["page"]<=MAX_PAGE:
        raise ValueError("Invalid branding inventory page")
    return r


def _record(row,now):
    tid,revision,raw,digest,created=row
    _id(tid)
    if (type(revision) is not int or not 1<=revision<=10000 or not _hex(digest)
            or type(created) is not int or not 0<=created<=now
            or not isinstance(raw,str) or len(raw.encode("utf-8"))>branding.MAX_PAYLOAD
            or _digest(raw)!=digest):
        raise ValueError("Invalid recorded branding revision")
    data=parse_request(raw,branding.MAX_PAYLOAD)
    if (not isinstance(data,dict) or set(data)!={"schema_version","name","font","color","caption_style","logo"}
            or _payload(data)!=raw or type(data["schema_version"]) is not int or data["schema_version"]!=1
            or not isinstance(data["name"],str) or not re.fullmatch(r"[A-Za-z0-9 _-]{1,64}",data["name"])
            or not data["name"].strip() or not isinstance(data["font"],str) or data["font"] not in branding.FONTS
            or data["caption_style"] not in branding.STYLES):
        raise ValueError("Invalid recorded branding configuration")
    branding._color(data["color"])
    logo=data["logo"]
    summary=None
    if logo is not None:
        if (not isinstance(logo,dict) or set(logo)!={"path","sha256","width","height"}
                or not safe_text(logo["path"],4096) or not logo["path"].strip()
                or not _hex(logo["sha256"]) or any(type(logo[k]) is not int or not 1<=logo[k]<=1024 for k in ("width","height"))):
            raise ValueError("Invalid recorded logo reference")
        # Do not resolve, stat, open or return the stored path.
        summary={k:logo[k] for k in ("sha256","width","height")}
    return {"template_id":tid,"revision":revision,"sha256":digest,"created_at":created,
            "name":data["name"],"font":data["font"],"color":data["color"],
            "caption_style":data["caption_style"],"logo":summary}


def report(data_dir,raw,*,clock=time.time):
    r=_request(raw)
    cid=r["campaign_id"]
    now=_epoch(int(clock()))
    with publication_inspection.database(data_dir) as conn:
        with conn:
            conn.execute("BEGIN")
            if conn.execute("SELECT 1 FROM campaigns WHERE id=?",(cid,)).fetchone() is None:
                raise ValueError("Unknown campaign")
            total=conn.execute("SELECT COUNT(DISTINCT template_id) FROM branding_templates WHERE campaign_id=?",(cid,)).fetchone()[0]
            if type(total) is not int or not 0<=total<=MAX_COUNT:
                raise ValueError("Invalid branding inventory count")
            page=min(r["page"],max(0,(total-1)//PAGE_SIZE))
            rows=conn.execute("""SELECT b.template_id,b.revision,
                CASE WHEN typeof(b.payload_json)='text' AND length(CAST(b.payload_json AS BLOB))<=?
                     THEN b.payload_json END,b.payload_sha256,b.created_at
                FROM branding_templates b
                WHERE b.campaign_id=? AND NOT EXISTS (
                    SELECT 1 FROM branding_templates newer
                    WHERE newer.campaign_id=b.campaign_id AND newer.template_id=b.template_id
                    AND newer.revision>b.revision)
                ORDER BY b.template_id COLLATE BINARY LIMIT ? OFFSET ?""",
                (branding.MAX_PAYLOAD,cid,PAGE_SIZE,page*PAGE_SIZE)).fetchall()
            items=[_record(row,now) for row in rows]
            ids=[item["template_id"] for item in items]
            if len(items)!=min(PAGE_SIZE,max(0,total-page*PAGE_SIZE)) or ids!=sorted(set(ids)):
                raise ValueError("Inconsistent branding inventory")
            return {"schema_version":1,"campaign_id":cid,"observed_at":now,"page":page,
                    "page_size":PAGE_SIZE,"page_limit":MAX_PAGE,"total":total,
                    "browsing_limited":total>(MAX_PAGE+1)*PAGE_SIZE,"items":items,
                    "read_only":True,"recorded_only":True,"recorded_payloads_checked":True,
                    "logo_bytes_checked":False,"logo_paths_disclosed":False,"revision_written":False,
                    "native_render_verified":False,"rendering_enabled":False,"publishing_enabled":False}
