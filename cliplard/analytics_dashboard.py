"""Bounded, read-only synthetic analytics and exclusive local CSV export."""
import csv
import os
from pathlib import Path
from datetime import datetime,timezone
import tempfile

from . import synthetic_analytics as analytics,publication_drafts as drafts

MAX_DAYS=31
MAX_CAMPAIGNS=2


def _paired(rows,key):
    pairs=[(r["metrics"]["views"],r["metrics"][key]) for r in rows
           if r["metrics"]["views"] is not None and r["metrics"][key] is not None]
    views=sum(v for v,_ in pairs)
    total=sum(n for _,n in pairs)
    return {"value":round(total/views,6) if views else None,
            "paired_rows":len(pairs),"denominator_views":views}


def dashboard(conn,campaign_ids,start_day,end_day):
    if conn.in_transaction or not isinstance(campaign_ids,(list,tuple)) or not 1<=len(campaign_ids)<=MAX_CAMPAIGNS:
        raise ValueError("Invalid analytics dashboard request")
    ids=[drafts._id(cid) for cid in campaign_ids]
    if len(set(ids))!=len(ids):
        raise ValueError("Duplicate campaign selection")
    start,end=analytics._day(start_day),analytics._day(end_day)
    if not 0<end-start<=MAX_DAYS*analytics.DAY:
        raise ValueError("Select one to 31 UTC days")
    result=[]
    with conn:
        conn.execute("BEGIN")
        for cid in ids:
            rows=analytics._rows(conn,cid,start_day=start,end_day=end)
            grouped={}
            for row in rows:
                grouped.setdefault(row["day_utc"],[]).append(row)
            days=[]
            for day in range(start,end,analytics.DAY):
                daily=grouped.get(day,[])
                agg=analytics._aggregate(daily)
                days.append({"day_utc":day,"row_count":len(daily),
                    "views":agg["metrics"]["views"]["sum"],
                    "views_known_rows":agg["metrics"]["views"]["known_rows"],
                    "watch_ms":agg["metrics"]["watch_ms"]["sum"],
                    "watch_known_rows":agg["metrics"]["watch_ms"]["known_rows"],
                    "completed_views":agg["metrics"]["completed_views"]["sum"],
                    "completion_known_rows":agg["metrics"]["completed_views"]["known_rows"]})
            result.append({"campaign_id":cid,"summary":analytics._aggregate(rows),
                "average_watch_ms":_paired(rows,"watch_ms"),
                "completion_fraction":_paired(rows,"completed_views"),"days":days})
    return {"schema_version":1,"start_day":start,"end_day":end,"campaigns":result,
            "simulated":True,"metric_kind":"daily_increment","publishing_enabled":False}


def export_csv(conn,campaign_ids,start_day,end_day,destination,*,confirmed=False):
    if confirmed is not True:
        raise ValueError("Explicit synthetic CSV export required")
    path=Path(destination).expanduser()
    if not path.is_absolute() or path.suffix.lower()!=".csv":
        raise ValueError("Absolute CSV destination required")
    path=path.parent.resolve(strict=True)/path.name
    if path.exists() or path.is_symlink():
        raise FileExistsError("CSV already exists")
    report=dashboard(conn,campaign_ids,start_day,end_day)
    # Fixed headers, hex campaign IDs, fixed ISO dates and bounded numeric
    # fields only. No user-controlled names/text or spreadsheet formulas.
    fields=("row_count","views","views_known_rows","watch_ms","watch_known_rows",
            "completed_views","completion_known_rows")
    with tempfile.TemporaryDirectory(prefix=".cliplard-analytics-",dir=path.parent) as tmp:
        stage=Path(tmp)/"report.csv"
        with stage.open("x",encoding="utf-8",newline="") as stream:
            writer=csv.writer(stream)
            writer.writerow(("data_kind","campaign_id","utc_date",*fields))
            for campaign in report["campaigns"]:
                for day in campaign["days"]:
                    writer.writerow(("synthetic",campaign["campaign_id"],
                        datetime.fromtimestamp(day["day_utc"],timezone.utc).date().isoformat(),
                        *(day[k] for k in fields)))
        os.link(stage,path)
    return {"rows":sum(len(c["days"]) for c in report["campaigns"]),
            "simulated":True,"publishing_enabled":False}
