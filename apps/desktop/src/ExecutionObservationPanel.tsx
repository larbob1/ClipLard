import {useEffect,useId,useState} from "react";
import {readExecutionObservations} from "./backend";
import {type ExecutionObservationInventory} from "./executionObservationContract";

type Query={expected:string|null};
type Outcome={query:Query;result:ExecutionObservationInventory|null};

/** Parent keys this panel by a reviewed run selection. No worker commands. */
export function ExecutionObservationPanel({campaignId,runId,simulated}:{campaignId:string;runId:string;simulated:boolean}){
  const heading=useId();
  const [query,setQuery]=useState<Query|null>(null);
  const [outcome,setOutcome]=useState<Outcome|null>(null);
  useEffect(()=>{
    if(!query)return;
    let cancelled=false;
    readExecutionObservations(campaignId,runId,query.expected).then(
      result=>{if(!cancelled)setOutcome({query,result:simulated&&result.recorded_observation_count!==0?null:result});},
      ()=>{if(!cancelled)setOutcome({query,result:null});});
    return ()=>{cancelled=true;};
  },[campaignId,runId,simulated,query]);
  const visible=query&&outcome?.query===query?outcome:null;
  const result=visible?.result;
  const loading=query!==null&&visible===null;
  return <section className="panel" aria-labelledby={heading}>
    <h3 id={heading}>Recorded execution observations</h3>
    <p>Read-only aggregate review. Current campaign and media eligibility must pass; historical database maintenance does not require original media.</p>
    <div className="toolbar">
      <button type="button" disabled={loading} onClick={()=>setQuery({expected:null})}>{query?"Refresh inventory":"Inspect receipt coverage"}</button>
      {result&&<button type="button" disabled={loading} onClick={()=>setQuery({expected:result.inventory_sha256})}>Recheck exact inventory</button>}
    </div>
    {loading?<p role="status">Checking recorded observations…</p>:visible&&!result?<p role="status">Inventory unavailable or changed. Check campaign eligibility and refresh. No processing was requested.</p>:result&&<>
      <p role="status">{result.expected_inventory_matched?"Exact inventory matched. ":""}{result.recorded_observation_count} of {result.window_count} planned windows have recorded observations.</p>
      <progress aria-label="Recorded observation coverage" max={result.window_count} value={result.recorded_observation_count}/>
      <dl><dt>Completed windows</dt><dd>{result.completed_window_count}</dd>
        <dt>Completed windows without receipts</dt><dd>{result.missing_completed_observation_count}</dd>
        <dt>Not yet completed</dt><dd>{result.window_count-result.completed_window_count}</dd></dl>
      {result.missing_completed_observation_count>0&&<p>Historical or unrecorded completions can lack receipts. Missing evidence is not proof of failure.</p>}
      <p>{result.all_windows_observed?"All planned windows have recorded observations.":"Full planned-window observation coverage has not been established."}</p>
      <details><summary>Inventory fingerprint</summary><code>{result.inventory_sha256}</code></details>
    </>}
    <p>Recorded digest and payload consistency checks are not trusted producer authentication, independently recomputed PCM, native runtime or seek verification. No cache, render, publishing or production admission authority.</p>
  </section>;
}
