"""Narrow desktop policy editors and non-mutating workflow preview."""
import json
import re
import time

from . import transcription_workflow,workflow,render_workflow
from .automation import _progress_locked
from .policy_revision import revision
from .render_profiles import PROFILES,get_profile

MAX_INPUT=8192
MODULES={"transcription":transcription_workflow,"highlights":workflow,"render":render_workflow}
FIELDS={"transcription":{"enabled","seconds","device"},
        "highlights":{"enabled","min_ms","target_ms","max_ms","limit"},
        "render":{"enabled","folder","profile","allow_cpu_fallback"}}


def _campaign(value):
    if not isinstance(value,str) or not re.fullmatch(r"[0-9a-f]{32}",value):
        raise ValueError("Invalid campaign identifier")
    return value


def snapshot(conn,campaign_id,*,clock=time.time):
    _campaign(campaign_id)
    if conn.in_transaction:
        raise ValueError("Workflow snapshot requires idle connection")
    with conn:
        conn.execute("BEGIN")
        progress=_progress_locked(conn,campaign_id,clock=clock)
        active=not progress["paused"] and progress["automation_mode"]!="manual"
        policies={}
        for stage,module in MODULES.items():
            value=module.policy(conn,campaign_id)
            policies[stage]={"settings":value,"revision":revision(value)}
        # Historical records only: no scanning, enqueue, rights grant or worker.
        preview={stage:("campaign_inactive" if not active else
                        "policy_disabled" if not enabled else "eligible_to_check")
                 for stage,enabled in progress["stage_enabled"].items()}
        return {"schema_version":1,"campaign_id":campaign_id,"policies":policies,
                "progress":progress,"preview":preview,
                "profiles":[{"id":name,"dynamic":p.dynamic,"gpu":p.encoder=="h264_nvenc"}
                            for name,p in PROFILES.items()],
                "publishing_enabled":False}


def save(conn,payload):
    if conn.in_transaction or not isinstance(payload,str) or len(payload.encode("utf-8"))>MAX_INPUT:
        raise ValueError("Invalid workflow request")
    try:
        data=json.loads(payload)
    except (ValueError,RecursionError) as exc:
        raise ValueError("Invalid workflow JSON") from exc
    if not isinstance(data,dict) or set(data)!={"campaign_id","stage","revision","settings","confirmed"} or data["confirmed"] is not True:
        raise ValueError("Explicit workflow confirmation required")
    campaign_id=_campaign(data["campaign_id"])
    stage=data["stage"]
    expected=data["revision"]
    values=data["settings"]
    if (not isinstance(stage,str) or stage not in MODULES or not isinstance(expected,str)
            or not re.fullmatch(r"[0-9a-f]{64}",expected)
            or not isinstance(values,dict) or set(values)!=FIELDS[stage]):
        raise ValueError("Invalid workflow fields")
    if stage=="transcription":
        result=transcription_workflow.configure(conn,campaign_id,expected_revision=expected,**values)
    elif stage=="highlights":
        result=workflow.set_policy(conn,campaign_id,expected_revision=expected,**values)
    else:
        folder=values["folder"]
        if not isinstance(folder,str) or len(folder)>2048 or any(ord(c)<32 or ord(c)==127 or 0xD800<=ord(c)<=0xDFFF for c in folder):
            raise ValueError("Invalid output folder")
        layout=get_profile(values["profile"])
        result=render_workflow.configure(conn,campaign_id,expected_revision=expected,
            use_existing_crop_plan=layout.dynamic,**values)
    return {"campaign_id":campaign_id,"stage":stage,"settings":result,"revision":revision(result),
            "publishing_enabled":False}
