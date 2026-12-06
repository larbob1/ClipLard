"""Explicit read-only reservation preparation and confirmed simulated local write."""
import time

from . import mock_publication_schedule as schedule,publication_inspection
from .crop_plans import _hex
from .desktop_validation import parse_request
from .publication_drafts import _id,_json

MAX_INPUT=2048
_SELECTION={"campaign_id","draft_id","scheduled_at","timezone","spacing_seconds"}


def _request(raw):
    request=parse_request(raw,MAX_INPUT)
    if not isinstance(request,dict):
        raise ValueError("Invalid reservation request")
    mode=request.get("mode")
    fields=_SELECTION|{"mode","draft_sha256"}
    if mode not in ("prepare","reserve") or set(request)!=(fields if mode=="prepare" else fields|{"confirmed","plan_sha256"}):
        raise ValueError("Invalid reservation fields")
    _id(request["campaign_id"]);_id(request["draft_id"])
    if not _hex(request["draft_sha256"]):
        raise ValueError("Invalid draft reference")
    selection={k:request[k] for k in _SELECTION}
    if mode!="prepare" and (request["confirmed"] is not True or not _hex(request["plan_sha256"])):
        raise ValueError("Explicit exact reservation confirmation required")
    return request


def report(data_dir,raw,*,clock=time.time):
    request=_request(raw)
    mode=request["mode"]
    selection={k:request[k] for k in _SELECTION}
    if mode=="prepare":
        with publication_inspection.database(data_dir) as conn:
            return schedule.prepare(conn,selection,clock=clock,expected_draft_sha256=request["draft_sha256"])
    with publication_inspection.confirmed_write_database(data_dir) as conn:
        slot=schedule.reserve(conn,_json({**selection,"confirmed":True}),clock=clock,
                              expected_draft_sha256=request["draft_sha256"],
                              expected_plan_sha256=request["plan_sha256"])
    return {"schema_version":1,"slot":slot,"draft_sha256":request["draft_sha256"],
            "plan_sha256":request["plan_sha256"],"reservation_written":True,
            "simulated":True,"dispatch_performed":False,"publication_permission_verified":False,
            "published":False,"publishing_enabled":False}
