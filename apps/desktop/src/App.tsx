import {useInlineFocus} from "./useInlineFocus";
import {sessionSummary} from "./sessionSummary";
import {JournalRecoveryPanel,useJournalRecovery} from "./JournalRecoveryPanel";
import { useEffect, useLayoutEffect, useState, useRef } from "react";
import { readBackendStatus, jobStates, taskStates, changeCampaignState, readCampaignDetail, saveCampaign, type CampaignSave, type CampaignStatus, type BackendStatus, type TaskCounts } from "./backend";

import { CampaignEditor, type EditorSpec } from "./CampaignEditor";
import { ProcessingTasks } from "./ProcessingTasks";
import { MediaLibrary } from "./MediaLibrary";
import { ClipReviewPanel } from "./ClipReviewPanel";
import {BrandingInventoryPanel} from "./BrandingInventoryPanel";
import {LearningInventoryPanel,LearningWriteSessionPanel} from "./LearningInventoryPanel";
import {useLearningWriteSession} from "./useLearningWriteSession";
import {BrandingWriteSessionPanel} from "./BrandingEditorPanel";
import {useBrandingWriteSession} from "./useBrandingWriteSession";
import {TranscriptQualityPanel} from "./TranscriptQualityPanel";
import { DiscoveryFolders } from "./DiscoveryFolders";
import { DiscoveryJobs } from "./DiscoveryJobs";
import {MetadataImportPanel,MetadataImportSessionPanel} from "./MetadataImportPanel";
import {MetadataLibraryPanel} from "./MetadataLibraryPanel";
import {useMetadataImportSession} from "./useMetadataImportSession";
import { LocalModels } from "./LocalModels";
import { ResourceSettingsPanel } from "./ResourceSettings";
import { WorkflowPanel } from "./WorkflowPanel";
import { ActivityPanel } from "./ActivityPanel";
import { MockAccountsPanel } from "./MockAccountsPanel";
import { MockDraftPanel } from "./MockDraftPanel";
import { DraftCreatePanel } from "./DraftCreatePanel";
import {useDraftCreationSession} from "./useDraftCreationSession";
import {useReservationSession} from "./useReservationSession";
import {ReservationSessionPanel} from "./ReservationPanel";
import {MetadataEditorPanel,MetadataWriteSessionPanel} from "./MetadataEditorPanel";
import {useMetadataWriteSession} from "./useMetadataWriteSession";
import {SubtitleEditorPanel,SubtitleWriteSessionPanel,SubtitleExportSessionPanel} from "./SubtitleEditorPanel";
import {useSubtitleExportSession} from "./useSubtitleExportSession";
import {useSubtitleWriteSession} from "./useSubtitleWriteSession";
import {TimelineEditorPanel,TimelineWriteSessionPanel} from "./TimelineEditorPanel";
import {useTimelineWriteSession} from "./useTimelineWriteSession";
import {CaptionEditorPanel,CaptionWriteSessionPanel} from "./CaptionEditorPanel";
import {useCaptionWriteSession} from "./useCaptionWriteSession";
import type {MetadataCandidateTarget,SubtitleExportTarget} from "./campaignReviewSelection";
import { ScheduleReviewPanel } from "./ScheduleReviewPanel";
import { AnalyticsPanel } from "./AnalyticsPanel";
import { CampaignCostPanel } from "./CampaignCostPanel";
import { BackupPanel } from "./BackupPanel";
import { MaintenancePanel } from "./MaintenancePanel";
import { SetupDiagnosticsPanel } from "./SetupDiagnosticsPanel";
import {onboardingStep} from "./onboarding";

const sections = [
  ["Dashboard", "Overview of discovery, processing and publishing."],
  ["Campaigns", "Configure independent content campaigns and automation rules."],
  ["Discovery", "Monitor eligible sources and review discovered video candidates."],
  ["Source videos", "Manage local media and verify reuse permissions."],
  ["Clips", "Review generated clips, captions, framing and exports."],
  ["Processing", "Manage local AI jobs and resource limits."],
  ["Schedule", "Review recorded scheduler readiness and simulated publication slots."],
  ["Publishing", "Prepare local simulated drafts and inspect recorded publication reviews."],
  ["Accounts", "Review simulated account records; live integrations are not enabled."],
  ["Local AI", "Configure transcription, inference and hardware resources."],
  ["Analytics", "Review stored synthetic metrics and local cost estimates."],
  ["Permissions", "Track licenses, attribution, expiration and takedowns."],
  ["Logs", "Inspect application activity and diagnostic events."],
  ["Settings", "Manage application preferences and data storage."],
] as const;

