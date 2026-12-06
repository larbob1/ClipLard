import {useState,useRef} from "react";
import {CampaignReviewSelector,type CampaignReviewSource} from "./CampaignReviewSelector";
import {validScopedReviewTarget,matchesMetadataCandidate,type MetadataCandidateTarget} from "./campaignReviewSelection";
import {reviewMetadataEditor,browseMetadataEditor} from "./backend";
import {metadataPreparation,metadataSaveRequest,metadataApprovalRequest,validManualMetadata,metadataBrowseRequest,matchesMetadataBrowse,type MetadataBrowseResult,type MetadataPlatform,type MetadataEditorResult,type ManualMetadata} from "./metadataAuthoringContract";
import type {MetadataWriteController} from "./useMetadataWriteSession";

const platforms:MetadataPlatform[]=["youtube","instagram","facebook","tiktok","snapchat"];
const empty=()=>({title:"",description:"",hashtags:[]});
export function MetadataEditorPanel({source,controller,pinned=null,onClearPinned,onWriteStart}:{source:CampaignReviewSource;controller:MetadataWriteController;pinned?:MetadataCandidateTarget|null;onClearPinned?:()=>void;onWriteStart:()=>void}){
  const [campaign,setCampaign]=useState(pinned?.campaignId??""),[candidate,setCandidate]=useState(pinned?.targetId??"");
  const [platform,setPlatform]=useState<MetadataPlatform>("youtube");
  const [snapshot,setSnapshot]=useState<MetadataEditorResult|null>(null);
  const [history,setHistory]=useState<MetadataBrowseResult|null>(null),[suggestion,setSuggestion]=useState<MetadataBrowseResult|null>(null);
  const [title,setTitle]=useState(""),[description,setDescription]=useState(""),[tags,setTags]=useState("");
  const [saveAck,setSaveAck]=useState(false),[approveAck,setApproveAck]=useState(false);
  const [busy,setBusy]=useState(false),[notice,setNotice]=useState("");
  const editorHeading=useRef<HTMLHeadingElement>(null);
  const lock=useRef(false);
  const scoped=pinned?matchesMetadataCandidate(pinned,campaign,candidate):validScopedReviewTarget(source.status,source.loading,campaign,candidate);
  const selected=scoped&&snapshot?.campaign_id===campaign&&snapshot.candidate_id===candidate&&snapshot.platform===platform?snapshot:null;
  const blocked=busy||controller.state.state!=="idle";
  const page=selected&&history?.mode==="history"&&matchesMetadataBrowse(selected,history)?history.history:null;
  const cue=selected&&suggestion?.mode==="suggest"&&matchesMetadataBrowse(selected,suggestion)?suggestion.suggestion:null;
  const metadata:ManualMetadata={title,description,hashtags:tags.trim()?tags.trim().split(/\s+/):[]};
  const save=selected?metadataSaveRequest(selected,metadata,saveAck):null;
  const approval=selected?metadataApprovalRequest(selected,approveAck):null;
  function fields(v:ManualMetadata){setTitle(v.title);setDescription(v.description);setTags(v.hashtags.join(" "));}
  function clearBrowse(){setHistory(null);setSuggestion(null);}
  function clear(){clearBrowse();setSnapshot(null);fields(empty());setSaveAck(false);setApproveAck(false);setNotice("");}
  function edited(){setSaveAck(false);setApproveAck(false);setNotice("");}
  async function open(){
    if(lock.current||blocked||!scoped)return;
    lock.current=true;editorHeading.current?.focus();setBusy(true);clear();
    try{const value=await reviewMetadataEditor({mode:"open",campaign_id:campaign,candidate_id:candidate,platform});setSnapshot(value);fields(value.current?.metadata??empty());}
    catch{setNotice("Editor unavailable. Check the exact candidate, campaign, permission and approval state.");}
    finally{lock.current=false;setBusy(false);}
  }
  async function prepare(){
    if(lock.current||blocked||!selected||!validManualMetadata(metadata,platform))return;
    const request=metadataPreparation(selected,metadata);
    if(!request)return;
    lock.current=true;editorHeading.current?.focus();setBusy(true);edited();clearBrowse();setSnapshot(null);
    try{setSnapshot(await reviewMetadataEditor(request));}
    catch{setNotice("Preparation unavailable or revision changed. Reload the editor before preparing again.");}
    finally{lock.current=false;setBusy(false);}
  }
  async function browse(mode:"history"|"suggest",page=0){
    if(lock.current||blocked||!selected)return;
    const request=metadataBrowseRequest(selected,mode,page);
    if(!request)return;
    lock.current=true;editorHeading.current?.focus();setBusy(true);setNotice("");setSaveAck(false);setApproveAck(false);
    if(mode==="history")setHistory(null);else setSuggestion(null);
    try{
      const result=await browseMetadataEditor(request);
      if(!matchesMetadataBrowse(selected,result))throw Error("Metadata browse scope changed");
      if(result.mode==="history")setHistory(result);else setSuggestion(result);
    }catch{clearBrowse();setSnapshot(null);setNotice("History or suggestion unavailable. Reload current metadata before further editing.");}
    finally{lock.current=false;setBusy(false);}
  }
  function copySuggestion(){
    if(blocked||!selected||!cue?.metadata)return;
    fields(cue.metadata);edited();clearBrowse();
    setSnapshot({...selected,mode:"open",plan:null});
    setNotice("Exact cue copied into unsaved manual fields. Prepare a new revision before saving.");
  }
  async function write(kind:"save"|"approve"){
    const request=kind==="save"?save:approval;
    if(lock.current||blocked||!selected||!request||!controller.writeAvailable)return;
    lock.current=true;onWriteStart();setBusy(true);clearBrowse();setSnapshot(null);setSaveAck(false);setApproveAck(false);
    try{await controller.submit(request,selected);}
    finally{lock.current=false;setBusy(false);}
  }
  return <section className="panel" aria-label="Local metadata editor"><h2 id="metadata-editor-heading" tabIndex={-1} ref={editorHeading}>Local metadata editor</h2>
    <p>Author a new immutable metadata revision for an approved clip candidate. Select Edit metadata in the Clips library or enter an exact candidate ID manually. Saving and approving are separate local actions; existing drafts are not changed.</p>
    {!controller.writeAvailable&&<p role="status">Refresh the persistent journal inventory and review any unresolved metadata intent before saving or approving. Read-only preparation remains available.</p>}
    <form className="campaign-editor" aria-busy={busy} onSubmit={e=>{e.preventDefault();void open();}}>
      {pinned?<><p>Selected from approved candidate records in Clips.</p>
        <p>Campaign: <code>{campaign}</code> · Candidate: <code>{candidate}</code></p>
        <p>The recorded approval is not current eligibility; loading the editor rechecks local permission, candidate approval and provenance.</p>
        <button type="button" disabled={blocked} onClick={onClearPinned}>Clear selected candidate and enter an ID manually</button></>:<>
        <CampaignReviewSelector source={source} value={campaign} busy={blocked} onChange={id=>{clear();setCampaign(id);setCandidate("");}}/>
        <label>Candidate ID<input required maxLength={32} value={candidate} disabled={blocked} onChange={e=>{clear();setCandidate(e.target.value);}}/></label></>}
      <label>Fixture platform<select value={platform} disabled={blocked} onChange={e=>{clear();setPlatform(e.target.value as MetadataPlatform);}}>{platforms.map(p=><option key={p} value={p}>{p}</option>)}</select></label>
      <button type="submit" disabled={blocked||!scoped}>Load current metadata</button>
    </form>
    <p role="status">{busy?"Checking exact local metadata…":notice||(!selected?"Load the editor to begin or reload after reviewing a write.":"Current metadata snapshot loaded.")}</p>
    {selected&&<div className="campaign">
      <p>Base SHA-256: <code>{selected.base_sha256}</code></p>
      {selected.current?<><h3>Current saved revision {selected.current.revision}</h3>
        <p>{selected.current.stale?"Stale provenance":selected.current.approved?"Approved locally":"Not approved"} · {selected.current.origin}</p>
        <p>SHA-256: <code>{selected.current.sha256}</code></p>
        <p>Saved title: {selected.current.metadata.title}</p><p>Saved description: {selected.current.metadata.description||"Empty"}</p>
        <p>Saved hashtags: {selected.current.metadata.hashtags.join(" ")||"None"}</p>
        {metadataApprovalRequest(selected,true)&&<><label><input type="checkbox" checked={approveAck} disabled={blocked} onChange={e=>setApproveAck(e.target.checked)}/>I reviewed the saved revision shown above (not unsaved edits) and approve it locally.</label>
          <button type="button" disabled={blocked||!approval||!controller.writeAvailable} onClick={()=>void write("approve")}>Approve exact saved revision</button></>}
      </>:<p>No saved revision.</p>}
      <div className="campaign"><h3>Saved revision history</h3>
        <p>Historical approval is not current approval authority. These records cannot be modified or approved from history.</p>
        <button type="button" disabled={blocked} onClick={()=>void browse("history",page?.page??0)}>Load revision history</button>
        {page&&<><p>{page.total} saved revisions · page {page.page+1} of {Math.max(1,Math.ceil(page.total/5))}</p>
          {page.items.map(item=><article key={item.revision}><h4>Revision {item.revision}{item.revision===page.total?" (latest observed)":""}</h4>
            <p>{item.stale?"Stale provenance":item.approved_at===null?"No recorded approval":"Recorded approval"} · {item.origin} · saved {new Date(item.created_at*1000).toISOString()}</p>
            <p>Title: {item.metadata.title}</p><p>Description: {item.metadata.description||"Empty"}</p><p>Hashtags: {item.metadata.hashtags.join(" ")||"None"}</p>
            <p>SHA-256: <code>{item.sha256}</code></p></article>)}
          <div className="toolbar"><button type="button" disabled={blocked||page.page===0} onClick={()=>void browse("history",page.page-1)}>Previous revisions</button>
            <button type="button" disabled={blocked||(page.page+1)*5>=page.total} onClick={()=>void browse("history",page.page+1)}>Next revisions</button></div></>}
      </div>
      <div className="campaign"><h3>Source-grounded suggestion</h3>
        <p>Deterministic exact transcript cue, not AI-generated claims or verified semantic accuracy. Copying replaces unsaved manual fields only.</p>
        <button type="button" disabled={blocked} onClick={()=>void browse("suggest")}>Find exact cue suggestion</button>
        {cue&&(cue.metadata?<><p>Title: {cue.metadata.title}</p><p>Description: {cue.metadata.description||"Empty"}</p>
          <button type="button" disabled={blocked} onClick={copySuggestion}>Replace unsaved fields with suggestion</button></>:<p>No supported complete cue fits the fixture limits.</p>)}
      </div>
      <h3>Prepare new manual revision</h3>
      <form className="campaign-editor" onSubmit={e=>{e.preventDefault();void prepare();}}>
        <label>Title<input required maxLength={200} value={title} disabled={blocked} onChange={e=>{edited();setTitle(e.target.value);}}/></label>
        <label>Description<textarea maxLength={10000} value={description} disabled={blocked} onChange={e=>{edited();setDescription(e.target.value);}}/></label>
        <label>Hashtag candidates (space separated)<input maxLength={420} value={tags} disabled={blocked} onChange={e=>{edited();setTags(e.target.value);}}/></label>
        <p>{Array.from(title).length} title characters · {Array.from(description).length} description characters · {metadata.hashtags.length} hashtags. Conservative fixture limits apply.</p>
        <button type="submit" disabled={blocked||!validManualMetadata(metadata,platform)||!metadataPreparation(selected,metadata)}>Prepare read-only revision</button>
      </form>
      {selected.plan&&metadataSaveRequest(selected,metadata,true)&&<div className="campaign"><h4>Review prepared revision {selected.plan.next_revision}</h4>
        <p>Title: {selected.plan.metadata.title}</p><p>Description: {selected.plan.metadata.description||"Empty"}</p><p>Hashtags: {selected.plan.metadata.hashtags.join(" ")||"None"}</p>
        <p>Plan SHA-256: <code>{selected.plan.plan_sha256}</code></p>
        <p>Exact cue match: {selected.plan.extractive_match?"Yes":"No"}. Semantic accuracy is not verified.</p>
        <label><input type="checkbox" checked={saveAck} disabled={blocked} onChange={e=>setSaveAck(e.target.checked)}/>Save this exact metadata as a new unapproved revision.</label>
        <button type="button" disabled={blocked||!save||!controller.writeAvailable} onClick={()=>void write("save")}>Confirm local revision save</button>
      </div>}
      <p>Local metadata approval is not publication permission. No platform contact, upload or publishing.</p>
    </div>}
  </section>;
}

