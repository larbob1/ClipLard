"""Immutable offline publication drafts. Never grants rights or contacts a platform."""
import hashlib
import json
import re
import time
import unicodedata
from uuid import uuid4

from . import clip_library,mock_accounts
from .campaigns import get_campaign
from .timeline_editor import _base

MAX_INPUT=16384
CAPACITY=1000
# Internal conservative fixture bounds, not claims about current platform APIs.
LIMITS={"youtube":(100,5000),"instagram":(100,2200),"facebook":(100,2200),
        "tiktok":(100,2200),"snapchat":(80,250)}


def _id(value):
    if not isinstance(value,str) or not re.fullmatch(r"[0-9a-f]{32}",value):
        raise ValueError("Invalid draft identifier")
    return value


def _digest(value):
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _json(value):
    return json.dumps(value,sort_keys=True,separators=(",",":"),ensure_ascii=True)


def _metadata(platform,value):
    if not isinstance(value,dict) or set(value)!={"title","description"} or platform not in LIMITS:
        raise ValueError("Invalid draft metadata")
    for field,limit in zip(("title","description"),LIMITS[platform]):
        text=value[field]
        if (not isinstance(text,str) or len(text)>limit or
                (field=="title" and not text.strip()) or
                any(unicodedata.category(c) in ("Cc","Cf","Cs") and not (field=="description" and c=="\n")
                    for c in text)):
            raise ValueError("Invalid draft metadata text")
    return value


def _provenance(conn,campaign_id,clip_id,clock):
    row=clip_library._row(conn,campaign_id,clip_id)
    candidate,base=_base(conn,campaign_id,row["candidate_id"],clock)
    if (row["state"]!="exported" or type(row["size_bytes"]) is not int or
            not 0<row["size_bytes"]<=256*1024**2 or
            any(row[k]!=candidate[k] for k in ("source_sha256","transcript_sha256","reviewed_at"))):
        raise ValueError("Export provenance unavailable")
    clip_library._check_crop_provenance(conn,campaign_id,row,candidate)
    clip_library.check_caption_link(conn,campaign_id,row,historical=True,clock=clock)
    if clip_library._integrity(row)!="verified":
        raise ValueError("Export bytes not verified")
    linked=clip_library.caption_link(conn,row)
    return _digest(_json({"base":base,"clip":row,"caption_link":linked}))


def _decode(row,account):
    identifier,cid,clip,aid,raw,digest,provenance,created=row
    if (not isinstance(raw,str) or len(raw.encode("utf-8"))>MAX_INPUT or _digest(raw)!=digest or
            not re.fullmatch(r"[0-9a-f]{64}",provenance)):
        raise ValueError("Draft integrity failed")
    return {"id":identifier,"campaign_id":cid,"clip_id":clip,"account_id":aid,
            "platform":account["platform"],"metadata":_metadata(account["platform"],json.loads(raw)),
            "payload_sha256":digest,"created_at":created,"simulated":True,"publishing_enabled":False}


def _checked_plan(conn,cid,clip,aid,metadata,clock,expected_selection=None):
    """Validate the complete offline draft selection inside the caller transaction."""
    if not conn.in_transaction:
        raise ValueError("Draft preparation requires active transaction")
    account=mock_accounts.detail(conn,aid,clock=clock)
    if account["health"]!="mock_ready":
        raise ValueError("Mock account not ready")
    output=clip_library._row(conn,cid,clip)["output_sha256"]
    if expected_selection is not None and expected_selection!={"output_sha256":output,
            "account_revision":account["revision"],"platform":account["platform"]}:
        raise ValueError("Recorded draft selection changed; refresh inventory")
    raw=_json(_metadata(account["platform"],metadata))
    if len(raw.encode("utf-8"))>MAX_INPUT:
        raise ValueError("Oversized draft metadata")
    provenance=_provenance(conn,cid,clip,clock)
    if conn.execute("SELECT COUNT(*) FROM publication_drafts WHERE campaign_id=?",(cid,)).fetchone()[0]>=CAPACITY:
        raise ValueError("Draft capacity reached")
    if conn.execute("SELECT 1 FROM publication_drafts WHERE clip_id=? AND account_id=?",(clip,aid)).fetchone():
        raise ValueError("Draft already exists")
    plan={"campaign_id":cid,"clip_id":clip,"account_id":aid,"platform":account["platform"],
          "account_revision":account["revision"],"output_sha256":output,"metadata_sha256":_digest(raw),
          "export_provenance_sha256":provenance}
    return account,raw,plan,_digest(_json(plan))


def prepare(conn,campaign_id,clip_id,account_id,metadata,*,clock=time.time,expected_selection=None):
    """Advisory plan digest, not an approval or publication permission."""
    if conn.in_transaction:
        raise ValueError("Draft preparation requires idle connection")
    cid,clip,aid=(_id(value) for value in (campaign_id,clip_id,account_id))
    with conn:
        conn.execute("BEGIN")
        _,_,plan,digest=_checked_plan(conn,cid,clip,aid,metadata,clock,expected_selection)
        return {"schema_version":1,**plan,"plan_sha256":digest,
                "read_only":True,"simulated":True,"draft_written":False,
                "publication_permission_verified":False,"publishing_enabled":False}


