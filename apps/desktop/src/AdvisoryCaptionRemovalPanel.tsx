import {useRef,useState} from "react";
import {previewAdvisoryCaptionRemoval,confirmAdvisoryCaptionRemoval,readAdvisoryCaptionRemovalReceipt} from "./backend";
import type {AdvisoryLineageItem,AdvisoryDraftItem,AdvisoryCaptionRevisionItem,AdvisoryCaptionRemovalSelected,
  AdvisoryCaptionRemovalResult,AdvisoryCaptionRemovalReceipt} from "./longHighlightContract";

type State={kind:"idle"|"reviewing"|"unavailable"|"missing"}|
  {kind:"ready"|"removing"|"uncertain";reviewed:AdvisoryCaptionRemovalSelected}|
  {kind:"removed";reviewed:AdvisoryCaptionRemovalSelected;result:AdvisoryCaptionRemovalResult};
type Reconciliation={kind:"idle"|"checking"|"unavailable"}|
  {kind:"checked";receipt:AdvisoryCaptionRemovalReceipt};

/** Scoped to one selected historical item. All reads/writes are explicit. */
export function AdvisoryCaptionRemovalPanel({parent,draft,item,onRefresh}:{
  parent:AdvisoryLineageItem;draft:AdvisoryDraftItem;item:AdvisoryCaptionRevisionItem;onRefresh:()=>void}){
  const [state,setState]=useState<State>({kind:"idle"});
  const [confirmed,setConfirmed]=useState(false);
  const [reconciliation,setReconciliation]=useState<Reconciliation>({kind:"idle"});
  const lock=useRef(false);
  const busy=state.kind==="reviewing"||state.kind==="removing"||reconciliation.kind==="checking";
  const reviewed="reviewed" in state?state.reviewed:null;
  async function review(){
    if(lock.current||(state.kind!=="idle"&&state.kind!=="unavailable"))return;
    lock.current=true;setConfirmed(false);setState({kind:"reviewing"});
    try{
      const result=await previewAdvisoryCaptionRemoval(parent,draft,item);
      setState(result.found?{kind:"ready",reviewed:result}:{kind:"missing"});
    }catch{setState({kind:"unavailable"});}
    finally{lock.current=false;}
  }
  async function remove(){
    if(lock.current||!confirmed||state.kind!=="ready")return;
    const reviewed=state.reviewed;
    lock.current=true;setConfirmed(false);setReconciliation({kind:"idle"});setState({kind:"removing",reviewed});
    try{
      const result=await confirmAdvisoryCaptionRemoval(parent,draft,item,reviewed,true);
      setState({kind:"removed",reviewed,result});
    }catch{setState({kind:"uncertain",reviewed});}
    finally{lock.current=false;}
  }
  async function reconcile(){
    if(lock.current||state.kind!=="uncertain")return;
    const reviewed=state.reviewed;
    lock.current=true;setReconciliation({kind:"checking"});
    try{
      const receipt=await readAdvisoryCaptionRemovalReceipt(reviewed.generation,reviewed.selection_sha256);
      setReconciliation({kind:"checked",receipt});
    }catch{setReconciliation({kind:"unavailable"});}
    finally{lock.current=false;}
  }
  return <section className="panel" aria-busy={busy}>
    <h6>Review removal of one saved caption revision</h6>
    <p>Record <code>{item.record_sha256}</code> · {item.changed_count} of {item.cue_count} cues · Saved at (UTC) {new Date(item.recorded_at*1000).toISOString()}.</p>
    <p>Logical removal deletes only the selected revision from the active database. Unencrypted replacement text may remain in database backups, WAL files, snapshots, freed pages and other copies. This is not secure erasure and does not remove the original transcript, media, parent draft or backups.</p>
    <p>A successful removal invalidates outstanding caption save and removal confirmations across this database. An identical revision can be recreated only through fresh preparation and confirmation.</p>
    <p>Leaving this review does not cancel an already requested removal. No automatic retry is performed.</p>
    {(state.kind==="idle"||state.kind==="reviewing"||state.kind==="unavailable")&&<>
      <button type="button" disabled={busy} onClick={()=>{void review();}}>{busy?"Checking…":"Preview exact removal"}</button>
      {state.kind==="unavailable"&&<p role="alert">Removal preview unavailable or selected metadata changed. No removal requested. Refresh history to select the current record.</p>}
    </>}
    {state.kind==="missing"&&<p role="status">The record was not present at review time. No removal requested; absence does not prove erasure.</p>}
    {reviewed&&<details open><summary>Exact reviewed removal identity</summary><dl>
      <dt>Database generation</dt><dd><code>{reviewed.generation}</code></dd>
      <dt>Selection fingerprint</dt><dd><code>{reviewed.selection_sha256}</code></dd>
    </dl></details>}
    {(state.kind==="ready"||state.kind==="removing")&&<>
      <label className="check-label"><input type="checkbox" checked={confirmed} disabled={busy} onChange={e=>setConfirmed(e.target.checked)}/> I confirm logical removal of this exact single revision and understand that other copies may retain the text and pending confirmations will become stale.</label>
      <button type="button" disabled={busy||!confirmed} onClick={()=>{void remove();}}>{busy?"Removing…":"Confirm logical removal"}</button>
      {state.kind==="removing"&&<p role="status">Revalidating the exact selection and attempting removal.</p>}
    </>}
    {state.kind==="removed"&&<p role="status">One revision logically removed; generation rotated and parent preserved. This receipt describes the committed operation, not secure erasure or current absence.</p>}
    {state.kind==="uncertain"&&<div role="alert">
      <p>Removal result uncertain. Check the exact historical marker. Do not retry an old confirmation.</p>
      <button type="button" disabled={busy} onClick={()=>{void reconcile();}}>{busy?"Checking…":"Check exact removal receipt"}</button>
      {reconciliation.kind==="checked"&&<p role="status">{reconciliation.receipt.latest_marker_matches?
        "The latest historical marker matches this removal. This is not proof of current absence or secure erasure.":
        "No matching latest marker. The result remains unknown; this does not prove removal failed."}</p>}
      {reconciliation.kind==="unavailable"&&<p role="status">Receipt lookup unavailable. The result remains unknown.</p>}
      <p>Keep the generation and selection fingerprint if you need to check the historical receipt again. Only the latest marker is retained. Refresh history before considering a new removal.</p>
    </div>}
    <button type="button" disabled={busy} onClick={onRefresh}>Close review and refresh revision history</button>
  </section>;
}