export function MetadataWriteSessionPanel({controller,onPublishing,onDismissed}:{controller:MetadataWriteController;onPublishing:()=>void;onDismissed:()=>void}){
  const [ack,setAck]=useState(false);
  const state=controller.state,check=controller.recovery;
  if(state.state==="idle")return null;
  const r=state.reference;
  const checking=check.state==="checking";
  return <section className="panel" aria-label="Local metadata write session">
    <h2>Metadata {r.mode==="save"?"save":"approval"} — {state.state==="verified"?"verified":state.state==="pending"?"pending":"unverified"}</h2>
    <p>Campaign: <code>{r.campaign_id}</code> · Candidate: <code>{r.candidate_id}</code> · {r.platform} · revision {r.revision}</p>
    <p>Expected SHA-256: <code>{r.sha256}</code></p>
    <p role="status">{state.state==="pending"?"Waiting for exact local receipt.":state.state==="verified"?"Exact local receipt verified. Review and acknowledge the persistent journal intent, refresh its inventory, and reload the editor for further work.":"The operation may have written locally. Do not retry. Inspect the exact historical revision before another write."}</p>
    {state.state!=="pending"&&<p>The persistent journal is separate from this session. Dismissing this session does not clear a journal intent. Refresh the journal inventory and explicitly review any unresolved record before another write.</p>}
    {state.state==="uncertain"&&<>
      <button type="button" disabled={checking} onClick={()=>{setAck(false);void controller.inspect();}}>{checking?"Inspecting historical metadata references…":"Inspect exact revision and approval (read only)"}</button>
      <p role="status">{checking?"Checking recorded payload integrity.":check.state==="unavailable"?"Inspection unavailable; no outcome inferred. Retry only the read-only inspection.":check.state==="observed"?"Recorded observation available; the originating write remains uncertain.":""}</p>
      {check.state==="observed"&&check.owner===state&&<>
        <p>Observed {new Date(check.result.observed_at*1000).toISOString()} · candidate recorded state: {check.result.candidate_state}.</p>
        <p>Exact revision observation: {check.result.status} · approval observation: {check.result.approval_status}.</p>
        <p>Target revision: {check.result.target?.revision??"Absent"} · <code>{check.result.target?.sha256??"No digest"}</code></p>
        <p>Target recorded approval: {check.result.target?.approved_at==null?"Not recorded":new Date(check.result.target.approved_at*1000).toISOString()}.</p>
        <p>Latest recorded head: {check.result.head?.revision??"None"} · <code>{check.result.head?.sha256??"No digest"}</code></p>
        <p>Stored payload integrity was checked, not source bytes or current eligibility. Matching records or approvals may result from another operation. Absence does not prove failure.</p>
        <label><input type="checkbox" checked={ack} onChange={e=>setAck(e.target.checked)}/>I reviewed the recorded observation and understand the original write outcome remains uncertain.</label>
      </>}
    </>}
    {state.state!=="pending"&&<><button type="button" onClick={onPublishing}>Open Publishing</button><button type="button" disabled={checking||state.state==="uncertain"&&(!ack||check.state!=="observed"||check.owner!==state)} onClick={()=>{if(controller.reset(ack)){setAck(false);onDismissed();}}}>Dismiss session and require fresh editor load</button></>}
    <p>App-session guard only; not restart durable. No automatic retry.</p>
  </section>;
}
