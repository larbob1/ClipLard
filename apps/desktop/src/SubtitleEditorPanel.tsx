import {useState,useRef} from "react";
import {CampaignReviewSelector,type CampaignReviewSource} from "./CampaignReviewSelector";
import {validScopedReviewTarget,matchesSubtitleExport,type SubtitleExportTarget} from "./campaignReviewSelection";
import {reviewSubtitleEditor,prepareSubtitleSidecar} from "./backend";
import {validSubtitleLanguage,subtitlePreparation,subtitleSaveRequest,subtitleApprovalRequest,matchesSubtitleSource,subtitleSidecarSelection,matchesSubtitleSidecar,visibleSubtitleSidecar,canonicalSubtitleSidecarPayload,subtitleConfirmedExport,subtitleManagedFilename,type SubtitleSidecarFormat,type SubtitleSidecarResult,type SubtitleResult} from "./subtitleAuthoringContract";
import type {SubtitleWriteController} from "./useSubtitleWriteSession";
import type {SubtitleExportController} from "./useSubtitleExportSession";

const stamp=(ms:number)=>String(Math.floor(ms/60000)).padStart(2,"0")+":"+String(Math.floor(ms/1000)%60).padStart(2,"0")+"."+String(ms%1000).padStart(3,"0");
export function SubtitleEditorPanel({source,controller,exportController,pinned=null,onClearPinned,onWriteStart}:{source:CampaignReviewSource;controller:SubtitleWriteController;exportController:SubtitleExportController;pinned?:SubtitleExportTarget|null;onClearPinned?:()=>void;onWriteStart:()=>void}){
  const [campaign,setCampaign]=useState(pinned?.campaignId??""),[clip,setClip]=useState(pinned?.targetId??""),[language,setLanguage]=useState("es");
  const [snapshot,setSnapshot]=useState<SubtitleResult|null>(null),[texts,setTexts]=useState<string[]>([]);
  const [saveAck,setSaveAck]=useState(false),[approveAck,setApproveAck]=useState(false);
  const [busy,setBusy]=useState(false),[notice,setNotice]=useState("");
  const editorHeading=useRef<HTMLHeadingElement>(null);
  const lock=useRef(false);
  const [exportAck,setExportAck]=useState(false);
  const [format,setFormat]=useState<SubtitleSidecarFormat>("srt"),[sidecar,setSidecar]=useState<SubtitleSidecarResult|null>(null),[sidecarNotice,setSidecarNotice]=useState("");
  const scoped=(pinned?matchesSubtitleExport(pinned,campaign,clip):validScopedReviewTarget(source.status,source.loading,campaign,clip))&&validSubtitleLanguage(language);
  const selected=scoped&&snapshot?.campaign_id===campaign&&snapshot.clip_id===clip&&snapshot.target_language===language?snapshot:null;
  const blocked=busy||controller.state.state!=="idle"||exportController.state.state!=="idle";
  const prepare=selected?subtitlePreparation(selected,texts):null;
  const save=selected?subtitleSaveRequest(selected,texts,saveAck):null;
  const approval=selected?subtitleApprovalRequest(selected,approveAck):null;
  const sidecarRequest=selected?subtitleSidecarSelection(selected,format):null;
  const preview=visibleSubtitleSidecar(sidecar,selected,format,!blocked);
  const exportRequest=subtitleConfirmedExport(preview,selected,format,exportAck);
  function clearSidecar(){setSidecar(null);setSidecarNotice("");setExportAck(false);}
  function clear(){clearSidecar();setSnapshot(null);setTexts([]);setSaveAck(false);setApproveAck(false);setNotice("");}
  function edit(next:string[]){if(lock.current||blocked)return;clearSidecar();setTexts(next);setSaveAck(false);setApproveAck(false);setNotice("");setSnapshot(s=>s?{...s,mode:"open",plan:null}:null);}
  async function open(){
    if(lock.current||blocked||!scoped)return;
    lock.current=true;editorHeading.current?.focus();setBusy(true);clear();
    try{
      const result=await reviewSubtitleEditor({mode:"open",campaign_id:campaign,clip_id:clip,target_language:language});
      setSnapshot(result);setTexts(result.current&&!result.current.stale?[...result.current.texts]:result.source_cues.map(()=> ""));
    }catch{setNotice("Subtitle editor unavailable. Check exported clip, source permission, target language and snapshot size. Large snapshots require the existing local CLI.");}
    finally{lock.current=false;setBusy(false);}
  }
  async function prepareRevision(){
    if(lock.current||blocked||!selected||!prepare)return;
    lock.current=true;editorHeading.current?.focus();setBusy(true);clearSidecar();setSaveAck(false);setApproveAck(false);setNotice("");setSnapshot(null);
    try{
      const result=await reviewSubtitleEditor(prepare);
      if(!matchesSubtitleSource(selected,result))throw Error("Subtitle source changed");
      setSnapshot(result);
    }catch{setNotice("Preparation unavailable or source/revision changed. Reload the editor before further editing.");}
    finally{lock.current=false;setBusy(false);}
  }
  async function write(kind:"save"|"approve"){
    const request=kind==="save"?save:approval;
    if(lock.current||blocked||!selected||!request||!controller.writeAvailable)return;
    lock.current=true;onWriteStart();setBusy(true);clearSidecar();setSnapshot(null);setSaveAck(false);setApproveAck(false);
    try{await controller.submit(request,selected);}
    finally{lock.current=false;setBusy(false);}
  }
  async function prepareSidecar(){
    if(lock.current||blocked||!selected||!sidecarRequest)return;
    lock.current=true;editorHeading.current?.focus();setBusy(true);clearSidecar();
    try{
      const result=await prepareSubtitleSidecar(sidecarRequest);
      if(!matchesSubtitleSidecar(result,selected,format))throw Error("Approved subtitle snapshot changed");
      setSidecar(result);
      setSidecarNotice("Exact approved subtitle payload independently verified.");
    }catch{
      setSidecarNotice("Sidecar preparation unavailable or approved revision changed. Reload the editor before preparing again.");
      setSnapshot(null);
      setSaveAck(false);setApproveAck(false);
    }finally{lock.current=false;setBusy(false);}
  }
  async function writeSidecar(){
    if(lock.current||blocked||!selected||!preview||!exportRequest)return;
    lock.current=true;onWriteStart();setBusy(true);clearSidecar();setSnapshot(null);setSaveAck(false);setApproveAck(false);
    try{await exportController.submit(exportRequest,preview,selected);}
    finally{lock.current=false;setBusy(false);}
  }
  return <section className="panel" aria-label="Local subtitle editor"><h2 id="subtitle-editor-heading" tabIndex={-1} ref={editorHeading}>Local subtitle editor</h2>
    <p>Review existing clip-relative cues and author a local translation revision for an intact exported clip. Select Edit subtitles in the Clips export library or enter its export ID manually. Source timing is read-only. No inference or publication occurs. Approved subtitle sidecar preparation is read-only. Separate explicit confirmation creates a local managed subtitle file without modifying the media.</p>
    {!controller.writeAvailable&&<p role="status">Refresh the persistent journal inventory and review any unresolved translation intent before saving or approving. Read-only preparation remains available.</p>}
    <form className="campaign-editor" aria-busy={busy} onSubmit={e=>{e.preventDefault();void open();}}>
      {pinned?<><p>Selected from finalized export records in Clips.</p><p>Campaign: <code>{campaign}</code> · Export: <code>{clip}</code></p>
        <p>Recorded export state is not a current integrity or permission check. Loading revalidates local source and export bytes and provenance.</p>
        <button type="button" disabled={blocked} onClick={onClearPinned}>Clear selected export and enter an ID manually</button></>:<>
        <CampaignReviewSelector source={source} value={campaign} busy={blocked} onChange={id=>{clear();setCampaign(id);setClip("");}}/>
        <label>Export ID<input required maxLength={32} value={clip} disabled={blocked} onChange={e=>{clear();setClip(e.target.value);}}/></label></>}
      <label>Target language tag<input required maxLength={6} value={language} disabled={blocked} onChange={e=>{clear();setLanguage(e.target.value);}}/></label>
      <p>Use a lowercase two- or three-letter language tag, optionally with an uppercase region (for example es or pt-BR).</p>
      <button type="submit" disabled={blocked||!scoped}>Load subtitle editor</button>
    </form>
    <p role="status">{busy?"Checking local subtitle records…":notice||sidecarNotice||(!selected?"Load the exact export to begin.":"Subtitle snapshot loaded.")}</p>
    {selected&&<div className="campaign">
      <p>{selected.source_language} → {selected.target_language} · {selected.source_cues.length} cues · {selected.duration_ms/1000} seconds</p>
      <p>Source base SHA-256: <code>{selected.base_sha256}</code></p>
      {selected.current?<><h3>Saved revision {selected.current.revision}</h3>
        <p>{selected.current.stale?"Stale source; saved text is not aligned to current cues":selected.current.approved?"Approved locally":"Not approved"} · {selected.current.origin}</p>
        <p>SHA-256: <code>{selected.current.sha256}</code></p>
        {!selected.current.stale&&<div className="table-wrap" tabIndex={0} role="region" aria-label="Saved subtitle revision (scrollable)"><table>
          <caption>Exact saved revision, not unsaved edits</caption><thead><tr><th scope="col">Time</th><th scope="col">Source</th><th scope="col">Saved translation</th></tr></thead>
          <tbody>{selected.source_cues.map((c,i)=><tr key={i}><td>{stamp(c.start_ms)} – {stamp(c.end_ms)}</td><td>{c.text}</td><td>{selected.current!.texts[i]}</td></tr>)}</tbody></table></div>}
        {subtitleApprovalRequest(selected,true)&&<><label><input type="checkbox" checked={approveAck} disabled={blocked} onChange={e=>setApproveAck(e.target.checked)}/>I reviewed the exact saved translation and approve this revision locally, not the unsaved fields.</label>
          <button type="button" disabled={blocked||!approval||!controller.writeAvailable} onClick={()=>void write("approve")}>Approve saved subtitle revision</button></>}
      </>:<p>No saved translation revision.</p>}
      <section className="campaign" aria-label="Approved subtitle sidecar preparation">
        <h3>Prepare subtitle file</h3>
        <p>Only the exact saved, locally approved, current translation is used. Unsaved text is not included. Preparation checks local source and exported clip bytes and provenance again.</p>
        <label>Subtitle file format<select value={format} disabled={blocked} onChange={e=>{if(lock.current||blocked)return;const next=e.target.value;if(next==="srt"||next==="vtt"){clearSidecar();setFormat(next);}}}>
          <option value="srt">SubRip (.srt)</option><option value="vtt">WebVTT (.vtt)</option>
        </select></label>
        <button type="button" disabled={blocked||!sidecarRequest} onClick={()=>void prepareSidecar()}>Prepare approved subtitle file (read only)</button>
        <p role="status">{!sidecarRequest?"A current approved translation revision is required.":busy?"Checking local subtitle records…":sidecarNotice||"No verified file preview prepared."}</p>
        {preview&&<div className="campaign">
          <h4>Verified {preview.plan.format.toUpperCase()} file preview</h4>
          <dl>
            <dt>Approved revision</dt><dd>{preview.plan.revision}</dd>
            <dt>Approved at</dt><dd>{new Date(preview.plan.approved_at*1000).toISOString()}</dd>
            <dt>Prepared at</dt><dd>{new Date(preview.observed_at*1000).toISOString()}</dd>
            <dt>Language</dt><dd>{preview.plan.source_language} → {preview.plan.target_language}</dd>
            <dt>Cues / duration</dt><dd>{preview.plan.cue_count} / {preview.plan.duration_ms/1000} seconds</dd>
            <dt>Encoding / size</dt><dd>UTF-8 / {preview.plan.size_bytes.toLocaleString()} bytes</dd>
            <dt>Translation SHA-256</dt><dd><code>{preview.plan.translation_sha256}</code></dd>
            <dt>Source SHA-256</dt><dd><code>{preview.plan.source_sha256}</code></dd>
            <dt>File SHA-256</dt><dd><code>{preview.plan.payload_sha256}</code></dd>
            <dt>Plan SHA-256</dt><dd><code>{preview.plan.plan_sha256}</code></dd>
          </dl>
          <div className="table-wrap" role="region" tabIndex={0} aria-label="Exact subtitle text preview (scrollable)"><pre style={{whiteSpace:"pre-wrap",overflowWrap:"anywhere"}}>{canonicalSubtitleSidecarPayload(preview)}</pre></div>
          <p>Exact normalized text preview with preserved timing. No file has been created. Preparation is an observation, not proof that eligibility will remain unchanged.</p>
          <h4>Managed local destination</h4>
          <p>Inside the configured ClipLard data directory:</p>
          <p><code style={{overflowWrap:"anywhere"}}>subtitle-exports/{subtitleManagedFilename(preview.selection,preview.plan.plan_sha256)}</code></p>
          <p>Export checks current approval and source integrity again. Existing files are never replaced. No destination picker, media modification or publishing.</p>
          <label><input type="checkbox" checked={exportAck} disabled={blocked} onChange={e=>setExportAck(e.target.checked)}/>I reviewed this exact subtitle file and confirm creating it at the managed destination.</label>
          <button type="button" disabled={blocked||!exportRequest} onClick={()=>void writeSidecar()}>Confirm local subtitle export</button>
        </div>}
      </section>
      <h3>Manual cue editing</h3>
      {selected.fixture_texts&&<><p>A small exact synthetic fixture is available. It is not general machine translation.</p><button type="button" disabled={blocked} onClick={()=>edit([...selected.fixture_texts!])}>Replace unsaved text with fixture</button></>}
      <form className="campaign-editor" onSubmit={e=>{e.preventDefault();void prepareRevision();}}>
        <div className="table-wrap" tabIndex={0} role="region" aria-label="Subtitle editing cues (scrollable)"><table>
          <caption>Source and editable translated text</caption><thead><tr><th scope="col">Cue / fixed time</th><th scope="col">Source text</th><th scope="col">Manual translation</th></tr></thead>
          <tbody>{selected.source_cues.map((c,i)=><tr key={i}><th scope="row">{i+1}: {stamp(c.start_ms)} – {stamp(c.end_ms)}</th><td>{c.text}</td>
            <td><textarea aria-label={"Translation cue "+(i+1)} maxLength={1000} required value={texts[i]??""} disabled={blocked} onChange={e=>edit(texts.map((t,j)=>j===i?e.target.value:t))}/>
            <small>{Array.from(texts[i]??"").length}/500 characters</small></td></tr>)}</tbody></table></div>
        <button type="submit" disabled={blocked||!prepare}>Prepare read-only subtitle revision</button>
      </form>
      {selected.plan&&subtitleSaveRequest(selected,texts,true)&&<div className="campaign"><h3>Prepared revision {selected.plan.next_revision}</h3>
        <p>{selected.plan.cue_count} cues · fixed source timestamps. Review the exact text in the editing table above.</p>
        <p>Plan SHA-256: <code>{selected.plan.plan_sha256}</code></p><p>SRT payload SHA-256: <code>{selected.plan.subtitle_payload_sha256}</code></p>
        <label><input type="checkbox" checked={saveAck} disabled={blocked} onChange={e=>setSaveAck(e.target.checked)}/>Save this exact text collection as a new unapproved revision.</label>
        <button type="button" disabled={blocked||!save||!controller.writeAvailable} onClick={()=>void write("save")}>Confirm subtitle save</button>
      </div>}
      <p>Translation accuracy is not verified. Local approval does not apply subtitles to exports or grant publishing permission.</p>
    </div>}
  </section>;
}

