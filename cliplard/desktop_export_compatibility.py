"""Bounded desktop export compatibility request; no arbitrary file selection."""
from dataclasses import asdict
import time

from . import export_presets,publication_inspection,publication_drafts
from .desktop_validation import parse_request
from .crop_plans import _hex

MAX_INPUT=2048


def report(data_dir,raw,*,clock=time.time):
    request=parse_request(raw,MAX_INPUT)
    if not isinstance(request,dict) or set(request)!={"campaign_id","draft_id","draft_sha256","preset"}:
        raise ValueError("Invalid export compatibility request")
    cid,did,digest,config=(request[k] for k in ("campaign_id","draft_id","draft_sha256","preset"))
    publication_drafts._id(cid);publication_drafts._id(did)
    if not _hex(digest) or not isinstance(config,dict):
        raise ValueError("Invalid draft reference or preset")
    platform=config.get("platform")
    # Exact preset fields and bounds are validated before opening the database.
    preset=export_presets.parse(platform,publication_drafts._json(config))
    with publication_inspection.database(data_dir) as conn:
        result=export_presets.report(conn,cid,did,preset_json=publication_drafts._json(asdict(preset)),
            expected_draft_sha256=digest,clock=clock)
    return {"schema_version":1,"campaign_id":cid,"draft_id":did,"draft_sha256":digest,
            "report":result,"read_only":True,"simulated":True,"cover_inspection_performed":False,
            "draft_written":False,"platform_contacted":False,"publishing_enabled":False}
