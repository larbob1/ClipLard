import {useRef,useState} from "react";
import {CampaignReviewSelector,type CampaignReviewSource} from "./CampaignReviewSelector";
import {validScopedReviewTarget,matchesMetadataCandidate,type MetadataCandidateTarget} from "./campaignReviewSelection";
import {reviewCaptionEdit} from "./backend";
import {captionPreparation,captionSaveRequest,captionApprovalRequest,sameCaptionSnapshot,validCaptionCues,type CaptionMode,type CaptionCue,type CaptionResult} from "./captionEditorContract";
import type {CaptionWriteController} from "./useCaptionWriteSession";
const numeric=(v:string)=>/^\d+$/.test(v)?Number(v):NaN;
const display=(n:number)=>Number.isFinite(n)?String(n):"";

export function CaptionEditorPanel({source,controller,pinned=null,onClearPinned,onWriteStart}:{source:CampaignReviewSource;controller:CaptionWriteController;pinned?:MetadataCandidateTarget|null;onClearPinned:()=>void;onWriteStart:()=>void}){
  const [campaign,setCampaign]=useState(pinned?.campaignId??""),[candidate,setCandidate]=useState(pinned?.targetId??"");
  const [captionMode,setCaptionMode]=useState<CaptionMode>("segments"),[snapshot,setSnapshot]=useState<CaptionResult|null>(null),[cues,setCues]=useState<CaptionCue[]>([]);
  const [busy,setBusy]=useState(false),[notice,setNotice]=useState(""),[saveAck,setSaveAck]=useState(false),[approvalAck,setApprovalAck]=useState(false);
  const [style,setStyle]=useState<"box"|"outline"|"word-highlight"|"word-pop">("outline");
  const editorHeading=useRef<HTMLHeadingElement>(null);
  const lock=useRef(false),cueHeading=useRef<HTMLHeadingElement>(null);
  const scoped=pinned?matchesMetadataCandidate(pinned,campaign,candidate):validScopedReviewTarget(source.status,source.loading,campaign,candidate);
  const selected=scoped&&snapshot?.campaign_id===campaign&&snapshot.candidate_id===candidate?snapshot:null;
  const blocked=busy||controller.state.state!=="idle";
  const prepare=selected?captionPreparation(selected,captionMode,cues):null;
  const save=selected?captionSaveRequest(selected,captionMode,cues,saveAck):null;
  const approval=selected?captionApprovalRequest(selected,captionMode,cues,approvalAck):null;
  const nextStart=cues[cues.length-1]?.end_ms??0;
  function clear(){setSnapshot(null);setCues([]);setSaveAck(false);setApprovalAck(false);setNotice("");}
  function edit(next:CaptionCue[]){setCues(next);setSaveAck(false);setApprovalAck(false);setNotice("");setSnapshot(s=>s?{...s,mode:"open",plan:null}:null);}
  async function open(){
    if(lock.current||blocked||!scoped)return;
    lock.current=true;editorHeading.current?.focus();setBusy(true);clear();
    try{const result=await reviewCaptionEdit({mode:"open",campaign_id:campaign,candidate_id:candidate,caption_mode:captionMode});setSnapshot(result);setCaptionMode(result.caption_mode);setCues(structuredClone(result.cues));}
    catch{setNotice("Caption editor unavailable. Check current candidate approval, source permission, integrity and desktop cue limits.");}
    finally{lock.current=false;setBusy(false);}
  }
  async function prepareRevision(){
    if(lock.current||blocked||!selected||!prepare)return;
    lock.current=true;editorHeading.current?.focus();setBusy(true);setSaveAck(false);setApprovalAck(false);setNotice("");setSnapshot(null);
    try{const result=await reviewCaptionEdit(prepare);if(!sameCaptionSnapshot(selected,result))throw Error("Caption base changed");setSnapshot(result);}
    catch{setNotice("Preparation unavailable or source/revision changed. Reload the editor before editing further.");}
    finally{lock.current=false;setBusy(false);}
  }
  async function write(operation:"save"|"approve"){
    const r=operation==="save"?save:approval;
    if(lock.current||blocked||!selected||!r)return;
    lock.current=true;onWriteStart();setBusy(true);clear();
    try{await controller.submit(r,selected);}
    finally{lock.current=false;setBusy(false);}
  }
  return <section className="panel" aria-label="Local short candidate caption editor">
    <h2 id="caption-editor-heading" tabIndex={-1} ref={editorHeading}>Caption editor</h2><p>Edit candidate-relative text and timing in a separate local revision. Manual edits are not original transcript evidence. No video rendering or publishing occurs.</p>
    <form className="campaign-editor" aria-busy={busy} onSubmit={e=>{e.preventDefault();void open();}}>
      {pinned?<><p>Approved candidate record: <code>{candidate}</code> · Campaign <code>{campaign}</code>.</p>
        <button type="button" disabled={blocked} onClick={onClearPinned}>Clear selected candidate and enter an ID manually</button></>:<>
        <CampaignReviewSelector source={source} value={campaign} busy={blocked} onChange={id=>{clear();setCampaign(id);setCandidate("");}}/>
        <label>Candidate ID<input required maxLength={32} value={candidate} disabled={blocked} onChange={e=>{clear();setCandidate(e.target.value);}}/></label></>}
      <label>Initial cue mode<select value={captionMode} disabled={blocked} onChange={e=>{clear();setCaptionMode(e.target.value==="words"?"words":"segments");}}><option value="segments">Segments</option><option value="words">Words</option></select></label>
      <p>Existing current revisions retain their recorded cue mode. Loading checks current eligibility.</p>
      <button type="submit" disabled={blocked||!scoped}>Load caption editor</button>
    </form>
    <p role="status">{busy?"Checking local caption records…":notice||(!selected?"Load an approved candidate to begin.":"Caption snapshot loaded.")}</p>
    {selected&&<div className="campaign">
      <p>{selected.duration_ms/1000} seconds · {selected.status} · revision {selected.head?.revision??"None"} · {selected.head?.approved_at!=null?"Approved recorded head":"Not approved"}</p>
      {selected.status==="stale"&&<p>The old revision is stale. Initial cues come from the current approved candidate, not the old revision.</p>}
      <p>Base SHA-256: <code>{selected.base_sha256}</code></p>
      <form className="campaign-editor" onSubmit={e=>{e.preventDefault();void prepareRevision();}}>
        <h3 ref={cueHeading} tabIndex={-1} className="inline-review-focus">Caption cues (milliseconds relative to candidate start)</h3>
        <p>Up to 100 non-overlapping cues, each at most 500 characters. Larger revisions require the existing local CLI.</p>
        {cues.map((c,i)=><fieldset key={i} disabled={blocked}><legend>Cue {i+1}</legend>
          <label>Start (ms)<input type="number" min={0} max={selected.duration_ms-1} step={1} value={display(c.start_ms)} onChange={e=>edit(cues.map((x,j)=>j===i?{...x,start_ms:numeric(e.target.value)}:x))}/></label>
          <label>End (ms)<input type="number" min={1} max={selected.duration_ms} step={1} value={display(c.end_ms)} onChange={e=>edit(cues.map((x,j)=>j===i?{...x,end_ms:numeric(e.target.value)}:x))}/></label>
          <label>Text<textarea rows={2} value={c.text} onChange={e=>edit(cues.map((x,j)=>j===i?{...x,text:e.target.value}:x))}/></label>
          <button type="button" onClick={()=>{cueHeading.current?.focus();edit(cues.filter((_,j)=>j!==i));}}>Remove cue {i+1}</button>
        </fieldset>)}
        <button type="button" disabled={blocked||cues.length>=100||!Number.isSafeInteger(nextStart)||nextStart<0||nextStart>=selected.duration_ms} onClick={()=>edit([...cues,{start_ms:nextStart,end_ms:Math.min(nextStart+1000,selected.duration_ms),text:""}])}>Add cue</button>
        <p role="status">{cues.length} {cues.length===1?"cue":"cues"}. {validCaptionCues(cues,selected.duration_ms)?"":"Enter nonempty text and valid ordered timings before preparing."}</p>
        <button type="submit" disabled={blocked||!prepare}>Prepare caption revision (read only)</button>
      </form>
      <h3>Illustrative style preview</h3>
      <label>Preview preset<select value={style} onChange={e=>{const v=e.target.value;if(v==="box"||v==="outline"||v==="word-highlight"||v==="word-pop")setStyle(v);}}><option value="outline">Outline</option><option value="box">Box</option><option value="word-highlight">Word highlight</option><option value="word-pop">Word pop (static sample)</option></select></label>
      <div role="img" aria-label="Static caption style illustration" style={{aspectRatio:"9 / 16",maxWidth:180,background:"#292c35",display:"flex",alignItems:"flex-end",justifyContent:"center",padding:"16px 8px 36px",boxSizing:"border-box"}}>
        <span style={{overflowWrap:"anywhere",maxWidth:"100%",color:style.startsWith("word-")?"#ffe800":"white",background:style==="box"?"#101010":"transparent",fontWeight:700,textAlign:"center",textShadow:"1px 1px 2px black,-1px -1px 2px black"}}>{Array.from(cues[0]?.text??"Example caption").slice(0,70).join("")}</span>
      </div><p>Static schematic only, not actual ASS glyphs, wrapping, animation or video playback. Style selection is not saved.</p>
      {selected.plan&&captionSaveRequest(selected,captionMode,cues,true)&&<div className="campaign">
        <h3>Prepared revision {selected.plan.next_revision}</h3><p>Plan SHA-256: <code>{selected.plan.plan_sha256}</code></p><p>Revision SHA-256: <code>{selected.plan.payload_sha256}</code></p>
        <p>SRT: {selected.plan.preview.srt_bytes} bytes · {selected.plan.preview.ass_rounding_dropped_cues} cues dropped by ASS centisecond rounding.</p>
        <ul>{selected.plan.preview.styles.map(s=><li key={s.style}>{s.style}: {s.status}{s.status==="compiled"?" · "+s.bytes+" bytes":""}</li>)}</ul>
        <p>SRT bytes and SHA-256 were independently checked against these exact cues. ASS style diagnostics remain backend-reported, not rendered-output verification.</p>
        {selected.plan.preview.ass_rounding_dropped_cues>0&&<p role="status">Some cues are too short for ASS timing. Composition review rejects any included cue lost after trim-relative rounding; revise timing before relying on this for video captions.</p>}
        {selected.plan.preview.styles.every(s=>s.status==="unavailable")&&<p role="status">No fixed style compiled for the full candidate. The text revision may still be saved, but this does not establish render compatibility.</p>}
        <p>Composition review separately checks the approved caption revision, selected trim and profile.</p>
        <label><input type="checkbox" checked={saveAck} disabled={blocked} onChange={e=>setSaveAck(e.target.checked)}/>I reviewed the exact cue text and timing and confirm saving a new local revision.</label>
        <button type="button" disabled={blocked||!save} onClick={()=>void write("save")}>Confirm caption save</button>
      </div>}
      {captionApprovalRequest(selected,captionMode,cues,true)&&<div className="campaign">
        <h3>Approve recorded caption revision {selected.head?.revision}</h3><p>SHA-256: <code>{selected.head?.sha256}</code></p>
        <label><input type="checkbox" checked={approvalAck} disabled={blocked} onChange={e=>setApprovalAck(e.target.checked)}/>I reviewed the recorded, unedited revision and confirm local caption approval.</label>
        <button type="button" disabled={blocked||!approval} onClick={()=>void write("approve")}>Confirm separate caption approval</button>
      </div>}
      <h3>Recorded revision history</h3>{selected.history_truncated&&<p>Latest 25 revisions shown.</p>}
      {selected.history.length?<div className="table-wrap" role="region" aria-label="Caption revision history" tabIndex={0}><table><caption>Recorded caption revision references</caption><thead><tr><th scope="col">Revision</th><th scope="col">Created UTC</th><th scope="col">Approved UTC</th><th scope="col">SHA-256</th></tr></thead><tbody>{selected.history.map(h=><tr key={h.revision}><th scope="row">{h.revision}</th><td>{new Date(h.created_at*1000).toISOString()}</td><td>{h.approved_at===null?"Not approved":new Date(h.approved_at*1000).toISOString()}</td><td><code>{h.sha256}</code></td></tr>)}</tbody></table></div>:<p>No saved revisions.</p>}
    </div>}
  </section>;
}
export function CaptionWriteSessionPanel({controller,onClips,onDismissed}:{controller:CaptionWriteController;onClips:()=>void;onDismissed:()=>void}){
  const [ack,setAck]=useState(false),s=controller.state;
  if(s.state==="idle")return null;
  const check=controller.recovery,checking=check.state==="checking";
  return <section className="panel" aria-label="Caption write session"><h2>Caption {s.reference.operation} — {s.state}</h2>
    <p>Campaign <code>{s.reference.campaign_id}</code> · Candidate <code>{s.reference.candidate_id}</code> · Revision {s.reference.revision}.</p><p>Expected SHA-256: <code>{s.reference.sha256}</code></p>
    <p role="status">{s.state==="pending"?"Waiting for exact local receipt.":s.state==="verified"?"Exact receipt verified. Reload before further editing.":"The operation may have written locally. Do not retry. Inspect the exact historical record before further caption writes."}</p>
    {s.state==="verified"&&<><label><input type="checkbox" checked={ack} onChange={e=>setAck(e.target.checked)}/>I reviewed the verified receipt.</label><button type="button" disabled={!ack} onClick={()=>{if(controller.dismiss(ack)){setAck(false);onDismissed();}}}>Dismiss receipt and require fresh editor load</button></>}
    {s.state==="uncertain"&&<>
      <button type="button" disabled={checking} onClick={()=>{setAck(false);void controller.inspect();}}>{checking?"Inspecting historical caption references…":"Inspect exact revision and approval (read only)"}</button>
      <p role="status">{checking?"Checking recorded payload integrity.":check.state==="unavailable"?"Inspection unavailable; no outcome inferred. Retry only the read-only inspection.":check.state==="observed"?"Recorded observation available; the originating write remains uncertain.":""}</p>
      {check.state==="observed"&&<>
        <p>Observed {new Date(check.result.observed_at*1000).toISOString()} · candidate recorded state: {check.result.candidate_state}.</p>
        <p>Exact revision observation: {check.result.status} · approval observation: {check.result.approval_status}.</p>
        <p>Target revision: {check.result.target?.revision??"Absent"} · <code>{check.result.target?.sha256??"No digest"}</code></p>
        <p>Target recorded approval: {check.result.target?.approved_at==null?"Not recorded":new Date(check.result.target.approved_at*1000).toISOString()}.</p>
        <p>Latest recorded head: {check.result.head?.revision??"None"} · <code>{check.result.head?.sha256??"No digest"}</code></p>
        <p>Stored payload integrity was checked, not source bytes or current eligibility. Matching records or approvals may result from another operation. Absence does not prove failure.</p>
        <label><input type="checkbox" checked={ack} onChange={e=>setAck(e.target.checked)}/>I reviewed this recorded observation and understand the original operation remains uncertain.</label>
        <button type="button" disabled={!ack} onClick={()=>{if(controller.dismiss(ack)){setAck(false);onDismissed();}}}>Acknowledge observation and require fresh editor load</button>
      </>}
    </>}
    <button type="button" onClick={onClips}>Open Clips</button><p>App-session protection only; not restart durable. No automatic retry, rendering or publishing.</p>
  </section>;
}
