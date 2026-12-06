import {useEffect,useId,useState} from "react";
import {readAttemptEvidence} from "./backend";
import {type AttemptEvidence,type AttemptEvidencePage} from "./attemptEvidenceContract";

type Query={page:number;expected:string|null};
type Outcome={query:Query;result:AttemptEvidencePage|null};
const errors:Record<NonNullable<AttemptEvidence["error_code"]>,string>={
  window_failed:"Window processing failed",
  source_changed:"Source changed during processing",
  interrupted:"Recorded interruption"
};

/** Parent keys this panel by a validated history selection; no worker commands. */
export function AttemptEvidencePanel({campaignId,runId,configSha256,simulated}:{campaignId:string;runId:string;configSha256:string;simulated:boolean}){
  const heading=useId();
  const [query,setQuery]=useState<Query>({page:0,expected:null});
  const [outcome,setOutcome]=useState<Outcome|null>(null);
  useEffect(()=>{
    let cancelled=false;
    readAttemptEvidence(campaignId,runId,query.page,query.expected).then(
      result=>{
        const matches=result.simulated===simulated&&result.attempts.every(a=>a.config_sha256===configSha256);
        if(!cancelled)setOutcome({query,result:matches?result:null});
      },
      ()=>{if(!cancelled)setOutcome({query,result:null});});
    return ()=>{cancelled=true;};
  },[campaignId,runId,configSha256,simulated,query]);
  const visible=outcome?.query===query?outcome:null;
  const result=visible?.result;
  const loading=visible===null;
  function navigate(page:number){
    if(result&&page>=0&&page<=30)setQuery({page,expected:result.snapshot_sha256});
  }
  return <section className="panel" aria-labelledby={heading}>
    <h3 id={heading}>Recorded attempt evidence</h3>
    <p>Run <code>{runId}</code> · {simulated?"Simulated fixture":"Non-simulated run"}</p>
    <div className="toolbar">
      <button type="button" disabled={loading} onClick={()=>setQuery({page:0,expected:null})}>Refresh from first page</button>
    </div>
    {loading?<p role="status">Reading recorded evidence…</p>:!result?<p role="status">Evidence unavailable or changed. Refresh from the first page or reopen run history.</p>:<>
      <p>{result.recorded_attempts} recorded attempts · {result.unrecorded_attempts} attempts without recorded evidence</p>
      <p>{result.completed_windows_with_evidence}/{result.completed_windows} recorded completed windows have evidence.</p>
      <p>{result.all_completed_windows_have_evidence?"All planned windows are recorded complete with evidence.":"Full planned-window evidence coverage has not been established."}</p>
      {result.unrecorded_attempts>0&&<p>Older or unrecorded attempts may lack evidence; this does not prove they failed.</p>}
      <details><summary>Recorded evidence fingerprints</summary><p>Attempt journal <code>{result.attempt_evidence_sha256}</code></p><p>Page snapshot <code>{result.snapshot_sha256}</code></p></details>
      <div className="toolbar">
        <button type="button" disabled={result.page===0} onClick={()=>navigate(result.page-1)}>Previous evidence page</button>
        <span>Page {result.page+1} of {Math.max(1,Math.ceil(result.recorded_attempts/25))}</span>
        <button type="button" disabled={result.page>=30||(result.page+1)*25>=result.recorded_attempts} onClick={()=>navigate(result.page+1)}>Next evidence page</button>
      </div>
      {result.attempts.length===0?<p role="status">No recorded attempt evidence.</p>:<div className="table-wrap" role="region" tabIndex={0} aria-label="Attempt evidence (scrollable)">
        <table><caption>Recorded window attempts</caption><thead><tr><th scope="col">Window / attempt</th><th scope="col">Recorded outcome</th><th scope="col">Evidence fingerprints</th></tr></thead>
          <tbody>{result.attempts.map(item=><tr key={item.window_index+":"+item.attempt}>
            <td>Window {item.window_index+1} (index {item.window_index}) · Attempt {item.attempt}/3</td>
            <td>{item.state}{item.error_code&&<p>{errors[item.error_code]}</p>}<p>Recorded start (Unix seconds): {item.started_at}</p>{item.state==="running"&&<p>Worker liveness unknown.</p>}</td>
            <td><details><summary>Show recorded fingerprints</summary><p>Configuration <code>{item.config_sha256}</code></p><p>Runtime review <code>{item.review_sha256}</code></p><p>Payload {item.payload_sha256===null?"Not recorded":<code>{item.payload_sha256}</code>}</p></details></td>
          </tr>)}</tbody>
        </table>
      </div>}
    </>}
    <p>Read-only metadata. The page snapshot fences recorded attempt rows and window journal metadata; it is not a live lock. No runtime, payload bytes, permission or worker liveness is verified. No launch, recovery, candidate creation, cache or publishing authorization.</p>
  </section>;
}
