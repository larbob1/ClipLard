"""Explicit offline calendar reservations; no publication executor or timer."""
from datetime import datetime,timezone
import json
import time

from .campaigns import get_campaign
from . import mock_accounts,publication_drafts as drafts
from .scheduler_config import _zone,_epoch

MAX_INPUT=4096
HORIZON=30*86400


def _local(stamp,zone):
    return datetime.fromtimestamp(_epoch(stamp),timezone.utc).astimezone(zone)


def _public(row):
    draft,campaign,account,stamp,zone,spacing,created=row
    for identifier in (draft,campaign,account):
        drafts._id(identifier)
    _epoch(created)
    local=_local(stamp,_zone(zone))
    if type(spacing) is not int or not 60<=spacing<=86400 or created>stamp:
        raise ValueError("Invalid mock reservation")
    return {"draft_id":draft,"campaign_id":campaign,"account_id":account,
            "scheduled_at":stamp,"timezone":zone,"local_time":local.isoformat(),
            "spacing_seconds":spacing,"created_at":created,"simulated":True,
            "published":False,"publishing_enabled":False}


def _selection(data,now):
    cid,did=(drafts._id(data[k]) for k in ("campaign_id","draft_id"))
    stamp=_epoch(data["scheduled_at"])
    if not now<=stamp<=now+HORIZON:
        raise ValueError("Slot must be within the next 30 days")
    zone_name=data["timezone"]
    zone=_zone(zone_name)
    spacing=data["spacing_seconds"]
    if type(spacing) is not int or not 60<=spacing<=86400:
        raise ValueError("Invalid minimum spacing")
    return cid,did,stamp,zone_name,zone,spacing


def _checked_plan(conn,data,now,expected_draft_sha256=None):
    if not conn.in_transaction:
        raise ValueError("Reservation preparation requires active transaction")
    cid,did,stamp,zone_name,zone,spacing=_selection(data,now)
    day=_local(stamp,zone).date()
    campaign=get_campaign(conn,cid)
    if campaign.paused:
        raise ValueError("Campaign paused")
    draft=conn.execute("SELECT * FROM publication_drafts WHERE campaign_id=? AND id=?",(cid,did)).fetchone()
    if draft is None or (expected_draft_sha256 is not None and draft[5]!=expected_draft_sha256):
        raise ValueError("Unknown or changed draft")
    account=mock_accounts.detail(conn,draft[3],clock=lambda:now)
    drafts._decode(draft,account)
    if account["health"]!="mock_ready" or now<draft[7]:
        raise ValueError("Mock draft not ready")
    if drafts._provenance(conn,cid,draft[2],lambda:now)!=draft[6]:
        raise ValueError("Draft provenance changed")
    if conn.execute("SELECT 1 FROM mock_publication_slots WHERE draft_id=?",(did,)).fetchone():
        raise ValueError("Draft already reserved")
    # First reservation pins timezone and spacing. Keep the existing caps and
    # spacing semantics, including checks across local day boundaries.
    rows=conn.execute("""SELECT draft_id,account_id,scheduled_at,timezone,spacing_seconds,created_at
        FROM mock_publication_slots WHERE campaign_id=? ORDER BY scheduled_at,draft_id LIMIT 1001""",(cid,)).fetchall()
    if len(rows)>=1000:
        raise ValueError("Mock calendar capacity reached")
    if any(z!=zone_name or s!=spacing for _,_,_,z,s,_ in rows):
        raise ValueError("Calendar timezone or spacing differs from existing reservations")
    for old_draft,old_account,old,old_zone,old_spacing,created in rows:
        _public((old_draft,cid,old_account,old,old_zone,old_spacing,created))
    daily_count=sum(_local(old,zone).date()==day for _,_,old,_,_,_ in rows)
    if daily_count>=campaign.daily_post_limit:
        raise ValueError("Campaign daily slot limit reached")
    if any(abs(old-stamp)<spacing for _,_,old,_,_,_ in rows):
        raise ValueError("Campaign minimum spacing not satisfied")
    if conn.execute("SELECT 1 FROM mock_publication_slots WHERE account_id=? AND scheduled_at=?",(draft[3],stamp)).fetchone():
        raise ValueError("Mock account slot already reserved")
    plan={"campaign_id":cid,"draft_id":did,"draft_sha256":draft[5],
          "export_provenance_sha256":draft[6],"account_id":draft[3],"platform":account["platform"],
          "account_revision":account["revision"],"scheduled_at":stamp,"timezone":zone_name,
          "local_time":_local(stamp,zone).isoformat(),"spacing_seconds":spacing,
          "daily_post_limit":campaign.daily_post_limit,"daily_recorded_count":daily_count,
          "calendar_count":len(rows),"calendar_sha256":drafts._digest(drafts._json(rows))}
    return (did,cid,draft[3],stamp,zone_name,spacing,now),plan,drafts._digest(drafts._json(plan))


