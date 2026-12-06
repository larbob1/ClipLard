import {useRef,useState} from "react";
import {saveAdvisoryLineage} from "./backend";
import {type AdvisoryLineageSave,type LongHighlightReview,type LongHighlightSettings,type LongClipLineage} from "./longHighlightContract";

type Outcome={kind:"idle"}|{kind:"pending"}|{kind:"uncertain"}|{kind:"saved";receipt:AdvisoryLineageSave};

/** This child is scoped to the validated projection and never saves on mount. */
export function AdvisoryLineageSavePanel({review,settings,proposalSha256,configSha256,lineage}:{
  review:LongHighlightReview;settings:LongHighlightSettings;proposalSha256:string;configSha256:string;lineage:LongClipLineage}){
  const [confirmed,setConfirmed]=useState(false);
  const [outcome,setOutcome]=useState<Outcome>({kind:"idle"});
  const lock=useRef(false);
  const pending=outcome.kind==="pending";
  async function submit(){
    if(lock.current||!confirmed||outcome.kind==="saved")return;
    lock.current=true;setConfirmed(false);setOutcome({kind:"pending"});
    try{
      const receipt=await saveAdvisoryLineage(review,settings,proposalSha256,configSha256,lineage,true);
      setOutcome({kind:"saved",receipt});
    }catch{
      // A timeout or rejected receipt can occur after the database committed.
      setOutcome({kind:"uncertain"});
    }finally{lock.current=false;}
  }
  return <div className="panel" aria-busy={pending}>
    <h4>Save advisory lineage</h4>
    <p>Store only the selected projection metadata and fingerprints in the local database. This does not save media or transcript text, approve a clip, or publish anything.</p>
    {outcome.kind==="saved"?<div role="status">
      <p>{outcome.receipt.created?"Advisory record saved.":"Identical advisory record already saved."}</p>
      <p>Recorded at (UTC): {new Date(outcome.receipt.recorded_at*1000).toISOString()}</p>
      <p>Saved lineage <code>{outcome.receipt.lineage_sha256}</code></p>
      <p>Open Review saved lineage in campaign history to find this record.</p>
    </div>:<>
      {outcome.kind==="uncertain"&&<div role="alert">
        <p>Save outcome could not be confirmed. The record may already exist. Check Review saved lineage for this exact fingerprint before retrying.</p>
        <p><code>{lineage.lineage_sha256}</code></p>
        <p>An explicitly confirmed retry of this exact proposal is duplicate-safe, but will recheck current eligibility. Do not assume a missing receipt means no write occurred.</p>
      </div>}
      <label className="check-label"><input type="checkbox" checked={confirmed} disabled={pending} onChange={e=>setConfirmed(e.target.checked)}/> I confirm saving this exact advisory metadata record locally.</label>
      <button type="button" disabled={pending||!confirmed} onClick={()=>{void submit();}}>{pending?"Saving…":outcome.kind==="uncertain"?"Retry exact advisory save":"Save advisory record"}</button>
      {pending&&<p role="status">Revalidating and saving. Leaving this panel does not cancel a save already requested; check saved lineage if the receipt is not visible.</p>}
    </>}
  </div>;
}
