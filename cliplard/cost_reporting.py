"""Informational cost preview from persisted inspection wall-clock intervals.

Power and rate are caller-supplied scenario assumptions, never telemetry or
billing. Overlapping known intervals within one campaign are counted once.
Other processing, open runs, idle time, and cross-campaign attribution are
outside coverage. No file access, provider calls, or money movement.
"""
from dataclasses import dataclass
import re

from .campaigns import get_campaign
from .publication_drafts import _id
from .scheduler_config import _epoch

MAX_ROWS = 10000
MAX_WINDOW = 31 * 86400


@dataclass(frozen=True)
class Assumptions:
    low_watts: int
    high_watts: int
    rate_microunits_per_kwh: int
    currency: str

    def __post_init__(self):
        if (type(self.low_watts) is not int or type(self.high_watts) is not int
                or not 0 <= self.low_watts <= self.high_watts <= 5000
                or type(self.rate_microunits_per_kwh) is not int
                or not 0 <= self.rate_microunits_per_kwh <= 100000000
                or not isinstance(self.currency,str)
                or not re.fullmatch(r"[A-Z]{3}",self.currency)):
            raise ValueError("Invalid cost assumptions")


def _union_seconds(intervals):
    end=0
    seconds=0
    for start,finish in sorted(intervals):
        seconds+=max(0,finish-max(start,end))
        end=max(end,finish)
    return seconds


def _round_ratio(numerator,denominator):
    return (numerator+denominator//2)//denominator


def report(conn,cid,start,end,*,assumptions=None):
    """Bounded report for [start,end), in UTC seconds; open runs are unknown.

    The persisted timestamps have whole-second resolution and are not a
    monotonic timer. Scenarios are not statistical confidence bounds.
    """
    if conn.in_transaction:
        raise ValueError("Cost report requires idle connection")
    _id(cid)
    start,end=_epoch(start),_epoch(end)
    if not 0<end-start<=MAX_WINDOW:
        raise ValueError("Select a positive interval of up to 31 days")
    if assumptions is not None and type(assumptions) is not Assumptions:
        raise ValueError("Invalid cost assumptions")
    with conn:
        conn.execute("BEGIN")
        return _report_locked(conn,cid,start,end,assumptions)


def _report_locked(conn,cid,start,end,assumptions):
    if not conn.in_transaction:
        raise ValueError("Report requires active read transaction")
    get_campaign(conn,cid)
    rows=conn.execute("""SELECT state,started_at,finished_at FROM inspection_runs
        WHERE campaign_id=? AND started_at<? AND
        (finished_at IS NULL OR finished_at>=?)
        ORDER BY started_at,id LIMIT ?""",(cid,end,start,MAX_ROWS+1)).fetchall()
    if len(rows)>MAX_ROWS:
        raise ValueError("Cost report row limit exceeded; narrow interval")
    counts={"completed":0,"failed":0,"running":0}
    intervals=[]
    zero_resolution=0
    for state,began,finished in rows:
        began=_epoch(began)
        if state not in counts or (state=="running")!=(finished is None):
            raise ValueError("Invalid inspection history")
        if finished is None:
            counts[state]+=1
            continue
        finished=_epoch(finished)
        if finished<began:
            raise ValueError("Invalid inspection interval")
        if finished==began:
            if start<=began<end:
                counts[state]+=1
                zero_resolution+=1
            continue
        left,right=max(start,began),min(end,finished)
        if left<right:
            counts[state]+=1
            intervals.append((left,right))
    covered=_union_seconds(intervals)
    estimate=None
    if assumptions is not None and intervals:
        a=assumptions
        # W*s / 3600000 = kWh; W*s / 3.6 = mWh.
        estimate={"currency":a.currency,"low_watts":a.low_watts,"high_watts":a.high_watts,
                  "rate_microunits_per_kwh":a.rate_microunits_per_kwh,
                  "energy_mwh_low":_round_ratio(covered*a.low_watts*10,36),
                  "energy_mwh_high":_round_ratio(covered*a.high_watts*10,36),
                  "cost_microunits_low":_round_ratio(covered*a.low_watts*a.rate_microunits_per_kwh,3600000),
                  "cost_microunits_high":_round_ratio(covered*a.high_watts*a.rate_microunits_per_kwh,3600000)}
    return {"schema_version":1,"campaign_id":cid,"start_utc":start,"end_utc":end,
            "coverage":"inspection_runs_only","run_counts":counts,
            "zero_resolution_runs":zero_resolution,
            "known_interval_count":len(intervals),"covered_wall_seconds":covered,
            "summed_wall_seconds":sum(b-a for a,b in intervals),
            "estimate":estimate,"measured_energy":False,"complete_cost":False,
            "cross_campaign_additive":False,"guaranteed_revenue":False,
            "publishing_enabled":False,
            "limitations":["wall_clock_seconds_not_monotonic","open_runs_excluded",
                           "subsecond_runs_unknown","power_and_rate_assumed",
                           "other_work_and_idle_excluded","not_a_bill_or_revenue_forecast"]}