export function SubtitleWriteSessionPanel({controller,onPublishing,onDismissed}:{controller:SubtitleWriteController;onPublishing:()=>void;onDismissed:()=>void}){
  const [ack,setAck]=useState(false);
  const state=controller.state,check=controller.recovery;
  if(state.state==="idle")return null;
  const r=state.reference;
  const checking=check.state==="checking";
  return <section className="panel" aria-label="Local subtitle write session">
    <h2>Subtitle {r.mode==="save"?"save":"approval"} — {state.state==="verified"?"verified":state.state==="pending"?"pending":"unverified"}</h2>
    <p>Campaign: <code>{r.campaign_id}</code> · Export: <code>{r.clip_id}</code> · {r.target_language} · revision {r.revision}</p>
    <p>Expected SHA-256: <code>{r.sha256}</code></p>
    <p role="status">{state.state==="pending"?"Waiting for exact local receipt.":state.state==="verified"?"Exact local receipt verified. Review and acknowledge the persistent journal intent, refresh its inventory, and reload the editor for further work.":"The operation may have written locally. Do not retry. Inspect the exact historical revision before another write."}</p>
    {state.state!=="pending"&&<p>The persistent journal is separate from this session. Dismissing this session does not clear a journal intent. Refresh the journal inventory and explicitly review any unresolved record before another write.</p>}
    {state.state==="uncertain"&&<>
      <button type="button" disabled={checking} onClick={()=>{setAck(false);void controller.inspect();}}>{checking?"Inspecting historical translation references…":"Inspect exact revision and approval (read only)"}</button>
      <p role="status">{checking?"Checking recorded payload integrity.":check.state==="unavailable"?"Inspection unavailable; no outcome inferred. Retry only the read-only inspection.":check.state==="observed"?"Recorded observation available; the originating write remains uncertain.":""}</p>
      {check.state==="observed"&&check.owner===state&&<>
        <p>Observed {new Date(check.result.observed_at*1000).toISOString()} · export recorded state: {check.result.export_state}.</p>
        <p>Exact revision observation: {check.result.status} · approval observation: {check.result.approval_status}.</p>
        <p>Target revision: {check.result.target?.revision??"Absent"} · <code>{check.result.target?.sha256??"No digest"}</code></p>
        <p>Target recorded approval: {check.result.target?.approved_at==null?"Not recorded":new Date(check.result.target.approved_at*1000).toISOString()}.</p>
        <p>Latest recorded head: {check.result.head?.revision??"None"} · <code>{check.result.head?.sha256??"No digest"}</code></p>
        <p>Stored payload integrity was checked, not source/export bytes, cue alignment or current eligibility. Matching records or approvals may result from another operation. Absence does not prove failure.</p>
        <label><input type="checkbox" checked={ack} onChange={e=>setAck(e.target.checked)}/>I reviewed the recorded observation and understand the original write outcome remains uncertain.</label>
      </>}
    </>}
    {state.state!=="pending"&&<><button type="button" onClick={onPublishing}>Open Publishing</button><button type="button" disabled={checking||state.state==="uncertain"&&(!ack||check.state!=="observed"||check.owner!==state)} onClick={()=>{if(controller.reset(ack)){setAck(false);onDismissed();}}}>Dismiss session and require fresh editor load</button></>}
    <p>App-session guard only; not restart durable. No automatic retry.</p>
  </section>;
}

