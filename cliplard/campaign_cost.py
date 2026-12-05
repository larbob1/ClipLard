"""Single-snapshot informational campaign report; never infer device cost from task time."""
from dataclasses import asdict

from . import cost_reporting, cost_preferences, worker_runtime
from .campaigns import get_campaign


def report(conn,cid,start,end,*,assumptions=None,use_saved=False):
    if conn.in_transaction or type(use_saved) is not bool:
        raise ValueError("Combined report requires idle connection")
    worker_runtime._id(cid)
    start,end=worker_runtime._epoch(start),worker_runtime._epoch(end)
    if not 0<end-start<=worker_runtime.MAX_WINDOW:
        raise ValueError("Select a positive interval of up to 31 days")
    if assumptions is not None and type(assumptions) is not cost_reporting.Assumptions:
        raise ValueError("Invalid cost assumptions")
    if use_saved and assumptions is not None:
        raise ValueError("Saved and inline assumptions are mutually exclusive")
    with conn:
        conn.execute("BEGIN")
        get_campaign(conn,cid)
        revision=None
        source="not_configured" if assumptions is None else "inline"
        if use_saved:
            pref=cost_preferences._read(conn)
            if pref["assumptions"] is None:
                raise ValueError("No saved cost assumptions configured")
            assumptions=cost_reporting.Assumptions(**pref["assumptions"])
            revision=pref["revision"]
            source="saved_device_preference"
        inspection=cost_reporting._report_locked(conn,cid,start,end,assumptions)
        workers=worker_runtime._report_locked(conn,cid,start,end)
        return {"schema_version":1,"campaign_id":cid,"start_utc":start,"end_utc":end,
                "consistent_database_snapshot":True,
                "assumptions":asdict(assumptions) if assumptions is not None else None,
                "assumptions_source":source,"assumptions_revision":revision,
                "inspection":inspection,"queued_workers":workers,
                "estimated_total_device_energy_mwh":None,
                "estimated_total_device_cost_microunits":None,
                "complete_cost":False,"measured_energy":False,"guaranteed_revenue":False,
                "cross_campaign_additive":False,"publishing_enabled":False,
                "limitations":["inspection_estimate_only","worker_attempts_selected_by_admission",
                               "worker_and_inspection_durations_not_additive",
                               "device_power_not_measured","other_work_and_idle_excluded",
                               "not_a_bill_or_revenue_forecast"]}
