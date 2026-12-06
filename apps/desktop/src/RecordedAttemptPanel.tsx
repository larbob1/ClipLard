import {useRef,useState} from "react";
import {readRecordedAttemptDetail} from "./backend";
import type {RecordedAttemptDetail,SlotRecoveryReference} from "./reservationContract";

const time=(stamp:number|null)=>stamp===null?"None recorded":new Date(stamp*1000).toISOString();
const label=(state:string)=>state==="accepted"?"Accepted fixture (not published)":state.replaceAll("_"," ");
export function RecordedAttemptPanel({reference}:{reference:SlotRecoveryReference}){
  const [result,setResult]=useState<RecordedAttemptDetail|null>(null);
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState(false);
  const lock=useRef(false);
  async function load(){
    if(lock.current)return;
    lock.current=true;setBusy(true);setResult(null);setError(false);
    try{setResult(await readRecordedAttemptDetail(reference));}
    catch{setError(true);}
    finally{lock.current=false;setBusy(false);}
  }
  return <section className="campaign" aria-label="Recorded simulated publication attempts">
    <h3>Recorded attempt history</h3>
    <p>Draft: <code>{reference.draft_id}</code> · {reference.platform} · fixture account: <code>{reference.account_id}</code></p>
    <p>Scheduled UTC: {time(reference.scheduled_at)} ({reference.timezone})</p>
    <button type="button" disabled={busy} onClick={()=>void load()}>{busy?"Reading attempts…":result?"Refresh recorded attempts":"Read exact recorded attempts"}</button>
    <p role="status">{busy?"Reading a local snapshot…":error?"Attempt detail unavailable or reservation identity changed. Close and reload the calendar; no outcome inferred.":result?"Recorded snapshot loaded.":"No attempt detail loaded."}</p>
    {result&&<div>
      <p>Observed UTC: {time(result.as_of)} · {result.attempt_count} of 3 recorded attempts · {label(result.state)}</p>
      <p>Calendar local time: {result.slot.local_time}</p>
      {result.clock_regressed&&<p role="alert">The observation clock is earlier than recorded history. Do not infer retry readiness.</p>}
      {result.requires_reconciliation&&<p role="alert">The last fixture attempt is pending or ambiguous. Recorded reconciliation review is required before any separately authorized action.</p>}
      {result.attempts.length===0?<p>No attempt rows observed in this snapshot.</p>:<div className="table-wrap" tabIndex={0} role="region" aria-label="Recorded attempts (scrollable)"><table>
        <caption>Historical fixture attempts (UTC)</caption><thead><tr><th scope="col">Attempt</th><th scope="col">State</th><th scope="col">Started</th><th scope="col">Updated</th><th scope="col">Recorded cooldown end</th></tr></thead>
        <tbody>{result.attempts.map(a=><tr key={a.attempt}><td>{a.attempt}</td><td>{label(a.state)}</td><td>{time(a.started_at)}</td><td>{time(a.updated_at)}</td><td>{time(a.retry_at)}</td></tr>)}</tbody>
      </table></div>}
      <p>Historical records only. Media integrity, eligibility and account readiness were not checked. A cooldown ending does not authorize a retry. No reconciliation, dispatch or publication performed.</p>
    </div>}
  </section>;
}
