import {useRef,useState} from "react";
import {prepareAdvisoryCaptionRevision,saveAdvisoryCaptionRevision,readAdvisoryCaptionRevisionLookup} from "./backend";
import type {AdvisoryDraftReplay,AdvisoryCaptionTextPage,AdvisoryCaptionReplacement,
  AdvisoryCaptionRevisionPrepared,AdvisoryCaptionRevisionSave,AdvisoryCaptionRevisionItem} from "./longHighlightContract";

type State={kind:"idle"|"preparing"|"prepare_error"}|
  {kind:"ready"|"saving"|"uncertain";prepared:AdvisoryCaptionRevisionPrepared}|
  {kind:"saved";prepared:AdvisoryCaptionRevisionPrepared;receipt:AdvisoryCaptionRevisionSave}|
  {kind:"found";prepared:AdvisoryCaptionRevisionPrepared;item:AdvisoryCaptionRevisionItem};
type Lookup="idle"|"checking"|"missing"|"unavailable";

/** Mounted for one verified correction preview. No automatic writes or retries. */
export function AdvisoryCaptionRevisionSavePanel({replay,preview,replacements}:{
  replay:AdvisoryDraftReplay;preview:AdvisoryCaptionTextPage;replacements:AdvisoryCaptionReplacement[]}){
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
      const prepared=await prepareAdvisoryCaptionRevision(replay,preview,replacements);
      setState({kind:"ready",prepared});
    }catch{setState({kind:"prepare_error"});}
    finally{lock.current=false;}
  }
  function discardPreparation(){
    if(lock.current)return;
    setConfirmed(false);setLookup("idle");setState({kind:"idle"});
  }
  async function submit(){
    if(lock.current||!confirmed||(state.kind!=="ready"&&state.kind!=="uncertain"))return;
    const prepared=state.prepared;
    lock.current=true;setConfirmed(false);setLookup("idle");setState({kind:"saving",prepared});
    try{
      const receipt=await saveAdvisoryCaptionRevision(replay,preview,replacements,prepared,true);
      setState({kind:"saved",prepared,receipt});
    }catch{setState({kind:"uncertain",prepared});}
    finally{lock.current=false;}
  }
  async function checkStatus(){
    if(lock.current||state.kind!=="uncertain")return;
    const prepared=state.prepared;
    lock.current=true;setConfirmed(false);setLookup("checking");
    try{
      const result=await readAdvisoryCaptionRevisionLookup(replay.parent,replay.item,prepared.record_sha256);
      const item=result.item;
      if(item===null)setLookup("missing");
      else{
        if(item.record_sha256!==prepared.record_sha256||item.base_sha256!==prepared.base_sha256||
          item.revision_sha256!==prepared.revision_sha256||item.srt_sha256!==prepared.srt_sha256||
          item.srt_bytes!==prepared.srt_bytes||item.changed_count!==prepared.changed_count||
          item.cue_count!==prepared.cue_count||item.duration_ms!==prepared.duration_ms)
          throw Error("Stored revision metadata differs");
        setState({kind:"found",prepared,item});setLookup("idle");
      }
    }catch{setLookup("unavailable");}
    finally{lock.current=false;}
  }
  return <section className="panel" aria-busy={busy}>
    <h6>Save exact caption revision</h6>
    <p>Saving stores all {preview.changed_count} reviewed corrections, including corrections on other pages, as an immutable local advisory revision. Replacement text is unencrypted in the local database and its backups. Only save text you intend to retain. Closing this editor does not delete saved revisions.</p>
    <p>Limits: 25 revisions per draft and 100 per lineage. No automatic eviction or overwrite. No production editing or export authorization.</p>
    {(state.kind==="idle"||state.kind==="preparing"||state.kind==="prepare_error")&&<>
      <button type="button" disabled={busy} onClick={()=>{void prepare();}}>{busy?"Preparing…":"Prepare exact revision"}</button>
      {state.kind==="prepare_error"&&<p role="alert">Preparation unavailable. No save requested. The evidence or correction set may no longer match.</p>}
      {state.kind==="preparing"&&<p role="status">Checking current eligibility and exact correction fingerprints. No records are being written.</p>}
    </>}
    {prepared&&<div>
      <p>Exact record fingerprint <code>{prepared.record_sha256}</code></p>
      <p>{prepared.changed_count} corrections · {prepared.cue_count} cues</p>
    </div>}
    {state.kind==="saved"?<div role="status">
      <p>{state.receipt.created?"Caption revision saved.":"Identical caption revision already saved."}</p>
      <p>Recorded at (UTC): {new Date(state.receipt.recorded_at*1000).toISOString()}. Refresh saved revision history to view it.</p>
    </div>:state.kind==="found"?<div role="status">
      <p>Exact matching caption revision found in local storage.</p>
      <p>Recorded at (UTC): {new Date(state.item.recorded_at*1000).toISOString()}. This confirms historical storage, not current eligibility or when a particular save completed.</p>
    </div>:(state.kind==="ready"||state.kind==="saving"||state.kind==="uncertain")&&<>
      {state.kind==="uncertain"&&<div role="alert">
        <p>The save result is uncertain. Check the exact record fingerprint before retrying.</p>
        <button type="button" disabled={busy} onClick={()=>{void checkStatus();}}>{lookup==="checking"?"Checking…":"Check revision save status"}</button>
        {lookup==="missing"&&<p role="status">No matching record at lookup time. This does not prove the earlier save failed.</p>}
        {lookup==="unavailable"&&<p role="status">Lookup unavailable. The record may still exist.</p>}
        <p>A separately confirmed retry of this exact revision is duplicate-safe only within the prepared database generation and rechecks eligibility. If storage changed or was restored, discard this preparation and explicitly prepare again.</p>
      </div>}
      <button type="button" disabled={busy} onClick={discardPreparation}>Discard preparation and confirmation</button>
      <label className="check-label"><input type="checkbox" checked={confirmed} disabled={busy} onChange={e=>setConfirmed(e.target.checked)}/> I confirm saving this exact correction set as unencrypted local text, including database backups.</label>
      <button type="button" disabled={busy||!confirmed} onClick={()=>{void submit();}}>{state.kind==="saving"?"Saving…":state.kind==="uncertain"?"Retry exact revision save":"Save exact caption revision"}</button>
      {state.kind==="saving"&&<p role="status">Revalidating and saving. Leaving or changing the preview does not cancel an already requested save.</p>}
    </>}
  </section>;
}
