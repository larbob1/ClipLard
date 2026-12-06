"""Staged read-only preparation for two-kind journal admission.

No production writer calls this module yet. No intent is admitted, consumed,
cleared or executed by preparation. The writer must later revalidate the
confirmed request and exact reference inside its fenced transaction.
"""
from . import desktop_metadata_editor as metadata, desktop_subtitle_editor as subtitle
from . import local_write_recovery as journal, publication_drafts as drafts
from .scheduler_config import _epoch


def prepare(conn,kind,raw,*,now):
    """Derive a minimal reference and idle generation in one read snapshot."""
    if conn.in_transaction:
        raise ValueError("Write preparation requires idle connection")
    _epoch(now)
    if kind not in journal.KINDS:
        raise ValueError("Unsupported local write preparation kind")
    editor=metadata if kind=="metadata" else subtitle
    request=editor._request(raw)
    mode=request["mode"]
    if mode not in ("save","approve"):
        raise ValueError("Confirmed write request required")
    with conn:
        conn.execute("BEGIN")
        slot=journal.read_locked(conn)[kind]
        if slot["phase"]!="idle":
            raise ValueError("Local recovery slot unavailable")
        cid=request["campaign_id"]
        if kind=="metadata":
            scope={"campaign_id":cid,"candidate_id":request["candidate_id"],"platform":request["platform"]}
            base,texts,current=metadata._snapshot(conn,cid,scope["candidate_id"],scope["platform"],now)
            if mode=="save":
                plan=metadata._confirmed_plan(request,base,texts,current)
            else:
                metadata._check_approval(request,base,current)
        else:
            scope={"campaign_id":cid,"clip_id":request["clip_id"],"target_language":request["target_language"]}
            source,cues,duration,base,current,_=subtitle._snapshot(conn,cid,scope["clip_id"],scope["target_language"],now)
            if mode=="save":
                plan=subtitle._confirmed_plan(request,source,cues,duration,base,current)
            else:
                subtitle._check_approval(request,source,cues,duration,base,current)
        reference={**scope,"mode":mode,"base_sha256":base,
                   "revision":plan["next_revision"] if mode=="save" else current["revision"],
                   "sha256":plan["payload_sha256"] if mode=="save" else current["sha256"]}
        return {"reference":journal._reference(kind,drafts._json(reference)),
                "expected_generation":slot["generation"]}
