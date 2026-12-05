"""Fixed read-only desktop diagnostic bridge; no arbitrary SQL or maintenance writes."""
from . import database_health,database_plans,database_retention
from .desktop_validation import parse_request

MAX_INPUT=512


def report(data_dir,payload):
    value=parse_request(payload,MAX_INPUT)
    if not isinstance(value,dict) or set(value)!={"mode","before_utc"}:
        raise ValueError("Invalid maintenance review request")
    mode=value["mode"]
    before=value["before_utc"]
    if mode=="retention":
        result=database_retention.report(data_dir,before=before)
    elif mode=="health" and before is None:
        result=database_health.report(data_dir)
    elif mode=="plans" and before is None:
        result=database_plans.report(data_dir)
    else:
        raise ValueError("Invalid diagnostic mode or cutoff")
    # A successfully delivered incomplete report is not a successful check.
    return {"schema_version":1,"mode":mode,"report":result,
            "read_only":True,"maintenance_performed":False,"publishing_enabled":False}
