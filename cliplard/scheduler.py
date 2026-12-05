"""Durable, explicitly driven, queue-only supervisor.

One tick advances at most one campaign through existing bounded stages.
A reservation is never automatically expired or reclaimed after process death.
"""
import time
from uuid import uuid4

from .automation import tick as automation_tick
from . import scheduler_config


def _row(conn):
    row=conn.execute("SELECT state,cursor,token,campaign_id,revision FROM scheduler_state WHERE id=1").fetchone()
    if row is None:
        raise ValueError("Scheduler state missing")
    return row


def status(conn):
    state,cursor,token,campaign,revision=_row(conn)
    return {"state":state,"cursor":cursor,"active_campaign_id":campaign,"revision":revision,
            "requires_stopped_confirmation":state in ("running","stopping","interrupted"),
            "background_service":False,"publishing_enabled":False}


def control(conn,action,*,expected_revision,confirmed=False):
    """Start, request a boundary stop, or explicitly recover a stopped worker.

    Recovery clears only supervisor ownership, not downstream task reservations.
    """
    if (conn.in_transaction or type(expected_revision) is not int or expected_revision<0
            or action not in ("start","stop","recover") or confirmed is not True):
        raise ValueError("Explicit scheduler control confirmation required")
    with conn:
        conn.execute("BEGIN IMMEDIATE")
        state,cursor,token,campaign,revision=_row(conn)
        if expected_revision!=revision:
            raise ValueError("Scheduler changed; refresh before controlling")
        if action=="start" and state=="stopped":
            next_state="ready"
        elif action=="stop" and state=="ready":
            next_state="stopped"
        elif action=="stop" and state=="running":
            next_state="stopping"
        elif action=="stop" and state in ("stopped","stopping"):
            return status(conn)
        elif action=="recover" and state in ("running","stopping","interrupted"):
            # Caller must have confirmed the old supervisor has actually stopped.
            next_state="stopped"
        else:
            raise ValueError("Invalid scheduler transition")
        if next_state!="stopping":
            token=campaign=None
        conn.execute("""UPDATE scheduler_state SET state=?,token=?,campaign_id=?,revision=revision+1
                        WHERE id=1""",(next_state,token,campaign))
        return status(conn)


def _finish(conn,token,*,interrupted=False):
    if conn.in_transaction:
        raise ValueError("Scheduler completion requires idle connection")
    with conn:
        conn.execute("BEGIN IMMEDIATE")
        state,cursor,owner,campaign,revision=_row(conn)
        if owner!=token or state not in ("running","stopping"):
            raise ValueError("Scheduler ownership changed")
        if interrupted:
            conn.execute("UPDATE scheduler_state SET state='interrupted',revision=revision+1 WHERE id=1")
        else:
            next_state="stopped" if state=="stopping" else "ready"
            conn.execute("""UPDATE scheduler_state SET state=?,token=NULL,campaign_id=NULL,
                            revision=revision+1 WHERE id=1""",(next_state,))
        return status(conn)


def next_campaign(conn,cursor):
    """Read the same stable keyset rotation for dispatch and diagnostics.

    COALESCE uses the wraparound lookup only if no later active campaign
    exists. Callers own their read snapshot or writer transaction.
    """
    return conn.execute("""SELECT COALESCE(
        (SELECT id FROM campaigns WHERE paused=0 AND automation_mode!='manual'
            AND id>? ORDER BY id LIMIT 1),
        (SELECT id FROM campaigns WHERE paused=0 AND automation_mode!='manual'
            ORDER BY id LIMIT 1))""",(cursor,)).fetchone()[0]


def tick(conn,sample_for,*,clock=time.time):
    """Explicit bounded queue-only tick; no worker execution or background loop."""
    if conn.in_transaction or not callable(sample_for):
        raise ValueError("Invalid scheduler invocation")
    with conn:
        conn.execute("BEGIN IMMEDIATE")
        state,cursor,owner,campaign,revision=_row(conn)
        if state!="ready":
            return {"outcome":"inactive","scheduler":status(conn),"campaign_id":None,"result":None}
        # Stable keyset rotation. Cursor advances at claim, including when a
        # campaign is deferred; busy campaigns cannot monopolize later ticks.
        campaign=next_campaign(conn,cursor)
        if campaign is None:
            return {"outcome":"no_campaign","scheduler":status(conn),"campaign_id":None,"result":None}
        now=int(clock())
        try:
            schedule=scheduler_config.evaluate(conn,campaign,now)
        except (ValueError,OSError):
            schedule={"allowed":False,"reasons":["schedule_unavailable"]}
        if not schedule["allowed"]:
            conn.execute("UPDATE scheduler_state SET cursor=?,revision=revision+1 WHERE id=1",(campaign,))
            return {"outcome":"schedule_deferred","scheduler":status(conn),"campaign_id":campaign,
                    "result":None,"schedule_reasons":schedule["reasons"]}
        scheduler_config.record_dispatch(conn,campaign,now,schedule["revision"])
        token=uuid4().hex
        conn.execute("""UPDATE scheduler_state SET state='running',cursor=?,token=?,campaign_id=?,
                        revision=revision+1 WHERE id=1""",(campaign,token,campaign))
    try:
        # Stop requests arriving before this boundary skip dispatch. Those
        # arriving after it allow the already claimed bounded tick to finish.
        state,_,owner,_,_=_row(conn)
        if owner!=token:
            raise ValueError("Scheduler ownership changed")
        if state=="stopping":
            return {"outcome":"stopped_before_dispatch","scheduler":_finish(conn,token),
                    "campaign_id":campaign,"result":None}
        result=automation_tick(conn,campaign,sample_for,clock=clock)
        if conn.in_transaction:
            raise ValueError("Unexpected open stage transaction")
    except BaseException:
        conn.rollback()
        # Hard process death cannot reach here; durable running ownership then
        # remains and requires the same confirmed recovery.
        _finish(conn,token,interrupted=True)
        raise
    return {"outcome":"advanced","scheduler":_finish(conn,token),
            "campaign_id":campaign,"result":result}
