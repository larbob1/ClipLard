import {useEffect,useId,useState} from "react";
import {readAdvisoryLineageHistory} from "./backend";
import {AdvisoryDraftHistoryPanel} from "./AdvisoryDraftHistoryPanel";
import {formatTimelineTime as formatTime} from "./highlightTimeline";
import {type AdvisoryLineageHistory,type AdvisoryLineageItem} from "./longHighlightContract";

type Query={page:number};
type Outcome={query:Query;campaignId:string;result:AdvisoryLineageHistory|null};
const fingerprints=[["lineage_sha256","Lineage"],["proposal_sha256","Proposal"],
  ["review_sha256","Review"],["journal_sha256","Journal"],["attempt_evidence_sha256","Attempt evidence"],
  ["config_sha256","Configuration"],["permission_sha256","Permission record"],["clip_transcript_sha256","Projected transcript"]] as const;

function StoredLineageDetails({item}:{item:AdvisoryLineageItem}){
  return <div>
    <p>Run <code>{item.run_id}</code></p>
    <p>Original recording duration: {formatTime(item.source_audio_ms)}.</p>
    <p>Clip-local interval: {formatTime(0)} – {formatTime(item.clip_audio_ms)}.</p>
    <p>{item.segment_count} segments · {item.word_count} words</p>
    <p>{item.all_completed_windows_have_evidence?"Complete recorded attempt evidence at save":"Incomplete recorded attempt evidence at save"}.</p>
    <dl>{fingerprints.map(([key,label])=><div key={key}><dt>{label}</dt><dd><code>{item[key]}</code></dd></div>)}</dl>
  </div>;
}

/** Historical metadata only. Parent mounts after an explicit campaign selection. */
export function AdvisoryLineageHistoryPanel({campaignId}:{campaignId:string}){
  const heading=useId();
  const [query,setQuery]=useState<Query>({page:0});
  const [outcome,setOutcome]=useState<Outcome|null>(null);
  const [draftSelection,setDraftSelection]=useState<{history:AdvisoryLineageHistory;item:AdvisoryLineageItem}|null>(null);
  useEffect(()=>{
    let cancelled=false;
    readAdvisoryLineageHistory(campaignId,query.page).then(
      result=>{if(!cancelled)setOutcome({query,campaignId,result});},
      ()=>{if(!cancelled)setOutcome({query,campaignId,result:null});});
    return ()=>{cancelled=true;};
  },[campaignId,query]);
  const visible=outcome?.query===query&&outcome?.campaignId===campaignId?outcome:null;
  const result=visible?.result;
  const selected=result&&draftSelection?.history===result?draftSelection.item:null;
  return <section className="panel" aria-labelledby={heading}>
    <h3 id={heading}>Saved advisory clip lineage</h3>
    <p>Campaign <code>{campaignId}</code>. Historical metadata and fingerprints only, not current permission or verified production eligibility.</p>
    <button type="button" onClick={()=>setQuery({page:0})}>Refresh from first page</button>
    {!visible?<p role="status">Reading saved advisory lineage…</p>:!result?<p role="status">Saved lineage unavailable. Refresh to try again.</p>:<>
      <p role="status">{result.total} saved records · Page {result.page+1} of {Math.max(1,Math.ceil(result.total/result.page_size))} · {result.campaign_paused?"Campaign paused":"Campaign resumed"}.</p>
      <p>Manifest fingerprints checked for the displayed records. Pages reflect separate database snapshots and may change after saves or removals.</p>
      <div className="toolbar">
        <button type="button" disabled={result.page===0} onClick={()=>setQuery({page:result.page-1})}>Previous</button>
        <button type="button" disabled={result.page>=40000||(result.page+1)*result.page_size>=result.total} onClick={()=>setQuery({page:result.page+1})}>Next</button>
      </div>
      {result.items.length===0?<p>No saved advisory lineage records.</p>:<div className="table-wrap" role="region" tabIndex={0} aria-label="Saved advisory lineage (scrollable)">
        <table><caption>Saved advisory proposals, newest first</caption><thead><tr><th scope="col">Saved at (UTC)</th><th scope="col">Source interval</th><th scope="col">Duration</th><th scope="col">Recorded provenance</th><th scope="col">Stored details</th></tr></thead>
          <tbody>{result.items.map(item=><tr key={item.lineage_sha256}>
            <td>{new Date(item.recorded_at*1000).toISOString()}</td>
            <td>{formatTime(item.source_start_ms)} – {formatTime(item.source_end_ms)}</td>
            <td>{formatTime(item.clip_audio_ms)}</td>
            <td>{item.simulated?"Simulated fixture":"Experimental record"}</td>
            <td><details><summary>Inspect stored lineage</summary><StoredLineageDetails item={item}/></details>
              <button type="button" aria-expanded={selected===item} onClick={()=>setDraftSelection(selected===item?null:{history:result,item})}>{selected===item?"Close saved drafts":"Review saved drafts"}</button></td>
          </tr>)}</tbody>
        </table>
      </div>}
      {selected&&<AdvisoryDraftHistoryPanel key={selected.lineage_sha256} parent={selected}/>}
    </>}
    <p>Lineage history does not revalidate current journal or permission. Saved draft replay requires an explicit fresh check. No production conversion, rendering or publishing controls.</p>
  </section>;
}
