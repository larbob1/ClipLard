import {useRef,useState} from "react";
import {CampaignReviewSelector,type CampaignReviewSource} from "./CampaignReviewSelector";
import {validScopedReviewTarget,matchesMetadataCandidate,type MetadataCandidateTarget} from "./campaignReviewSelection";
import {reviewTimelineEdit} from "./backend";
import {timelineGeometryChoices,timelineGeometryFor,timelinePreparation,timelineSaveRequest,sameTimelineBase,nextTimelineFrame,timelineDecisionFits,type TimelineDecision,type TimelineResult,type TimelineFrame} from "./timelineEditorContract";
import type {TimelineWriteController} from "./useTimelineWriteSession";

const numberValue=(value:string)=>/^\d+$/.test(value)?Number(value):NaN;
const show=(value:number)=>Number.isFinite(value)?String(value):"";
const stamp=(ms:number)=>(ms/1000).toFixed(3)+" s";

export function TimelineEditorPanel({source,controller,pinned=null,onClearPinned,onWriteStart}:{source:CampaignReviewSource;controller:TimelineWriteController;pinned?:MetadataCandidateTarget|null;onClearPinned:()=>void;onWriteStart:()=>void}){
  const [campaign,setCampaign]=useState(pinned?.campaignId??""),[candidate,setCandidate]=useState(pinned?.targetId??"");
  const [snapshot,setSnapshot]=useState<TimelineResult|null>(null),[decision,setDecision]=useState<TimelineDecision|null>(null);
  const [frameIndex,setFrameIndex]=useState(0),[ack,setAck]=useState(false),[busy,setBusy]=useState(false),[notice,setNotice]=useState("");
  const editorHeading=useRef<HTMLHeadingElement>(null);
  const lock=useRef(false),keyframeHeading=useRef<HTMLHeadingElement>(null);
  const scoped=pinned?matchesMetadataCandidate(pinned,campaign,candidate):validScopedReviewTarget(source.status,source.loading,campaign,candidate);
  const selected=scoped&&snapshot?.campaign_id===campaign&&snapshot.candidate_id===candidate?snapshot:null;
  const blocked=busy||controller.state.state!=="idle";
  const g=selected&&decision?timelineGeometryFor(selected,decision):null;
  const prepare=selected&&decision?timelinePreparation(selected,decision):null;
  const save=selected&&decision?timelineSaveRequest(selected,decision,ack):null;
  const valid=!!selected&&!!decision&&timelineDecisionFits(decision,selected.candidate_start_ms,selected.candidate_end_ms,g);
  const frame=decision?.keyframes[frameIndex];
  const nextFrame=decision?nextTimelineFrame(decision,g):null;
  function clear(){setSnapshot(null);setDecision(null);setFrameIndex(0);setAck(false);setNotice("");}
  function edit(d:TimelineDecision){setDecision(d);setAck(false);setNotice("");setSnapshot(s=>s?{...s,mode:"open",plan:null}:null);}
  async function open(){
    if(lock.current||blocked||!scoped)return;
    lock.current=true;editorHeading.current?.focus();setBusy(true);clear();
    try{
      const result=await reviewTimelineEdit({mode:"open",campaign_id:campaign,candidate_id:candidate});
      setSnapshot(result);setDecision(structuredClone(result.decision));
    }catch{setNotice("Timeline unavailable. Check candidate approval, current source permission and integrity, and campaign state.");}
    finally{lock.current=false;setBusy(false);}
  }
  async function prepareRevision(){
    if(lock.current||blocked||!selected||!prepare)return;
    lock.current=true;editorHeading.current?.focus();setBusy(true);setAck(false);setNotice("");setSnapshot(null);
    try{
      const result=await reviewTimelineEdit(prepare);
      if(!sameTimelineBase(selected,result))throw Error("Timeline base changed");
      setSnapshot(result);
    }catch{setNotice("Preparation failed or source/revision changed. Reload the editor before editing further.");}
    finally{lock.current=false;setBusy(false);}
  }
  async function commit(){
    if(lock.current||blocked||!selected||!save)return;
    lock.current=true;onWriteStart();setBusy(true);
    try{await controller.submit(save,selected);clear();}
    finally{lock.current=false;setBusy(false);}
  }
  function chooseCrop(id:string){
    if(!decision||!selected)return;
    const choice=timelineGeometryChoices(selected).find(x=>x.id===id);
    edit({...decision,crop_plan_id:choice?.id??null,crop_plan_sha256:choice?.sha256??null,
      keyframes:choice?[{time_ms:0,x:choice.initial_x,y:choice.initial_y}]:[]});setFrameIndex(0);
  }
  function editFrame(i:number,field:keyof TimelineFrame,value:string){
    if(!decision)return;
    edit({...decision,keyframes:decision.keyframes.map((k,j)=>j===i?{...k,[field]:numberValue(value)}:k)});
  }
  return <section className="panel" aria-label="Non-destructive timeline editor">
    <h2 id="timeline-editor-heading" tabIndex={-1} ref={editorHeading}>Timeline editor</h2>
    <p>Trim an approved candidate and edit crop keyframes against recorded geometry. Edits are separate local revisions, not rendered video. Loading checks current source and permission.</p>
    <form className="campaign-editor" aria-busy={busy} onSubmit={e=>{e.preventDefault();void open();}}>
      {pinned?<><p>Selected from approved candidate records.</p><p>Campaign: <code>{campaign}</code> · Candidate: <code>{candidate}</code></p>
        <button type="button" disabled={blocked} onClick={onClearPinned}>Clear selected candidate and enter an ID manually</button></>:<>
        <CampaignReviewSelector source={source} value={campaign} busy={blocked} onChange={id=>{clear();setCampaign(id);setCandidate("");}}/>
        <label>Candidate ID<input required maxLength={32} value={candidate} disabled={blocked} onChange={e=>{clear();setCandidate(e.target.value);}}/></label>
      </>}
      <button type="submit" disabled={blocked||!scoped}>Load timeline editor</button>
    </form>
    <p role="status">{busy?"Checking local timeline records…":notice||(!selected?"Load an approved candidate to begin.":"Timeline snapshot loaded.")}</p>
    {selected&&decision&&<div className="campaign">
      <p>Approved source interval: {stamp(selected.candidate_start_ms)} – {stamp(selected.candidate_end_ms)}. Head: {selected.head?.revision??"None"} · {selected.status}.</p>
      {selected.status==="stale"&&<p>Previous revision is stale; the editor starts from the current approved candidate bounds, not the stale editing decision.</p>}
      <p>Base SHA-256: <code>{selected.base_sha256}</code></p>
      <form className="campaign-editor" onSubmit={e=>{e.preventDefault();void prepareRevision();}}>
        <h3>Trim (absolute source milliseconds)</h3>
        <label>Start (ms)<input type="number" min={selected.candidate_start_ms} max={selected.candidate_end_ms-1000} step={1} required value={show(decision.start_ms)} disabled={blocked} onChange={e=>edit({...decision,start_ms:numberValue(e.target.value)})}/></label>
        <label>End (ms)<input type="number" min={selected.candidate_start_ms+1000} max={selected.candidate_end_ms} step={1} required value={show(decision.end_ms)} disabled={blocked} onChange={e=>edit({...decision,end_ms:numberValue(e.target.value)})}/></label>
        <button type="button" disabled={blocked} onClick={()=>edit({...decision,start_ms:selected.candidate_start_ms,end_ms:selected.candidate_end_ms})}>Reset trim to approved range</button>
        {Number.isSafeInteger(decision.start_ms)&&Number.isSafeInteger(decision.end_ms)&&decision.start_ms>=selected.candidate_start_ms&&decision.end_ms<=selected.candidate_end_ms&&decision.end_ms-decision.start_ms>=1000&&<>
          <svg viewBox="0 0 1000 80" width="100%" role="img" aria-label="Schematic selected trim and keyframe positions">
            <rect x="0" y="28" width="1000" height="24" fill="currentColor" opacity=".15"/>
            <rect x={(decision.start_ms-selected.candidate_start_ms)/(selected.candidate_end_ms-selected.candidate_start_ms)*1000} y="28"
              width={(decision.end_ms-decision.start_ms)/(selected.candidate_end_ms-selected.candidate_start_ms)*1000} height="24" fill="currentColor" opacity=".55"/>
            {decision.keyframes.filter(k=>Number.isSafeInteger(k.time_ms)&&k.time_ms>=0&&k.time_ms<decision.end_ms-decision.start_ms).map((k,i)=><line key={i} x1={(decision.start_ms+k.time_ms-selected.candidate_start_ms)/(selected.candidate_end_ms-selected.candidate_start_ms)*1000} x2={(decision.start_ms+k.time_ms-selected.candidate_start_ms)/(selected.candidate_end_ms-selected.candidate_start_ms)*1000} y1="15" y2="65" stroke="currentColor" strokeWidth="3"/>)}
          </svg>
          <p>Selected duration: {stamp(decision.end_ms-decision.start_ms)}. Schematic only; vertical marks represent keyframes.</p>
        </>}
        <h3 ref={keyframeHeading} tabIndex={-1} className="inline-review-focus">Crop geometry and trim-relative keyframes</h3>
        <label>Recorded crop plan<select value={decision.crop_plan_id??""} disabled={blocked} onChange={e=>chooseCrop(e.target.value)}>
          <option value="">No manual crop</option>{timelineGeometryChoices(selected).map(x=><option key={x.id} value={x.id}>{x.id} · {x.width} × {x.height}</option>)}
        </select></label>
        {selected.invalid_crop_plans>0&&<p>{selected.invalid_crop_plans} stale or invalid crop plans omitted.</p>}
        {selected.crop_plans_truncated&&<p>Recent crop plans only; older active geometry is included separately.</p>}
        <p>Changing the crop plan resets keyframes. Changing the trim retains existing trim-relative times; adjust invalid times before preparing.</p>
        {g&&<>
          <p>Source geometry {g.source_width} × {g.source_height}; fixed crop {g.width} × {g.height}. Coordinates must be even and remain inside source bounds.</p>
          {frame&&Number.isSafeInteger(frame.x)&&Number.isSafeInteger(frame.y)&&frame.x>=0&&frame.y>=0&&frame.x<=g.source_width-g.width&&frame.y<=g.source_height-g.height&&<svg viewBox={`0 0 ${g.source_width} ${g.source_height}`} width="100%" height="200" role="img" aria-label="Schematic crop position for selected keyframe">
            <rect width={g.source_width} height={g.source_height} fill="currentColor" opacity=".12"/><rect x={frame.x} y={frame.y} width={g.width} height={g.height} fill="currentColor" opacity=".55" stroke="currentColor" strokeWidth="4"/>
          </svg>}
          <p>Geometry diagram only, not a decoded video frame.</p>
          <div className="table-wrap" role="region" aria-label="Editable crop keyframes" tabIndex={0}><table><caption>Keyframes: time relative to trim start, pixels in source coordinates</caption>
            <thead><tr><th scope="col">Frame</th><th scope="col">Time (ms)</th><th scope="col">X</th><th scope="col">Y</th><th scope="col">Actions</th></tr></thead>
            <tbody>{decision.keyframes.map((k,i)=><tr key={i}><th scope="row">{i+1}</th>
              <td><input aria-label={"Keyframe "+(i+1)+" time"} type="number" min={0} step={1} value={show(k.time_ms)} disabled={blocked||i===0} onChange={e=>editFrame(i,"time_ms",e.target.value)}/></td>
              <td><input aria-label={"Keyframe "+(i+1)+" x"} type="number" min={0} max={g.source_width-g.width} step={2} value={show(k.x)} disabled={blocked} onChange={e=>editFrame(i,"x",e.target.value)}/></td>
              <td><input aria-label={"Keyframe "+(i+1)+" y"} type="number" min={0} max={g.source_height-g.height} step={2} value={show(k.y)} disabled={blocked} onChange={e=>editFrame(i,"y",e.target.value)}/></td>
              <td><button type="button" disabled={blocked} aria-label={"View position for keyframe "+(i+1)} aria-pressed={frameIndex===i} onClick={()=>setFrameIndex(i)}>View position</button>
              <button type="button" disabled={blocked||i===0} aria-label={"Remove keyframe "+(i+1)} onClick={()=>{keyframeHeading.current?.focus();edit({...decision,keyframes:decision.keyframes.filter((_,j)=>j!==i)});setFrameIndex(0);}}>Remove</button></td></tr>)}</tbody>
          </table></div>
          <button type="button" disabled={blocked||!nextFrame} onClick={()=>{if(nextFrame){edit({...decision,keyframes:[...decision.keyframes,nextFrame]});setFrameIndex(decision.keyframes.length);}}}>Add keyframe</button>
        </>}
        <p role="status">{decision.keyframes.length} {decision.keyframes.length===1?"keyframe":"keyframes"}. {valid?"":"Trim or crop keyframes are outside supported bounds. Correct values before preparing."}</p>
        <button type="submit" disabled={blocked||!prepare}>Prepare timeline revision (read only)</button>
      </form>
      {selected.plan&&timelineSaveRequest(selected,decision,true)&&<div className="campaign">
        <h3>Prepared revision {selected.plan.next_revision}</h3><p>{stamp(selected.plan.duration_ms)} · {decision.keyframes.length} keyframes.</p>
        <p>Plan SHA-256: <code>{selected.plan.plan_sha256}</code></p><p>Revision SHA-256: <code>{selected.plan.payload_sha256}</code></p>
        <label><input type="checkbox" checked={ack} disabled={blocked} onChange={e=>setAck(e.target.checked)}/>I reviewed the exact trim and crop keyframes and confirm saving a new local revision.</label>
        <button type="button" disabled={blocked||!save} onClick={()=>void commit()}>Confirm timeline save</button>
      </div>}
      <h3>Recorded revision history</h3>
      {selected.history_truncated&&<p>Showing the most recent 25 revisions.</p>}
      {selected.history.length?<div className="table-wrap" role="region" aria-label="Timeline revision history" tabIndex={0}><table><caption>Historical revision references, not current rendering approval</caption>
        <thead><tr><th scope="col">Revision</th><th scope="col">Created UTC</th><th scope="col">SHA-256</th></tr></thead><tbody>{selected.history.map(h=><tr key={h.revision}><th scope="row">{h.revision}</th><td>{new Date(h.created_at*1000).toISOString()}</td><td><code>{h.sha256}</code></td></tr>)}</tbody>
      </table></div>:<p>No saved revisions.</p>}
      <p>Saving does not modify the approved candidate, source video or export. Manual crop rendering and caption compatibility remain unverified.</p>
    </div>}
  </section>;
}
export function TimelineWriteSessionPanel({controller,onClips,onDismissed}:{controller:TimelineWriteController;onClips:()=>void;onDismissed:()=>void}){
  const [ack,setAck]=useState(false),state=controller.state;
  if(state.state==="idle")return null;
  const r=state.reference,check=controller.recovery,checking=check.state==="checking";
  return <section className="panel" aria-label="Timeline write session">
    <h2>Timeline save — {state.state}</h2><p>Campaign <code>{r.campaign_id}</code> · Candidate <code>{r.candidate_id}</code> · Revision {r.revision}</p>
    <p>Expected SHA-256: <code>{r.sha256}</code></p>
    <p role="status">{state.state==="pending"?"Waiting for exact local receipt.":state.state==="verified"?"Exact revision receipt verified. Reload the editor before further edits.":"The save may have written locally. Do not retry. Inspect the exact recorded revision before another save."}</p>
    {state.state==="verified"&&<><label><input type="checkbox" checked={ack} onChange={e=>setAck(e.target.checked)}/>I reviewed the saved revision receipt.</label>
      <button type="button" disabled={!ack} onClick={()=>{if(controller.dismiss(ack)){setAck(false);onDismissed();}}}>Dismiss receipt and require fresh editor load</button></>}
    {state.state==="uncertain"&&<>
      <button type="button" disabled={checking} onClick={()=>{setAck(false);void controller.inspect();}}>{checking?"Inspecting recorded revisions…":"Inspect exact revision (read only)"}</button>
      <p role="status">{checking?"Checking stored payload integrity.":check.state==="unavailable"?"Inspection unavailable; no outcome inferred. Retry only the read-only inspection.":check.state==="observed"?"Recorded observation available. It does not prove the original save succeeded or failed.":""}</p>
      {check.state==="observed"&&<>
        <p>Observed {new Date(check.result.observed_at*1000).toISOString()} · candidate recorded state: {check.result.candidate_state}.</p>
        <p>Expected revision observation: {check.result.status}.</p>
        <p>Exact revision: {check.result.target?.revision??"Absent"} · <code>{check.result.target?.sha256??"No digest"}</code></p>
        <p>Latest recorded head: {check.result.head?.revision??"None"} · <code>{check.result.head?.sha256??"No digest"}</code></p>
        <p>Stored payloads were checked, not source bytes or current eligibility. A matching historical revision may have been written by another operation.</p>
        <label><input type="checkbox" checked={ack} onChange={e=>setAck(e.target.checked)}/>I reviewed the recorded observation and understand that the original save remains uncertain.</label>
        <button type="button" disabled={!ack} onClick={()=>{if(controller.dismiss(ack)){setAck(false);onDismissed();}}}>Acknowledge observation and require fresh editor load</button>
      </>}
    </>}
    <button type="button" onClick={onClips}>Open Clips</button>
    <p>App-session protection only, not restart durable. No automatic retry or rendering.</p>
  </section>;
}
