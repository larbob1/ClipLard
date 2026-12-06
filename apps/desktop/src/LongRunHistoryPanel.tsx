import {LongHighlightPanel} from "./LongHighlightPanel";
import {AdvisoryLineageHistoryPanel} from "./AdvisoryLineageHistoryPanel";
import {AttemptEvidencePanel} from "./AttemptEvidencePanel";
import {ExecutionObservationPanel} from "./ExecutionObservationPanel";
import {useEffect,useState} from "react";
import {readLongRunHistory} from "./backend";
import {type LongRunHistory} from "./longRunContract";

type Selection={id:string;page:number;revision:number};
type Outcome={selection:Selection;refresh:number;result:LongRunHistory|null};

export function LongRunHistoryPanel({refresh}:{refresh:number}){
  const [campaignId,setCampaignId]=useState("");
  const [selection,setSelection]=useState<Selection|null>(null);
  const [outcome,setOutcome]=useState<Outcome|null>(null);
  const [review,setReview]=useState<{history:LongRunHistory;runId:string}|null>(null);
  const [highlight,setHighlight]=useState<{history:LongRunHistory;runId:string}|null>(null);
  const [saved,setSaved]=useState<{history:LongRunHistory}|null>(null);
  useEffect(()=>{
    if(!selection)return;
    let cancelled=false;
    readLongRunHistory(selection.id,selection.page).then(
      result=>{if(!cancelled)setOutcome({selection,refresh,result});},
      ()=>{if(!cancelled)setOutcome({selection,refresh,result:null});});
    return ()=>{cancelled=true;};
  },[selection,refresh]);
  const visible=outcome?.selection===selection&&outcome?.refresh===refresh?outcome:null;
  const result=visible?.result;
  const loading=selection!==null&&visible===null;
  const selected=result&&review?.history===result?result.items.find(item=>item.id===review.runId):undefined;
  const highlightRun=result&&!result.campaign_paused&&highlight?.history===result?result.items.find(item=>item.id===highlight.runId&&item.complete):undefined;
  function navigate(page:number){
    if(selection&&result&&page>=0&&page<=40000)setSelection({...selection,page});
  }
  return <section className="panel">
    <h2>Long transcription history</h2>
    <p>Review recorded window progress for one campaign. Use its ID from campaign or task history.</p>
    <form className="toolbar task-filters" onSubmit={e=>{e.preventDefault();
      if(/^[0-9a-f]{32}$/.test(campaignId)&&campaignId.length===32)setSelection({id:campaignId,page:0,revision:(selection?.revision??0)+1});}}>
      <label>Campaign ID<input value={campaignId} maxLength={32} required pattern="[0-9a-f]{32}" onChange={e=>{setCampaignId(e.target.value);setSelection(null);setOutcome(null);}}/></label>
      <button type="submit" disabled={loading||campaignId.length!==32||!/^[0-9a-f]{32}$/.test(campaignId)}>Review long runs</button>
    </form>
    {loading?<p role="status">Reading recorded runs…</p>:visible&&!result?<p role="status">Long transcription history unavailable. Check the campaign ID and try again.</p>:result&&<>
      <p>{result.total} runs · Page {result.page+1} · Campaign <code>{result.campaign_id}</code> · {result.campaign_paused?"Paused":"Resumed"}</p>
      <div className="toolbar">
        <button type="button" aria-expanded={saved?.history===result} onClick={()=>{setReview(null);setHighlight(null);setSaved(saved?.history===result?null:{history:result});}}>{saved?.history===result?"Close saved lineage":"Review saved lineage"}</button>
        <button type="button" disabled={result.page===0} onClick={()=>navigate(result.page-1)}>Previous</button>
        <button type="button" disabled={result.page>=40000||(result.page+1)*25>=result.total} onClick={()=>navigate(result.page+1)}>Next</button>
      </div>
      {result.items.length===0?<p role="status">No long transcription runs recorded.</p>:<div className="table-wrap" role="region" tabIndex={0} aria-label="Long transcription history (scrollable)">
        <table><caption>Recorded long transcription progress</caption><thead><tr><th scope="col">Run / provenance</th><th scope="col">Device</th><th scope="col">Windows</th><th scope="col">Core coverage</th><th scope="col">Evidence / review</th></tr></thead>
          <tbody>{result.items.map(item=><tr key={item.id}><td><code>{item.id}</code><p>{item.simulated?"Simulated fixture":"Experimental configured run"}</p><details><summary>Configuration fingerprint</summary><code>{item.config_sha256}</code></details></td>
            <td>{item.device==="cuda"?"GPU (CUDA)":"CPU"}</td>
            <td>{item.window_counts.completed}/{item.window_count} completed<p>{item.window_counts.queued} queued · {item.window_counts.running} running · {item.window_counts.failed} failed</p></td>
            <td><progress aria-label="Recorded core coverage" max={item.total_ms} value={item.completed_core_ms}/><p>{(item.completed_core_ms/1000).toFixed(3)} / {(item.total_ms/1000).toFixed(3)} seconds</p><p>{item.complete?"All windows recorded complete":"Incomplete"}</p></td>
            <td><button type="button" aria-expanded={selected?.id===item.id} onClick={()=>{setSaved(null);setHighlight(null);setReview(selected?.id===item.id?null:{history:result,runId:item.id});}}>{selected?.id===item.id?"Close evidence":"Inspect attempts"}</button>
            <button type="button" disabled={!item.complete||result.campaign_paused} aria-expanded={highlightRun?.id===item.id} onClick={()=>{setSaved(null);setReview(null);setHighlight(highlightRun?.id===item.id?null:{history:result,runId:item.id});}}>{highlightRun?.id===item.id?"Close highlights":"Review highlights"}</button>
            {(!item.complete||result.campaign_paused)&&<p>{result.campaign_paused?"Campaign paused":"Complete all windows to review highlights."}</p>}</td>
          </tr>)}</tbody>
        </table>
      </div>}
      {saved?.history===result&&<AdvisoryLineageHistoryPanel key={result.campaign_id} campaignId={result.campaign_id}/>}
      {selected&&<AttemptEvidencePanel key={result.campaign_id+":"+selected.id} campaignId={result.campaign_id} runId={selected.id} configSha256={selected.config_sha256} simulated={selected.simulated}/>}
      {selected&&!result.campaign_paused&&<ExecutionObservationPanel key={result.campaign_id+":"+selected.id} campaignId={result.campaign_id} runId={selected.id} simulated={selected.simulated}/>}
      {selected&&result.campaign_paused&&<p>Current-eligibility receipt review is unavailable for paused campaigns. Historical attempt metadata remains available above.</p>}
      {highlightRun&&<LongHighlightPanel key={result.campaign_id+":"+highlightRun.id} campaignId={result.campaign_id} runId={highlightRun.id} totalMs={highlightRun.total_ms} simulated={highlightRun.simulated} configSha256={highlightRun.config_sha256}/>}
    </>}
    <p>Stored metadata only: no permission, payload integrity, media duration, runtime or worker liveness verification. No launch, retry, recovery, production conversion or publishing controls.</p>
  </section>;
}
