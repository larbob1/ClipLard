"""Command line entry point for the development foundation."""
import argparse
import json
from pathlib import Path
import sqlite3
import sys
import time

from . import __version__
from .events import emit_event
from . import activity,mock_accounts,publication_drafts,mock_publication_schedule,mock_publication_attempts,offline_adapters,export_presets,metadata_editor,translation,synthetic_analytics,analytics_dashboard,learning_preferences,cost_reporting,cost_preferences,worker_runtime,campaign_cost
from .campaigns import (MODES, create_campaign, list_campaigns, update_campaign,
                        duplicate_campaign, set_paused)
from .campaign_discovery import (add_source, list_sources, enable_source, due_sources,
                                 scan_source, history)
from .jobs import enqueue_due, list_jobs, claim, execute_claimed, recover_expired, cancel
from .offline_import import import_file
from .metadata_workflow import preview_import,apply_import,metadata_page,campaign_retention
from .provider_contracts import capabilities,PROVIDERS,ProviderError
from .metadata import MetadataFilter
from .external_store import list_external, retention_preview
from .eligibility import (record_local_permission, revoke_local_permission,
                          local_processing_eligibility)
from .media_tools import inspect_media
from .whisper_adapter import WhisperConfig, LocalWhisper
from .local_models import register_model,verify_model,inventory,set_preference,preference
from .transcript_pipeline import transcribe_local
from .long_transcription import run_status as long_run_status
from .long_transcription import create_configured_run,control_window as long_control_window
from .transcription_cache import cache_report
from .transcript_quality import transcript_quality,long_quality
from .highlights import preview_highlights
from .clip_candidates import generate_candidates, list_candidates, review_candidate
from .renderer import render_candidate
from .hardware import hardware_status
from .subject_detector import LocalCascade
from .subject_pipeline import preview_crop
from .crop_plans import generate_plan,list_plans
from . import crop_generation
from .resources import sample_resources,resource_status
from .automation import tick as automation_tick,progress as automation_progress
from . import scheduler,scheduler_config,scheduler_readiness,queue_inspection
from .transcription_workflow import policy as transcription_workflow_policy,configure as transcription_workflow_configure,tick as transcription_workflow_tick,list_runs as transcription_workflow_runs
from .render_workflow import policy as render_workflow_policy,configure as render_workflow_configure,tick as render_workflow_tick,list_runs as render_workflow_runs
from .workflow import policy as workflow_policy,set_policy as set_workflow_policy,list_runs as workflow_runs,tick as workflow_tick
from .media_tasks import enqueue_transcribe,enqueue_render,list_tasks,request as task_request,execute_task,change_task,next_task,reconcile_task
from .media_slots import media_slot,sample_media,running_count,list_slots,clear_stopped_slot,ResourceDeferred
from .render_profiles import get_profile
from .render_profiles import SOURCE, PROFILES
from .clip_library import list_clips, verify_clip, reconcile_export
from . import library_details,caption_editor,audio_analysis,render_quality
from .captions import export_srt
from .backup import backup_database, restore_database
from .backup_preview import backup_preview, restore_preview
from .backup_execution import backup_confirmed, restore_confirmed
from .desktop_validation import read_bounded_json
from . import desktop_journal_recovery,desktop_write_admission
from . import desktop_backup,database_health,database_plans,database_retention,setup_diagnostics,long_readiness,timeline_preflight,composition_preflight,export_review,draft_review,calendar_review,desktop_cost,desktop_maintenance,desktop_schedule,desktop_clip_review,desktop_draft_inventory,desktop_draft_review,publication_inspection,desktop_export_compatibility,desktop_draft_create,desktop_export_inventory,desktop_draft_recovery,desktop_slot_reservation,desktop_slot_recovery,desktop_attempt_detail,desktop_metadata_editor,desktop_metadata_recovery,desktop_subtitle_editor,desktop_translation_recovery,desktop_transcript_quality,desktop_transcript_inventory,desktop_metadata_import,desktop_metadata_import_recovery,desktop_metadata_library,desktop_timeline_editor,desktop_timeline_recovery,desktop_caption_editor,desktop_caption_recovery,desktop_branding_inventory,desktop_branding_editor,desktop_branding_recovery,desktop_subtitle_sidecar,desktop_subtitle_export,desktop_subtitle_recovery,desktop_learning_inventory,desktop_learning_proposal,desktop_learning_change,desktop_learning_recovery
from .providers import LocalDiscoveryProvider
from .status import dashboard_status
from .desktop_status import desktop_status,change_campaign_state
from . import desktop_resources,desktop_workflows
from .desktop_campaigns import campaign_detail,save_campaign
from .desktop_tasks import list_desktop_tasks,control_desktop_task
from .desktop_library import library_page,candidate_preview,desktop_review,desktop_verify
from .source_quality import source_audit
from .desktop_permissions import source_detail,change_permission,check_source,MAX_REQUEST_BYTES
from .permission_lifecycle import permission_warnings,revocation_impact,export_manifest
from .inspection_runs import inspect_registered,inspection_history
from .desktop_discovery import list_folders,folder_detail,save_folder,MAX_INPUT as MAX_FOLDER_INPUT
from .bounded_discovery import bounded_scan,scan_history
from .desktop_discovery_jobs import list_discovery_jobs,cancel_discovery_job
from .settings import DEFAULTS, read_settings, write_setting
from .storage import database, default_data_dir, register_candidate

class _PrivateArgumentParser(argparse.ArgumentParser):
    """Do not echo rejected CLI values, including paths or accidental secrets."""
    def error(self,message):
        self.exit(2,"cliplard: invalid arguments; see --help\n")


