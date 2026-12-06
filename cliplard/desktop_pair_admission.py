"""Internal fresh admission for simulated draft and reservation writes.

Not an IPC command or replay API. Live pair routes remain ordinary writers
until their app-owned acknowledgement lifecycle is coordinated.
"""
import json
import time

from . import desktop_draft_create,desktop_slot_reservation
from . import publication_drafts as drafts,mock_publication_schedule as schedule
from . import local_write_recovery as journal
from .scheduler_config import _epoch

MAX_RECEIPT=60000


def _request(kind,raw):
    if kind=="draft":
        request=desktop_draft_create._request(raw)
        if request["mode"]=="create":
            return request
    elif kind=="reservation":
        request=desktop_slot_reservation._request(raw)
        if request["mode"]=="reserve":
            return request
    raise ValueError("Confirmed mock pair write required")


def _draft_args(request,now):
    return ((request[k] for k in ("campaign_id","clip_id","account_id","metadata")),
            {"clock":lambda:now,"expected_plan_sha256":request["plan_sha256"],
             "expected_selection":{k:request[k] for k in ("output_sha256","account_revision","platform")}})


def _reservation_args(request,now):
    return (({k:request[k] for k in desktop_slot_reservation._SELECTION},now),
            {"expected_draft_sha256":request["draft_sha256"],"expected_plan_sha256":request["plan_sha256"]})


def _reference_locked(conn,kind,request,now):
    if kind=="draft":
        args,kwargs=_draft_args(request,now)
        _,_,plan=drafts._confirmed_plan(conn,*args,**kwargs)
        reference=drafts._write_reference(plan)
    else:
        args,kwargs=_reservation_args(request,now)
        _,plan=schedule._confirmed_plan(conn,*args,**kwargs)
        reference=schedule._write_reference(plan)
    return journal._reference(kind,drafts._json(reference))


def admit_fresh(conn,kind,raw,*,clock=time.time):
    """Commit the exact reference under the same lock as plan validation."""
    if conn.in_transaction:
        raise ValueError("Fresh pair admission requires idle connection")
    request=_request(kind,raw)
    with conn:
        conn.execute("BEGIN IMMEDIATE")
        slot=journal.read_locked(conn)[kind]
        if slot["phase"]!="idle":
            raise ValueError("Local recovery slot unavailable")
        now=_epoch(int(clock()))
        reference=_reference_locked(conn,kind,request,now)
        admitted_at=_epoch(int(clock()))
        if admitted_at<now:
            raise ValueError("Local admission clock regressed")
        return journal._admit_locked(conn,kind,reference,
            expected_generation=slot["generation"],admitted_at=admitted_at)


def _receipt(kind,request,record):
    common={"schema_version":1,"plan_sha256":request["plan_sha256"],"simulated":True,
            "publication_permission_verified":False,"published":False,"publishing_enabled":False}
    if kind=="draft":
        return {**common,"draft":record,"draft_written":True}
    return {**common,"slot":record,"draft_sha256":request["draft_sha256"],
            "reservation_written":True,"dispatch_performed":False}


def _check_receipt(kind,request,result,reference,observation,now):
    if observation["state"]!="matching" or observation["reference"]!=reference:
        raise ValueError("Fenced pair recorded result mismatch")
    evidence=observation["record"]
    if kind=="draft":
        expected={"id":evidence["id"],"campaign_id":reference["campaign_id"],
                  "clip_id":reference["clip_id"],"account_id":reference["account_id"],
                  "platform":reference["platform"],"metadata":request["metadata"],
                  "payload_sha256":reference["metadata_sha256"],"created_at":now,
                  "simulated":True,"publishing_enabled":False}
        if evidence["created_at"]!=now or drafts._digest(drafts._json(expected["metadata"]))!=reference["metadata_sha256"]:
            raise ValueError("Fenced draft evidence mismatch")
    else:
        expected=evidence["slot"]
        if expected["created_at"]!=now:
            raise ValueError("Fenced reservation evidence mismatch")
    # Compare serialized values, not Python bool/int equality.
    if drafts._json(result)!=drafts._json(_receipt(kind,request,expected)):
        raise ValueError("Fenced pair receipt mismatch")
    if len(json.dumps(result).encode("utf-8"))+1>MAX_RECEIPT:
        raise ValueError("Fenced pair receipt too large")


def execute_admitted(conn,kind,raw,*,reference,generation,admitted_at,clock=time.time):
    """Trusted caller owns a freshly created generation; never retry."""
    request=_request(kind,raw)
    reference=journal._reference(kind,drafts._json(reference))
    with journal.fenced_database_write(conn,kind,reference,generation=generation,admitted_at=admitted_at):
        now=_epoch(int(clock()))
        if now<admitted_at:
            raise ValueError("Local write clock regressed")
        if kind=="draft":
            args,kwargs=_draft_args(request,now)
            record=drafts._create_locked(conn,*args,**kwargs,expected_reference=reference)
        else:
            args,kwargs=_reservation_args(request,now)
            record=schedule._reserve_locked(conn,*args,**kwargs,expected_reference=reference)
        result=_receipt(kind,request,record)
        observation=journal._review_locked(conn,kind,now)["observation"]
        _check_receipt(kind,request,result,reference,observation,now)
        return result
