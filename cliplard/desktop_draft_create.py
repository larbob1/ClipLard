"""Explicit two-step mock draft preparation and confirmed local creation."""
import json
import time

from . import publication_drafts as drafts,publication_inspection
from .desktop_validation import parse_request
from .crop_plans import _hex

MAX_INPUT=drafts.MAX_INPUT
_FIELDS={"mode","campaign_id","clip_id","account_id","metadata","output_sha256","account_revision","platform"}


def _request(raw):
    request=parse_request(raw,MAX_INPUT)
    if not isinstance(request,dict):
        raise ValueError("Invalid desktop draft request")
    mode=request.get("mode")
    expected=_FIELDS if mode=="prepare" else _FIELDS|{"confirmed","plan_sha256"}
    if mode not in ("prepare","create") or set(request)!=expected:
        raise ValueError("Invalid desktop draft fields")
    cid,clip,aid=(drafts._id(request[k]) for k in ("campaign_id","clip_id","account_id"))
    selection={k:request[k] for k in ("output_sha256","account_revision","platform")}
    if (not _hex(selection["output_sha256"]) or type(selection["account_revision"]) is not int
            or not 1<=selection["account_revision"]<=1000000
            or not isinstance(selection["platform"],str) or selection["platform"] not in drafts.LIMITS):
        raise ValueError("Invalid recorded selection")
    metadata=request["metadata"]
    if not isinstance(metadata,dict) or set(metadata)!={"title","description"} or not all(isinstance(v,str) for v in metadata.values()):
        raise ValueError("Invalid draft metadata fields")
    if mode!="prepare" and (request["confirmed"] is not True or not _hex(request["plan_sha256"])):
        raise ValueError("Explicit exact draft confirmation required")
    return request


def report(data_dir,raw,*,clock=time.time):
    request=_request(raw)
    mode=request["mode"]
    cid,clip,aid=(request[k] for k in ("campaign_id","clip_id","account_id"))
    selection={k:request[k] for k in ("output_sha256","account_revision","platform")}
    metadata=request["metadata"]
    if mode=="prepare":
        with publication_inspection.database(data_dir) as conn:
            return drafts.prepare(conn,cid,clip,aid,metadata,clock=clock,expected_selection=selection)
    payload=json.dumps({"campaign_id":cid,"clip_id":clip,"account_id":aid,
                        "metadata":metadata,"confirmed":True},ensure_ascii=False,separators=(",",":"))
    with publication_inspection.confirmed_write_database(data_dir) as conn:
        draft=drafts.create(conn,payload,expected_plan_sha256=request["plan_sha256"],clock=clock,expected_selection=selection)
    return {"schema_version":1,"draft":draft,"plan_sha256":request["plan_sha256"],
            "draft_written":True,"simulated":True,"publication_permission_verified":False,
            "published":False,"publishing_enabled":False}
