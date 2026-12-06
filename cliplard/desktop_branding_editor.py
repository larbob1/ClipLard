"""Exact metadata-only branding preparation and confirmed immutable append.

A caller supplies a preallocated template identity for new templates, so an
uncertain first save can be inspected without creating a second identity.
Existing logo-bearing heads are intentionally not editable here.
"""
import json
import time

from . import branding,publication_inspection
from .crop_plans import _hex,_payload,_digest
from .desktop_branding_inventory import _record
from .desktop_validation import parse_request
from .publication_drafts import _id
from .scheduler_config import _epoch

MAX_INPUT=2048
MAX_RESPONSE=8192
_FIELDS={"mode","campaign_id","template_id","expected_revision","expected_head_sha256","name","font","color","caption_style"}


def _request(raw):
    r=parse_request(raw,MAX_INPUT)
    if not isinstance(r,dict) or r.get("mode") not in ("prepare","save"):
        raise ValueError("Invalid branding editor request")
    write=r["mode"]=="save"
    if set(r)!=(_FIELDS|{"confirmed","plan_sha256"} if write else _FIELDS):
        raise ValueError("Invalid branding editor fields")
    _id(r["campaign_id"])
    _id(r["template_id"])
    rev=r["expected_revision"]
    if (type(rev) is not int or not 0<=rev<10000
            or (r["expected_head_sha256"] is not None if rev==0 else not _hex(r["expected_head_sha256"]))):
        raise ValueError("Invalid branding revision fence")
    if write and (r["confirmed"] is not True or not _hex(r["plan_sha256"])):
        raise ValueError("Explicit exact branding confirmation required")
    config=branding._template({"schema_version":1,"name":r["name"],"font":r["font"],
                               "color":r["color"],"caption_style":r["caption_style"],"logo":None})
    return r,config


def _head(conn,cid,tid,now):
    stored=conn.execute("""SELECT template_id,revision,
        CASE WHEN typeof(payload_json)='text' AND length(CAST(payload_json AS BLOB))<=?
             THEN payload_json END,payload_sha256,created_at
        FROM branding_templates WHERE campaign_id=? AND template_id=?
        ORDER BY revision DESC LIMIT 1""",(branding.MAX_PAYLOAD,cid,tid)).fetchone()
    return _record(stored,now) if stored is not None else None


def report(data_dir,raw,*,clock=time.time):
    r,config=_request(raw)
    cid,tid=r["campaign_id"],r["template_id"]
    now=_epoch(int(clock()))
    write=r["mode"]=="save"
    opener=publication_inspection.confirmed_write_database if write else publication_inspection.database
    with opener(data_dir) as conn:
        with conn:
            conn.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            if conn.execute("SELECT 1 FROM campaigns WHERE id=?",(cid,)).fetchone() is None:
                raise ValueError("Unknown campaign")
            before=_head(conn,cid,tid,now)
            if ((before["revision"] if before else 0)!=r["expected_revision"]
                    or (before["sha256"] if before else None)!=r["expected_head_sha256"]):
                raise ValueError("Branding head changed; reload")
            if before is not None and before["logo"] is not None:
                raise ValueError("Logo-bearing template editing requires separate asset review")
            payload_sha256=_digest(_payload(config))
            plan={"campaign_id":cid,"template_id":tid,"expected_revision":r["expected_revision"],
                  "expected_head_sha256":r["expected_head_sha256"],"next_revision":r["expected_revision"]+1,
                  "config":config,"payload_sha256":payload_sha256}
            plan={**plan,"plan_sha256":_digest(_payload(plan))}
            after=before
            if write:
                if plan["plan_sha256"]!=r["plan_sha256"]:
                    raise ValueError("Branding preparation changed")
                saved=branding._save_locked(conn,cid,tid,r["expected_revision"],config,clock=lambda:now)
                after=_head(conn,cid,tid,now)
                expected={"template_id":tid,"revision":plan["next_revision"],"sha256":payload_sha256}
                expected_head={**expected,"created_at":now,**{k:config[k] for k in ("name","font","color","caption_style","logo")}}
                if saved!=expected or after!=expected_head:
                    raise ValueError("Branding save receipt mismatch")
            result={"schema_version":1,"mode":r["mode"],"campaign_id":cid,"template_id":tid,
                    "observed_at":now,"previous_head":before,"head":after,"plan":plan,
                    "read_only":not write,"revision_written":write,"metadata_only":True,
                    "logo_bytes_checked":False,"logo_paths_disclosed":False,"logo_changed":False,
                    "media_rendered":False,"native_render_verified":False,
                    "rendering_enabled":False,"publishing_enabled":False}
            if len(json.dumps(result).encode("ascii"))+1>MAX_RESPONSE:
                raise ValueError("Branding editor response too large")
            return result
