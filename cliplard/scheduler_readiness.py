"""Read-only scheduler policy and durable ownership diagnostics."""
from contextlib import closing
from pathlib import Path
import re
import sqlite3
import stat
import time

from .backup import DB_NAME
from .database_health import MAX_BYTES
from .migrations import SCHEMA_VERSION
from .campaigns import get_campaign
from .scheduler import status
from .scheduler_config import evaluate,_epoch
from .resources import Resources,admission
from .settings import read_settings
from .media_slots import running_count


def preview(conn,campaign_id,*,at_utc=None,clock=time.time,sample=None):
    if conn.in_transaction or not isinstance(campaign_id,str) or not re.fullmatch(r"[0-9a-f]{32}",campaign_id):
        raise ValueError("Invalid scheduler review request")
    now=_epoch(int(clock()) if at_utc is None else at_utc)
    if sample is None:
        sample=Resources()
    if not isinstance(sample,Resources):
        raise ValueError("Invalid advisory resource sample")
    with conn:
        conn.execute("BEGIN")
        campaign=get_campaign(conn,campaign_id)
        supervisor=status(conn)
        # Match tick's selection order, not a scan for the next allowed campaign.
        next_campaign=None
        if supervisor["state"]=="ready":
            item=conn.execute("""SELECT id FROM campaigns WHERE paused=0 AND automation_mode!='manual'
                AND id>? ORDER BY id LIMIT 1""",(supervisor["cursor"],)).fetchone()
            if item is None:
                item=conn.execute("""SELECT id FROM campaigns WHERE paused=0 AND automation_mode!='manual'
                    ORDER BY id LIMIT 1""").fetchone()
            next_campaign=item[0] if item else None
        try:
            schedule=evaluate(conn,campaign_id,now)
        except (ValueError,OSError):
            schedule={"configured":None,"revision":None,"allowed":False,"reasons":["schedule_unavailable"],
                      "last_dispatch":None,"active_tasks":None,"local_time":None}
        def count(sql,*args):
            return conn.execute(sql,args).fetchone()[0]
        # Group counts in the same read snapshot. Do not combine overlapping
        # queue categories into a worker count or infer process liveness.
        media=dict(conn.execute("""SELECT state,COUNT(*) FROM media_tasks
            WHERE campaign_id=? AND state IN ('queued','running','review_required')
            GROUP BY state""",(campaign_id,)))
        crop=dict(conn.execute("""SELECT state,COUNT(*) FROM crop_generation_tasks
            WHERE campaign_id=? AND state IN ('queued','running')
            GROUP BY state""",(campaign_id,)))
        windows=dict(conn.execute("""SELECT w.state,COUNT(*) FROM long_transcription_windows w
            JOIN long_transcription_runs r ON r.id=w.run_id
            WHERE r.campaign_id=? AND w.state IN ('queued','running')
            GROUP BY w.state""",(campaign_id,)))
        queues={
            "media_queued":media.get("queued",0),
            "media_running":media.get("running",0),
            "media_review_required":media.get("review_required",0),
            "crop_queued":crop.get("queued",0),
            "crop_running":crop.get("running",0),
            "long_windows_queued":windows.get("queued",0),
            "long_windows_running":windows.get("running",0),
            "inspection_running_records":count("SELECT COUNT(*) FROM inspection_runs WHERE campaign_id=? AND state='running'",campaign_id),
        }
        discovery=conn.execute("""SELECT
            COUNT(CASE WHEN j.state='queued' AND j.available_at<=? THEN 1 END),
            COUNT(CASE WHEN j.state='queued' AND j.available_at>? THEN 1 END),
            COUNT(CASE WHEN j.state='running' AND j.lease_until>? THEN 1 END),
            COUNT(CASE WHEN j.state='running' AND j.lease_until<=? THEN 1 END)
            FROM jobs j JOIN campaign_sources s ON s.id=j.source_id
            WHERE s.campaign_id=? AND j.state IN ('queued','running')""",
            (now,now,now,now,campaign_id)).fetchone()
        queues.update(zip(("discovery_queued_ready","discovery_queued_delayed",
                           "discovery_running_leased","discovery_running_expired"),discovery))
        slots=count("SELECT COUNT(*) FROM media_slots")
        unlinked=count("""SELECT COUNT(*) FROM media_slots s
            WHERE NOT EXISTS(SELECT 1 FROM media_tasks t WHERE t.slot_id=s.id)
            AND NOT EXISTS(SELECT 1 FROM crop_generation_tasks t WHERE t.slot_id=s.id)
            AND NOT EXISTS(SELECT 1 FROM long_transcription_windows w WHERE w.slot_id=s.id)""")
        running=running_count(conn,now)
        settings=read_settings(conn)
        blockers=[]
        if supervisor["state"]!="ready":
            blockers.append("supervisor_not_ready")
        elif next_campaign!=campaign_id:
            blockers.append("not_next_campaign")
        blockers.extend(schedule["reasons"])
        return {"schema_version":1,"campaign_id":campaign_id,"at_utc":now,
                "supervisor":supervisor,"next_campaign_id":next_campaign,
                "campaign_paused":campaign.paused,"automation_mode":campaign.automation_mode,
                "schedule":{k:schedule[k] for k in ("configured","revision","allowed","reasons",
                             "last_dispatch","active_tasks","local_time")},
                "dispatch_policy_matches":not blockers,"dispatch_blockers":blockers,
                "campaign_queue_records":queues,"global_media_reservations":slots,
                "global_unlinked_media_reservations":unlinked,"global_admission_running_count":running,
                "cpu_admission_advisory":admission(settings,sample,running=running),
                "gpu_admission_advisory":admission(settings,sample,running=running,requires_gpu=True),
                "queue_counts_additive":False,"resource_sample_measured":False,
                "process_liveness_verified":False,"recovery_performed":False,
                "dispatch_performed":False,"worker_started":False,"read_only":True,
                "launch_authorized":False,"publishing_enabled":False,
                "limitations":["recorded_running_not_process_liveness","unlinked_slots_may_be_active",
                               "expired_discovery_lease_not_recovery_permission",
                               "next_campaign_not_next_eligible_campaign",
                               "dispatch_policy_not_worker_admission",
                               "historical_time_applied_to_current_database_snapshot"]}


def report(data_dir,campaign_id,**options):
    path=Path(data_dir).expanduser()/DB_NAME
    info=path.lstat()
    if not stat.S_ISREG(info.st_mode) or not 0<info.st_size<=MAX_BYTES:
        raise ValueError("Unsupported database file")
    with closing(sqlite3.connect(path.resolve(strict=True).as_uri()+"?mode=ro",uri=True,timeout=1)) as conn:
        conn.execute("PRAGMA trusted_schema=OFF")
        conn.execute("PRAGMA query_only=ON")
        if conn.execute("PRAGMA user_version").fetchone()[0]!=SCHEMA_VERSION:
            raise ValueError("Incompatible database schema")
        return preview(conn,campaign_id,**options)