type Section = typeof sections[number][0];
type EditorDestination="caption"|"timeline"|"metadata"|"subtitle";
const editorHeadings:Record<EditorDestination,string>={caption:"caption-editor-heading",timeline:"timeline-editor-heading",metadata:"metadata-editor-heading",subtitle:"subtitle-editor-heading"};

function QueueTable({transcription,render}: {transcription: TaskCounts; render: TaskCounts}) {
  return <div className="table-wrap" tabIndex={0} role="region" aria-label="Scrollable media task counts"><table><caption>Media task counts by state</caption><thead><tr><th scope="col">State</th><th scope="col">Transcription</th><th scope="col">Rendering</th></tr></thead>
    <tbody>{taskStates.map(state => <tr key={state}><th scope="row">{state.replaceAll("_"," ")}</th><td>{transcription[state]}</td><td>{render[state]}</td></tr>)}</tbody>
  </table></div>;
}

export function App() {
  const [active, setActive] = useState<Section>("Dashboard");
  const journalRecovery=useJournalRecovery();
  const draftCreation=useDraftCreationSession(journalRecovery);
  const reservation=useReservationSession(journalRecovery);
  const metadataWrite=useMetadataWriteSession(journalRecovery);
  const subtitleWrite=useSubtitleWriteSession(journalRecovery);
  const subtitleExport=useSubtitleExportSession();
  const timelineWrite=useTimelineWriteSession();
  const captionWrite=useCaptionWriteSession();
  const brandingWrite=useBrandingWriteSession();
  const learningWrite=useLearningWriteSession();
  const [captionTarget,setCaptionTarget]=useState<MetadataCandidateTarget|null>(null);
  const [timelineTarget,setTimelineTarget]=useState<MetadataCandidateTarget|null>(null);
  const metadataImport=useMetadataImportSession();
  const [metadataTarget,setMetadataTarget]=useState<MetadataCandidateTarget|null>(null);
  const [subtitleTarget,setSubtitleTarget]=useState<SubtitleExportTarget|null>(null);
  const navigationScope=useRef(0);
  const pageHeading = useRef<HTMLHeadingElement>(null);
  const pendingFocus=useRef<{section:Section;editor:EditorDestination|null}|null>(null);
  const [focusRequest,setFocusRequest]=useState(0);
  function restoreWorkspaceFocus(){pageHeading.current?.focus();}
  function requestWorkspaceFocus(section:Section,editor:EditorDestination|null=null){
    pendingFocus.current={section,editor};
    setFocusRequest(n=>n+1);
  }
  useLayoutEffect(()=>{
    const intent=pendingFocus.current;
    pendingFocus.current=null;
    if(!intent||intent.section!==active)return;
    const destination=intent.editor?document.getElementById(editorHeadings[intent.editor]):null;
    (destination??pageHeading.current)?.focus();
  },[active,focusRequest]);
  const [status, setStatus] = useState<BackendStatus | null>(null);
  const [loading, setLoading] = useState(true);
  const [request, setRequest] = useState(0);
  const [page, setPage] = useState(0);
  const [changing, setChanging] = useState(false);
  const mutationLock = useRef(false);
  const [notice, setNotice] = useState("");
  const [confirmResume, setConfirmResume] = useState<CampaignStatus | null>(null);
  const [editor, setEditor] = useState<EditorSpec | null>(null);
  const reviewFocus=useInlineFocus(active==="Campaigns"&&(editor!==null||confirmResume!==null));
  const [workflowCampaign,setWorkflowCampaign]=useState<string|null>(null);
  async function openEditor(c:CampaignStatus,action:"edit"|"duplicate") {
    if (mutationLock.current || loading) return;
    mutationLock.current=true;
    setChanging(true);
    setNotice("");
    const scope=navigationScope.current;
    try {
      const detail=await readCampaignDetail(c.id);
      if(scope===navigationScope.current)setEditor({action,detail});
    } catch {
      if(scope===navigationScope.current)setNotice("Campaign details unavailable. Refresh and try again.");
    } finally {
      setChanging(false);
      mutationLock.current=false;
    }
  }
  async function persistCampaign(payload:CampaignSave) {
    if (mutationLock.current || loading) return;
    mutationLock.current=true;
    setChanging(true);
    setNotice("");
    try {
      const saved=await saveCampaign(payload);
      setNotice("Saved campaign: "+saved.name);
    } catch {
      setNotice("Save could not be confirmed. Check refreshed records before retrying, especially creation or duplication.");
    } finally {
      setEditor(null);
      setLoading(true);
      setRequest(n=>n+1);
      setChanging(false);
      mutationLock.current=false;
    }
  }
  async function applyState(c: CampaignStatus, paused: boolean) {
    if (mutationLock.current || loading) return;
    mutationLock.current = true;
    setChanging(true);
    setConfirmResume(null);
    setNotice("");
    try {
      await changeCampaignState(c, paused);
      setNotice(paused ? "Campaign paused. Existing running work may finish." : "Campaign resumed. Enabled stages may run on a future worker invocation.");
    } catch {
      setNotice("The change could not be confirmed. Check the refreshed campaign state before retrying.");
    } finally {
      setLoading(true);
      setRequest(n => n + 1);
      setChanging(false);
      mutationLock.current = false;
    }
  }
  function goToPage(next: number) {
    setConfirmResume(null);
    setEditor(null);
    setLoading(true);
    setWorkflowCampaign(null);
    setPage(next);
  }
  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    readBackendStatus(page).then(
      value => { if (!cancelled) setStatus(value); },
      () => { if (!cancelled) setStatus(null); },
    ).finally(() => { if (!cancelled) setLoading(false); });
    return () => { cancelled = true; };
  }, [request, page]);
  function navigate(name:Section,editorDestination:EditorDestination|null=null){
    if(name===active&&!editorDestination)return;
    requestWorkspaceFocus(name,editorDestination);
    if(name===active)return;
    navigationScope.current++;
    if(name!=="Publishing"){setMetadataTarget(null);setSubtitleTarget(null);}
    if(name!=="Clips"){setTimelineTarget(null);setCaptionTarget(null);}
    setEditor(null);setConfirmResume(null);setWorkflowCampaign(null);setActive(name);
  }
  function openCandidateCaption(target:MetadataCandidateTarget){
    if(active==="Clips"&&captionWrite.state.state==="idle"){
      setCaptionTarget({...target});requestWorkspaceFocus("Clips","caption");
    }
  }
  function openCandidateTimeline(target:MetadataCandidateTarget){
    if(active==="Clips"&&timelineWrite.state.state==="idle"){
      setTimelineTarget({...target});requestWorkspaceFocus("Clips","timeline");
    }
  }
  function openCandidateMetadata(target:MetadataCandidateTarget){
    if(active!=="Clips"||metadataWrite.state.state!=="idle")return;
    setSubtitleTarget(null);setMetadataTarget(target);navigate("Publishing","metadata");
  }
  function openExportSubtitle(target:SubtitleExportTarget){
    if(active!=="Clips"||subtitleWrite.state.state!=="idle"||subtitleExport.state.state!=="idle")return;
    setMetadataTarget(null);setSubtitleTarget(target);navigate("Publishing","subtitle");
  }
  const step=onboardingStep(loading,status);
  const reviewSource={status,loading,onPage:goToPage};
  const reviewKey=page+":"+request;
  const description = sections.find(([name]) => name === active)?.[1];
  return (
    <div className="shell">
      <a className="skip-link" href="#workspace-heading" onClick={event=>{event.preventDefault();pageHeading.current?.focus();}}>Skip to workspace</a>
      <aside className="sidebar">
        <div className="brand"><span className="mark" aria-hidden="true">CL</span><div>ClipLard<small>LOCAL STUDIO</small></div></div>
        <nav aria-label="Application navigation">
          {sections.map(([name]) => (
            <button key={name} className={active === name ? "nav active" : "nav"}
              aria-current={active === name ? "page" : undefined} onClick={() => navigate(name)}>
              {name}
            </button>
          ))}
        </nav>
        <div className="sidebarFooter">v0.1.0 development<br />Local processing only</div>
      </aside>
      <main className="workspace" aria-labelledby="workspace-heading">
        <header className="topbar"><span>Workspace / {active}</span><span className="status" role="status">{loading ? "Checking backend…" : status ? "Backend connected" : "Backend unavailable"}</span></header>
        <div className="content">
          <p className="eyebrow">CLIPLARD / DEVELOPMENT BUILD</p>
          <h1 id="workspace-heading" ref={pageHeading} tabIndex={-1}>{active}</h1><p className="muted">{description}</p>
          <div className="toolbar">
            <button disabled={loading || changing} onClick={() => { setConfirmResume(null); setEditor(null); setLoading(true); setRequest(n => n + 1); }}>{loading ? "Refreshing…" : "Refresh status"}</button>
            <span className="muted">Stored status records · does not verify live processes</span>
          </div>
          <p className="muted" role="status" aria-atomic="true" aria-label="Local write sessions">{sessionSummary({
            draft:draftCreation.state.state,
            reservation:reservation.state.state,
            metadata:metadataWrite.state.state,
            subtitle:subtitleWrite.state.state,
            subtitleExport:subtitleExport.state.state,
            timeline:timelineWrite.state.state,
            caption:captionWrite.state.state,
            branding:brandingWrite.state.state,
            learning:learningWrite.state.state,
            metadataImport:metadataImport.state.state,
          })}</p>
          <JournalRecoveryPanel controller={journalRecovery}/>
          {active!=="Publishing"&&draftCreation.state.state!=="idle"&&<section className="panel" aria-label="Local draft creation session"><p role="status">{draftCreation.state.state==="pending"?"Confirmed local draft creation is awaiting a result.":draftCreation.state.state==="uncertain"?"Local draft creation result unverified; inspect recorded drafts before retrying.":"A local simulated draft was saved in this session."}</p><button type="button" onClick={()=>navigate("Publishing")}>Review draft creation in Publishing</button></section>}
          <ReservationSessionPanel key={reservation.state.state==="idle"?"idle":reservation.state.reference.plan_sha256} controller={reservation} onCalendar={()=>navigate("Schedule")} onDismissed={restoreWorkspaceFocus}/>
          <MetadataWriteSessionPanel key={metadataWrite.state.state==="idle"?"idle":metadataWrite.state.reference.mode+":"+metadataWrite.state.reference.sha256} controller={metadataWrite} onPublishing={()=>navigate("Publishing")} onDismissed={restoreWorkspaceFocus}/>
          <SubtitleExportSessionPanel key={subtitleExport.state.state==="idle"?"idle":subtitleExport.state.reference.plan_sha256} controller={subtitleExport} onPublishing={()=>navigate("Publishing")} onDismissed={restoreWorkspaceFocus}/>
          <SubtitleWriteSessionPanel key={subtitleWrite.state.state==="idle"?"idle":subtitleWrite.state.reference.mode+":"+subtitleWrite.state.reference.sha256} controller={subtitleWrite} onPublishing={()=>navigate("Publishing")} onDismissed={restoreWorkspaceFocus}/>
          <LearningWriteSessionPanel key={learningWrite.state.state==="idle"?"idle":learningWrite.state.reference.campaign_id+":"+learningWrite.state.reference.revision} controller={learningWrite} onLocalAI={()=>navigate("Local AI")} onDismissed={restoreWorkspaceFocus}/>
          <BrandingWriteSessionPanel key={brandingWrite.state.state==="idle"?"idle":brandingWrite.state.reference.template_id+":"+brandingWrite.state.reference.revision} controller={brandingWrite} onClips={()=>navigate("Clips")} onDismissed={restoreWorkspaceFocus}/>
          <CaptionWriteSessionPanel key={captionWrite.state.state==="idle"?"idle":captionWrite.state.reference.operation+":"+captionWrite.state.reference.sha256} controller={captionWrite} onClips={()=>navigate("Clips")} onDismissed={restoreWorkspaceFocus}/>
          <TimelineWriteSessionPanel key={timelineWrite.state.state==="idle"?"idle":timelineWrite.state.reference.plan_sha256} controller={timelineWrite} onClips={()=>navigate("Clips")} onDismissed={restoreWorkspaceFocus}/>
          <MetadataImportSessionPanel key={metadataImport.state.state==="idle"?"idle":metadataImport.state.reference.plan_sha256} controller={metadataImport} onDiscovery={()=>navigate("Discovery")} onDismissed={restoreWorkspaceFocus}/>
          {active === "Dashboard" ? <>
            <section className="panel"><h2>Getting started</h2>
              <p>This development workspace uses local media, explicit permissions and simulated publishing only. These suggestions use global record counts, not workflow readiness.</p>
              {step==="checking"?<p role="status">Checking stored application status…</p>:
                step==="setup"?<><p>Backend status unavailable. Check the trusted interpreter and dedicated data-directory launch configuration. Use the offline CLI diagnostic if the bridge cannot start.</p>
                  <div className="toolbar"><button type="button" onClick={()=>navigate("Settings")}>Open setup diagnostics</button></div></>:
                step==="campaign"?<><p>No campaign is registered. Create a manual, paused campaign before configuring its discovery and processing policies.</p>
                  <div className="toolbar"><button type="button" onClick={()=>navigate("Campaigns")}>Open campaigns</button></div></>:
                step==="discovery"?<><p>No source videos are registered globally. Review a trusted local discovery folder and record appropriate reuse permissions separately.</p>
                  <div className="toolbar"><button type="button" onClick={()=>navigate("Discovery")}>Open discovery</button></div></>:
                <><p>Campaign and source records exist. Review each source permission and local AI setup before processing. Records alone do not establish eligibility, current bytes, model readiness or campaign association.</p>
                  <div className="toolbar"><button type="button" onClick={()=>navigate("Permissions")}>Review permissions</button><button type="button" onClick={()=>navigate("Local AI")}>Review local AI</button></div></>}
              {step!=="setup"&&<div className="toolbar"><button type="button" onClick={()=>navigate("Settings")}>Setup and prerequisites</button></div>}
            </section>
            <section className="metrics" aria-label="System overview">
              {[
                ["Source videos", status?.source_videos, "Registered local candidates"],
                ["Exported clips", status?.clips.exported, "Recorded finalized exports"],
                ["Awaiting review", status?.candidates.pending, "Pending clip candidates"],
                ["Queued media tasks", status ? status.media_tasks.transcribe.queued + status.media_tasks.render.queued : undefined, "Transcription and rendering"],
              ].map(([label, value, note]) =>
                <article className="panel metric" key={label}><h2>{label}</h2><strong>{value ?? "—"}</strong><p>{note}</p></article>)}
            </section>
            <section className="panel"><h2>Application status</h2>
              <dl><dt>Backend</dt><dd>{status?.version ?? "Unavailable"}</dd><dt>Publishing</dt><dd>Disabled</dd>
                <dt>Campaigns</dt><dd>{status?.campaign_count ?? "—"}</dd>
                <dt>Permission records</dt><dd>{status?.permission_records ?? "—"}</dd>
                <dt>Production transcripts</dt><dd>{status?.production_transcripts ?? "—"}</dd></dl>
              <p>Permission records are date-checked, not verified against current file bytes. Export counts are journal records, not live integrity checks.</p>
              {!status && !loading && <p>Check the matching backend, CLIPLARD_PYTHON and CLIPLARD_DESKTOP_DATA_DIR in the desktop launch environment.</p>}
            </section>
            <section className="panel"><h2>Discovery queue</h2>
              {status ? <dl>{jobStates.map(state => <div className="count-row" key={state}><dt>{state}</dt><dd>{status.discovery_jobs[state]}</dd></div>)}</dl> : <p>Backend unavailable.</p>}
              <p>Counts reflect stored states, including leases awaiting recovery.</p>
            </section>
          </> : active === "Campaigns" ? <section className="panel">
            <h2 ref={reviewFocus.fallback} tabIndex={-1}>Campaign progress</h2>
            <p role="status">{notice}</p>
            {status && <div className="toolbar"><button disabled={loading || changing || editor!==null || confirmResume!==null} onClick={e=>{reviewFocus.remember(e.currentTarget);setNotice("");setEditor({action:"create"});}}>New campaign</button></div>}
            {editor && <div ref={reviewFocus.region} tabIndex={-1} role="group" aria-label="Campaign editor" className="inline-review-focus"><CampaignEditor spec={editor} busy={changing || loading} onSave={payload=>void persistCampaign(payload)} onCancel={()=>setEditor(null)}/></div>}
            {confirmResume && <div ref={reviewFocus.region} tabIndex={-1} role="group" aria-label="Resume campaign confirmation" className="inline-review-focus"><div className="campaign"><h3>Resume {confirmResume.name}?</h3>
              <p>Enabled local workflows may run on future worker invocations. This does not start a worker or enable publishing.</p>
              <div className="toolbar"><button disabled={loading || changing} onClick={() => void applyState(confirmResume,false)}>Confirm resume</button>
                <button onClick={() => setConfirmResume(null)}>Cancel</button></div></div></div>}
            {!status ? <p role="status">{loading?"Loading campaigns…":"Backend unavailable."}</p> : status.campaigns.length === 0 ? <p>No campaigns registered. Select New campaign to get started.</p> : <>
              <p role="status">Showing {status.page * status.page_size + 1}–{status.page * status.page_size + status.campaigns.length} of {status.campaign_count} campaigns.</p>
              <div className="toolbar" role="group" aria-label="Campaign pagination">
                <button disabled={loading || changing || editor!==null || status.page === 0} onClick={() => goToPage(status.page - 1)}>Previous</button>
                <span>Page {status.page + 1} of {Math.ceil(status.campaign_count / status.page_size)}</span>
                <button disabled={loading || changing || editor!==null || status.page >= 40000 || (status.page + 1) * status.page_size >= status.campaign_count} onClick={() => goToPage(status.page + 1)}>Next</button>
              </div>
              <div className="campaign-list">{status.campaigns.map(c => <article className="campaign" key={c.id}>
                <h3>{c.name}</h3>
                <p>Campaign ID: <code>{c.id}</code></p>
                <p>{c.automation_mode.replaceAll("_"," ")} · {c.paused ? "Paused" : "Resumed"}</p>
                <div className="toolbar"><button disabled={loading || changing || editor!==null || confirmResume !== null} onClick={e => {
                  if (c.paused) {reviewFocus.remember(e.currentTarget);setConfirmResume(c);} else void applyState(c,true);
                }}>{c.paused ? "Resume campaign" : "Pause campaign"}</button>
                <button disabled={loading || changing || editor!==null || confirmResume!==null} onClick={e=>{reviewFocus.remember(e.currentTarget);void openEditor(c,"edit");}}>Edit</button>
                <button disabled={loading || changing || editor!==null || confirmResume!==null} onClick={e=>{reviewFocus.remember(e.currentTarget);void openEditor(c,"duplicate");}}>Duplicate</button><button disabled={loading||changing} onClick={()=>setWorkflowCampaign(workflowCampaign===c.id?null:c.id)}>{workflowCampaign===c.id?"Close workflow settings":"Workflow settings"}</button></div>
                <dl><dt>Discovered</dt><dd>{c.discovered_local}</dd><dt>Transcripts</dt><dd>{c.production_transcripts}</dd>
                  <dt>Awaiting review</dt><dd>{c.candidates.pending}</dd><dt>Approved</dt><dd>{c.candidates.approved}</dd>
                  <dt>Exported clips</dt><dd>{c.exported_clips}</dd></dl>
                <p>Enabled policies: {Object.entries(c.stage_enabled).filter(([,on]) => on).map(([stage]) => stage).join(", ") || "None"}</p>
                <QueueTable transcription={c.media_tasks.transcribe} render={c.media_tasks.render}/>
                {workflowCampaign===c.id&&<WorkflowPanel key={c.id} campaignId={c.id} refresh={request} onChanged={()=>{setRequest(n=>n+1);}}/>}
              </article>)}</div>
            </>}
          </section> : active === "Processing" ? <><section className="panel">
            <h2>Media processing queue</h2>
            {status ? <QueueTable transcription={status.media_tasks.transcribe} render={status.media_tasks.render}/> : <p>Backend unavailable.</p>}
            <p>Running records can include interrupted workers awaiting recovery.</p>
          </section><ProcessingTasks refresh={request} onChanged={()=>{setLoading(true);setRequest(n=>n+1);}}/><ScheduleReviewPanel key={"scheduler:"+reviewKey} mode="scheduler" source={reviewSource}/></> : active==="Discovery" ? <><MetadataImportPanel key={"import:"+reviewKey+":"+metadataImport.state.state} source={reviewSource} controller={metadataImport} onWriteStart={restoreWorkspaceFocus}/><MetadataLibraryPanel key={"metadata-library:"+reviewKey+":"+metadataImport.state.state+":"+(metadataImport.state.state==="idle"?"":metadataImport.state.reference.plan_sha256)} source={reviewSource} importPending={metadataImport.state.state==="pending"}/><DiscoveryFolders refresh={request} onChanged={()=>{setLoading(true);setRequest(n=>n+1);}}/><DiscoveryJobs refresh={request} onChanged={()=>{setLoading(true);setRequest(n=>n+1);}}/></> : active==="Schedule" ? <><ScheduleReviewPanel key={"schedule-scheduler:"+reviewKey} mode="scheduler" source={reviewSource}/><ScheduleReviewPanel key={"schedule-calendar:"+reviewKey} mode="calendar" source={reviewSource}/></> : active==="Analytics" ? <><AnalyticsPanel key={request}/><CampaignCostPanel key={reviewKey} source={reviewSource}/></> : active==="Publishing" ? <><MetadataEditorPanel key={"metadata:"+reviewKey+":"+metadataWrite.state.state+":"+(metadataTarget?metadataTarget.campaignId+":"+metadataTarget.targetId:"manual")} source={reviewSource} controller={metadataWrite} pinned={metadataTarget} onClearPinned={()=>setMetadataTarget(null)} onWriteStart={restoreWorkspaceFocus}/><SubtitleEditorPanel key={"subtitle:"+reviewKey+":"+subtitleWrite.state.state+":"+subtitleExport.state.state+":"+(subtitleTarget?subtitleTarget.campaignId+":"+subtitleTarget.targetId:"manual")} source={reviewSource} controller={subtitleWrite} exportController={subtitleExport} pinned={subtitleTarget} onClearPinned={()=>setSubtitleTarget(null)} onWriteStart={restoreWorkspaceFocus}/><DraftCreatePanel key={"create:"+reviewKey} source={reviewSource} creation={draftCreation}/><MockDraftPanel key={"draft:"+reviewKey} source={reviewSource} reservation={reservation}/><ScheduleReviewPanel key={"calendar:"+reviewKey} mode="calendar" source={reviewSource}/></> : active==="Accounts" ? <MockAccountsPanel/> : active==="Logs" ? <ActivityPanel/> : active==="Settings" ? <><SetupDiagnosticsPanel/><ResourceSettingsPanel/><BackupPanel/><MaintenancePanel/></> : active==="Local AI" ? <><LocalModels refresh={request}/><LearningInventoryPanel key={"learning:"+reviewKey+":"+learningWrite.state.state} source={reviewSource} controller={learningWrite} onWriteStart={restoreWorkspaceFocus}/></> : active==="Source videos"||active==="Permissions"||active==="Clips" ? <><MediaLibrary key={active} initialView={active==="Clips"?"candidates":"sources"} refresh={request} onMetadata={active==="Clips"?openCandidateMetadata:undefined} metadataBlocked={metadataWrite.state.state!=="idle"} onSubtitle={active==="Clips"?openExportSubtitle:undefined} subtitleBlocked={subtitleWrite.state.state!=="idle"||subtitleExport.state.state!=="idle"} onTimeline={active==="Clips"?openCandidateTimeline:undefined} timelineBlocked={timelineWrite.state.state!=="idle"} onCaption={active==="Clips"?openCandidateCaption:undefined} captionBlocked={captionWrite.state.state!=="idle"} onChanged={()=>{setLoading(true);setRequest(n=>n+1);}}/>{active==="Clips"&&<><TimelineEditorPanel key={"timeline:"+reviewKey+":"+timelineWrite.state.state+":"+(timelineTarget?timelineTarget.campaignId+":"+timelineTarget.targetId:"manual")} source={reviewSource} controller={timelineWrite} pinned={timelineTarget} onClearPinned={()=>setTimelineTarget(null)} onWriteStart={restoreWorkspaceFocus}/><CaptionEditorPanel key={"caption:"+reviewKey+":"+captionWrite.state.state+":"+(captionTarget?captionTarget.campaignId+":"+captionTarget.targetId:"manual")} source={reviewSource} controller={captionWrite} pinned={captionTarget} onClearPinned={()=>setCaptionTarget(null)} onWriteStart={restoreWorkspaceFocus}/><BrandingInventoryPanel key={"branding:"+reviewKey+":"+brandingWrite.state.state} source={reviewSource} controller={brandingWrite} onWriteStart={restoreWorkspaceFocus}/><ClipReviewPanel key={"clip:"+reviewKey} source={reviewSource}/><TranscriptQualityPanel key={"quality:"+reviewKey} source={reviewSource}/></>}</> : <section className="panel"><h2>Planned workspace</h2><p>This page is a navigation placeholder. Its controls and backend integration are not implemented.</p></section>}
        </div>
      </main>
    </div>
  );
}
