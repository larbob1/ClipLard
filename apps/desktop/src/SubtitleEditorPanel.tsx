import {useState,useRef} from "react";
import {CampaignReviewSelector,type CampaignReviewSource} from "./CampaignReviewSelector";
import {validScopedReviewTarget,matchesSubtitleExport,type SubtitleExportTarget} from "./campaignReviewSelection";
import {reviewSubtitleEditor} from "./backend";
import {validSubtitleLanguage,subtitlePreparation,subtitleSaveRequest,subtitleApprovalRequest,matchesSubtitleSource,type SubtitleResult} from "./subtitleAuthoringContract";
import type {SubtitleWriteController} from "./useSubtitleWriteSession";

const stamp=(ms:number)=>String(Math.floor(ms/60000)).padStart(2,"0")+":"+String(Math.floor(ms/1000)%60).padStart(2,"0")+"."+String(ms%1000).padStart(3,"0");
export function SubtitleEditorPanel({source,controller,pinned=null,onClearPinned}:{source:CampaignReviewSource;controller:SubtitleWriteController;pinned?:SubtitleExportTarget|null;onClearPinned?:()=>void}){
  const [campaign,setCampaign]=useState(pinned?.campaignId??""),[clip,setClip]=useState(pinned?.targetId??""),[language,setLanguage]=useState("es");
  const [snapshot,setSnapshot]=useState<SubtitleResult|null>(null),[texts,setTexts]=useState<string[]>([]);
  const [saveAck,setSaveAck]=useState(false),[approveAck,setApproveAck]=useState(false);
  const [busy,setBusy]=useState(false),[notice,setNotice]=useState("");
  const lock=useRef(false);
  const scoped=(pinned?matchesSubtitleExport(pinned,campaign,clip):validScopedReviewTarget(source.status,source.loading,campaign,clip))&&validSubtitleLanguage(language);
  const selected=scoped&&snapshot?.campaign_id===campaign&&snapshot.clip_id===clip&&snapshot.target_language===language?snapshot:null;
  const blocked=busy||controller.state.state!=="idle";
  const prepare=selected?subtitlePreparation(selected,texts):null;
  const save=selected?subtitleSaveRequest(selected,texts,saveAck):null;
  const approval=selected?subtitleApprovalRequest(selected,approveAck):null;
  function clear(){setSnapshot(null);setTexts([]);setSaveAck(false);setApproveAck(false);setNotice("");}
  function edit(next:string[]){setTexts(next);setSaveAck(false);setApproveAck(false);setNotice("");setSnapshot(s=>s?{...s,mode:"open",plan:null}:null);}
  async function open(){
    if(lock.current||blocked||!scoped)return;
    lock.current=true;setBusy(true);clear();
    try{
      const result=await reviewSubtitleEditor({mode:"open",campaign_id:campaign,clip_id:clip,target_language:language});
      setSnapshot(result);setTexts(result.current&&!result.current.stale?[...result.current.texts]:result.source_cues.map(()=> ""));
    }catch{setNotice("Subtitle editor unavailable. Check exported clip, source permission, target language and snapshot size. Large snapshots require the existing local CLI.");}
    finally{lock.current=false;setBusy(false);}
  }
  async function prepareRevision(){
    if(lock.current||blocked||!selected||!prepare)return;
    lock.current=true;setBusy(true);setSaveAck(false);setApproveAck(false);setNotice("");setSnapshot(null);
    try{
      const result=await reviewSubtitleEditor(prepare);
      if(!matchesSubtitleSource(selected,result))throw Error("Subtitle source changed");
      setSnapshot(result);
    }catch{setNotice("Preparation unavailable or source/revision changed. Reload the editor before further editing.");}
    finally{lock.current=false;setBusy(false);}
  }
  async function write(kind:"save"|"approve"){
    const request=kind==="save"?save:approval;
    if(lock.current||blocked||!selected||!request)return;
    lock.current=true;setBusy(true);setSnapshot(null);setSaveAck(false);setApproveAck(false);
    try{await controller.submit(request,selected);}
    finally{lock.current=false;setBusy(false);}
  }
  return <section className="panel" aria-label="Local subtitle editor"><h2>Local subtitle editor</h2>
    <p>Review existing clip-relative cues and author a local translation revision for an intact exported clip. Select Edit subtitles in the Clips export library or enter its export ID manually. Source timing is read-only. No inference, sidecar export or publication occurs.</p>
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
    <p role="status">{busy?"Checking local subtitle records…":notice||(!selected?"Load the exact export to begin.":"Subtitle snapshot loaded.")}</p>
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
          <button type="button" disabled={blocked||!approval} onClick={()=>void write("approve")}>Approve saved subtitle revision</button></>}
      </>:<p>No saved translation revision.</p>}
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
        <button type="button" disabled={blocked||!save} onClick={()=>void write("save")}>Confirm subtitle save</button>
      </div>}
      <p>Translation accuracy is not verified. Local approval does not apply subtitles to exports or grant publishing permission.</p>
    </div>}
  </section>;
}

export function SubtitleWriteSessionPanel({controller,onPublishing}:{controller:SubtitleWriteController;onPublishing:()=>void}){
  const [ack,setAck]=useState(false);
  const state=controller.state,check=controller.recovery;
  if(state.state==="idle")return null;
  const r=state.reference,checking=check.state==="checking";
  return <section className="panel" aria-label="Local subtitle write session">
    <h2>Subtitle {r.mode==="save"?"save":"approval"} — {state.state==="verified"?"verified":state.state==="pending"?"pending":"unverified"}</h2>
    <p>Campaign: <code>{r.campaign_id}</code> · Export: <code>{r.clip_id}</code> · {r.target_language} · revision {r.revision}</p>
    <p>Expected SHA-256: <code>{r.sha256}</code></p>
    <p role="status">{state.state==="pending"?"Waiting for exact local receipt.":state.state==="verified"?"Exact local receipt verified. Reload the editor.":"The operation may have written locally. Inspect the recorded head before another write."}</p>
    {state.state==="uncertain"&&<>
      <button type="button" disabled={checking} onClick={()=>{setAck(false);void controller.inspect();}}>{checking?"Reading recorded head…":"Inspect exact recorded head"}</button>
      <p role="status">{checking?"Reading local snapshot…":check.state==="unavailable"?"Recorded head unavailable. No outcome inferred.":check.state==="observed"?check.matches?"Current head matches the expected outcome; it does not establish which operation wrote it.":"Current head does not match; this is not proof of failure.":""}</p>
      {check.state==="observed"&&<p>Current revision: {check.revision??"None"} · {check.approved?"Approved":"Not approved"} · <code>{check.sha256??"No digest"}</code></p>}
      <label><input type="checkbox" checked={ack} disabled={checking||check.state==="idle"} onChange={e=>setAck(e.target.checked)}/>I reviewed the inspection result and understand the original write remains uncertain.</label>
    </>}
    {state.state!=="pending"&&<><button type="button" onClick={onPublishing}>Open Publishing</button><button type="button" disabled={checking||state.state==="uncertain"&&(!ack||check.state==="idle")} onClick={()=>{if(controller.reset(ack))setAck(false);}}>Dismiss session and require fresh editor load</button></>}
    <p>App-session protection only, not restart durable. No automatic retry.</p>
  </section>;
}
