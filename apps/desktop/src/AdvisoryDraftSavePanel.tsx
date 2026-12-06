import {useRef,useState} from "react";
import {prepareAdvisoryDraft,saveAdvisoryDraft,checkAdvisoryDraftSave} from "./backend";
import {formatTimelineTime as formatTime} from "./highlightTimeline";
import type {AdvisoryDraftPrepared,AdvisoryDraftSave,AdvisoryDraftItem,AdvisoryCaptionCompatibility,
  LongHighlightReview,LongHighlightSettings,LongClipLineage} from "./longHighlightContract";

type State={kind:"idle"|"preparing"|"prepare_error"}|
  {kind:"ready"|"saving"|"uncertain";prepared:AdvisoryDraftPrepared}|
  {kind:"saved";prepared:AdvisoryDraftPrepared;receipt:AdvisoryDraftSave}|
  {kind:"found";prepared:AdvisoryDraftPrepared;item:AdvisoryDraftItem};
type Lookup="idle"|"checking"|"missing"|"unavailable";

/** Mounted only for a current compatibility result. No automatic preparation,
 * saving, reconciliation or retry. Changing the preview unmounts this panel. */
export function AdvisoryDraftSavePanel({review,settings,proposalSha256,configSha256,lineage,compatibility}:{
  review:LongHighlightReview;settings:LongHighlightSettings;proposalSha256:string;configSha256:string;
  lineage:LongClipLineage;compatibility:AdvisoryCaptionCompatibility}){
  const [state,setState]=useState<State>({kind:"idle"});
  const [confirmed,setConfirmed]=useState(false);
  const [lookup,setLookup]=useState<Lookup>("idle");
  const lock=useRef(false);
  const busy=state.kind==="preparing"||state.kind==="saving"||lookup==="checking";
  const prepared="prepared" in state?state.prepared:null;
  async function prepare(){
    if(lock.current||(state.kind!=="idle"&&state.kind!=="prepare_error"))return;
    lock.current=true;setConfirmed(false);setLookup("idle");setState({kind:"preparing"});
    try{
      const prepared=await prepareAdvisoryDraft(review,settings,proposalSha256,configSha256,lineage,compatibility);
      setState({kind:"ready",prepared});
    }catch{setState({kind:"prepare_error"});}
    finally{lock.current=false;}
  }
  async function submit(){
    if(lock.current||!confirmed||(state.kind!=="ready"&&state.kind!=="uncertain"))return;
    const prepared=state.prepared;
    lock.current=true;setConfirmed(false);setLookup("idle");setState({kind:"saving",prepared});
    try{
      const receipt=await saveAdvisoryDraft(prepared,lineage,settings,compatibility,true);
      setState({kind:"saved",prepared,receipt});
    }catch{setState({kind:"uncertain",prepared});}
    finally{lock.current=false;}
  }
  async function checkStatus(){
    if(lock.current||state.kind!=="uncertain")return;
    const prepared=state.prepared;
    lock.current=true;setConfirmed(false);setLookup("checking");
    try{
      const item=await checkAdvisoryDraftSave(prepared,lineage,settings,compatibility);
      if(item===null)setLookup("missing");
      else{setState({kind:"found",prepared,item});setLookup("idle");}
    }catch{setLookup("unavailable");}
    finally{lock.current=false;}
  }
  return <section className="panel" aria-busy={busy}>
    <h4>Save advisory editing draft</h4>
    <p>Save trim positions, caption mode, review settings and fingerprints locally. Save the parent advisory lineage first. No media or caption text is stored by this action.</p>
    {(state.kind==="idle"||state.kind==="prepare_error"||state.kind==="preparing")&&<>
      <button type="button" disabled={busy} onClick={()=>{void prepare();}}>{state.kind==="preparing"?"Preparing…":"Prepare exact draft"}</button>
      {state.kind==="prepare_error"&&<p role="alert">Preparation unavailable. Check that the parent lineage is saved and the current source and compatibility evidence still match.</p>}
      {state.kind==="preparing"&&<p role="status">Rechecking saved lineage and current compatibility. No records are being written.</p>}
    </>}
    {prepared&&<>
      <dl>
        <dt>Source interval</dt><dd>{formatTime(prepared.recipe.proposal_source_start_ms+prepared.recipe.trim_start_ms)} – {formatTime(prepared.recipe.proposal_source_start_ms+prepared.recipe.trim_end_ms)}</dd>
        <dt>Local trim (ms)</dt><dd>{prepared.recipe.trim_start_ms} – {prepared.recipe.trim_end_ms}</dd>
        <dt>Caption mode</dt><dd>{prepared.recipe.mode}</dd>
        <dt>Review lengths (min / target / max, ms)</dt><dd>{prepared.recipe.min_ms} / {prepared.recipe.target_ms} / {prepared.recipe.max_ms}</dd>
        <dt>Review limit</dt><dd>{prepared.recipe.limit}</dd>
      </dl>
      <details><summary>Draft fingerprints</summary>
        <p>Draft <code>{prepared.draft_sha256}</code></p>
        <p>Parent <code>{prepared.lineage_sha256}</code></p>
        <p>Compatibility <code>{prepared.recipe.compatibility_sha256}</code></p>
      </details>
    </>}
    {state.kind==="saved"?<div role="status">
      <p>{state.receipt.created?"Advisory draft saved.":"Identical advisory draft already saved."}</p>
      <p>Recorded at (UTC): {new Date(state.receipt.recorded_at*1000).toISOString()}</p>
      <p>Saved draft <code>{state.receipt.draft_sha256}</code></p>
    </div>:state.kind==="found"?<div role="status">
      <p>Exact matching draft found in local storage.</p>
      <p>Recorded at (UTC): {new Date(state.item.recorded_at*1000).toISOString()}</p>
      <p>This confirms historical storage, not current eligibility or when a particular save completed.</p>
    </div>:(state.kind==="ready"||state.kind==="saving"||state.kind==="uncertain")&&<>
      {state.kind==="uncertain"&&<div role="alert">
        <p>The save result is uncertain. The draft may already exist. Check this exact fingerprint before retrying.</p>
        <p><code>{state.prepared.draft_sha256}</code></p>
        <button type="button" disabled={busy} onClick={()=>{void checkStatus();}}>{lookup==="checking"?"Checking…":"Check draft save status"}</button>
        {lookup==="missing"&&<p role="status">No matching draft was present at lookup time. This does not prove the earlier save failed.</p>}
        {lookup==="unavailable"&&<p role="status">Lookup unavailable. The draft may still exist.</p>}
        <p>A separately confirmed retry of this exact recipe is duplicate-safe and rechecks eligibility.</p>
      </div>}
      <label className="check-label"><input type="checkbox" checked={confirmed} disabled={busy} onChange={e=>setConfirmed(e.target.checked)}/> I confirm saving this exact advisory recipe locally.</label>
      <button type="button" disabled={busy||!confirmed} onClick={()=>{void submit();}}>{state.kind==="saving"?"Saving…":state.kind==="uncertain"?"Retry exact draft save":"Save exact draft"}</button>
      {state.kind==="saving"&&<p role="status">Revalidating and saving. Leaving or changing this preview does not cancel an already requested save.</p>}
    </>}
    <p>Advisory storage only. This does not authorize production editing, subtitle export, rendering or publishing.</p>
  </section>;
}
