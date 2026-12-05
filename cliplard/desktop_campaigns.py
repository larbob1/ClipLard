"""Narrow desktop campaign preferences interface with optimistic edit checks."""
import hashlib
import json
import re
from dataclasses import replace
from .campaigns import get_campaign,create_campaign,update_campaign,duplicate_campaign

MAX_REQUEST_BYTES=8192


def _id(value):
    if not isinstance(value,str) or not re.fullmatch(r"[0-9a-f]{32}",value):
        raise ValueError("Invalid campaign identifier")
    return value


def _revision(campaign):
    payload=json.dumps(campaign.to_dict(),sort_keys=True,separators=(",",":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _public(campaign):
    return {**campaign.to_dict(),"revision":_revision(campaign),"publishing_enabled":False}


def campaign_detail(conn,campaign_id):
    return _public(get_campaign(conn,_id(campaign_id)))


def _text(value,limit,*,required=False):
    if (not isinstance(value,str) or len(value)>limit or
        any(ord(ch)<32 or 0xD800<=ord(ch)<=0xDFFF or ord(ch)==127 for ch in value) or
        (required and not value.strip())):
        raise ValueError("Invalid campaign text")
    return value.strip() if required else value


def save_campaign(conn,payload):
    """Accept a bounded JSON object; no arbitrary field or command execution."""
    if conn.in_transaction or not isinstance(payload,str) or len(payload.encode("utf-8"))>MAX_REQUEST_BYTES:
        raise ValueError("Invalid campaign request")
    try:
        data=json.loads(payload)
    except (ValueError,RecursionError) as exc:
        raise ValueError("Invalid campaign JSON") from exc
    if not isinstance(data,dict):
        raise ValueError("Expected campaign object")
    action=data.get("action")
    fields={"create":{"action","name","topic"},
            "edit":{"action","id","revision","name","topic","automation_mode",
                    "daily_post_limit","discovery_interval_minutes"},
            "duplicate":{"action","id","revision","name"}}
    if not isinstance(action,str) or action not in fields or set(data)!=fields[action]:
        raise ValueError("Unsupported campaign request")
    name=_text(data["name"],100,required=True)
    with conn:
        conn.execute("BEGIN IMMEDIATE")
        if action=="create":
            result=create_campaign(conn,name,_text(data["topic"],500))
        else:
            current=get_campaign(conn,_id(data["id"]))
            if data["revision"]!=_revision(current):
                raise ValueError("Campaign changed; reload before editing")
            if action=="duplicate":
                result=duplicate_campaign(conn,current.id,name)
            else:
                values={"name":name,"topic":_text(data["topic"],500),
                        "automation_mode":data["automation_mode"],
                        "daily_post_limit":data["daily_post_limit"],
                        "discovery_interval_minutes":data["discovery_interval_minutes"]}
                # Validate even unchanged fields, before computing the delta.
                validated=replace(current,**values)
                changes={k:getattr(validated,k) for k in values if getattr(validated,k)!=getattr(current,k)}
                result=update_campaign(conn,current.id,**changes) if changes else current
    return _public(result)
