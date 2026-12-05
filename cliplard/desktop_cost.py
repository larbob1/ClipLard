"""Read-only desktop bridge for bounded campaign cost scenarios."""
from contextlib import closing
from pathlib import Path
import sqlite3
import stat

from .backup import DB_NAME
from .database_health import MAX_BYTES
from .migrations import SCHEMA_VERSION
from .desktop_validation import parse_request
from .campaign_cost import report as campaign_report
from .cost_reporting import Assumptions

MAX_INPUT=2048


def report(data_dir,payload):
    value=parse_request(payload,MAX_INPUT)
    if not isinstance(value,dict) or set(value)!={"campaign_id","start_utc","end_utc","mode","assumptions"}:
        raise ValueError("Invalid cost report request")
    mode=value["mode"]
    assumptions=value["assumptions"]
    if mode=="inline":
        if not isinstance(assumptions,dict) or set(assumptions)!={"low_watts","high_watts","rate_microunits_per_kwh","currency"}:
            raise ValueError("Invalid scenario assumptions")
        assumptions=Assumptions(**assumptions)
    elif mode not in ("none","saved") or assumptions is not None:
        raise ValueError("Invalid assumption selection")
    path=Path(data_dir).expanduser()/DB_NAME
    info=path.lstat()
    if not stat.S_ISREG(info.st_mode) or not 0<info.st_size<=MAX_BYTES:
        raise ValueError("Unsupported database file")
    with closing(sqlite3.connect(path.resolve(strict=True).as_uri()+"?mode=ro",uri=True,timeout=1)) as conn:
        conn.execute("PRAGMA trusted_schema=OFF")
        conn.execute("PRAGMA query_only=ON")
        if conn.execute("PRAGMA user_version").fetchone()[0]!=SCHEMA_VERSION:
            raise ValueError("Incompatible database schema")
        result=campaign_report(conn,value["campaign_id"],value["start_utc"],value["end_utc"],
                               assumptions=assumptions,use_saved=mode=="saved")
        return {**result,"read_only":True,"preferences_changed":False}