export function SubtitleExportSessionPanel({controller,onPublishing,onDismissed}:{controller:SubtitleExportController;onPublishing:()=>void;onDismissed:()=>void}){
  const [ack,setAck]=useState(false),s=controller.state,check=controller.recovery;
  const checking=check.state==="checking";
  if(s.state==="idle")return null;
  const r=s.reference;
  return <section className="panel" aria-label="Managed subtitle export session">
    <h2>Subtitle file export — {s.state==="verified"?"receipt verified":s.state}</h2>
    <p>Campaign <code>{r.selection.campaign_id}</code> · Export <code>{r.selection.clip_id}</code> · {r.selection.target_language} · revision {r.selection.revision}.</p>
    <p>Managed location: <code style={{overflowWrap:"anywhere"}}>{r.destination.directory}/{r.destination.filename}</code></p>
    <p>Expected file SHA-256: <code>{r.payload_sha256}</code> · {r.size_bytes.toLocaleString()} bytes · {r.cue_count} cues.</p>
    <p>Plan SHA-256: <code>{r.plan_sha256}</code></p>
    <p role="status">{s.state==="pending"?"Waiting for the exact local export receipt.":s.state==="verified"?"Backend export receipt matches the prepared file. This is not an independent disk inspection.":"The file may already exist. Do not retry. Inspect the exact managed destination before acknowledging the uncertain operation."}</p>
    {s.state==="verified"&&<><p>Receipt observed {new Date(s.receipt.observed_at*1000).toISOString()}.</p>
      <label><input type="checkbox" checked={ack} onChange={e=>setAck(e.target.checked)}/>I reviewed the exact export receipt.</label>
      <button type="button" disabled={!ack} onClick={()=>{if(controller.dismiss(ack)){setAck(false);onDismissed();}}}>Dismiss receipt and require fresh editor load</button></>}
    {s.state==="uncertain"&&<>
      <button type="button" disabled={checking} onClick={()=>{setAck(false);void controller.inspect();}}>{checking?"Inspecting managed file…":"Inspect exact managed file (read only)"}</button>
      <p role="status">{checking?"Checking bounded local file bytes…":check.state==="unavailable"?"File inspection unavailable or unsupported. No outcome inferred.":check.state==="observed"?check.observation.status==="matching"?"Observed file bytes match the expected size and SHA-256.":check.observation.status==="conflicting"?"Observed file bytes differ from the expected file.":"The managed file was absent at inspection.":""}</p>
      {check.state==="observed"&&<>
        <p>Observed {new Date(check.observation.observed_at*1000).toISOString()} · {check.observation.status}.</p>
        {check.observation.file&&<p>Observed SHA-256: <code>{check.observation.file.sha256}</code> · {check.observation.file.size_bytes.toLocaleString()} bytes.</p>}
        <p>Matching bytes do not prove which operation created the file. Absence does not prove failure. Current approval, source eligibility and publishing permission were not checked.</p>
        <label><input type="checkbox" checked={ack} onChange={e=>setAck(e.target.checked)}/>I reviewed this observation and understand the original export remains uncertain.</label>
        <button type="button" disabled={!ack} onClick={()=>{if(controller.dismiss(ack)){setAck(false);onDismissed();}}}>Acknowledge observation and require fresh editor load</button>
      </>}
    </>}
    <button type="button" onClick={onPublishing}>Open Publishing</button>
    <p>App-session protection only; not restart durable. No automatic retry, media change or publication.</p>
  </section>;
}