def create(conn,payload,*,clock=time.time,expected_plan_sha256=None,expected_selection=None):
    if conn.in_transaction or not isinstance(payload,str) or len(payload.encode("utf-8"))>MAX_INPUT:
        raise ValueError("Invalid draft request")
    try:
        data=json.loads(payload)
    except (ValueError,RecursionError) as exc:
        raise ValueError("Invalid draft JSON") from exc
    if (not isinstance(data,dict) or set(data)!={"campaign_id","clip_id","account_id","metadata","confirmed"}
            or data["confirmed"] is not True):
        raise ValueError("Explicit offline draft confirmation required")
    cid,clip,aid=(_id(data[k]) for k in ("campaign_id","clip_id","account_id"))
    if expected_plan_sha256 is not None and (not isinstance(expected_plan_sha256,str) or
            not re.fullmatch(r"[0-9a-f]{64}",expected_plan_sha256)):
        raise ValueError("Invalid expected draft plan")
    with conn:
        conn.execute("BEGIN IMMEDIATE")
        from .local_write_recovery import require_pair_writer_locked
        require_pair_writer_locked(conn,"draft")
        return _create_locked(conn,cid,clip,aid,data["metadata"],clock=clock,
                              expected_plan_sha256=expected_plan_sha256,expected_selection=expected_selection)


_RECOVERY_KEYS=("campaign_id","clip_id","account_id","platform","metadata_sha256","export_provenance_sha256")


def _confirmed_plan(conn,cid,clip,aid,metadata,*,clock,expected_plan_sha256,expected_selection):
    account,raw,plan,digest=_checked_plan(conn,cid,clip,aid,metadata,clock,expected_selection)
    if expected_plan_sha256 is not None and digest!=expected_plan_sha256:
        raise ValueError("Draft preparation changed; prepare again")
    return account,raw,plan


def _write_reference(plan):
    return {key:plan[key] for key in _RECOVERY_KEYS}


def _create_locked(conn,cid,clip,aid,metadata,*,clock,expected_plan_sha256,expected_selection,expected_reference=None):
    """Trusted transaction-owned body; caller owns admission or idle guard."""
    if not conn.in_transaction:
        raise ValueError("Draft creation requires active transaction")
    account,raw,plan=_confirmed_plan(conn,cid,clip,aid,metadata,clock=clock,
                                    expected_plan_sha256=expected_plan_sha256,expected_selection=expected_selection)
    if expected_reference is not None and (expected_plan_sha256 is None or expected_reference!=_write_reference(plan)):
        raise ValueError("Draft admission reference changed")
    now=int(clock())
    if not 0<=now<=4102444800:
        raise ValueError("Invalid draft time")
    identifier=uuid4().hex
    row=(identifier,cid,clip,aid,raw,plan["metadata_sha256"],plan["export_provenance_sha256"],now)
    conn.execute("INSERT INTO publication_drafts VALUES (?,?,?,?,?,?,?,?)",row)
    return _decode(row,account)


def preview(conn,campaign_id,draft_id,*,clock=time.time):
    if conn.in_transaction:
        raise ValueError("Draft preview requires idle connection")
    _id(campaign_id);_id(draft_id)
    with conn:
        conn.execute("BEGIN")
        get_campaign(conn,campaign_id)
        row=conn.execute("SELECT * FROM publication_drafts WHERE campaign_id=? AND id=?",(campaign_id,draft_id)).fetchone()
        if row is None:
            raise ValueError("Unknown draft")
        account=mock_accounts.detail(conn,row[3],clock=clock)
        draft=_decode(row,account)
        reasons=[]
        if account["health"]!="mock_ready":
            reasons.append("mock_account_not_ready")
        try:
            if _provenance(conn,campaign_id,row[2],clock)!=row[6]:
                reasons.append("provenance_changed")
        except (ValueError,OSError):
            reasons.append("local_eligibility_or_integrity_failed")
        return {"draft":draft,"mock_ready":not reasons,"reasons":reasons,
                "local_check_only":True,"publication_permission_verified":False,
                "published":False,"publishing_enabled":False}


def list_drafts(conn,campaign_id,*,clock=time.time):
    if conn.in_transaction:
        raise ValueError("Draft inventory requires idle connection")
    _id(campaign_id)
    with conn:
        conn.execute("BEGIN")
        get_campaign(conn,campaign_id)
        rows=conn.execute("SELECT * FROM publication_drafts WHERE campaign_id=? ORDER BY created_at DESC,id LIMIT 100",(campaign_id,)).fetchall()
        return {"items":[_decode(row,mock_accounts.detail(conn,row[3],clock=clock)) for row in rows],
                "limit":100,"publishing_enabled":False}
