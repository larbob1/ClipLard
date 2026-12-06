"""Two-kind journal admission for the fixed desktop revision CLI routes.

Only a fresh confirmed request can enter this path. The private executor
is not a replay command and must not be exposed through IPC.
"""
import json
import time

from . import desktop_metadata_editor as metadata, desktop_subtitle_editor as subtitle
from . import local_write_recovery as journal, publication_drafts as drafts
from .scheduler_config import _epoch

MAX_RECEIPT=60000


def _request(kind,raw):
    if kind not in journal.KINDS:
        raise ValueError("Unsupported local write preparation kind")
    editor=metadata if kind=="metadata" else subtitle
    request=editor._request(raw)
    if request["mode"] not in ("save","approve"):
        raise ValueError("Confirmed write request required")
    return editor,request


def _prepare_locked(conn,kind,editor,request,now):
    """Derive the confirmed reference from the caller's current snapshot."""
    _epoch(now)
    slot=journal.read_locked(conn)[kind]
    if slot["phase"]!="idle":
        raise ValueError("Local recovery slot unavailable")
    cid=request["campaign_id"]
    if kind=="metadata":
        snapshot=metadata._snapshot(conn,cid,request["candidate_id"],request["platform"],now)
    else:
        snapshot=subtitle._snapshot(conn,cid,request["clip_id"],request["target_language"],now)
    reference=editor._write_reference(request,*snapshot)
    return {"reference":journal._reference(kind,drafts._json(reference)),
            "expected_generation":slot["generation"]}


def prepare(conn,kind,raw,*,now):
    """Read-only advisory preparation; does not admit a write."""
    if conn.in_transaction:
        raise ValueError("Write preparation requires idle connection")
    editor,request=_request(kind,raw)
    with conn:
        conn.execute("BEGIN")
        return _prepare_locked(conn,kind,editor,request,now)


def _admit_fresh(conn,kind,raw,*,clock):
    """Commit an exact confirmed reference while excluding competing writers."""
    if conn.in_transaction:
        raise ValueError("Fresh write admission requires idle connection")
    editor,request=_request(kind,raw)
    with conn:
        conn.execute("BEGIN IMMEDIATE")
        now=_epoch(int(clock()))
        prepared=_prepare_locked(conn,kind,editor,request,now)
        admitted_at=_epoch(int(clock()))
        if admitted_at<now:
            raise ValueError("Local admission clock regressed")
        return journal._admit_locked(conn,kind,prepared["reference"],
            expected_generation=prepared["expected_generation"],admitted_at=admitted_at)


def _check_receipt(result,reference,kind,now):
    mode=reference["mode"]
    current=result.get("current")
    if (not isinstance(current,dict) or result.get("mode")!=mode
            or result.get("observed_at")!=now
            or result.get("base_sha256")!=reference["base_sha256"]
            or any(result.get(k)!=reference[k] for k in
                   (("campaign_id","candidate_id","platform") if kind=="metadata"
                    else ("campaign_id","clip_id","target_language")))
            or any(current.get(k)!=reference[k] for k in ("revision","sha256","base_sha256"))
            or current.get("stale") is not False or current.get("approved") is not (mode=="approve")
            or current.get("approved_at")!=(now if mode=="approve" else None)
            or result.get("read_only") is not False
            or result.get("revision_written") is not (mode=="save")
            or result.get("approval_written") is not (mode=="approve")
            or result.get("published") is not False or result.get("publishing_enabled") is not False):
        raise ValueError("Fenced editor receipt mismatch")
    if len(json.dumps(result).encode("utf-8"))+1>MAX_RECEIPT:
        raise ValueError("Fenced editor receipt too large")


def execute_admitted(conn,kind,raw,*,reference,generation,admitted_at,clock=time.time):
    """Execute one freshly admitted confirmed request; never replay after restart.

    The trusted caller must own the admission it just created. This function
    is internal and is not a general recovery API. The journal remains spent
    even on failure; no acknowledgement or retry is performed here.
    """
    editor,request=_request(kind,raw)
    reference=journal._reference(kind,drafts._json(reference))
    with journal.fenced_database_write(conn,kind,reference,generation=generation,admitted_at=admitted_at):
        now=_epoch(int(clock()))
        if now<admitted_at:
            raise ValueError("Local write clock regressed")
        # Re-derive and compare from the very same checked snapshot used for
        # SQL. The editor also retains all its original validation checks.
        result=editor._report_locked(conn,request,now,expected_reference=reference)
        _check_receipt(result,reference,kind,now)
        observation=journal._review_locked(conn,kind,now)["observation"]
        expected_approval="recorded_approved" if reference["mode"]=="approve" else "recorded_unapproved"
        if (observation["status"]!="matching" or observation["approval_status"]!=expected_approval
                or observation["target"]!=observation["head"]):
            raise ValueError("Fenced editor recorded result mismatch")
        return result


def report(data_dir,kind,raw,*,clock=None):
    """Fixed desktop route: read-only reports or freshly admitted writes.

    Preserve existing response schemas. A successful return is not a
    journal acknowledgement; the caller must explicitly review and clear
    the recorded intent through the separate recovery command.
    """
    from . import publication_inspection
    if kind not in journal.KINDS:
        raise ValueError("Unsupported desktop revision kind")
    clock=time.time if clock is None else clock
    editor=metadata if kind=="metadata" else subtitle
    request=editor._request(raw)
    if request["mode"] not in ("save","approve"):
        return editor.report(data_dir,raw,clock=clock)
    with publication_inspection.confirmed_write_database(data_dir) as conn:
        admitted=_admit_fresh(conn,kind,raw,clock=clock)
        # No lookup of a prior admission, retries or automatic clearing.
        return execute_admitted(conn,kind,raw,reference=admitted["reference"],
            generation=admitted["generation"],admitted_at=admitted["admitted_at"],clock=clock)