def main(argv=None) -> int:
    parser = _PrivateArgumentParser(prog="cliplard")
    parser.add_argument("--version", action="version", version=__version__)
    parser.add_argument("--data-dir", type=Path, default=default_data_dir())
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("setup-diagnostics",help="Offline prerequisite inventory without installing or executing tools")
    commands.add_parser("desktop-clip-review",help="Read-only timeline, composition and export review")
    commands.add_parser("desktop-draft-inventory",help="Read-only paginated mock draft identity inventory")
    commands.add_parser("desktop-draft-review",help="Read-only recorded draft references and exact compatibility review")
    commands.add_parser("desktop-export-compatibility",help="Read-only hash-bound fixture export compatibility")
    commands.add_parser("desktop-schedule-review",help="Read-only scheduler and mock calendar review")
    commands.add_parser("desktop-maintenance-review",help="Read-only fixed diagnostic review from stdin JSON")
    commands.add_parser("desktop-cost-report",help="Read-only cost report from bounded stdin JSON")
    calendar_review_parser=commands.add_parser("mock-calendar-review",help="Read-only offline reservation and attempt summary")
    calendar_review_parser.add_argument("campaign_id")
    calendar_review_parser.add_argument("--page",type=int,default=0)
    calendar_review_parser.add_argument("--at-utc",type=int)
    draft_review_parser=commands.add_parser("metadata-draft-review",help="Read-only exact offline draft metadata compatibility")
    draft_review_parser.add_argument("campaign_id")
    draft_review_parser.add_argument("draft_id")
    draft_review_parser.add_argument("--draft-sha256",required=True)
    draft_review_parser.add_argument("--metadata-revision",type=int,required=True)
    draft_review_parser.add_argument("--metadata-sha256",required=True)
    draft_review_parser.add_argument("--target-language")
    draft_review_parser.add_argument("--translation-revision",type=int)
    draft_review_parser.add_argument("--translation-sha256")
    queue_review=commands.add_parser("queue-inspection",help="Read-only queued media task diagnostics")
    queue_review.add_argument("campaign_id")
    queue_review.add_argument("--page",type=int,default=0)
    queue_review.add_argument("--kind",choices=("all","transcribe","render"),default="all")
    queue_review.add_argument("--device",choices=("cpu","cuda"))
    scheduler_review=commands.add_parser("scheduler-readiness",help="Read-only scheduler and queue policy review")
    scheduler_review.add_argument("campaign_id")
    scheduler_review.add_argument("--at-utc",type=int)
    export_review_parser=commands.add_parser("export-quality-review",help="Read-only recorded export lineage and metadata review")
    export_review_parser.add_argument("campaign_id")
    export_review_parser.add_argument("clip_id")
    export_review_parser.add_argument("--verify-bytes",action="store_true")
    composition=commands.add_parser("composition-preflight",help="Read-only caption and branding timeline compatibility")
    composition.add_argument("campaign_id")
    composition.add_argument("candidate_id")
    composition.add_argument("--revision",type=int,required=True)
    composition.add_argument("--revision-sha256",required=True)
    composition.add_argument("--profile",required=True)
    composition.add_argument("--caption-revision",type=int,required=True)
    composition.add_argument("--caption-sha256",required=True)
    composition.add_argument("--template-id")
    composition.add_argument("--template-revision",type=int)
    composition.add_argument("--template-sha256")
    timeline=commands.add_parser("timeline-render-preflight",help="Read-only exact timeline revision review")
    timeline.add_argument("campaign_id")
    timeline.add_argument("candidate_id")
    timeline.add_argument("--revision",type=int,required=True)
    timeline.add_argument("--revision-sha256",required=True)
    timeline.add_argument("--profile",required=True)
    readiness=commands.add_parser("long-transcription-readiness",help="Read-only advisory long transcription plan")
    readiness.add_argument("campaign_id")
    readiness.add_argument("source_id")
    readiness.add_argument("--total-ms",type=int,required=True)
    readiness.add_argument("--core-ms",type=int,default=300000)
    readiness.add_argument("--context-ms",type=int,default=2000)
    readiness.add_argument("--ram-bytes",type=int,required=True)
    readiness.add_argument("--vram-bytes",type=int,required=True)
    readiness.add_argument("--verify-assets",action="store_true")
    retention=commands.add_parser("database-retention-preview",help="Read-only retention and unlinked-record review")
    retention.add_argument("--before-utc",type=int,required=True)
    commands.add_parser("database-query-plans",help="Read-only fixed-query planner diagnostics")
    commands.add_parser("database-health",help="Read-only database integrity and schema inventory checks")
    commands.add_parser("status", help="Show local metadata counts")
    desktop=commands.add_parser("desktop-status", help="Read aggregate desktop dashboard snapshot")
    desktop.add_argument("--page",type=int,default=0)
    dc=commands.add_parser("desktop-campaign-state")
    dc.add_argument("id")
    dc.add_argument("state",choices=("paused","resumed"))
    dc.add_argument("expected_mode",choices=MODES)
    detail=commands.add_parser("desktop-campaign-detail")
    detail.add_argument("id")
    save=commands.add_parser("desktop-campaign-save")
    save.add_argument("payload",nargs="?")
    discover = commands.add_parser("discover", help="Register local video candidates")
    discover.add_argument("folder", type=Path)
    dw=commands.add_parser("desktop-workflows")
    dw.add_argument("campaign_id")
    commands.add_parser("desktop-workflow-save")
    wr=commands.add_parser("worker-runtime-report")
    wr.add_argument("campaign_id")
    wr.add_argument("--start-utc",type=int,required=True)
    wr.add_argument("--end-utc",type=int,required=True)
    costs=commands.add_parser("cost-preview",help="Informational inspection energy/cost estimate")
    combined=commands.add_parser("campaign-cost-report",help="Separate inspection cost and queued runtime coverage")
    for cp in (costs,combined):
        cp.add_argument("campaign_id")
        cp.add_argument("--start-utc",type=int,required=True)
        cp.add_argument("--end-utc",type=int,required=True)
        cp.add_argument("--low-watts",type=int)
        cp.add_argument("--high-watts",type=int)
        cp.add_argument("--rate-microunits",type=int)
        cp.add_argument("--currency")
        cp.add_argument("--use-saved",action="store_true")
    commands.add_parser("cost-preferences-status")
    cps=commands.add_parser("cost-preferences-set")
    cpr=commands.add_parser("cost-preferences-reset")
    for cp in (cps,cpr):
        cp.add_argument("--revision",type=int,required=True)
        cp.add_argument("--confirm",action="store_true",required=True)
    cps.add_argument("--low-watts",type=int,required=True)
    cps.add_argument("--high-watts",type=int,required=True)
    cps.add_argument("--rate-microunits",type=int,required=True)
    cps.add_argument("--currency",required=True)
    lp=commands.add_parser("synthetic-learning-preview")
    la=commands.add_parser("synthetic-learning-apply")
    lr=commands.add_parser("synthetic-learning-reset")
    ls=commands.add_parser("synthetic-learning-status")
    for cmd in (lp,la,lr,ls):
        cmd.add_argument("campaign_id")
    for cmd in (la,lr):
        cmd.add_argument("--revision",type=int,required=True)
        cmd.add_argument("--confirm",action="store_true",required=True)
    la.add_argument("--proposal-sha256",required=True)
    ad=commands.add_parser("synthetic-dashboard")
    ac=commands.add_parser("synthetic-dashboard-csv")
    for ap in (ad,ac):
        ap.add_argument("campaign_id")
        ap.add_argument("--compare")
        ap.add_argument("--start-day",type=int,required=True)
        ap.add_argument("--end-day",type=int,required=True)
    ac.add_argument("destination",type=Path)
    ac.add_argument("--confirm",action="store_true",required=True)
    commands.add_parser("synthetic-metrics-import")
    sm=commands.add_parser("synthetic-metrics-summary")
    sm.add_argument("campaign_id")
    sm.add_argument("--clip-id")
    sm.add_argument("--start-day",type=int)
    sm.add_argument("--end-day",type=int)
    to=commands.add_parser("translation-open")
    ts=commands.add_parser("translation-save")
    ta=commands.add_parser("translation-approve")
    te=commands.add_parser("translation-export")
    for tp in (to,ts,ta,te):
        tp.add_argument("campaign_id")
        tp.add_argument("clip_id")
        tp.add_argument("target_language")
    ts.add_argument("--revision",type=int,required=True)
    ts.add_argument("--base-sha256",required=True)
    for tp in (ta,te):
        tp.add_argument("--revision",type=int,required=True)
        tp.add_argument("--sha256",required=True)
        tp.add_argument("--confirm",action="store_true",required=True)
    te.add_argument("destination",type=Path)
    mg=commands.add_parser("metadata-suggest")
    mo=commands.add_parser("metadata-open")
    ms=commands.add_parser("metadata-save")
    ma=commands.add_parser("metadata-approve")
    for mp in (mg,mo,ms,ma):
        mp.add_argument("campaign_id")
        mp.add_argument("candidate_id")
        mp.add_argument("platform",choices=mock_accounts.PLATFORMS)
    ms.add_argument("--revision",type=int,required=True)
    ms.add_argument("--base-sha256",required=True)
    ma.add_argument("--revision",type=int,required=True)
    ma.add_argument("--sha256",required=True)
    ma.add_argument("--confirm",action="store_true",required=True)
    commands.add_parser("mock-export-presets")
    ep=commands.add_parser("mock-export-compatibility")
    ep.add_argument("campaign_id")
    ep.add_argument("draft_id")
    ep.add_argument("--preset-json")
    ep.add_argument("--cover",type=Path)
    ep.add_argument("--cover-confirmed",action="store_true")
    commands.add_parser("mock-adapter-capabilities")
    mf=commands.add_parser("mock-adapter-reconcile")
    mf.add_argument("campaign_id")
    mf.add_argument("draft_id")
    mf.add_argument("--attempt",type=int,required=True)
    mf.add_argument("--expected-state",choices=("pending","ambiguous"),required=True)
    mf.add_argument("--confirm",action="store_true",required=True)
    mm=commands.add_parser("mock-review-manifest")
    mm.add_argument("campaign_id")
    mm.add_argument("draft_id")
    mm.add_argument("destination",type=Path)
    mm.add_argument("--confirm",action="store_true",required=True)
    mas=commands.add_parser("mock-attempt-status")
    mab=commands.add_parser("mock-attempt-begin")
    mar=commands.add_parser("mock-attempt-reconcile")
    for mp in (mas,mab,mar):
        mp.add_argument("campaign_id")
        mp.add_argument("draft_id")
    mab.add_argument("--expected-attempt",type=int,required=True)
    mab.add_argument("--confirm",action="store_true",required=True)
    mar.add_argument("--attempt",type=int,required=True)
    mar.add_argument("--expected-state",choices=("pending","ambiguous"),required=True)
    mar.add_argument("--outcome",choices=mock_publication_attempts.OUTCOMES,required=True)
    mar.add_argument("--cooldown-seconds",type=int)
    mar.add_argument("--confirm",action="store_true",required=True)
    commands.add_parser("mock-slot-reserve")
    mc=commands.add_parser("mock-calendar")
    mc.add_argument("campaign_id")
    mc.add_argument("--after",type=int)
    commands.add_parser("mock-draft-create")
    commands.add_parser("desktop-draft-create",help="Prepare or explicitly confirm an exact offline mock draft")
    commands.add_parser("desktop-draft-recovery",help="Read-only exact recorded draft pair lookup")
    commands.add_parser("desktop-slot-reservation",help="Prepare or explicitly confirm a simulated calendar reservation")
    commands.add_parser("desktop-slot-recovery",help="Read-only exact recorded simulated reservation lookup")
    commands.add_parser("desktop-attempt-detail",help="Read-only exact recorded simulated attempt detail")
    commands.add_parser("desktop-metadata-editor",help="Local metadata editor, preparation and explicitly confirmed revision writes")
    commands.add_parser("desktop-metadata-recovery",help="Read-only historical metadata revision and approval observation")
    commands.add_parser("desktop-journal-recovery",help="Local two-kind recovery journal inventory, review and confirmed acknowledgement")
    commands.add_parser("desktop-subtitle-editor",help="Local subtitle editor, timing-preserving preparation and confirmed revision writes")
    commands.add_parser("desktop-translation-recovery",help="Read-only historical translation revision and approval observation")
    commands.add_parser("desktop-subtitle-sidecar",help="Read-only approved SRT or WebVTT sidecar preparation")
    commands.add_parser("desktop-subtitle-export",help="Confirmed non-overwriting managed subtitle export")
    commands.add_parser("desktop-subtitle-recovery",help="Read-only managed subtitle file observation")
    commands.add_parser("desktop-learning-inventory",help="Read-only synthetic learning preference history")
    commands.add_parser("desktop-learning-proposal",help="Read-only fixed synthetic learning proposal review")
    commands.add_parser("desktop-learning-change",help="Prepare reset or confirm exact synthetic learning revision")
    commands.add_parser("desktop-learning-recovery",help="Read-only historical synthetic learning revision observation")
    commands.add_parser("desktop-transcript-quality",help="Read-only recorded transcript timing quality review")
    commands.add_parser("desktop-transcript-inventory",help="Metadata-only recorded transcript and long-run selection")
    commands.add_parser("desktop-metadata-import",help="Read-only local metadata import preview and separately confirmed apply")
    commands.add_parser("desktop-metadata-import-recovery",help="Read-only recorded metadata recovery observation")
    commands.add_parser("desktop-metadata-library",help="Read-only scoped metadata inventory and retention preview")
    commands.add_parser("desktop-timeline-editor",help="Non-destructive timeline preparation and confirmed revision save")
    commands.add_parser("desktop-timeline-recovery",help="Read-only historical timeline revision inspection")
    commands.add_parser("desktop-caption-editor",help="Short candidate caption preparation, confirmed save and approval")
    commands.add_parser("desktop-caption-recovery",help="Read-only historical caption revision and approval observation")
    commands.add_parser("desktop-branding-inventory",help="Read-only recorded branding template heads")
    commands.add_parser("desktop-branding-editor",help="Metadata-only branding preparation and confirmed revision save")
    commands.add_parser("desktop-branding-recovery",help="Read-only historical branding revision observation")
    commands.add_parser("desktop-export-inventory",help="Recorded campaign-scoped exported clip selection")
    dl=commands.add_parser("mock-drafts")
    dl.add_argument("campaign_id")
    dp=commands.add_parser("mock-draft-preview")
    dp.add_argument("campaign_id")
    dp.add_argument("draft_id")
    commands.add_parser("mock-accounts")
    commands.add_parser("mock-account-change")
    al=commands.add_parser("activity-list")
    al.add_argument("--severity",choices=("all",*activity.SEVERITIES),default="all")
    al.add_argument("--category",choices=("all",*activity.CATEGORIES),default="all")
    al.add_argument("--before",type=int)
    ae=commands.add_parser("activity-export")
    ae.add_argument("destination",type=Path)
    ae.add_argument("--severity",choices=("all",*activity.SEVERITIES),default="all")
    ae.add_argument("--category",choices=("all",*activity.CATEGORIES),default="all")
    commands.add_parser("desktop-resources")
    commands.add_parser("desktop-resources-save")
    memory=commands.add_parser("models-memory-preview")
    memory.add_argument("campaign_id")
    memory.add_argument("--ram-mib",type=int,required=True)
    memory.add_argument("--vram-mib",type=int,required=True)
    memory.add_argument("--nvidia-smi",type=Path)
    memory.add_argument("--gaming",action="store_true",default=None)
    memory.add_argument("--idle-confirmed",action="store_true",default=None)
    commands.add_parser("settings-show", help="Show resource preferences")
    setting = commands.add_parser("settings-set", help="Save a resource preference as JSON")
    setting.add_argument("key", choices=sorted(DEFAULTS))
    setting.add_argument("value")
    commands.add_parser("desktop-backup-preview")
    bp=commands.add_parser("backup-preview",help="Inspect database-only snapshot coverage and destination")
    bp.add_argument("destination",type=Path)
    rp=commands.add_parser("restore-preview",help="Inspect trusted snapshot without restoring")
    rp.add_argument("backup_file",type=Path)
    rp.add_argument("new_data_dir",type=Path)
    bc=commands.add_parser("backup-confirmed",help="Create a new database snapshot after matching preflight")
    bc.add_argument("destination",type=Path)
    rc=commands.add_parser("restore-confirmed",help="Restore trusted paused snapshot into new directory")
    rc.add_argument("backup_file",type=Path)
    rc.add_argument("new_data_dir",type=Path)
    rc.add_argument("--trust-source",action="store_true",required=True)
    for cp in (bc,rc):
        cp.add_argument("--preview-sha256",required=True)
        cp.add_argument("--confirm",action="store_true",required=True)
    backup = commands.add_parser("backup", help="Create a new local database snapshot")
    backup.add_argument("destination", type=Path)
    restore = commands.add_parser("restore", help="Restore a trusted backup into a new data directory")
    restore.add_argument("backup_file", type=Path)
    restore.add_argument("new_data_dir", type=Path)
    commands.add_parser("campaign-list", help="List campaign preferences")
    create = commands.add_parser("campaign-create")
    create.add_argument("name")
    create.add_argument("--topic", default="")
    update = commands.add_parser("campaign-update")
    update.add_argument("id")
    update.add_argument("--name")
    update.add_argument("--topic")
    update.add_argument("--mode", dest="automation_mode", choices=MODES)
    update.add_argument("--daily-post-limit", type=int)
    update.add_argument("--discovery-interval-minutes", type=int)
    duplicate = commands.add_parser("campaign-duplicate")
    duplicate.add_argument("id")
    duplicate.add_argument("name")
    for action in ("campaign-pause", "campaign-resume"):
        command = commands.add_parser(action)
        command.add_argument("id")
    source_add = commands.add_parser("source-add")
    source_add.add_argument("campaign_id")
    source_add.add_argument("folder", type=Path)
    source_add.add_argument("--include", action="append", default=[])
    source_add.add_argument("--exclude", action="append", default=[])
    source_list = commands.add_parser("source-list")
    source_list.add_argument("campaign_id")
    for action in ("source-enable", "source-disable", "source-scan", "source-history"):
        command = commands.add_parser(action)
        command.add_argument("source_id")
    commands.add_parser("discovery-due", help="List due local sources; does not scan")
    commands.add_parser("discovery-tick", help="Run one explicit local scheduling pass")
    enqueue = commands.add_parser("jobs-enqueue-due")
    enqueue.add_argument("--priority", type=int, default=50)
    commands.add_parser("jobs-list")
    worker = commands.add_parser("jobs-work-once")
    worker.add_argument("--gaming",action="store_true",default=None)
    worker.add_argument("--idle-confirmed",action="store_true",default=None)
    resources = commands.add_parser("resources-check")
    resources.add_argument("--nvidia-smi",type=Path)
    resources.add_argument("--gaming",action="store_true",default=None)
    resources.add_argument("--idle-confirmed",action="store_true",default=None)
    commands.add_parser("jobs-recover")
    cancel_job = commands.add_parser("jobs-cancel")
    cancel_job.add_argument("job_id")
    metadata_import = commands.add_parser("metadata-import", help="Import a local metadata file")
    metadata_import.add_argument("campaign_id")
    metadata_import.add_argument("provider", choices=PROVIDERS)
    metadata_import.add_argument("file", type=Path)
    metadata_import.add_argument("--feed-id")
    metadata_import.add_argument("--include", action="append", default=[])
    metadata_import.add_argument("--exclude", action="append", default=[])
    metadata_import.add_argument("--min-duration", type=int)
    metadata_import.add_argument("--max-duration", type=int)
    metadata_import.add_argument("--limit", type=int, default=100)
    for action in ("metadata-preview","metadata-apply"):
        mp=commands.add_parser(action)
        mp.add_argument("campaign_id")
        mp.add_argument("provider",choices=PROVIDERS)
        mp.add_argument("file",type=Path)
        mp.add_argument("--feed-id")
        mp.add_argument("--include",action="append",default=[])
        mp.add_argument("--exclude",action="append",default=[])
        mp.add_argument("--min-duration",type=int)
        mp.add_argument("--max-duration",type=int)
        mp.add_argument("--limit",type=int,default=100)
        if action=="metadata-apply":
            mp.add_argument("--revision",required=True)
    mpage=commands.add_parser("metadata-page")
    mpage.add_argument("campaign_id")
    mpage.add_argument("--page",type=int,default=0)
    mpage.add_argument("--provider",choices=("all",*PROVIDERS),default="all")
    mpage.add_argument("--creator",default="")
    mpage.add_argument("--search",default="")
    mr=commands.add_parser("metadata-campaign-retention-preview")
    mr.add_argument("campaign_id")
    mr.add_argument("--before",type=int,required=True)
    mr.add_argument("--provider",choices=("all",*PROVIDERS),default="all")
    commands.add_parser("metadata-capabilities")
    metadata_list = commands.add_parser("metadata-list")
    metadata_list.add_argument("campaign_id")
    retention = commands.add_parser("metadata-retention-preview")
    retention.add_argument("--before", type=int, required=True, help="Unix timestamp cutoff")
    permission_record = commands.add_parser("permission-record", help="Record reviewed local-processing permission")
    permission_record.add_argument("campaign_id")
    permission_record.add_argument("path", type=Path)
    permission_record.add_argument("--evidence", required=True, help="Non-secret documented permission reference")
    permission_record.add_argument("--expires-at", type=int, help="Unix timestamp")
    permission_record.add_argument("--confirm-reviewed", action="store_true", required=True)
    for action in ("permission-check", "permission-revoke"):
        command = commands.add_parser(action)
        command.add_argument("campaign_id")
        command.add_argument("path", type=Path)
    inspect = commands.add_parser("media-inspect", help="Inspect eligible local media using a trusted FFprobe executable")
    inspect.add_argument("campaign_id")
    inspect.add_argument("path", type=Path)
    inspect.add_argument("--ffprobe", type=Path, required=True)
    transcribe = commands.add_parser("transcribe-local", help="Explicit local Whisper transcription of eligible media")
    transcribe.add_argument("campaign_id")
    transcribe.add_argument("path", type=Path)
    transcribe.add_argument("--ffmpeg", type=Path, required=True)
    transcribe.add_argument("--model-dir", type=Path, required=True)
    transcribe.add_argument("--model-label", required=True)
    transcribe.add_argument("--device", choices=("cpu","cuda"), default="cpu")
    transcribe.add_argument("--compute-type", choices=("int8","float32","float16","int8_float16"), default="int8")
    transcribe.add_argument("--cpu-threads", type=int, default=4)
    transcribe.add_argument("--language")
    transcribe.add_argument("--seconds", type=int, default=600)
    for action in ("highlights-preview","candidates-generate"):
        highlights = commands.add_parser(action)
        highlights.add_argument("campaign_id")
        highlights.add_argument("transcript_id")
        highlights.add_argument("--min-ms",type=int,default=15000)
        highlights.add_argument("--max-ms",type=int,default=60000)
        highlights.add_argument("--target-ms",type=int,default=30000)
        highlights.add_argument("--keyword",action="append",default=[])
        highlights.add_argument("--limit",type=int,default=5)
    long_highlights=commands.add_parser("long-transcription-highlights",help="Advisory highlights from a complete long transcription journal")
    long_highlights.add_argument("campaign_id")
    long_highlights.add_argument("run_id")
    long_highlights.add_argument("--min-ms",type=int,default=15000)
    long_highlights.add_argument("--max-ms",type=int,default=60000)
    long_highlights.add_argument("--target-ms",type=int,default=30000)
    long_highlights.add_argument("--keyword",action="append",default=[])
    long_highlights.add_argument("--limit",type=int,default=5)
    long_highlights.add_argument("--expected-review-sha256",help="Compare exact journal and scoring review")
    promotion=commands.add_parser("long-transcription-proposal-preflight",help="Read-only exact advisory proposal eligibility review")
    promotion.add_argument("campaign_id")
    promotion.add_argument("run_id")
    promotion.add_argument("--expected-review-sha256",required=True)
    promotion.add_argument("--proposal-sha256",required=True)
    promotion.add_argument("--min-ms",type=int,default=15000)
    promotion.add_argument("--target-ms",type=int,default=30000)
    promotion.add_argument("--max-ms",type=int,default=60000)
    promotion.add_argument("--keyword",action="append",default=[])
    promotion.add_argument("--limit",type=int,default=5)
    lineage=commands.add_parser("long-transcription-clip-lineage",help="Read-only exact advisory clip projection lineage")
    lineage.add_argument("campaign_id")
    lineage.add_argument("run_id")
    lineage.add_argument("--expected-review-sha256",required=True)
    lineage.add_argument("--proposal-sha256",required=True)
    lineage.add_argument("--expected-lineage-sha256")
    lineage.add_argument("--min-ms",type=int,default=15000)
    lineage.add_argument("--target-ms",type=int,default=30000)
    lineage.add_argument("--max-ms",type=int,default=60000)
    lineage.add_argument("--keyword",action="append",default=[])
    lineage.add_argument("--limit",type=int,default=5)
    lineage_save=commands.add_parser("long-transcription-lineage-save",help="Explicitly save advisory lineage metadata only")
    lineage_save.add_argument("campaign_id")
    lineage_save.add_argument("run_id")
    lineage_save.add_argument("--expected-review-sha256",required=True)
    lineage_save.add_argument("--proposal-sha256",required=True)
    lineage_save.add_argument("--expected-lineage-sha256",required=True)
    lineage_save.add_argument("--confirm-advisory-save",action="store_true",required=True)
    lineage_save.add_argument("--min-ms",type=int,default=15000)
    lineage_save.add_argument("--target-ms",type=int,default=30000)
    lineage_save.add_argument("--max-ms",type=int,default=60000)
    lineage_save.add_argument("--keyword",action="append",default=[])
    lineage_save.add_argument("--limit",type=int,default=5)
    lineage_history=commands.add_parser("long-transcription-lineage-history",help="Read-only historical advisory lineage metadata")
    lineage_history.add_argument("campaign_id")
    lineage_history.add_argument("--page",type=int,default=0)
    lineage_lookup=commands.add_parser("long-transcription-lineage-lookup",help="Read-only exact saved advisory lineage lookup")
    lineage_lookup.add_argument("campaign_id")
    lineage_lookup.add_argument("lineage_sha256")
    caption_compat=commands.add_parser("long-transcription-caption-compatibility",help="Read-only exact advisory caption and trim compatibility")
    caption_compat.add_argument("campaign_id")
    caption_compat.add_argument("run_id")
    caption_compat.add_argument("--expected-review-sha256",required=True)
    caption_compat.add_argument("--proposal-sha256",required=True)
    caption_compat.add_argument("--expected-lineage-sha256",required=True)
    caption_compat.add_argument("--trim-start-ms",type=int,required=True)
    caption_compat.add_argument("--trim-end-ms",type=int,required=True)
    caption_compat.add_argument("--mode",choices=("segments","words","emphasis"),default="segments")
    caption_compat.add_argument("--min-ms",type=int,default=15000)
    caption_compat.add_argument("--target-ms",type=int,default=30000)
    caption_compat.add_argument("--max-ms",type=int,default=60000)
    caption_compat.add_argument("--keyword",action="append",default=[])
    caption_compat.add_argument("--limit",type=int,default=5)
    caption_compat.add_argument("--expected-compatibility-sha256")
    draft_prepare=commands.add_parser("long-transcription-draft-prepare",help="Read-only exact advisory edit recipe preparation")
    draft_prepare.add_argument("campaign_id")
    draft_prepare.add_argument("run_id")
    for option in ("expected-review-sha256","proposal-sha256","expected-lineage-sha256","expected-compatibility-sha256"):
        draft_prepare.add_argument("--"+option,required=True)
    draft_prepare.add_argument("--trim-start-ms",type=int,required=True)
    draft_prepare.add_argument("--trim-end-ms",type=int,required=True)
    draft_prepare.add_argument("--mode",choices=("segments","words","emphasis"),default="segments")
    draft_prepare.add_argument("--min-ms",type=int,default=15000)
    draft_prepare.add_argument("--target-ms",type=int,default=30000)
    draft_prepare.add_argument("--max-ms",type=int,default=60000)
    draft_prepare.add_argument("--limit",type=int,default=5)
    draft_save=commands.add_parser("long-transcription-draft-save",help="Explicitly save a canonical advisory recipe")
    draft_save.add_argument("campaign_id")
    draft_save.add_argument("--recipe-json",required=True)
    draft_save.add_argument("--expected-draft-sha256",required=True)
    draft_save.add_argument("--confirm-advisory-draft-save",action="store_true",required=True)
    draft_history=commands.add_parser("long-transcription-draft-history",help="Read-only saved advisory draft history")
    draft_history.add_argument("campaign_id")
    draft_history.add_argument("lineage_sha256")
    draft_history.add_argument("--page",type=int,default=0)
    draft_lookup=commands.add_parser("long-transcription-draft-lookup",help="Read-only exact advisory draft lookup")
    draft_replay=commands.add_parser("long-transcription-draft-replay",help="Read-only exact advisory draft replay")
    for draft_read in (draft_lookup,draft_replay):
        draft_read.add_argument("campaign_id")
        draft_read.add_argument("lineage_sha256")
        draft_read.add_argument("draft_sha256")
    caption_page=commands.add_parser("long-transcription-caption-page",help="Explicit read-only saved-draft caption text page")
    caption_correction=commands.add_parser("long-transcription-caption-correction-preview",help="Read-only text correction preview from bounded UTF-8 JSON stdin")
    for caption_read in (caption_page,caption_correction):
        caption_read.add_argument("campaign_id")
        caption_read.add_argument("lineage_sha256")
        caption_read.add_argument("draft_sha256")
    caption_page.add_argument("--page",type=int,default=0)
    caption_page.add_argument("--expected-base-sha256")
    revision_prepare=commands.add_parser("long-transcription-caption-revision-prepare",
        help="Prepare exact private caption revision from bounded UTF-8 JSON stdin; no save")
    revision_save=commands.add_parser("long-transcription-caption-revision-save",
        help="Explicitly save correction text in the local unencrypted database and its backups")
    revision_history=commands.add_parser("long-transcription-caption-revision-history",
        help="Read-only metadata history, never caption text")
    revision_lookup=commands.add_parser("long-transcription-caption-revision-lookup",
        help="Read-only exact stored revision metadata")
    revision_replay=commands.add_parser("long-transcription-caption-revision-replay",
        help="Explicit read-only saved correction page with current eligibility")
    for revision_command in (revision_prepare,revision_save,revision_history,revision_lookup,revision_replay):
        revision_command.add_argument("campaign_id")
        revision_command.add_argument("lineage_sha256")
        revision_command.add_argument("draft_sha256")
    for revision_write in (revision_prepare,revision_save):
        revision_write.add_argument("--expected-revision-sha256",required=True)
    revision_save.add_argument("--expected-record-sha256",required=True)
    revision_save.add_argument("--expected-generation",required=True,help="Generation from exact preparation; never refresh automatically")
    revision_save.add_argument("--confirm-private-caption-storage",action="store_true",required=True,
        help="Confirm replacement text will be stored unencrypted locally and included in database backups")
    for revision_read in (revision_lookup,revision_replay):
        revision_read.add_argument("record_sha256")
    for revision_page in (revision_history,revision_replay):
        revision_page.add_argument("--page",type=int,default=0)
    revision_replay.add_argument("--expected-base-sha256",required=True)
    revision_replay.add_argument("--expected-revision-sha256",required=True)
    removal_preview=commands.add_parser("long-transcription-caption-removal-preview",
        help="Review one exact saved caption revision for logical removal; read-only")
    removal_confirmed=commands.add_parser("long-transcription-caption-removal-confirmed",
        help="Remove one confirmed local revision; backups and other copies may retain text")
    removal_receipt=commands.add_parser("long-transcription-caption-removal-receipt",
        help="Look up one exact historical removal marker; no current absence or erasure proof")
    for removal_command in (removal_preview,removal_confirmed):
        removal_command.add_argument("campaign_id")
        removal_command.add_argument("lineage_sha256")
        removal_command.add_argument("draft_sha256")
        removal_command.add_argument("record_sha256")
    for removal_identity in (removal_confirmed,removal_receipt):
        removal_identity.add_argument("--expected-generation",required=True)
        removal_identity.add_argument("--expected-selection-sha256",required=True)
    removal_confirmed.add_argument("--confirm-logical-removal",action="store_true",required=True,
        help="Confirm removal of exactly one active database row; backups, WAL, snapshots and freed pages may retain text; outstanding save confirmations become stale")
    conversion_review=commands.add_parser("long-transcription-conversion-review",
        help="Review exact advisory edit and caption selection; no production conversion or authorization")
    conversion_review.add_argument("campaign_id")
    conversion_review.add_argument("lineage_sha256")
    conversion_review.add_argument("draft_sha256")
    caption_selection=conversion_review.add_mutually_exclusive_group(required=True)
    caption_selection.add_argument("--original-captions",action="store_true",
        help="Explicitly select unchanged original captions")
    caption_selection.add_argument("--record-sha256",help="Select one exact saved caption correction record")
    conversion_review.add_argument("--expected-base-sha256",required=True)
    conversion_review.add_argument("--expected-revision-sha256",required=True)
    conversion_review.add_argument("--expected-review-sha256",help="Compare against an earlier exact conversion review")
    candidates = commands.add_parser("candidates-list")
    candidates.add_argument("campaign_id")
    for action in ("candidates-approve","candidates-reject"):
        review = commands.add_parser(action)
        review.add_argument("campaign_id")
        review.add_argument("candidate_id")
        if action=="candidates-approve":
            review.add_argument("--confirm-reviewed",action="store_true",required=True)
    render = commands.add_parser("clip-render", help="Render an approved local clip to a new MP4")
    render.add_argument("campaign_id")
    render.add_argument("candidate_id")
    render.add_argument("destination",type=Path)
    render.add_argument("--ffmpeg",type=Path,required=True)
    render.add_argument("--ffprobe",type=Path,required=True)
    render.add_argument("--profile",choices=tuple(PROFILES),default=SOURCE)
    render.add_argument("--allow-cpu-fallback",action="store_true")
    render.add_argument("--crop-plan-id")
    render.add_argument("--caption-revision",type=int)
    render.add_argument("--caption-revision-sha256")
    audio=commands.add_parser("audio-analyze")
    audio.add_argument("campaign_id")
    audio.add_argument("candidate_id")
    audio.add_argument("--ffmpeg",type=Path,required=True)
    audio.add_argument("--ffprobe",type=Path,required=True)
    audio.add_argument("--gaming",action="store_true",default=None)
    audio.add_argument("--idle-confirmed",action="store_true",default=None)
    hardware = commands.add_parser("hardware-check",help="Inspect trusted local FFmpeg encoders")
    hardware.add_argument("--ffmpeg",type=Path,required=True)
    hardware.add_argument("--test-gpu",action="store_true")
    library = commands.add_parser("clips-list",help="List local rendering history")
    library.add_argument("campaign_id")
    library.add_argument("--limit",type=int,default=100)
    verify = commands.add_parser("clips-verify",help="Check exported file and current local eligibility")
    verify.add_argument("campaign_id")
    verify.add_argument("clip_id")
    qc=commands.add_parser("clips-quality")
    qc.add_argument("campaign_id")
    qc.add_argument("clip_id")
    qc.add_argument("--ffmpeg",type=Path,required=True)
    qc.add_argument("--ffprobe",type=Path,required=True)
    qc.add_argument("--gaming",action="store_true",default=None)
    qc.add_argument("--idle-confirmed",action="store_true",default=None)
    detail=commands.add_parser("clips-detail")
    detail.add_argument("campaign_id")
    detail.add_argument("clip_id")
    lineage=commands.add_parser("clips-lineage")
    lineage.add_argument("campaign_id")
    lineage.add_argument("candidate_id")
    lineage.add_argument("--page",type=int,default=0)
    summary=commands.add_parser("clips-integrity-summary")
    summary.add_argument("campaign_id")
    summary.add_argument("clip_ids",nargs="+")
    rerender=commands.add_parser("clips-rerender")
    rerender.add_argument("campaign_id")
    rerender.add_argument("clip_id")
    rerender.add_argument("destination",type=Path)
    rerender.add_argument("--revision",required=True)
    rerender.add_argument("--confirm",action="store_true",required=True)
    rerender.add_argument("--profile",choices=tuple(PROFILES))
    rerender.add_argument("--crop-plan-id")
    rerender.add_argument("--caption-revision",type=int)
    rerender.add_argument("--caption-revision-sha256")
    rerender.add_argument("--allow-cpu-fallback",action="store_true")
    editor=commands.add_parser("caption-editor-open")
    editor.add_argument("campaign_id")
    editor.add_argument("candidate_id")
    editor.add_argument("--mode",choices=("segments","words"),default="segments")
    cs=commands.add_parser("caption-editor-save")
    cs.add_argument("campaign_id")
    cs.add_argument("candidate_id")
    cs.add_argument("--mode",choices=("segments","words"),required=True)
    cs.add_argument("--revision",type=int,required=True)
    cs.add_argument("--base-sha256",required=True)
    cs.add_argument("--cues-json",required=True)
    ca=commands.add_parser("caption-editor-approve")
    ca.add_argument("campaign_id")
    ca.add_argument("candidate_id")
    ca.add_argument("--revision",type=int,required=True)
    ca.add_argument("--sha256",required=True)
    ca.add_argument("--confirm",action="store_true",required=True)
    captions = commands.add_parser("captions-export",help="Export local SRT for a verified rendered clip")
    captions.add_argument("campaign_id")
    captions.add_argument("clip_id")
    captions.add_argument("destination",type=Path)
    captions.add_argument("--mode",choices=("segments","words"),default="segments")
    recovery = commands.add_parser("clips-reconcile",help="Explicitly reconcile an expired prepared export")
    recovery.add_argument("campaign_id")
    recovery.add_argument("clip_id")
    recovery.add_argument("decision",choices=("adopt","abandon"))
    recovery.add_argument("--confirm-no-active-render",action="store_true",required=True)
    crop = commands.add_parser("crop-preview",help="Preview subject-aware crop from an approved candidate")
    crop.add_argument("campaign_id")
    crop.add_argument("candidate_id")
    crop.add_argument("--ffmpeg",type=Path,required=True)
    crop.add_argument("--ffprobe",type=Path,required=True)
    crop.add_argument("--cascade",type=Path,required=True)
    crop.add_argument("--interval-ms",type=int,default=2000)
    crop.add_argument("--persist",action="store_true")
    crop_list=commands.add_parser("crop-plans-list")
    crop_list.add_argument("campaign_id")
    crop_list.add_argument("candidate_id")
    crop_list.add_argument("--include-invalid",action="store_true")
    cp=commands.add_parser("crop-workflow-policy")
    cp.add_argument("campaign_id")
    cc=commands.add_parser("crop-workflow-configure")
    cc.add_argument("campaign_id")
    cc.add_argument("state",choices=("enabled","disabled"))
    cc.add_argument("--model-sha256")
    cc.add_argument("--interval-ms",type=int,default=2000)
    ct=commands.add_parser("crop-workflow-tick")
    ct.add_argument("campaign_id")
    ce=commands.add_parser("crop-task-enqueue")
    ce.add_argument("campaign_id")
    ce.add_argument("candidate_id")
    ce.add_argument("--model-sha256",required=True)
    ce.add_argument("--interval-ms",type=int,default=2000)
    cl=commands.add_parser("crop-tasks-list")
    cl.add_argument("campaign_id")
    cw=commands.add_parser("crop-task-work")
    cw.add_argument("campaign_id")
    cw.add_argument("task_id")
    for name in ("ffmpeg","ffprobe","cascade"):
        cw.add_argument("--"+name,type=Path,required=True)
    cx=commands.add_parser("crop-task-change")
    cx.add_argument("campaign_id")
    cx.add_argument("task_id")
    cx.add_argument("action",choices=("cancel","retry","recover-stopped"))
    cx.add_argument("--confirm-stopped",action="store_true")
    for command in (ct,cw):
        command.add_argument("--gaming",action="store_true",default=None)
        command.add_argument("--idle-confirmed",action="store_true",default=None)
    for command in (inspect,transcribe,render,crop):
        command.add_argument("--nvidia-smi",type=Path)
        command.add_argument("--gaming",action="store_true",default=None)
        command.add_argument("--idle-confirmed",action="store_true",default=None)
    commands.add_parser("media-slots-list")
    clear = commands.add_parser("media-slots-clear")
    clear.add_argument("slot_id")
    clear.add_argument("--confirm-stopped",action="store_true",required=True)
    tq=commands.add_parser("media-enqueue-transcribe")
    tq.add_argument("campaign_id")
    tq.add_argument("path",type=Path)
    tq.add_argument("--seconds",type=int,default=600)
    tq.add_argument("--device",choices=("cpu","cuda"),default="cpu")
    tq.add_argument("--priority",type=int,default=50)
    rq=commands.add_parser("media-enqueue-render")
    rq.add_argument("campaign_id")
    rq.add_argument("candidate_id")
    rq.add_argument("destination",type=Path)
    rq.add_argument("--profile",choices=tuple(PROFILES),default=SOURCE)
    rq.add_argument("--crop-plan-id")
    rq.add_argument("--caption-revision",type=int)
    rq.add_argument("--caption-revision-sha256")
    rq.add_argument("--allow-cpu-fallback",action="store_true")
    rq.add_argument("--priority",type=int,default=50)
    tl=commands.add_parser("media-tasks-list")
    tl.add_argument("campaign_id")
    tw=commands.add_parser("media-work-task")
    tw.add_argument("task_id")
    nw=commands.add_parser("media-work-next")
    nw.add_argument("kind",choices=("transcribe","render"))
    nw.add_argument("--device",choices=("cpu","cuda"),default="cpu")
    nw.add_argument("--campaign-id")
    for tw in (tw,nw):
        tw.add_argument("--ffmpeg",type=Path,required=True)
        tw.add_argument("--ffprobe",type=Path)
        tw.add_argument("--model-dir",type=Path)
        tw.add_argument("--model-label")
        tw.add_argument("--compute-type")
        tw.add_argument("--nvidia-smi",type=Path)
        tw.add_argument("--gaming",action="store_true",default=None)
        tw.add_argument("--idle-confirmed",action="store_true",default=None)
    tc=commands.add_parser("media-task-control")
    tc.add_argument("task_id")
    tc.add_argument("action",choices=("cancel","retry","recover-stopped"))
    tc.add_argument("--confirm-stopped",action="store_true")
    rec=commands.add_parser("media-task-reconcile")
    rec.add_argument("task_id")
    rec.add_argument("decision",choices=("complete","abandon"))
    rec.add_argument("--confirm-stopped",action="store_true",required=True)
    wp=commands.add_parser("workflow-policy")
    wp.add_argument("campaign_id")
    ws=commands.add_parser("workflow-configure")
    ws.add_argument("campaign_id")
    ws.add_argument("state",choices=("enabled","disabled"))
    ws.add_argument("--min-ms",type=int,default=15000)
    ws.add_argument("--target-ms",type=int,default=30000)
    ws.add_argument("--max-ms",type=int,default=60000)
    ws.add_argument("--limit",type=int,default=5)
    wr=commands.add_parser("workflow-runs")
    wr.add_argument("campaign_id")
    wt=commands.add_parser("workflow-tick")
    wt.add_argument("campaign_id")
    wt.add_argument("--gaming",action="store_true",default=None)
    wt.add_argument("--idle-confirmed",action="store_true",default=None)
    rp=commands.add_parser("render-workflow-policy")
    rp.add_argument("campaign_id")
    rc=commands.add_parser("render-workflow-configure")
    rc.add_argument("campaign_id")
    rc.add_argument("state",choices=("enabled","disabled"))
    rc.add_argument("--folder",type=Path)
    rc.add_argument("--profile",choices=tuple(PROFILES),default="vertical-crop-outline-h264-aac-v1")
    rc.add_argument("--allow-cpu-fallback",action="store_true")
    rc.add_argument("--use-existing-crop-plan",action="store_true")
    rr=commands.add_parser("render-workflow-runs")
    rr.add_argument("campaign_id")
    rw=commands.add_parser("render-workflow-tick")
    rw.add_argument("campaign_id")
    rw.add_argument("--gaming",action="store_true",default=None)
    rw.add_argument("--idle-confirmed",action="store_true",default=None)
    tp=commands.add_parser("transcription-workflow-policy")
    tp.add_argument("campaign_id")
    tc=commands.add_parser("transcription-workflow-configure")
    tc.add_argument("campaign_id")
    tc.add_argument("state",choices=("enabled","disabled"))
    tc.add_argument("--seconds",type=int,default=600)
    tc.add_argument("--device",choices=("cpu","cuda"),default="cpu")
    tr=commands.add_parser("transcription-workflow-runs")
    tr.add_argument("campaign_id")
    tt=commands.add_parser("transcription-workflow-tick")
    tt.add_argument("campaign_id")
    tt.add_argument("--gaming",action="store_true",default=None)
    tt.add_argument("--idle-confirmed",action="store_true",default=None)
    sp=commands.add_parser("scheduler-schedule-preview")
    sp.add_argument("campaign_id")
    sp.add_argument("--at-utc",type=int)
    ss=commands.add_parser("scheduler-schedule-configure")
    ss.add_argument("campaign_id")
    ss.add_argument("--revision",type=int,required=True)
    ss.add_argument("--config-json",required=True)
    ss.add_argument("--confirm",action="store_true",required=True)
    commands.add_parser("scheduler-status")
    sc=commands.add_parser("scheduler-control")
    sc.add_argument("action",choices=("start","stop","recover"))
    sc.add_argument("--revision",type=int,required=True)
    sc.add_argument("--confirm",action="store_true",required=True)
    st=commands.add_parser("scheduler-tick")
    st.add_argument("--gaming",action="store_true",default=None)
    st.add_argument("--idle-confirmed",action="store_true",default=None)
    ap=commands.add_parser("automation-progress")
    ap.add_argument("campaign_id")
    at=commands.add_parser("automation-tick")
    at.add_argument("campaign_id")
    at.add_argument("--work",choices=("transcribe","render","crop"))
    at.add_argument("--cascade",type=Path)
    at.add_argument("--device",choices=("cpu","cuda"),default="cpu")
    at.add_argument("--ffmpeg",type=Path)
    at.add_argument("--ffprobe",type=Path)
    at.add_argument("--model-dir",type=Path)
    at.add_argument("--model-label")
    at.add_argument("--compute-type")
    at.add_argument("--nvidia-smi",type=Path)
    at.add_argument("--gaming",action="store_true",default=None)
    at.add_argument("--idle-confirmed",action="store_true",default=None)
    dt=commands.add_parser("desktop-tasks")
    dt.add_argument("--page",type=int,default=0)
    dt.add_argument("--kind",choices=("all","transcribe","render"),default="all")
    dt.add_argument("--state",choices=("all","queued","running","completed","failed","review_required","cancelled"),default="all")
    dt.add_argument("--search",default="")
    ctl=commands.add_parser("desktop-task-control")
    ctl.add_argument("id")
    ctl.add_argument("action",choices=("cancel","retry"))
    ctl.add_argument("attempts",type=int)
    library=commands.add_parser("desktop-library")
    library.add_argument("view",choices=("sources","candidates","exports"))
    library.add_argument("--page",type=int,default=0)
    library.add_argument("--state",default="all")
    library.add_argument("--search",default="")
    preview=commands.add_parser("desktop-library-preview")
    preview.add_argument("campaign_id")
    preview.add_argument("candidate_id")
    review=commands.add_parser("desktop-library-review")
    review.add_argument("campaign_id")
    review.add_argument("candidate_id")
    review.add_argument("decision",choices=("approved","rejected"))
    review.add_argument("revision")
    review.add_argument("--confirm-reviewed",action="store_true",required=True)
    verify=commands.add_parser("desktop-library-verify")
    verify.add_argument("campaign_id")
    verify.add_argument("clip_id")
    for action in ("desktop-permission-detail","desktop-permission-check"):
        p=commands.add_parser(action)
        p.add_argument("campaign_id")
        p.add_argument("source_id")
    commands.add_parser("desktop-permission-change")
    folders=commands.add_parser("desktop-discovery-folders")
    folders.add_argument("campaign_id")
    folders.add_argument("--page",type=int,default=0)
    fd=commands.add_parser("desktop-discovery-detail")
    fd.add_argument("campaign_id")
    fd.add_argument("source_id")
    commands.add_parser("desktop-discovery-save")
    dh=commands.add_parser("desktop-discovery-history")
    dh.add_argument("campaign_id")
    dh.add_argument("source_id")
    ds=commands.add_parser("desktop-discovery-scan")
    ds.add_argument("campaign_id")
    ds.add_argument("source_id")
    ds.add_argument("revision")
    ds.add_argument("--confirm-scan",action="store_true",required=True)
    ds.add_argument("--gaming",action="store_true",default=None)
    ds.add_argument("--idle-confirmed",action="store_true",default=None)
    dj=commands.add_parser("desktop-discovery-jobs")
    dj.add_argument("--page",type=int,default=0)
    dj.add_argument("--state",choices=("all","queued","running","completed","failed","cancelled"),default="all")
    dj.add_argument("--search",default="")
    dcj=commands.add_parser("desktop-discovery-cancel")
    dcj.add_argument("campaign_id")
    dcj.add_argument("job_id")
    dcj.add_argument("revision")
    dcj.add_argument("--confirm-cancel",action="store_true",required=True)
    audit=commands.add_parser("desktop-library-audit")
    audit.add_argument("campaign_id")
    audit.add_argument("--page",type=int,default=0)
    audit.add_argument("--sort",choices=("path","size","modified"),default="path")
    audit.add_argument("--search",default="")
    pw=commands.add_parser("permission-warnings")
    pw.add_argument("campaign_id")
    pw.add_argument("--days",type=int,default=30)
    ri=commands.add_parser("permission-revocation-impact")
    ri.add_argument("campaign_id")
    ri.add_argument("source_id")
    mf=commands.add_parser("permission-export-manifest")
    mf.add_argument("campaign_id")
    mf.add_argument("clip_id")
    ir=commands.add_parser("media-inspection-run")
    ir.add_argument("campaign_id")
    ir.add_argument("source_id")
    ir.add_argument("--ffprobe",type=Path,required=True)
    ir.add_argument("--confirm-inspect",action="store_true",required=True)
    ir.add_argument("--gaming",action="store_true",default=None)
    ir.add_argument("--idle-confirmed",action="store_true",default=None)
    ih=commands.add_parser("media-inspection-history")
    ih.add_argument("campaign_id")
    ih.add_argument("source_id")
    ih.add_argument("--page",type=int,default=0)
    observations=commands.add_parser("long-transcription-observations",
        help="Read-only recorded execution observation inventory; no native attestation")
    observations.add_argument("campaign_id")
    observations.add_argument("run_id")
    observations.add_argument("--expected-inventory-sha256")
    le=commands.add_parser("long-transcription-evidence",help="Read-only recorded experimental attempt evidence")
    le.add_argument("campaign_id")
    le.add_argument("run_id")
    lep=commands.add_parser("long-transcription-evidence-page",help="Bounded read-only attempt evidence page")
    lep.add_argument("campaign_id")
    lep.add_argument("run_id")
    lep.add_argument("--page",type=int,default=0)
    lep.add_argument("--expected-evidence-sha256",help="Legacy attempt-row-only continuation check")
    lep.add_argument("--expected-snapshot-sha256",help="Fence recorded attempt and window metadata")
    lh=commands.add_parser("long-transcription-list",help="Read-only recorded long transcription run history")
    lh.add_argument("campaign_id")
    lh.add_argument("--page",type=int,default=0)
    lr=commands.add_parser("long-transcription-runtime-review",help="Review trusted executable bytes and installed package metadata; no inference")
    lr.add_argument("--ffmpeg",type=Path,required=True)
    lr.add_argument("--ffprobe",type=Path,required=True)
    lr.add_argument("--confirm-review",action="store_true",required=True)
    lr.add_argument("--expected-review-sha256")
    lp=commands.add_parser("long-transcription-preflight",help="Explicit registered-model and source probe review; no inference")
    lp.add_argument("campaign_id")
    lp.add_argument("run_id")
    lp.add_argument("--ffprobe",type=Path,required=True)
    lp.add_argument("--confirm-probe",action="store_true",required=True)
    lp.add_argument("--ffmpeg",type=Path,help="Optional trusted decoder for one selected window")
    lp.add_argument("--window-index",type=int,help="Require --ffmpeg and decode only this window")
    lp.add_argument("--expected-review-sha256",help="Recheck reviewed executable bytes and package metadata before/after probe")
    lp.add_argument("--gaming",action="store_true",default=None)
    lp.add_argument("--idle-confirmed",action="store_true",default=None)
    lw=commands.add_parser("long-transcription-work-window",help="Experimental explicitly confirmed local inference of one window")
    lw.add_argument("campaign_id")
    lw.add_argument("run_id")
    lw.add_argument("index",type=int)
    lw.add_argument("--expected-attempts",type=int,required=True)
    lw.add_argument("--config-sha256",required=True)
    lw.add_argument("--expected-review-sha256",required=True)
    lw.add_argument("--ffmpeg",type=Path,required=True)
    lw.add_argument("--ffprobe",type=Path,required=True)
    lw.add_argument("--ram-mib",type=int,required=True)
    lw.add_argument("--vram-mib",type=int,required=True)
    lw.add_argument("--nvidia-smi",type=Path)
    lw.add_argument("--gaming",action="store_true",default=None)
    lw.add_argument("--idle-confirmed",action="store_true",default=None)
    lw.add_argument("--confirm-experimental-work",action="store_true",required=True)
    ls=commands.add_parser("long-transcription-status")
    ls.add_argument("campaign_id")
    ls.add_argument("run_id")
    lc=commands.add_parser("long-transcription-create",help="Queue a confirmed plan using a registered model; no inference")
    lc.add_argument("campaign_id")
    lc.add_argument("source_id")
    lc.add_argument("--total-ms",type=int,required=True)
    lc.add_argument("--core-ms",type=int,default=300000)
    lc.add_argument("--context-ms",type=int,default=2000)
    lc.add_argument("--config-sha256",required=True)
    lc.add_argument("--confirm-plan",action="store_true",required=True)
    for name,flag in (("retry","--confirm-retry"),("recover-stopped","--confirm-stopped")):
        control=commands.add_parser("long-transcription-"+name)
        control.add_argument("campaign_id")
        control.add_argument("run_id")
        control.add_argument("index",type=int)
        control.add_argument("--expected-attempts",type=int,required=True)
        control.add_argument(flag,dest="confirmed",action="store_true",required=True)
    ml=commands.add_parser("models-list")
    ml.add_argument("--page",type=int,default=0)
    mr=commands.add_parser("models-register")
    mr.add_argument("directory",type=Path)
    mr.add_argument("label")
    mr.add_argument("--confirm-trusted",action="store_true",required=True)
    mv=commands.add_parser("models-verify")
    mv.add_argument("model_id")
    mp=commands.add_parser("models-preference")
    mp.add_argument("campaign_id")
    ms=commands.add_parser("models-set-preference")
    ms.add_argument("campaign_id")
    ms.add_argument("model_id")
    ms.add_argument("--device",choices=("cpu","cuda"),default="cpu")
    ms.add_argument("--compute-type",choices=("int8","float32","float16","int8_float16"),default="int8")
    ms.add_argument("--cpu-threads",type=int,default=4)
    ms.add_argument("--language")
    ms.add_argument("--beam-size",type=int,default=5)
    ms.add_argument("--confirm-preference",action="store_true",required=True)
    tc=commands.add_parser("transcription-cache-report")
    tc.add_argument("campaign_id")
    tc.add_argument("--before",type=int)
    quality=commands.add_parser("transcript-quality")
    quality.add_argument("campaign_id")
    quality.add_argument("transcript_id")
    lq=commands.add_parser("long-transcription-quality")
    lq.add_argument("campaign_id")
    lq.add_argument("run_id")
    args = parser.parse_args(argv)
    def diagnostic(event,**counts):
        activity.emit_local(args.data_dir,event,persist=args.command not in ("mock-accounts","activity-list","activity-export","status","desktop-status","backup","restore","backup-preview","restore-preview","backup-confirmed","restore-confirmed","desktop-backup-preview","database-health","database-query-plans","database-retention-preview","setup-diagnostics","long-transcription-list","long-transcription-evidence","long-transcription-evidence-page","long-transcription-observations","long-transcription-highlights","long-transcription-proposal-preflight","long-transcription-clip-lineage","long-transcription-lineage-save","long-transcription-lineage-history","long-transcription-lineage-lookup","long-transcription-caption-compatibility","long-transcription-draft-prepare","long-transcription-draft-save","long-transcription-draft-history","long-transcription-draft-lookup","long-transcription-draft-replay","long-transcription-caption-page","long-transcription-caption-correction-preview","long-transcription-caption-revision-prepare","long-transcription-caption-revision-save","long-transcription-caption-revision-history","long-transcription-caption-revision-lookup","long-transcription-caption-revision-replay","long-transcription-caption-removal-preview","long-transcription-caption-removal-confirmed","long-transcription-caption-removal-receipt","long-transcription-conversion-review","long-transcription-runtime-review","long-transcription-readiness","timeline-render-preflight","composition-preflight","export-quality-review","scheduler-readiness","queue-inspection","metadata-draft-review","mock-calendar-review","desktop-cost-report","desktop-maintenance-review","desktop-schedule-review","desktop-clip-review","desktop-draft-inventory","desktop-draft-review","mock-drafts","mock-draft-preview","mock-calendar","mock-attempt-status","mock-export-presets","mock-adapter-capabilities","mock-export-compatibility","desktop-export-compatibility","desktop-draft-create","desktop-export-inventory","desktop-draft-recovery","desktop-slot-reservation","desktop-slot-recovery","desktop-attempt-detail","desktop-metadata-editor","desktop-metadata-recovery","desktop-journal-recovery","desktop-subtitle-editor","desktop-translation-recovery","desktop-subtitle-sidecar","desktop-subtitle-export","desktop-subtitle-recovery","desktop-learning-inventory","desktop-learning-proposal","desktop-learning-change","desktop-learning-recovery","desktop-transcript-quality","desktop-transcript-inventory","desktop-metadata-import","desktop-metadata-import-recovery","desktop-metadata-library","desktop-timeline-editor","desktop-timeline-recovery","desktop-caption-editor","desktop-caption-recovery","desktop-branding-inventory","desktop-branding-editor","desktop-branding-recovery"),**counts)
    try:
        if args.command=="desktop-branding-recovery":
            raw=read_bounded_json(sys.stdin.buffer,desktop_branding_recovery.MAX_INPUT)
            print(json.dumps(desktop_branding_recovery.report(args.data_dir,raw)))
            return 0
        if args.command=="desktop-branding-editor":
            raw=read_bounded_json(sys.stdin.buffer,desktop_branding_editor.MAX_INPUT)
            print(json.dumps(desktop_branding_editor.report(args.data_dir,raw)))
            return 0
        if args.command=="desktop-branding-inventory":
            raw=read_bounded_json(sys.stdin.buffer,desktop_branding_inventory.MAX_INPUT)
            print(json.dumps(desktop_branding_inventory.report(args.data_dir,raw)))
            return 0
        if args.command=="desktop-caption-recovery":
            raw=read_bounded_json(sys.stdin.buffer,desktop_caption_recovery.MAX_INPUT)
            print(json.dumps(desktop_caption_recovery.report(args.data_dir,raw)))
            return 0
        if args.command=="desktop-caption-editor":
            raw=read_bounded_json(sys.stdin.buffer,desktop_caption_editor.MAX_INPUT)
            print(json.dumps(desktop_caption_editor.report(args.data_dir,raw)))
            return 0
        if args.command=="desktop-timeline-recovery":
            raw=read_bounded_json(sys.stdin.buffer,desktop_timeline_recovery.MAX_INPUT)
            print(json.dumps(desktop_timeline_recovery.report(args.data_dir,raw)))
            return 0
        if args.command=="desktop-timeline-editor":
            raw=read_bounded_json(sys.stdin.buffer,desktop_timeline_editor.MAX_INPUT)
            print(json.dumps(desktop_timeline_editor.report(args.data_dir,raw)))
            return 0
        if args.command=="desktop-metadata-library":
            raw=read_bounded_json(sys.stdin.buffer,desktop_metadata_library.MAX_INPUT)
            print(json.dumps(desktop_metadata_library.report(args.data_dir,raw)))
            return 0
        if args.command=="desktop-metadata-import-recovery":
            raw=read_bounded_json(sys.stdin.buffer,desktop_metadata_import_recovery.MAX_INPUT)
            print(json.dumps(desktop_metadata_import_recovery.report(args.data_dir,raw)))
            return 0
        if args.command=="desktop-metadata-import":
            raw=read_bounded_json(sys.stdin.buffer,desktop_metadata_import.MAX_INPUT)
            print(json.dumps(desktop_metadata_import.report(args.data_dir,raw)))
            return 0
        if args.command=="desktop-transcript-inventory":
            raw=read_bounded_json(sys.stdin.buffer,desktop_transcript_inventory.MAX_INPUT)
            print(json.dumps(desktop_transcript_inventory.report(args.data_dir,raw)))
            return 0
        if args.command=="desktop-transcript-quality":
            raw=read_bounded_json(sys.stdin.buffer,desktop_transcript_quality.MAX_INPUT)
            print(json.dumps(desktop_transcript_quality.report(args.data_dir,raw)))
            return 0
        if args.command=="desktop-learning-recovery":
            raw=read_bounded_json(sys.stdin.buffer,desktop_learning_recovery.MAX_INPUT)
            print(json.dumps(desktop_learning_recovery.report(args.data_dir,raw)))
            return 0
        if args.command=="desktop-learning-change":
            raw=read_bounded_json(sys.stdin.buffer,desktop_learning_change.MAX_INPUT)
            print(json.dumps(desktop_learning_change.report(args.data_dir,raw)))
            return 0
        if args.command=="desktop-learning-proposal":
            raw=read_bounded_json(sys.stdin.buffer,desktop_learning_proposal.MAX_INPUT)
            print(json.dumps(desktop_learning_proposal.report(args.data_dir,raw)))
            return 0
        if args.command=="desktop-learning-inventory":
            raw=read_bounded_json(sys.stdin.buffer,desktop_learning_inventory.MAX_INPUT)
            print(json.dumps(desktop_learning_inventory.report(args.data_dir,raw)))
            return 0
        if args.command=="desktop-subtitle-recovery":
            raw=read_bounded_json(sys.stdin.buffer,desktop_subtitle_recovery.MAX_INPUT)
            print(json.dumps(desktop_subtitle_recovery.report(args.data_dir,raw)))
            return 0
        if args.command=="desktop-subtitle-export":
            raw=read_bounded_json(sys.stdin.buffer,desktop_subtitle_export.MAX_INPUT)
            print(json.dumps(desktop_subtitle_export.report(args.data_dir,raw)))
            return 0
        if args.command=="desktop-subtitle-sidecar":
            raw=read_bounded_json(sys.stdin.buffer,desktop_subtitle_sidecar.MAX_INPUT)
            print(json.dumps(desktop_subtitle_sidecar.report(args.data_dir,raw)))
            return 0
        if args.command=="desktop-translation-recovery":
            raw=read_bounded_json(sys.stdin.buffer,desktop_translation_recovery.MAX_INPUT)
            print(json.dumps(desktop_translation_recovery.report(args.data_dir,raw)))
            return 0
        if args.command=="desktop-subtitle-editor":
            raw=read_bounded_json(sys.stdin.buffer,desktop_subtitle_editor.MAX_INPUT)
            print(json.dumps(desktop_write_admission.report(args.data_dir,"subtitle",raw)))
            return 0
        if args.command=="desktop-journal-recovery":
            raw=read_bounded_json(sys.stdin.buffer,desktop_journal_recovery.MAX_INPUT)
            print(json.dumps(desktop_journal_recovery.report(args.data_dir,raw)))
            return 0
        if args.command=="desktop-metadata-recovery":
            raw=read_bounded_json(sys.stdin.buffer,desktop_metadata_recovery.MAX_INPUT)
            print(json.dumps(desktop_metadata_recovery.report(args.data_dir,raw)))
            return 0
        if args.command=="desktop-metadata-editor":
            raw=read_bounded_json(sys.stdin.buffer,desktop_metadata_editor.MAX_INPUT)
            print(json.dumps(desktop_write_admission.report(args.data_dir,"metadata",raw)))
            return 0
        if args.command=="desktop-attempt-detail":
            raw=read_bounded_json(sys.stdin.buffer,desktop_attempt_detail.MAX_INPUT)
            print(json.dumps(desktop_attempt_detail.report(args.data_dir,raw)))
            return 0
        if args.command=="desktop-slot-recovery":
            raw=read_bounded_json(sys.stdin.buffer,desktop_slot_recovery.MAX_INPUT)
            print(json.dumps(desktop_slot_recovery.report(args.data_dir,raw)))
            return 0
        if args.command=="desktop-slot-reservation":
            raw=read_bounded_json(sys.stdin.buffer,desktop_slot_reservation.MAX_INPUT)
            print(json.dumps(desktop_slot_reservation.report(args.data_dir,raw)))
            return 0
        if args.command=="desktop-draft-recovery":
            raw=read_bounded_json(sys.stdin.buffer,desktop_draft_recovery.MAX_INPUT)
            print(json.dumps(desktop_draft_recovery.report(args.data_dir,raw)))
            return 0
        if args.command=="desktop-export-inventory":
            raw=read_bounded_json(sys.stdin.buffer,desktop_export_inventory.MAX_INPUT)
            print(json.dumps(desktop_export_inventory.report(args.data_dir,raw)))
            return 0
        if args.command=="desktop-draft-create":
            raw=read_bounded_json(sys.stdin.buffer,desktop_draft_create.MAX_INPUT)
            print(json.dumps(desktop_draft_create.report(args.data_dir,raw)))
            return 0
        if args.command=="desktop-export-compatibility":
            raw=read_bounded_json(sys.stdin.buffer,desktop_export_compatibility.MAX_INPUT)
            print(json.dumps(desktop_export_compatibility.report(args.data_dir,raw)))
            return 0
        if args.command in ("mock-export-presets","mock-adapter-capabilities"):
            result=export_presets.inventory() if args.command=="mock-export-presets" else offline_adapters.capabilities()
            diagnostic("settings.completed")
            print(json.dumps(result))
            return 0
        if args.command in ("mock-drafts","mock-draft-preview","mock-calendar","mock-attempt-status","mock-accounts","mock-export-compatibility"):
            with publication_inspection.database(args.data_dir) as conn:
                if args.command=="mock-drafts":
                    result=publication_drafts.list_drafts(conn,args.campaign_id)
                elif args.command=="mock-draft-preview":
                    result=publication_drafts.preview(conn,args.campaign_id,args.draft_id)
                elif args.command=="mock-calendar":
                    result=mock_publication_schedule.calendar(conn,args.campaign_id,after=args.after)
                elif args.command=="mock-attempt-status":
                    result=mock_publication_attempts.status(conn,args.campaign_id,args.draft_id)
                elif args.command=="mock-accounts":
                    result=mock_accounts.snapshot(conn)
                else:
                    result=export_presets.report(conn,args.campaign_id,args.draft_id,preset_json=args.preset_json,
                        cover_path=args.cover,cover_confirmed=args.cover_confirmed)
            diagnostic("settings.completed")
            print(json.dumps(result))
            return 0
        if args.command == "desktop-draft-review":
            raw=read_bounded_json(sys.stdin.buffer,desktop_draft_review.MAX_INPUT)
            print(json.dumps(desktop_draft_review.report(args.data_dir,raw)))
            return 0
        if args.command == "desktop-draft-inventory":
            raw=read_bounded_json(sys.stdin.buffer,desktop_draft_inventory.MAX_INPUT)
            print(json.dumps(desktop_draft_inventory.report(args.data_dir,raw)))
            return 0
        if args.command == "desktop-clip-review":
            raw=read_bounded_json(sys.stdin.buffer,desktop_clip_review.MAX_INPUT)
            print(json.dumps(desktop_clip_review.report(args.data_dir,raw)))
            return 0
        if args.command == "desktop-schedule-review":
            raw=read_bounded_json(sys.stdin.buffer,desktop_schedule.MAX_INPUT)
            print(json.dumps(desktop_schedule.report(args.data_dir,raw)))
            return 0
        if args.command == "desktop-maintenance-review":
            raw=read_bounded_json(sys.stdin.buffer,desktop_maintenance.MAX_INPUT)
            print(json.dumps(desktop_maintenance.report(args.data_dir,raw)))
            return 0
        if args.command == "desktop-cost-report":
            raw=read_bounded_json(sys.stdin.buffer,desktop_cost.MAX_INPUT)
            print(json.dumps(desktop_cost.report(args.data_dir,raw)))
            return 0
        if args.command == "mock-calendar-review":
            print(json.dumps(calendar_review.report(args.data_dir,args.campaign_id,page=args.page,at_utc=args.at_utc)))
            return 0
        if args.command == "metadata-draft-review":
            print(json.dumps(draft_review.report(args.data_dir,args.campaign_id,args.draft_id,
                draft_sha256=args.draft_sha256,metadata_revision=args.metadata_revision,metadata_sha256=args.metadata_sha256,
                target_language=args.target_language,translation_revision=args.translation_revision,translation_sha256=args.translation_sha256)))
            return 0
        if args.command == "queue-inspection":
            print(json.dumps(queue_inspection.report(args.data_dir,args.campaign_id,page=args.page,
                kind=args.kind,device=args.device)))
            return 0
        if args.command == "scheduler-readiness":
            print(json.dumps(scheduler_readiness.report(args.data_dir,args.campaign_id,at_utc=args.at_utc)))
            return 0
        if args.command == "export-quality-review":
            print(json.dumps(export_review.report(args.data_dir,args.campaign_id,args.clip_id,verify_bytes=args.verify_bytes)))
            return 0
        if args.command == "composition-preflight":
            print(json.dumps(composition_preflight.report(args.data_dir,args.campaign_id,args.candidate_id,
                revision=args.revision,revision_sha256=args.revision_sha256,profile=args.profile,
                caption_revision=args.caption_revision,caption_sha256=args.caption_sha256,
                template_id=args.template_id,template_revision=args.template_revision,template_sha256=args.template_sha256)))
            return 0
        if args.command == "timeline-render-preflight":
            print(json.dumps(timeline_preflight.report(args.data_dir,args.campaign_id,args.candidate_id,
                revision=args.revision,revision_sha256=args.revision_sha256,profile=args.profile)))
            return 0
        if args.command == "long-transcription-evidence-page":
            from .long_attempt_evidence import page_report
            print(json.dumps(page_report(args.data_dir,args.campaign_id,args.run_id,
                page=args.page,expected_evidence_sha256=args.expected_evidence_sha256,
                expected_snapshot_sha256=args.expected_snapshot_sha256)))
            return 0
        if args.command == "long-transcription-observations":
            from .long_execution_reader import report
            print(json.dumps(report(args.data_dir,args.campaign_id,args.run_id,
                expected_inventory_sha256=args.expected_inventory_sha256)))
            return 0
        if args.command == "long-transcription-evidence":
            from .long_attempt_evidence import report
            print(json.dumps(report(args.data_dir,args.campaign_id,args.run_id)))
            return 0
        if args.command == "long-transcription-lineage-save":
            from .long_lineage_history import save_report
            print(json.dumps(save_report(args.data_dir,args.campaign_id,args.run_id,
                confirmed=args.confirm_advisory_save,expected_review_sha256=args.expected_review_sha256,
                proposal_sha256=args.proposal_sha256,expected_lineage_sha256=args.expected_lineage_sha256,
                min_ms=args.min_ms,target_ms=args.target_ms,max_ms=args.max_ms,
                keywords=tuple(args.keyword),limit=args.limit)))
            return 0
        if args.command == "long-transcription-lineage-lookup":
            from .long_lineage_history import lookup_report
            print(json.dumps(lookup_report(args.data_dir,args.campaign_id,args.lineage_sha256)))
            return 0
        if args.command == "long-transcription-lineage-history":
            from .long_lineage_history import history_report
            print(json.dumps(history_report(args.data_dir,args.campaign_id,page=args.page)))
            return 0
        if args.command == "long-transcription-caption-compatibility":
            from .long_caption_compatibility import report
            print(json.dumps(report(args.data_dir,args.campaign_id,args.run_id,
                expected_review_sha256=args.expected_review_sha256,proposal_sha256=args.proposal_sha256,
                expected_lineage_sha256=args.expected_lineage_sha256,trim_start_ms=args.trim_start_ms,
                trim_end_ms=args.trim_end_ms,mode=args.mode,min_ms=args.min_ms,target_ms=args.target_ms,
                max_ms=args.max_ms,keywords=tuple(args.keyword),limit=args.limit,
                expected_compatibility_sha256=args.expected_compatibility_sha256)))
            return 0
        if args.command == "long-transcription-caption-page":
            from .advisory_caption_pages import page_report
            print(json.dumps(page_report(args.data_dir,args.campaign_id,args.lineage_sha256,args.draft_sha256,
                page=args.page,expected_base_sha256=args.expected_base_sha256)))
            return 0
        if args.command == "long-transcription-caption-correction-preview":
            from . import advisory_caption_pages
            raw=read_bounded_json(sys.stdin.buffer,advisory_caption_pages.MAX_INPUT)
            print(json.dumps(advisory_caption_pages.correction_report(args.data_dir,args.campaign_id,
                args.lineage_sha256,args.draft_sha256,raw)))
            return 0
        if args.command in ("long-transcription-caption-revision-prepare","long-transcription-caption-revision-save"):
            from . import advisory_caption_pages,advisory_caption_storage
            raw=read_bounded_json(sys.stdin.buffer,advisory_caption_pages.MAX_INPUT)
            request=advisory_caption_pages.parse_correction_request(raw)
            if request["page"]!=0:
                raise ValueError("Caption revision storage requires page zero envelope")
            options={"expected_base_sha256":request["expected_base_sha256"],
                     "expected_revision_sha256":args.expected_revision_sha256,
                     "replacements":request["replacements"]}
            scope=(args.data_dir,args.campaign_id,args.lineage_sha256,args.draft_sha256)
            if args.command=="long-transcription-caption-revision-prepare":
                result=advisory_caption_storage.prepare_report(*scope,**options)
            else:
                result=advisory_caption_storage.save_report(*scope,**options,
                    expected_record_sha256=args.expected_record_sha256,expected_generation=args.expected_generation,
                    confirmed=args.confirm_private_caption_storage)
            print(json.dumps(result))
            return 0
        if args.command == "long-transcription-caption-revision-history":
            from .advisory_caption_history import history_report
            print(json.dumps(history_report(args.data_dir,args.campaign_id,args.lineage_sha256,
                args.draft_sha256,page=args.page)))
            return 0
        if args.command == "long-transcription-caption-revision-lookup":
            from .advisory_caption_history import lookup_report
            print(json.dumps(lookup_report(args.data_dir,args.campaign_id,args.lineage_sha256,
                args.draft_sha256,args.record_sha256)))
            return 0
        if args.command == "long-transcription-caption-revision-replay":
            from .advisory_caption_recovery import replay_report
            print(json.dumps(replay_report(args.data_dir,args.campaign_id,args.lineage_sha256,
                args.draft_sha256,args.record_sha256,page=args.page,expected_base_sha256=args.expected_base_sha256,
                expected_revision_sha256=args.expected_revision_sha256)))
            return 0
        if args.command == "long-transcription-caption-removal-preview":
            from .advisory_caption_retention import preview_report
            print(json.dumps(preview_report(args.data_dir,args.campaign_id,args.lineage_sha256,
                args.draft_sha256,args.record_sha256)))
            return 0
        if args.command == "long-transcription-caption-removal-confirmed":
            from .advisory_caption_removal import remove_report
            print(json.dumps(remove_report(args.data_dir,args.campaign_id,args.lineage_sha256,
                args.draft_sha256,args.record_sha256,expected_generation=args.expected_generation,
                expected_selection_sha256=args.expected_selection_sha256,confirmed=args.confirm_logical_removal)))
            return 0
        if args.command == "long-transcription-caption-removal-receipt":
            from .advisory_caption_retention import receipt_report
            print(json.dumps(receipt_report(args.data_dir,args.expected_generation,args.expected_selection_sha256)))
            return 0
        if args.command == "long-transcription-conversion-review":
            from .advisory_conversion_review import report
            print(json.dumps(report(args.data_dir,args.campaign_id,args.lineage_sha256,args.draft_sha256,
                record_sha256=args.record_sha256,expected_base_sha256=args.expected_base_sha256,
                expected_revision_sha256=args.expected_revision_sha256,expected_review_sha256=args.expected_review_sha256)))
            return 0
        if args.command == "long-transcription-draft-prepare":
            from .advisory_edit_drafts import prepare_report
            print(json.dumps(prepare_report(args.data_dir,args.campaign_id,args.run_id,
                expected_review_sha256=args.expected_review_sha256,proposal_sha256=args.proposal_sha256,
                expected_lineage_sha256=args.expected_lineage_sha256,expected_compatibility_sha256=args.expected_compatibility_sha256,
                trim_start_ms=args.trim_start_ms,trim_end_ms=args.trim_end_ms,mode=args.mode,
                min_ms=args.min_ms,target_ms=args.target_ms,max_ms=args.max_ms,limit=args.limit)))
            return 0
        if args.command == "long-transcription-draft-save":
            from .advisory_edit_recipe import decode
            from .advisory_edit_drafts import save_report
            recipe=decode(args.recipe_json,args.expected_draft_sha256)
            print(json.dumps(save_report(args.data_dir,args.campaign_id,recipe,
                expected_draft_sha256=args.expected_draft_sha256,confirmed=args.confirm_advisory_draft_save)))
            return 0
        if args.command == "long-transcription-draft-history":
            from .advisory_edit_drafts import history_report
            print(json.dumps(history_report(args.data_dir,args.campaign_id,args.lineage_sha256,page=args.page)))
            return 0
        if args.command == "long-transcription-draft-lookup":
            from .advisory_edit_drafts import lookup_report
            print(json.dumps(lookup_report(args.data_dir,args.campaign_id,args.lineage_sha256,args.draft_sha256)))
            return 0
        if args.command == "long-transcription-draft-replay":
            from .advisory_edit_drafts import replay_report
            print(json.dumps(replay_report(args.data_dir,args.campaign_id,args.lineage_sha256,args.draft_sha256)))
            return 0
        if args.command == "long-transcription-clip-lineage":
            from .long_clip_lineage import report
            print(json.dumps(report(args.data_dir,args.campaign_id,args.run_id,
                expected_review_sha256=args.expected_review_sha256,proposal_sha256=args.proposal_sha256,
                expected_lineage_sha256=args.expected_lineage_sha256,
                min_ms=args.min_ms,target_ms=args.target_ms,max_ms=args.max_ms,
                keywords=tuple(args.keyword),limit=args.limit)))
            return 0
        if args.command == "long-transcription-proposal-preflight":
            from .long_proposal_preflight import report
            print(json.dumps(report(args.data_dir,args.campaign_id,args.run_id,
                expected_review_sha256=args.expected_review_sha256,proposal_sha256=args.proposal_sha256,
                min_ms=args.min_ms,target_ms=args.target_ms,max_ms=args.max_ms,
                keywords=tuple(args.keyword),limit=args.limit)))
            return 0
        if args.command == "long-transcription-highlights":
            from .highlights import long_highlights_report
            print(json.dumps(long_highlights_report(args.data_dir,args.campaign_id,args.run_id,
                min_ms=args.min_ms,max_ms=args.max_ms,target_ms=args.target_ms,
                keywords=tuple(args.keyword),limit=args.limit,expected_review_sha256=args.expected_review_sha256)))
            return 0
        if args.command == "long-transcription-runtime-review":
            from .transcription_runtime_review import review
            print(json.dumps(review(args.ffmpeg,args.ffprobe,confirmed=args.confirm_review,
                                    expected_sha256=args.expected_review_sha256)))
            return 0
        if args.command == "long-transcription-list":
            from .long_run_history import report
            print(json.dumps(report(args.data_dir,args.campaign_id,page=args.page)))
            return 0
        if args.command == "long-transcription-readiness":
            print(json.dumps(long_readiness.report(args.data_dir,args.campaign_id,args.source_id,
                total_ms=args.total_ms,core_ms=args.core_ms,context_ms=args.context_ms,
                ram_bytes=args.ram_bytes,vram_bytes=args.vram_bytes,verify_assets=args.verify_assets)))
            return 0
        if args.command == "setup-diagnostics":
            print(json.dumps(setup_diagnostics.report()))
            return 0
        if args.command == "database-retention-preview":
            result=database_retention.report(args.data_dir,before=args.before_utc)
            print(json.dumps(result))
            return 0 if result["status"]=="complete" else 1
        if args.command == "database-query-plans":
            result=database_plans.report(args.data_dir)
            print(json.dumps(result))
            return 0 if result["status"]=="complete" else 1
        if args.command == "database-health":
            result=database_health.report(args.data_dir)
            print(json.dumps(result))
            return 0 if result["status"]=="checks_passed" else 1
        if args.command == "desktop-backup-preview":
            raw=read_bounded_json(sys.stdin.buffer,desktop_backup.MAX_INPUT)
            print(json.dumps(desktop_backup.request(args.data_dir,raw)))
            return 0
        if args.command == "backup-preview":
            print(json.dumps(backup_preview(args.data_dir,args.destination)))
            return 0
        if args.command == "restore-preview":
            print(json.dumps(restore_preview(args.backup_file,args.new_data_dir)))
            return 0
        if args.command == "backup-confirmed":
            print(json.dumps(backup_confirmed(args.data_dir,args.destination,preview_sha256=args.preview_sha256,
                                              confirmed=args.confirm)))
            return 0
        if args.command == "restore-confirmed":
            print(json.dumps(restore_confirmed(args.backup_file,args.new_data_dir,preview_sha256=args.preview_sha256,
                                               confirmed=args.confirm,trusted_source=args.trust_source)))
            return 0
        if args.command == "backup":
            audit=backup_database(args.data_dir, args.destination)
            diagnostic("backup.completed")
            print(json.dumps({"backup_created": True,"observation_audit":audit}))
            return 0
        if args.command == "restore":
            audit=restore_database(args.backup_file, args.new_data_dir)
            diagnostic("restore.completed")
            print(json.dumps({"restored_to_new_directory": True,"observation_audit":audit}))
            return 0
        if args.command == "jobs-work-once":
            # Commit the claim before execution so interrupted workers can be recovered.
            with database(args.data_dir.expanduser()) as conn:
                sample=sample_resources(args.data_dir.expanduser(),gaming=args.gaming,idle=args.idle_confirmed)
                job = claim(conn,resources=sample)
            if job is None:
                result = {"job": None}
            else:
                with database(args.data_dir.expanduser()) as conn:
                    result = execute_claimed(conn, job["id"], job["lease_token"])
            diagnostic("jobs.completed")
            print(json.dumps(result))
            return 0
        with database(args.data_dir.expanduser()) as conn:
            if args.command == "discover":
                scanned = 0
                for candidate in LocalDiscoveryProvider(args.folder).discover():
                    assert candidate.local_path is not None
                    register_candidate(conn, candidate.local_path)
                    scanned += 1
                result = {"scanned": scanned, "publishing_enabled": False}
            elif args.command=="worker-runtime-report":
                result=worker_runtime.report(conn,args.campaign_id,args.start_utc,args.end_utc)
            elif args.command=="cost-preferences-status":
                result=cost_preferences.status(conn)
            elif args.command in ("cost-preferences-set","cost-preferences-reset"):
                assumptions=(cost_reporting.Assumptions(args.low_watts,args.high_watts,args.rate_microunits,args.currency)
                             if args.command=="cost-preferences-set" else None)
                result=cost_preferences.save(conn,assumptions,expected_revision=args.revision,confirmed=args.confirm)
            elif args.command in ("cost-preview","campaign-cost-report"):
                inputs=(args.low_watts,args.high_watts,args.rate_microunits,args.currency)
                assumptions=None
                if any(v is not None for v in inputs):
                    if any(v is None for v in inputs):
                        raise ValueError("All cost assumptions must be supplied together")
                    assumptions=cost_reporting.Assumptions(*inputs)
                if args.command=="campaign-cost-report":
                    result=campaign_cost.report(conn,args.campaign_id,args.start_utc,args.end_utc,
                                                assumptions=assumptions,use_saved=args.use_saved)
                elif args.use_saved:
                    if assumptions is not None:
                        raise ValueError("Saved and inline assumptions are mutually exclusive")
                    result=cost_preferences.saved_report(conn,args.campaign_id,args.start_utc,args.end_utc)
                else:
                    result=cost_reporting.report(conn,args.campaign_id,args.start_utc,args.end_utc,
                                                 assumptions=assumptions)
            elif args.command in ("synthetic-learning-preview","synthetic-learning-apply"):
                raw=sys.stdin.buffer.read(learning_preferences.MAX_INPUT+1)
                if len(raw)>learning_preferences.MAX_INPUT:
                    raise ValueError("Oversized learning fixture input")
                if args.command=="synthetic-learning-preview":
                    result=learning_preferences.preview(conn,args.campaign_id,raw.decode("utf-8"))
                else:
                    result=learning_preferences.apply(conn,args.campaign_id,raw.decode("utf-8"),
                        expected_revision=args.revision,expected_sha256=args.proposal_sha256,confirmed=args.confirm)
            elif args.command=="synthetic-learning-status":
                result=learning_preferences.status(conn,args.campaign_id)
            elif args.command=="synthetic-learning-reset":
                result=learning_preferences.reset(conn,args.campaign_id,
                    expected_revision=args.revision,confirmed=args.confirm)
            elif args.command in ("synthetic-dashboard","synthetic-dashboard-csv"):
                ids=[args.campaign_id]+([args.compare] if args.compare is not None else [])
                if args.command=="synthetic-dashboard":
                    result=analytics_dashboard.dashboard(conn,ids,args.start_day,args.end_day)
                else:
                    result=analytics_dashboard.export_csv(conn,ids,args.start_day,args.end_day,args.destination,confirmed=args.confirm)
            elif args.command == "synthetic-metrics-import":
                raw=sys.stdin.buffer.read(synthetic_analytics.MAX_INPUT+1)
                if len(raw)>synthetic_analytics.MAX_INPUT:
                    raise ValueError("Oversized synthetic metrics input")
                result=synthetic_analytics.import_day(conn,raw.decode("utf-8"))
            elif args.command == "synthetic-metrics-summary":
                result=synthetic_analytics.summary(conn,args.campaign_id,clip_id=args.clip_id,
                    start_day=args.start_day,end_day=args.end_day)
            elif args.command == "translation-open":
                result=translation.open_editor(conn,args.campaign_id,args.clip_id,args.target_language)
            elif args.command == "translation-save":
                raw=sys.stdin.buffer.read(translation.MAX_INPUT+1)
                if len(raw)>translation.MAX_INPUT:
                    raise ValueError("Oversized translation input")
                result=translation.save(conn,args.campaign_id,args.clip_id,args.target_language,raw.decode("utf-8"),
                    expected_revision=args.revision,expected_base_sha256=args.base_sha256)
            elif args.command == "translation-approve":
                result=translation.approve(conn,args.campaign_id,args.clip_id,args.target_language,
                    args.revision,args.sha256,confirmed=args.confirm)
            elif args.command == "translation-export":
                result=translation.export(conn,args.campaign_id,args.clip_id,args.target_language,
                    args.revision,args.sha256,args.destination,confirmed=args.confirm)
            elif args.command == "metadata-suggest":
                result=metadata_editor.suggest(conn,args.campaign_id,args.candidate_id,args.platform)
            elif args.command == "metadata-open":
                result=metadata_editor.open_editor(conn,args.campaign_id,args.candidate_id,args.platform)
            elif args.command == "metadata-save":
                raw=sys.stdin.buffer.read(metadata_editor.MAX_INPUT+1)
                if len(raw)>metadata_editor.MAX_INPUT:
                    raise ValueError("Oversized metadata edit")
                result=metadata_editor.save(conn,args.campaign_id,args.candidate_id,args.platform,
                    raw.decode("utf-8"),expected_revision=args.revision,expected_base_sha256=args.base_sha256)
            elif args.command == "metadata-approve":
                result=metadata_editor.approve(conn,args.campaign_id,args.candidate_id,args.platform,
                    args.revision,args.sha256,confirmed=args.confirm)
            elif args.command == "mock-adapter-reconcile":
                raw=sys.stdin.buffer.read(offline_adapters.MAX_INPUT+1)
                if len(raw)>offline_adapters.MAX_INPUT:
                    raise ValueError("Oversized adapter fixture")
                result=offline_adapters.reconcile_fixture(conn,args.campaign_id,args.draft_id,
                    attempt=args.attempt,expected_state=args.expected_state,payload=raw.decode("utf-8"),confirmed=args.confirm)
            elif args.command == "mock-review-manifest":
                result=offline_adapters.manual_review_manifest(conn,args.campaign_id,args.draft_id,
                    args.destination,confirmed=args.confirm)
            elif args.command == "mock-attempt-begin":
                result=mock_publication_attempts.begin(conn,args.campaign_id,args.draft_id,
                    expected_attempt=args.expected_attempt,confirmed=args.confirm)
            elif args.command == "mock-attempt-reconcile":
                result=mock_publication_attempts.reconcile(conn,args.campaign_id,args.draft_id,
                    attempt=args.attempt,expected_state=args.expected_state,outcome=args.outcome,
                    cooldown_seconds=args.cooldown_seconds,confirmed=args.confirm)
            elif args.command == "mock-slot-reserve":
                raw=sys.stdin.buffer.read(mock_publication_schedule.MAX_INPUT+1)
                if len(raw)>mock_publication_schedule.MAX_INPUT:
                    raise ValueError("Oversized calendar input")
                result=mock_publication_schedule.reserve(conn,raw.decode("utf-8"))
            elif args.command == "mock-draft-create":
                raw=sys.stdin.buffer.read(publication_drafts.MAX_INPUT+1)
                if len(raw)>publication_drafts.MAX_INPUT:
                    raise ValueError("Oversized draft input")
                result=publication_drafts.create(conn,raw.decode("utf-8"))
            elif args.command == "mock-account-change":
                raw=sys.stdin.buffer.read(mock_accounts.MAX_INPUT+1)
                if len(raw)>mock_accounts.MAX_INPUT:
                    raise ValueError("Oversized fixture input")
                result=mock_accounts.change(conn,raw.decode("utf-8"))
            elif args.command == "activity-list":
                result=activity.page(conn,severity=args.severity,category=args.category,before=args.before)
            elif args.command == "activity-export":
                result=activity.export(conn,args.destination,severity=args.severity,category=args.category)
            elif args.command == "desktop-workflows":
                result=desktop_workflows.snapshot(conn,args.campaign_id)
            elif args.command == "desktop-workflow-save":
                raw=sys.stdin.buffer.read(desktop_workflows.MAX_INPUT+1)
                if len(raw)>desktop_workflows.MAX_INPUT:
                    raise ValueError("Oversized workflow input")
                result=desktop_workflows.save(conn,raw.decode("utf-8"))
            elif args.command == "desktop-resources":
                result=desktop_resources.snapshot(conn,sample_media(args.data_dir.expanduser()))
            elif args.command == "desktop-resources-save":
                raw=sys.stdin.buffer.read(desktop_resources.MAX_INPUT+1)
                if len(raw)>desktop_resources.MAX_INPUT:
                    raise ValueError("Settings request too large")
                result=desktop_resources.save(conn,raw.decode("utf-8"))
            elif args.command == "settings-show":
                result = read_settings(conn)
            elif args.command == "settings-set":
                write_setting(conn, args.key, json.loads(args.value))
                result = read_settings(conn)
            elif args.command == "campaign-list":
                result = {"campaigns": [c.to_dict() for c in list_campaigns(conn)]}
            elif args.command == "campaign-create":
                result = create_campaign(conn, args.name, args.topic).to_dict()
            elif args.command == "campaign-update":
                fields = ("name", "topic", "automation_mode", "daily_post_limit", "discovery_interval_minutes")
                changes = {key: getattr(args, key) for key in fields if getattr(args, key) is not None}
                result = update_campaign(conn, args.id, **changes).to_dict()
            elif args.command == "campaign-duplicate":
                result = duplicate_campaign(conn, args.id, args.name).to_dict()
            elif args.command in ("campaign-pause", "campaign-resume"):
                result = set_paused(conn, args.id, args.command == "campaign-pause").to_dict()
            elif args.command == "source-add":
                result = add_source(conn, args.campaign_id, args.folder, args.include, args.exclude).to_dict()
            elif args.command == "source-list":
                result = {"sources": [s.to_dict() for s in list_sources(conn, args.campaign_id)]}
            elif args.command in ("source-enable", "source-disable"):
                result = enable_source(conn, args.source_id, args.command == "source-enable").to_dict()
            elif args.command == "source-scan":
                result = scan_source(conn, args.source_id)
            elif args.command == "source-history":
                result = {"runs": history(conn, args.source_id)}
            elif args.command == "discovery-due":
                result = {"due_source_ids": due_sources(conn)}
            elif args.command == "discovery-tick":
                conn.execute("BEGIN IMMEDIATE")
                runs = [scan_source(conn, source_id, scheduled=True) for source_id in due_sources(conn)]
                result = {"runs": [run for run in runs if run is not None]}
            elif args.command == "jobs-enqueue-due":
                result = {"job_ids": enqueue_due(conn, priority=args.priority)}
            elif args.command == "jobs-list":
                result = {"jobs": list_jobs(conn)}
            elif args.command == "jobs-recover":
                result = {"recovered": recover_expired(conn)}
            elif args.command == "jobs-cancel":
                cancel(conn, args.job_id)
                result = {"cancelled": True}
            elif args.command == "metadata-capabilities":
                result=capabilities()
            elif args.command in ("metadata-preview","metadata-apply"):
                filters=MetadataFilter(include=tuple(args.include),exclude=tuple(args.exclude),
                    min_duration=args.min_duration,max_duration=args.max_duration)
                options={"feed_id":args.feed_id,"limit":args.limit}
                if args.command=="metadata-preview":
                    result=preview_import(conn,args.campaign_id,args.provider,args.file,filters,**options)
                else:
                    result=apply_import(conn,args.campaign_id,args.provider,args.file,filters,
                        revision=args.revision,now=int(time.time()),**options)
            elif args.command == "metadata-page":
                result=metadata_page(conn,args.campaign_id,page=args.page,provider=args.provider,
                                     creator=args.creator,search=args.search)
            elif args.command == "metadata-campaign-retention-preview":
                result=campaign_retention(conn,args.campaign_id,before=args.before,provider=args.provider)
            elif args.command == "metadata-import":
                filters = MetadataFilter(include=tuple(args.include), exclude=tuple(args.exclude),
                                         min_duration=args.min_duration,max_duration=args.max_duration)
                result = {"matched": import_file(conn,args.campaign_id,args.provider,args.file,filters,
                           now=int(time.time()),feed_id=args.feed_id,limit=args.limit)}
            elif args.command == "metadata-list":
                result = {"candidates": list_external(conn,args.campaign_id)}
            elif args.command == "metadata-retention-preview":
                result = {"stale_by_provider": retention_preview(conn,before=args.before)}
            elif args.command == "permission-record":
                path = args.path.expanduser().resolve(strict=True)
                record_local_permission(conn,args.campaign_id,path,args.evidence,
                                        now=int(time.time()),expires_at=args.expires_at)
                result = {"recorded": True, "scope": "local_processing"}
            elif args.command == "permission-check":
                path = args.path.expanduser().absolute()
                result = {"eligibility": local_processing_eligibility(
                    conn,args.campaign_id,path,now=int(time.time()))}
            elif args.command == "permission-revoke":
                revoke_local_permission(conn,args.campaign_id,args.path.expanduser().absolute())
                result = {"revoked": True}
            elif args.command == "media-inspection-run":
                sample=sample_media(args.data_dir.expanduser(),gaming=args.gaming,idle=args.idle_confirmed)
                result=inspect_registered(conn,args.campaign_id,args.source_id,args.ffprobe,sample,confirmed=args.confirm_inspect)
            elif args.command == "media-inspection-history":
                result=inspection_history(conn,args.campaign_id,args.source_id,page=args.page)
            elif args.command in ("media-inspect","media-inspection-run","media-inspection-history"):
                sample=sample_media(args.data_dir.expanduser(),gaming=args.gaming,idle=args.idle_confirmed)
                with media_slot(conn,"inspect",sample):
                    result = inspect_media(conn,args.campaign_id,args.path.expanduser().resolve(strict=True),
                                           args.ffprobe).to_dict()
            elif args.command=="models-list":
                result=inventory(conn,page=args.page)
            elif args.command=="models-register":
                result=register_model(conn,args.directory,args.label,confirmed=args.confirm_trusted)
            elif args.command=="models-verify":
                result=verify_model(conn,args.model_id)
            elif args.command=="models-memory-preview":
                from .local_models import memory_preview
                sample=sample_media(args.data_dir.expanduser(),nvidia_smi=args.nvidia_smi,
                                    gaming=args.gaming,idle=args.idle_confirmed)
                result=memory_preview(conn,args.campaign_id,sample,ram_bytes=args.ram_mib*1024**2,
                                      vram_bytes=args.vram_mib*1024**2)
            elif args.command=="models-preference":
                result=preference(conn,args.campaign_id)
            elif args.command=="models-set-preference":
                options={k:getattr(args,k) for k in ("device","compute_type","cpu_threads","language","beam_size")}
                result=set_preference(conn,args.campaign_id,args.model_id,options,confirmed=args.confirm_preference)
            elif args.command == "transcript-quality":
                result=transcript_quality(conn,args.campaign_id,args.transcript_id)
            elif args.command == "long-transcription-quality":
                result=long_quality(conn,args.campaign_id,args.run_id)
            elif args.command == "transcription-cache-report":
                result=cache_report(conn,args.campaign_id,before=args.before)
            elif args.command == "long-transcription-status":
                result=long_run_status(conn,args.campaign_id,args.run_id)
            elif args.command == "long-transcription-preflight":
                from .long_run_preflight import review
                sample=sample_media(args.data_dir.expanduser(),gaming=args.gaming,idle=args.idle_confirmed)
                result=review(conn,args.campaign_id,args.run_id,args.ffprobe,sample,confirmed=args.confirm_probe,
                              ffmpeg=args.ffmpeg,window_index=args.window_index,expected_review_sha256=args.expected_review_sha256)
            elif args.command == "long-transcription-work-window":
                from .long_configured_worker import work_configured
                sample=sample_media(args.data_dir.expanduser(),nvidia_smi=args.nvidia_smi,
                                    gaming=args.gaming,idle=args.idle_confirmed)
                result=work_configured(conn,args.campaign_id,args.run_id,args.index,args.ffmpeg,args.ffprobe,sample,
                    expected_attempts=args.expected_attempts,expected_config_sha256=args.config_sha256,
                    expected_review_sha256=args.expected_review_sha256,ram_bytes=args.ram_mib*1024**2,
                    vram_bytes=args.vram_mib*1024**2,confirmed=args.confirm_experimental_work)
            elif args.command == "long-transcription-create":
                result=create_configured_run(conn,args.campaign_id,args.source_id,total_ms=args.total_ms,
                    core_ms=args.core_ms,context_ms=args.context_ms,expected_config_sha256=args.config_sha256,
                    confirmed=args.confirm_plan)
            elif args.command in ("long-transcription-retry","long-transcription-recover-stopped"):
                result=long_control_window(conn,args.campaign_id,args.run_id,args.index,
                    "retry" if args.command=="long-transcription-retry" else "recover_stopped",
                    expected_attempts=args.expected_attempts,confirmed=args.confirmed)
            elif args.command == "transcribe-local":
                config = WhisperConfig(args.model_dir,args.model_label,args.device,args.compute_type,
                                       args.cpu_threads,args.language)
                sample=sample_media(args.data_dir.expanduser(),nvidia_smi=args.nvidia_smi,
                                    gaming=args.gaming,idle=args.idle_confirmed)
                with media_slot(conn,"transcribe",sample,requires_gpu=args.device=="cuda"):
                    result = transcribe_local(conn,args.campaign_id,args.path.expanduser().resolve(strict=True),
                                              args.ffmpeg,LocalWhisper(config),seconds=args.seconds)
            elif args.command == "highlights-preview":
                result = preview_highlights(conn,args.campaign_id,args.transcript_id,
                    min_ms=args.min_ms,max_ms=args.max_ms,target_ms=args.target_ms,
                    keywords=tuple(args.keyword),limit=args.limit)
            elif args.command == "candidates-generate":
                result = {"candidates":generate_candidates(conn,args.campaign_id,args.transcript_id,
                    min_ms=args.min_ms,max_ms=args.max_ms,target_ms=args.target_ms,
                    keywords=tuple(args.keyword),limit=args.limit)}
            elif args.command == "candidates-list":
                result = {"candidates":list_candidates(conn,args.campaign_id)}
            elif args.command in ("candidates-approve","candidates-reject"):
                result = review_candidate(conn,args.campaign_id,args.candidate_id,
                    "approved" if args.command=="candidates-approve" else "rejected")
            elif args.command == "clip-render":
                sample=sample_media(args.data_dir.expanduser(),destination=args.destination,
                                    nvidia_smi=args.nvidia_smi,gaming=args.gaming,idle=args.idle_confirmed)
                with media_slot(conn,"render",sample,requires_gpu=get_profile(args.profile).encoder=="h264_nvenc"):
                    result = render_candidate(conn,args.campaign_id,args.candidate_id,
                        args.destination,args.ffmpeg,args.ffprobe,profile=args.profile,
                        allow_cpu_fallback=args.allow_cpu_fallback,crop_plan_id=args.crop_plan_id,
                        caption_revision=args.caption_revision,caption_revision_sha256=args.caption_revision_sha256)
            elif args.command == "crop-preview":
                sample=sample_media(args.data_dir.expanduser(),gaming=args.gaming,idle=args.idle_confirmed)
                with media_slot(conn,"inspect",sample):
                    action=generate_plan if args.persist else preview_crop
                    result=action(conn,args.campaign_id,args.candidate_id,args.ffmpeg,args.ffprobe,
                                        LocalCascade(args.cascade),interval_ms=args.interval_ms)
            elif args.command == "crop-plans-list":
                result={"plans":list_plans(conn,args.campaign_id,args.candidate_id,
                                           include_invalid=args.include_invalid)}
            elif args.command == "crop-workflow-policy":
                result=crop_generation.policy(conn,args.campaign_id)
            elif args.command == "crop-workflow-configure":
                result=crop_generation.configure(conn,args.campaign_id,enabled=args.state=="enabled",
                    model_sha256=args.model_sha256,interval_ms=args.interval_ms)
            elif args.command == "crop-workflow-tick":
                sample=sample_media(args.data_dir.expanduser(),gaming=args.gaming,idle=args.idle_confirmed)
                result=crop_generation.tick(conn,args.campaign_id,sample)
            elif args.command == "crop-task-enqueue":
                result=crop_generation.enqueue(conn,args.campaign_id,args.candidate_id,
                    model_sha256=args.model_sha256,interval_ms=args.interval_ms)
            elif args.command == "crop-tasks-list":
                result={"tasks":crop_generation.list_tasks(conn,args.campaign_id)}
            elif args.command == "crop-task-work":
                sample=sample_media(args.data_dir.expanduser(),gaming=args.gaming,idle=args.idle_confirmed)
                result=crop_generation.work(conn,args.campaign_id,args.task_id,sample,
                    args.ffmpeg,args.ffprobe,args.cascade)
            elif args.command == "crop-task-change":
                result=crop_generation.change_task(conn,args.campaign_id,args.task_id,args.action,confirmed=args.confirm_stopped)
            elif args.command == "media-enqueue-transcribe":
                result=enqueue_transcribe(conn,args.campaign_id,args.path,seconds=args.seconds,
                                          device=args.device,priority=args.priority)
            elif args.command == "media-enqueue-render":
                result=enqueue_render(conn,args.campaign_id,args.candidate_id,args.destination,
                    profile=args.profile,crop_plan_id=args.crop_plan_id,
                    allow_cpu_fallback=args.allow_cpu_fallback,priority=args.priority,
                    caption_revision=args.caption_revision,caption_revision_sha256=args.caption_revision_sha256)
            elif args.command == "media-tasks-list":
                result={"tasks":list_tasks(conn,args.campaign_id)}
            elif args.command == "media-task-control":
                result=change_task(conn,args.task_id,args.action,confirmed=args.confirm_stopped)
            elif args.command == "media-task-reconcile":
                result=reconcile_task(conn,args.task_id,args.decision,confirmed=args.confirm_stopped)
            elif args.command in ("media-work-task","media-work-next"):
                task_id=args.task_id if args.command=="media-work-task" else next_task(
                    conn,kind=args.kind,device=args.device,campaign_id=args.campaign_id)
                if task_id is None:
                    result={"task":None}
                else:
                    task=task_request(conn,task_id)
                    provider=None
                    if task["kind"]=="transcribe":
                        if args.model_dir is None or args.model_label is None:
                            raise ValueError("Local model configuration required")
                        device=task["device"]
                        config=WhisperConfig(args.model_dir,args.model_label,device,
                            args.compute_type or ("int8" if device=="cpu" else "float16"))
                        provider=LocalWhisper(config)
                    sample=sample_media(args.data_dir.expanduser(),destination=task.get("destination"),
                                        nvidia_smi=args.nvidia_smi,gaming=args.gaming,idle=args.idle_confirmed)
                    result=execute_task(conn,task_id,sample,args.ffmpeg,ffprobe=args.ffprobe,provider=provider)
            elif args.command == "scheduler-schedule-preview":
                result=scheduler_config.preview(conn,args.campaign_id,at_utc=args.at_utc)
            elif args.command == "scheduler-schedule-configure":
                if len(args.config_json.encode("utf-8"))>scheduler_config.MAX_INPUT:
                    raise ValueError("Oversized schedule input")
                result=scheduler_config.configure(conn,args.campaign_id,json.loads(args.config_json),
                    expected_revision=args.revision,confirmed=args.confirm)
            elif args.command == "scheduler-status":
                result=scheduler.status(conn)
            elif args.command == "scheduler-control":
                result=scheduler.control(conn,args.action,expected_revision=args.revision,confirmed=args.confirm)
            elif args.command == "scheduler-tick":
                def scheduler_sample(destination):
                    return sample_media(args.data_dir.expanduser(),destination=destination,
                                        gaming=args.gaming,idle=args.idle_confirmed)
                result=scheduler.tick(conn,scheduler_sample)
            elif args.command == "automation-progress":
                result=automation_progress(conn,args.campaign_id)
            elif args.command == "automation-tick":
                provider=None
                if args.work=="transcribe":
                    if args.model_dir is None or args.model_label is None:
                        raise ValueError("Local model configuration required")
                    provider=LocalWhisper(WhisperConfig(args.model_dir,args.model_label,args.device,
                        args.compute_type or ("int8" if args.device=="cpu" else "float16")))
                def sample_for(destination):
                    return sample_media(args.data_dir.expanduser(),destination=destination,
                        nvidia_smi=args.nvidia_smi,gaming=args.gaming,idle=args.idle_confirmed)
                result=automation_tick(conn,args.campaign_id,sample_for,work=args.work,device=args.device,
                    ffmpeg=args.ffmpeg,ffprobe=args.ffprobe,provider=provider,cascade=args.cascade)
            elif args.command == "transcription-workflow-policy":
                result=transcription_workflow_policy(conn,args.campaign_id)
            elif args.command == "transcription-workflow-configure":
                result=transcription_workflow_configure(conn,args.campaign_id,enabled=args.state=="enabled",
                    seconds=args.seconds,device=args.device)
            elif args.command == "transcription-workflow-runs":
                result={"runs":transcription_workflow_runs(conn,args.campaign_id)}
            elif args.command == "transcription-workflow-tick":
                sample=sample_media(args.data_dir.expanduser(),gaming=args.gaming,idle=args.idle_confirmed)
                result=transcription_workflow_tick(conn,args.campaign_id,sample)
            elif args.command == "render-workflow-policy":
                result=render_workflow_policy(conn,args.campaign_id)
            elif args.command == "render-workflow-configure":
                result=render_workflow_configure(conn,args.campaign_id,enabled=args.state=="enabled",
                    folder=args.folder,profile=args.profile,allow_cpu_fallback=args.allow_cpu_fallback,
                    use_existing_crop_plan=args.use_existing_crop_plan)
            elif args.command == "render-workflow-runs":
                result={"runs":render_workflow_runs(conn,args.campaign_id)}
            elif args.command == "render-workflow-tick":
                configured=render_workflow_policy(conn,args.campaign_id)
                destination=Path(configured["folder"])/"preview.mp4" if configured["folder"] else None
                sample=sample_media(args.data_dir.expanduser(),destination=destination,
                                    gaming=args.gaming,idle=args.idle_confirmed)
                result=render_workflow_tick(conn,args.campaign_id,sample)
            elif args.command == "workflow-policy":
                result=workflow_policy(conn,args.campaign_id)
            elif args.command == "workflow-configure":
                result=set_workflow_policy(conn,args.campaign_id,enabled=args.state=="enabled",
                    min_ms=args.min_ms,target_ms=args.target_ms,max_ms=args.max_ms,limit=args.limit)
            elif args.command == "workflow-runs":
                result={"runs":workflow_runs(conn,args.campaign_id)}
            elif args.command == "workflow-tick":
                sample=sample_media(args.data_dir.expanduser(),gaming=args.gaming,idle=args.idle_confirmed)
                result=workflow_tick(conn,args.campaign_id,sample)
            elif args.command == "media-slots-list":
                result={"slots":list_slots(conn)}
            elif args.command == "media-slots-clear":
                result=clear_stopped_slot(conn,args.slot_id,confirmed=args.confirm_stopped)
            elif args.command == "resources-check":
                sample=sample_resources(args.data_dir.expanduser(),nvidia_smi=args.nvidia_smi,
                                        gaming=args.gaming,idle=args.idle_confirmed)
                running=running_count(conn,int(time.time()))
                result=resource_status(read_settings(conn),sample,running=running)
            elif args.command == "audio-analyze":
                sample=sample_media(args.data_dir.expanduser(),gaming=args.gaming,idle=args.idle_confirmed)
                result=audio_analysis.analyze_candidate(conn,args.campaign_id,args.candidate_id,sample,args.ffmpeg,args.ffprobe)
            elif args.command == "hardware-check":
                result = hardware_status(args.ffmpeg,test_gpu=args.test_gpu)
            elif args.command == "clips-list":
                result = {"clips":list_clips(conn,args.campaign_id,limit=args.limit)}
            elif args.command == "clips-verify":
                result = verify_clip(conn,args.campaign_id,args.clip_id)
            elif args.command == "clips-quality":
                sample=sample_media(args.data_dir.expanduser(),gaming=args.gaming,idle=args.idle_confirmed)
                result=render_quality.inspect_export(conn,args.campaign_id,args.clip_id,sample,args.ffmpeg,args.ffprobe)
            elif args.command == "clips-detail":
                result=library_details.detail(conn,args.campaign_id,args.clip_id)
            elif args.command == "clips-lineage":
                result=library_details.lineage(conn,args.campaign_id,args.candidate_id,page=args.page)
            elif args.command == "clips-integrity-summary":
                result=library_details.integrity_summary(conn,args.campaign_id,args.clip_ids)
            elif args.command == "clips-rerender":
                result=library_details.queue_rerender(conn,args.campaign_id,args.clip_id,args.destination,
                    expected_revision=args.revision,confirmed=args.confirm,profile=args.profile,
                    crop_plan_id=args.crop_plan_id,allow_cpu_fallback=args.allow_cpu_fallback,
                    caption_revision=args.caption_revision,caption_revision_sha256=args.caption_revision_sha256)
            elif args.command == "clips-reconcile":
                result = reconcile_export(conn,args.campaign_id,args.clip_id,args.decision,
                                           confirmed=args.confirm_no_active_render)
            elif args.command == "caption-editor-open":
                result=caption_editor.open_editor(conn,args.campaign_id,args.candidate_id,mode=args.mode)
            elif args.command == "caption-editor-save":
                if len(args.cues_json.encode("utf-8"))>caption_editor.MAX_PAYLOAD:
                    raise ValueError("Oversized caption input")
                result=caption_editor.save(conn,args.campaign_id,args.candidate_id,json.loads(args.cues_json),
                    mode=args.mode,expected_revision=args.revision,expected_base_sha256=args.base_sha256)
            elif args.command == "caption-editor-approve":
                result=caption_editor.approve(conn,args.campaign_id,args.candidate_id,args.revision,
                    args.sha256,confirmed=args.confirm)
            elif args.command == "captions-export":
                result = export_srt(conn,args.campaign_id,args.clip_id,args.destination,mode=args.mode)
            elif args.command == "desktop-discovery-jobs":
                result=list_discovery_jobs(conn,page=args.page,state=args.state,search=args.search)
            elif args.command == "desktop-discovery-cancel":
                result=cancel_discovery_job(conn,args.campaign_id,args.job_id,args.revision,confirmed=args.confirm_cancel)
            elif args.command == "desktop-discovery-history":
                result=scan_history(conn,args.campaign_id,args.source_id)
            elif args.command == "desktop-discovery-scan":
                sample=sample_media(args.data_dir.expanduser(),gaming=args.gaming,idle=args.idle_confirmed)
                result=bounded_scan(conn,args.campaign_id,args.source_id,args.revision,sample,confirmed=args.confirm_scan)
            elif args.command == "desktop-discovery-folders":
                result=list_folders(conn,args.campaign_id,page=args.page)
            elif args.command == "desktop-discovery-detail":
                result=folder_detail(conn,args.campaign_id,args.source_id)
            elif args.command == "desktop-discovery-save":
                raw=sys.stdin.buffer.read(MAX_FOLDER_INPUT+1)
                if len(raw)>MAX_FOLDER_INPUT:
                    raise ValueError("Folder request too large")
                result=save_folder(conn,raw.decode("utf-8"))
            elif args.command == "permission-warnings":
                result=permission_warnings(conn,args.campaign_id,days=args.days)
            elif args.command == "permission-revocation-impact":
                result=revocation_impact(conn,args.campaign_id,args.source_id)
            elif args.command == "permission-export-manifest":
                result=export_manifest(conn,args.campaign_id,args.clip_id)
            elif args.command == "desktop-permission-detail":
                result=source_detail(conn,args.campaign_id,args.source_id)
            elif args.command == "desktop-permission-check":
                result=check_source(conn,args.campaign_id,args.source_id)
            elif args.command == "desktop-permission-change":
                raw=sys.stdin.buffer.read(MAX_REQUEST_BYTES+1)
                if len(raw)>MAX_REQUEST_BYTES:
                    raise ValueError("Permission request too large")
                result=change_permission(conn,raw.decode("utf-8"))
            elif args.command == "desktop-library-audit":
                result=source_audit(conn,args.campaign_id,page=args.page,sort=args.sort,search=args.search)
            elif args.command == "desktop-library":
                result=library_page(conn,view=args.view,page=args.page,state=args.state,search=args.search)
            elif args.command == "desktop-library-preview":
                result=candidate_preview(conn,args.campaign_id,args.candidate_id)
            elif args.command == "desktop-library-review":
                result=desktop_review(conn,args.campaign_id,args.candidate_id,args.decision,args.revision,
                                      confirmed=args.confirm_reviewed)
            elif args.command == "desktop-library-verify":
                result=desktop_verify(conn,args.campaign_id,args.clip_id)
            elif args.command == "desktop-tasks":
                result=list_desktop_tasks(conn,page=args.page,kind=args.kind,state=args.state,search=args.search)
            elif args.command == "desktop-task-control":
                result=control_desktop_task(conn,args.id,args.action,attempts=args.attempts)
            elif args.command == "desktop-status":
                result = desktop_status(conn,page=args.page)
            elif args.command == "desktop-campaign-detail":
                result=campaign_detail(conn,args.id)
            elif args.command == "desktop-campaign-save":
                payload=args.payload
                if payload is None:
                    raw=sys.stdin.buffer.read(8193)
                    if len(raw)>8192:
                        raise ValueError("Oversized campaign request")
                    payload=raw.decode("utf-8")
                result=save_campaign(conn,payload)
            elif args.command == "desktop-campaign-state":
                result=change_campaign_state(conn,args.id,paused=args.state=="paused",expected_mode=args.expected_mode)
            else:
                result = dashboard_status(conn)
        if args.command == "discover":
            diagnostic("discovery.completed", scanned=scanned)
        elif args.command in ("status","desktop-status"):
            diagnostic("status.completed", source_videos=result["source_videos"])
        elif args.command.startswith("campaign-") or args.command.startswith("desktop-campaign-"):
            diagnostic("campaign.completed")
        elif args.command.startswith("source-") or args.command.startswith(("discovery-","desktop-discovery-")):
            diagnostic("source.completed")
        elif args.command.startswith("jobs-"):
            diagnostic("jobs.completed")
        elif args.command.startswith("metadata-"):
            diagnostic("metadata.completed")
        elif args.command.startswith(("permission-","desktop-permission-")):
            diagnostic("permission.completed")
        elif args.command == "media-inspect":
            diagnostic("media.completed")
        elif args.command == "crop-preview":
            diagnostic("crop.completed")
        elif args.command == "transcribe-local":
            diagnostic("transcription.completed")
        elif args.command == "highlights-preview":
            diagnostic("highlights.completed")
        elif args.command.startswith("candidates-"):
            diagnostic("candidates.completed")
        elif args.command == "clip-render":
            diagnostic("render.completed")
        elif args.command == "hardware-check":
            diagnostic("hardware.completed")
        elif args.command.startswith(("media-enqueue-","media-task","desktop-task")) or args.command in ("media-work-task","media-work-next"):
            diagnostic("media_tasks.completed")
        elif args.command.startswith("scheduler-"):
            diagnostic("scheduler.completed")
        elif args.command == "clips-quality":
            diagnostic("quality.completed")
        elif args.command == "desktop-workflow-save":
            diagnostic("workflow_policy.saved")
        elif args.command.startswith(("workflow-","render-workflow-","transcription-workflow-","automation-")):
            diagnostic("workflow.completed")
        elif args.command == "resources-check" or args.command.startswith("media-slots-"):
            diagnostic("resources.completed")
        elif args.command.startswith(("clips-","desktop-library")):
            diagnostic("library.completed")
        elif args.command == "captions-export":
            diagnostic("captions.completed")
        else:
            diagnostic("settings.completed")
        print(json.dumps(result))
        return 0
    except ResourceDeferred as exc:
        diagnostic("resources.deferred")
        print(json.dumps({"deferred":True,"reasons":exc.reasons}))
        return 2
    except ProviderError as exc:
        diagnostic("command.failed")
        print(json.dumps({"error":exc.code,"publishing_enabled":False}))
        return 1
    except (OSError, sqlite3.Error, ValueError):
        diagnostic("command.failed")
        return 1

if __name__ == "__main__":
    raise SystemExit(main())
