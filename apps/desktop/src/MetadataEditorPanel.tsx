import {useState,useRef} from "react";
import {CampaignReviewSelector,type CampaignReviewSource} from "./CampaignReviewSelector";
import {validScopedReviewTarget} from "./campaignReviewSelection";
import {reviewMetadataEditor} from "./backend";
import {metadataPreparation,metadataSaveRequest,metadataApprovalRequest,validManualMetadata,type MetadataPlatform,type MetadataEditorResult,type ManualMetadata} from "./metadataAuthoringContract";
import type {MetadataWriteController} from "./useMetadataWriteSession";

const platforms:MetadataPlatform[]=["youtube","instagram","facebook","tiktok","snapchat"];
const empty=()=>({title:"",description:"",hashtags:[]});
export function MetadataEditorPanel({source,controller}:{source:CampaignReviewSource;controller:MetadataWriteController}){
  const [campaign,setCampaign]=useState(""),[candidate,setCandidate]=useState("");
  const [platform,setPlatform]=useState<MetadataPlatform>("youtube");
  const [snapshot,setSnapshot]=useState<MetadataEditorResult|null>(null);
  const [title,setTitle]=useState(""),[description,setDescription]=useState(""),[tags,setTags]=useState("");
  const [saveAck,setSaveAck]=useState(false),[approveAck,setApproveAck]=useState(false);
  const [busy,setBusy]=useState(false),[notice,setNotice]=useState("");
  const lock=useRef(false);
  const scoped=validScopedReviewTarget(source.status,source.loading,campaign,candidate);
  const selected=scoped&&snapshot?.campaign_id===campaign&&snapshot.candidate_id===candidate&&snapshot.platform===platform?snapshot:null;
  const blocked=busy||controller.state.state!=="idle";
  const metadata:ManualMetadata={title,description,hashtags:tags.trim()?tags.trim().split(/\s+/):[]};
  const save=selected?metadataSaveRequest(selected,metadata,saveAck):null;
  const approval=selected?metadataApprovalRequest(selected,approveAck):null;
  function fields(v:ManualMetadata){setTitle(v.title);setDescription(v.description);setTags(v.hashtags.join(" "));}
  function clear(){setSnapshot(null);fields(empty());setSaveAck(false);setApproveAck(false);setNotice("");}
  function edited(){setSaveAck(false);setApproveAck(false);setNotice("");}
  async function open(){
    if(lock.current||blocked||!scoped)return;
    lock.current=true;setBusy(true);clear();
    try{const value=await reviewMetadataEditor({mode:"open",campaign_id:campaign,candidate_id:candidate,platform});setSnapshot(value);fields(value.current?.metadata??empty());}
    catch{setNotice("Editor unavailable. Check the exact candidate, campaign, permission and approval state.");}
    finally{lock.current=false;setBusy(false);}
  }
  async function prepare(){
    if(lock.current||blocked||!selected||!validManualMetadata(metadata,platform))return;
    const request=metadataPreparation(selected,metadata);
    if(!request)return;
    lock.current=true;setBusy(true);edited();setSnapshot(null);
    try{setSnapshot(await reviewMetadataEditor(request));}
    catch{setNotice("Preparation unavailable or revision changed. Reload the editor before preparing again.");}
    finally{lock.current=false;setBusy(false);}
  }
  async function write(kind:"save"|"approve"){
    const request=kind==="save"?save:approval;
    if(lock.current||blocked||!selected||!request)return;
    lock.current=true;setBusy(true);setSnapshot(null);setSaveAck(false);setApproveAck(false);
    try{await controller.submit(request,selected);}
    finally{lock.current=false;setBusy(false);}
  }
  return <section className="panel" aria-label="Local metadata editor"><h2>Local metadata editor</h2>
    <p>Author a new immutable metadata revision for an approved clip candidate. Enter the exact candidate ID from Clips. Saving and approving are separate local actions; existing drafts are not changed.</p>
    <form className="campaign-editor" aria-busy={busy} onSubmit={e=>{e.preventDefault();void open();}}>
      <CampaignReviewSelector source={source} value={campaign} busy={blocked} onChange={id=>{clear();setCampaign(id);setCandidate("");}}/>
      <label>Candidate ID<input required maxLength={32} value={candidate} disabled={blocked} onChange={e=>{clear();setCandidate(e.target.value);}}/></label>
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
          <button type="button" disabled={blocked||!approval} onClick={()=>void write("approve")}>Approve exact saved revision</button></>}
      </>:<p>No saved revision.</p>}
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
        <button type="button" disabled={blocked||!save} onClick={()=>void write("save")}>Confirm local revision save</button>
      </div>}
      <p>Local metadata approval is not publication permission. No platform contact, upload or publishing.</p>
    </div>}
  </section>;
}

export function MetadataWriteSessionPanel({controller,onPublishing}:{controller:MetadataWriteController;onPublishing:()=>void}){
  const [ack,setAck]=useState(false);
  const state=controller.state,check=controller.recovery;
  if(state.state==="idle")return null;
  const r=state.reference;
  const checking=check.state==="checking";
  return <section className="panel" aria-label="Local metadata write session">
    <h2>Metadata {r.mode==="save"?"save":"approval"} — {state.state==="verified"?"verified":state.state==="pending"?"pending":"unverified"}</h2>
    <p>Campaign: <code>{r.campaign_id}</code> · Candidate: <code>{r.candidate_id}</code> · {r.platform} · revision {r.revision}</p>
    <p>Expected SHA-256: <code>{r.sha256}</code></p>
    <p role="status">{state.state==="pending"?"Waiting for exact local receipt.":state.state==="verified"?"Exact local receipt verified. Reload the editor for further work.":"The operation may have written locally. Inspect the recorded head before another write."}</p>
    {state.state==="uncertain"&&<>
      <button type="button" disabled={checking} onClick={()=>{setAck(false);void controller.inspect();}}>{checking?"Reading recorded head…":"Inspect exact recorded head"}</button>
      <p role="status">{checking?"Reading local snapshot…":check.state==="unavailable"?"Recorded head unavailable. No outcome inferred.":check.state==="observed"?check.matches?"Current head matches the expected outcome; this does not prove which operation wrote it.":"Current head does not match the expected outcome; this is not proof of failure.":""}</p>
      {check.state==="observed"&&<p>Current revision: {check.revision??"None"} · {check.approved?"Approved":"Not approved"} · <code>{check.sha256??"No digest"}</code></p>}
      <label><input type="checkbox" checked={ack} disabled={checking||check.state==="idle"} onChange={e=>setAck(e.target.checked)}/>I reviewed the inspection result and understand the original write outcome remains uncertain.</label>
    </>}
    {state.state!=="pending"&&<><button type="button" onClick={onPublishing}>Open Publishing</button><button type="button" disabled={checking||state.state==="uncertain"&&(!ack||check.state==="idle")} onClick={()=>{if(controller.reset(ack))setAck(false);}}>Dismiss session and require fresh editor load</button></>}
    <p>App-session guard only; not restart durable. No automatic retry.</p>
  </section>;
}
