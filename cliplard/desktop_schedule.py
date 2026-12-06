"""Bounded read-only desktop scheduler and mock calendar review."""
import re
import time

from . import scheduler_readiness,calendar_review
from .desktop_validation import parse_request

MAX_INPUT=512


def report(data_dir,raw,*,clock=time.time):
    value=parse_request(raw,MAX_INPUT)
    if not isinstance(value,dict) or set(value)!={"mode","campaign_id","page"}:
        raise ValueError("Invalid schedule review request")
    cid=value["campaign_id"]
    mode=value["mode"]
    page=value["page"]
    if (not isinstance(cid,str) or not re.fullmatch(r"[0-9a-f]{32}",cid)
            or type(page) is not int or not 0<=page<40):
        raise ValueError("Invalid schedule review selection")
    if mode=="scheduler" and page==0:
        result=scheduler_readiness.report(data_dir,cid,clock=clock)
    elif mode=="calendar":
        result=calendar_review.report(data_dir,cid,page=page,clock=clock,include_attempt_reference=True)
        daily=result.pop("daily_recorded_counts")
        visible_dates={row["local_time"][:10] for row in result["items"] if row["state"]!="invalid_record"}
        result["daily_recorded_counts"]=[row for row in daily if row["local_date"] in visible_dates]
        result["daily_summary_scope"]="visible_page_dates"
        result["recorded_days"]=len(daily)
        result["days_exceeding_current_limit"]=sum(row["exceeds_current_limit"] for row in daily)
    else:
        raise ValueError("Invalid schedule review mode")
    return {"schema_version":1,"mode":mode,"report":result,"read_only":True,
            "dispatch_performed":False,"publishing_enabled":False}
