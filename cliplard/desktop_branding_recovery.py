"""Read-only historical branding save observation; no asset reads or attribution."""
import time

from . import branding,publication_inspection
from .crop_plans import _hex
from .desktop_branding_editor import _head
from .desktop_branding_inventory import _record
from .desktop_validation import parse_request
from .publication_drafts import _id
from .scheduler_config import _epoch

MAX_INPUT=1024
_FIELDS={"campaign_id","template_id","revision","sha256","plan_sha256"}


def _request(raw):
    r=parse_request(raw,MAX_INPUT)
    if not isinstance(r,dict) or set(r)!=_FIELDS:
        raise ValueError("Invalid branding recovery reference")
    _id(r["campaign_id"])
    _id(r["template_id"])
    if (type(r["revision"]) is not int or not 1<=r["revision"]<=10000
            or not _hex(r["sha256"]) or not _hex(r["plan_sha256"])):
        raise ValueError("Invalid branding recovery reference")
    return r


def _target(conn,r,now):
    stored=conn.execute("""SELECT template_id,revision,
        CASE WHEN typeof(payload_json)='text' AND length(CAST(payload_json AS BLOB))<=?
             THEN payload_json END,payload_sha256,created_at
        FROM branding_templates WHERE campaign_id=? AND template_id=? AND revision=?""",
        (branding.MAX_PAYLOAD,r["campaign_id"],r["template_id"],r["revision"])).fetchone()
    return _record(stored,now) if stored is not None else None


def _reference(item):
    if item is None:
        return None
    return {**{k:item[k] for k in ("template_id","revision","sha256","created_at")},
            "logo_present":item["logo"] is not None}


def report(data_dir,raw,*,clock=time.time):
    r=_request(raw)
    now=_epoch(int(clock()))
    with publication_inspection.database(data_dir) as conn:
        with conn:
            conn.execute("BEGIN")
            if conn.execute("SELECT 1 FROM campaigns WHERE id=?",(r["campaign_id"],)).fetchone() is None:
                raise ValueError("Unknown campaign")
            target=_target(conn,r,now)
            head=_head(conn,r["campaign_id"],r["template_id"],now)
            if (target is not None and (target["template_id"]!=r["template_id"]
                    or target["revision"]!=r["revision"] or head is None
                    or head["revision"]<target["revision"] or head["created_at"]<target["created_at"]
                    or head["revision"]==target["revision"] and head!=target)
                    or head is not None and head["template_id"]!=r["template_id"]
                    or target is None and head is not None and head["revision"]==r["revision"]):
                raise ValueError("Inconsistent recorded branding head")
            status=("absent" if target is None else "matching"
                    if target["sha256"]==r["sha256"] and target["logo"] is None else "conflicting")
            return {"schema_version":1,"reference":r,"observed_at":now,"target":_reference(target),
                    "head":_reference(head),"status":status,
                    "read_only":True,"recorded_only":True,"recorded_payloads_checked":True,
                    "logo_bytes_checked":False,"logo_paths_disclosed":False,"settings_disclosed":False,
                    "write_attempt_verified":False,"absence_proves_failure":False,"revision_written":False,
                    "rendering_enabled":False,"publishing_enabled":False}
