"""Bounded local recovery access for the four installed journal kinds.

No replay, external access or ten-kind startup claim. Desktop CLI metadata
and translation writes retain intents until explicit reviewed acknowledgement.
"""
import time

from . import local_write_recovery as journal, publication_inspection
from .crop_plans import _hex
from .desktop_validation import parse_request
from .scheduler_config import _epoch

MAX_INPUT=1024


def _request(raw):
    request=parse_request(raw,MAX_INPUT)
    if not isinstance(request,dict):
        raise ValueError("Invalid local journal request")
    mode=request.get("mode")
    if mode=="inventory" and set(request)=={"mode"}:
        return request
    if request.get("kind") not in journal.KINDS_48:
        raise ValueError("Unsupported local recovery kind")
    if mode=="review" and set(request)=={"mode","kind"}:
        return request
    if mode=="acknowledge" and set(request)=={"mode","kind","generation","reviewed_at","review_sha256","confirmed"}:
        journal._generation(request["generation"])
        _epoch(request["reviewed_at"])
        if request["confirmed"] is True and _hex(request["review_sha256"]):
            return request
    raise ValueError("Invalid local journal request")


def report(data_dir,raw,*,clock=None):
    request=_request(raw)
    clock=time.time if clock is None else clock
    mode=request["mode"]
    write=mode=="acknowledge"
    opener=publication_inspection.confirmed_write_database if write else publication_inspection.database
    with opener(data_dir) as conn:
        if mode=="inventory":
            records=journal.inspect(conn)
            result={"supported_kinds":list(journal.KINDS_48),
                    "inventory":{kind:int(records[kind]["reference"] is not None) for kind in journal.KINDS_48},
                    "supported_inventory_checked":True,"complete_inventory_checked":False}
        elif mode=="review":
            result=journal.review_intent(conn,request["kind"],now=_epoch(int(clock())))
        else:
            result=journal.acknowledge_intent(conn,request["kind"],generation=request["generation"],
                reviewed_at=request["reviewed_at"],review_sha256=request["review_sha256"],
                confirmed=request["confirmed"],clock=clock)
    return {"schema_version":1,"mode":mode,"read_only":not write,"result":result,
            "journal_only":True,"revision_written":False,"write_attempt_verified":False,
            "write_authorized":False,"retry_authorized":False,"publishing_enabled":False}