def prepare(conn,data,*,clock=time.time,expected_draft_sha256):
    from .crop_plans import _hex
    if (conn.in_transaction or not isinstance(data,dict)
            or set(data)!={"campaign_id","draft_id","scheduled_at","timezone","spacing_seconds"}
            or not _hex(expected_draft_sha256)):
        raise ValueError("Invalid reservation preparation")
    now=_epoch(int(clock()))
    with conn:
        conn.execute("BEGIN")
        _,plan,digest=_checked_plan(conn,data,now,expected_draft_sha256)
        return {"schema_version":1,**plan,"plan_sha256":digest,"observed_at":now,
                "read_only":True,"simulated":True,"reservation_written":False,
                "dispatch_performed":False,"publication_permission_verified":False,
                "published":False,"publishing_enabled":False}


def reserve(conn,payload,*,clock=time.time,expected_draft_sha256=None,expected_plan_sha256=None):
    from .crop_plans import _hex
    if conn.in_transaction or not isinstance(payload,str) or len(payload.encode("utf-8"))>MAX_INPUT:
        raise ValueError("Invalid schedule request")
    try:
        data=json.loads(payload)
    except (ValueError,RecursionError) as exc:
        raise ValueError("Invalid schedule JSON") from exc
    if not isinstance(data,dict) or set(data)!={"campaign_id","draft_id","scheduled_at","timezone","spacing_seconds","confirmed"} or data["confirmed"] is not True:
        raise ValueError("Explicit mock scheduling confirmation required")
    if ((expected_draft_sha256 is None)!=(expected_plan_sha256 is None) or
            expected_draft_sha256 is not None and (not _hex(expected_draft_sha256) or not _hex(expected_plan_sha256))):
        raise ValueError("Invalid expected reservation plan")
    now=_epoch(int(clock()))
    with conn:
        conn.execute("BEGIN IMMEDIATE")
        from .local_write_recovery import require_pair_writer_locked
        require_pair_writer_locked(conn,"reservation")
        return _reserve_locked(conn,data,now,expected_draft_sha256=expected_draft_sha256,
                               expected_plan_sha256=expected_plan_sha256)


_RECOVERY_KEYS=("campaign_id","draft_id","account_id","platform","draft_sha256",
                "export_provenance_sha256","scheduled_at","timezone","spacing_seconds")


def _confirmed_plan(conn,data,now,*,expected_draft_sha256,expected_plan_sha256):
    row,plan,digest=_checked_plan(conn,data,now,expected_draft_sha256)
    if expected_plan_sha256 is not None and digest!=expected_plan_sha256:
        raise ValueError("Reservation preparation changed; prepare again")
    return row,plan


def _write_reference(plan):
    return {key:plan[key] for key in _RECOVERY_KEYS}


def _reserve_locked(conn,data,now,*,expected_draft_sha256,expected_plan_sha256,expected_reference=None):
    """Trusted transaction-owned body; caller owns admission or idle guard."""
    if not conn.in_transaction:
        raise ValueError("Reservation creation requires active transaction")
    row,plan=_confirmed_plan(conn,data,now,expected_draft_sha256=expected_draft_sha256,
                             expected_plan_sha256=expected_plan_sha256)
    if expected_reference is not None and (expected_plan_sha256 is None or expected_reference!=_write_reference(plan)):
        raise ValueError("Reservation admission reference changed")
    conn.execute("INSERT INTO mock_publication_slots VALUES (?,?,?,?,?,?,?)",row)
    return _public(row)


def calendar(conn,campaign_id,*,after=None,clock=time.time):
    """Read-only ordered page. Past slots never auto-transition to published."""
    if conn.in_transaction:
        raise ValueError("Calendar requires idle connection")
    drafts._id(campaign_id)
    now=_epoch(int(clock()))
    if after is not None:
        _epoch(after)
    with conn:
        conn.execute("BEGIN")
        campaign=get_campaign(conn,campaign_id)
        rows=conn.execute("""SELECT s.* FROM mock_publication_slots s
            JOIN publication_drafts d ON d.id=s.draft_id AND d.campaign_id=s.campaign_id AND d.account_id=s.account_id
            WHERE s.campaign_id=? AND s.scheduled_at>? ORDER BY s.scheduled_at LIMIT 101""",
            (campaign_id,-1 if after is None else after)).fetchall()
        items=[]
        for row in rows[:100]:
            item=_public(row)
            item["status"]="elapsed_unexecuted" if item["scheduled_at"]<=now else "reserved"
            items.append(item)
        return {"schema_version":1,"items":items,"next_after":items[-1]["scheduled_at"] if len(rows)>100 else None,
                "daily_post_limit":campaign.daily_post_limit,"as_of":now,
                "simulated":True,"publishing_enabled":False}
