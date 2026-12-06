import {useEffect,useId,useState} from "react";
import {AdvisoryCaptionRevisionHistoryPanel} from "./AdvisoryCaptionRevisionHistoryPanel";
import {AdvisoryCaptionTextPanel} from "./AdvisoryCaptionTextPanel";
import {readAdvisoryDraftHistory,readAdvisoryDraftLookup,replayAdvisoryDraft} from "./backend";
import {formatTimelineTime as formatTime} from "./highlightTimeline";
import type {AdvisoryLineageItem,AdvisoryDraftItem,AdvisoryDraftHistory,AdvisoryDraftLookup,AdvisoryDraftReplay} from "./longHighlightContract";

type Query={kind:"page";page:number}|{kind:"lookup";digest:string};
type Result={kind:"page";value:AdvisoryDraftHistory}|{kind:"lookup";value:AdvisoryDraftLookup};
type Outcome={parent:AdvisoryLineageItem;query:Query;result:Result|null};
type ReplayRequest={item:AdvisoryDraftItem;outcome:Outcome};
type ReplayOutcome={request:ReplayRequest;result:AdvisoryDraftReplay|null};
const validDigest=(s:string)=>s.length===64&&!/[^0-9a-f]/.test(s);

/** Both parent records have already passed the historical response contract. */
function sameParent(a:AdvisoryLineageItem,b:AdvisoryLineageItem):boolean{
  return Object.keys(a).length===Object.keys(b).length&&Object.entries(a).every(([k,v])=>
    Object.hasOwn(b,k)&&b[k as keyof AdvisoryLineageItem]===v);
}
function RecipeDetails({item}:{item:AdvisoryDraftItem}){
  const r=item.recipe;
  return <dl>
    <dt>Source interval</dt><dd>{formatTime(r.proposal_source_start_ms+r.trim_start_ms)} – {formatTime(r.proposal_source_start_ms+r.trim_end_ms)}</dd>
    <dt>Proposal-local trim (ms)</dt><dd>{r.trim_start_ms} – {r.trim_end_ms}</dd>
    <dt>Caption mode</dt><dd>{r.mode}</dd>
    <dt>Review lengths (min / target / max, ms)</dt><dd>{r.min_ms} / {r.target_ms} / {r.max_ms}</dd>
    <dt>Review limit</dt><dd>{r.limit}</dd>
    <dt>Draft fingerprint</dt><dd><code>{item.draft_sha256}</code></dd>
    <dt>Compatibility fingerprint</dt><dd><code>{r.compatibility_sha256}</code></dd>
    <dt>Review fingerprint</dt><dd><code>{r.review_sha256}</code></dd>
    <dt>Proposal fingerprint</dt><dd><code>{r.proposal_sha256}</code></dd>
  </dl>;
}

/** Historical browsing is mounted only after explicit lineage selection.
 * Replay is a separate requested read, never an automatic consequence of lookup. */
export function AdvisoryDraftHistoryPanel({parent}:{parent:AdvisoryLineageItem}){
  const heading=useId();
  const [query,setQuery]=useState<Query>({kind:"page",page:0});
  const [outcome,setOutcome]=useState<Outcome|null>(null);
  const [digest,setDigest]=useState("");
  const [revisionSelection,setRevisionSelection]=useState<ReplayRequest|null>(null);
  const [request,setRequest]=useState<ReplayRequest|null>(null);
  const [replayed,setReplayed]=useState<ReplayOutcome|null>(null);
  useEffect(()=>{
    let cancelled=false;
    const finish=(result:Result|null)=>{
      if(!cancelled)setOutcome({parent,query,result:result&&sameParent(parent,result.value.parent)?result:null});
    };
    if(query.kind==="page")readAdvisoryDraftHistory(parent.campaign_id,parent.lineage_sha256,query.page)
      .then(value=>finish({kind:"page",value}),()=>finish(null));
    else readAdvisoryDraftLookup(parent.campaign_id,parent.lineage_sha256,query.digest)
      .then(value=>finish({kind:"lookup",value}),()=>finish(null));
    return ()=>{cancelled=true;};
  },[parent,query]);
  const visible=outcome?.parent===parent&&outcome?.query===query?outcome:null;
  const result=visible?.result;
  const active=request&&request.outcome===visible?request:null;
  const revisionActive=revisionSelection&&revisionSelection.outcome===visible?revisionSelection:null;
  useEffect(()=>{
    if(!active)return;
    let cancelled=false;
    replayAdvisoryDraft(active.outcome.parent,active.item).then(
      result=>{if(!cancelled)setReplayed({request:active,result});},
      ()=>{if(!cancelled)setReplayed({request:active,result:null});});
    return ()=>{cancelled=true;};
  },[active]);
  const replayResult=replayed?.request===active?replayed:null;
  function navigate(next:Query){
    setRevisionSelection(null);setRequest(null);setReplayed(null);setQuery(next);
  }
  function reopen(item:AdvisoryDraftItem){
    if(!visible?.result)return;
    setRevisionSelection(null);setRequest({item,outcome:visible});
    setReplayed(null);
  }
  const items=result?.kind==="page"?result.value.items:result?.kind==="lookup"&&result.value.item?[result.value.item]:[];
  return <section className="panel" aria-labelledby={heading}>
    <h4 id={heading}>Saved advisory editing drafts</h4>
    <p>Parent lineage <code>{parent.lineage_sha256}</code>. These are historical recipes, not current source permission or production approval.</p>
    <button type="button" onClick={()=>navigate({kind:"page",page:0})}>Refresh drafts from first page</button>
    <form className="toolbar task-filters" onSubmit={e=>{e.preventDefault();if(validDigest(digest))navigate({kind:"lookup",digest});}}>
      <label>Exact draft fingerprint<input value={digest} maxLength={64} pattern="[0-9a-f]{64}" required onChange={e=>setDigest(e.target.value)}/></label>
      <button type="submit" disabled={!validDigest(digest)}>Find saved draft</button>
    </form>
    {!visible?<p role="status">Reading saved draft metadata…</p>:!result?<p role="status">Saved drafts unavailable or parent metadata changed. Refresh the lineage history and try again.</p>:<>
      {result.kind==="page"?<>
        <p role="status">{result.value.total} of 100 drafts saved · Page {result.value.page+1} of {Math.max(1,Math.ceil(result.value.total/25))} · {result.value.campaign_paused?"Campaign paused":"Campaign resumed"}.</p>
        <p>Each page is a separate database snapshot. Refresh after saving to see newly stored drafts.</p>
        <div className="toolbar">
          <button type="button" disabled={result.value.page===0} onClick={()=>navigate({kind:"page",page:result.value.page-1})}>Previous draft page</button>
          <button type="button" disabled={result.value.page>=3||(result.value.page+1)*25>=result.value.total} onClick={()=>navigate({kind:"page",page:result.value.page+1})}>Next draft page</button>
        </div>
        {items.length===0&&<p>No saved editing drafts for this lineage.</p>}
      </>:<p role="status">{result.value.found?"Exact matching draft found.":"No matching draft was present at lookup time. An earlier save may still complete."} <code>{result.value.draft_sha256}</code></p>}
      {items.length>0&&<div className="table-wrap" role="region" tabIndex={0} aria-label="Saved editing drafts (scrollable)">
        <table><caption>Saved editing recipes</caption><thead><tr><th scope="col">Saved at (UTC)</th><th scope="col">Trim (ms)</th><th scope="col">Mode</th><th scope="col">Details and replay</th></tr></thead>
          <tbody>{items.map(item=><tr key={item.draft_sha256}>
            <td>{new Date(item.recorded_at*1000).toISOString()}</td>
            <td>{item.recipe.trim_start_ms} – {item.recipe.trim_end_ms}</td>
            <td>{item.recipe.mode}</td>
            <td><details><summary>Inspect saved recipe</summary><RecipeDetails item={item}/></details>
              <button type="button" disabled={active!==null&&replayResult===null} onClick={()=>reopen(item)}>Reopen exact compatibility</button>
              <button type="button" onClick={()=>{if(visible){setRequest(null);setReplayed(null);setRevisionSelection({item,outcome:visible});}}}>Browse saved caption revisions</button></td>
          </tr>)}</tbody>
        </table>
      </div>}
      {revisionActive&&<div className="panel">
        <button type="button" onClick={()=>setRevisionSelection(null)}>Close revision history</button>
        <AdvisoryCaptionRevisionHistoryPanel key={revisionActive.item.draft_sha256} parent={revisionActive.outcome.parent} draft={revisionActive.item}/>
      </div>}
      {active&&<div className="panel">
        <h5>Reopened compatibility</h5>
        <p>Selected draft <code>{active.item.draft_sha256}</code></p>
        <button type="button" onClick={()=>{setRequest(null);setReplayed(null);}}>Close replay</button>
        {!replayResult?<p role="status">Rechecking current source eligibility and exact journal evidence…</p>:!replayResult.result?<p role="alert">Exact replay unavailable. Source permission, campaign status or evidence may have changed. The saved recipe remains historical; no settings were changed.</p>:<>
          <p role="status">Exact saved compatibility reconstructed. Current local eligibility was checked at replay time.</p>
          <RecipeDetails item={replayResult.result.item}/>
          <dl>
            <dt>Edited duration</dt><dd>{formatTime(replayResult.result.compatibility.duration_ms)}</dd>
            <dt>Caption cues</dt><dd>{replayResult.result.compatibility.cue_count}</dd>
            <dt>Caption coverage</dt><dd><progress aria-label="Replayed caption coverage" max={replayResult.result.compatibility.duration_ms} value={replayResult.result.compatibility.cue_coverage_ms}/> {formatTime(replayResult.result.compatibility.cue_coverage_ms)}</dd>
            <dt>Subtitle compatibility</dt><dd>{replayResult.result.compatibility.srt_compatible?"Non-empty in-memory encoding validated":"No complete caption cues"}</dd>
          </dl>
          <AdvisoryCaptionTextPanel key={replayResult.result.draft_sha256} replay={replayResult.result}/>
        </>}
      </div>}
    </>}
    <p>Advisory reconstruction, not a production editing session. Caption text requires an explicit preview or recovery after fresh exact replay. Historical revision browsing does not require current source permission. Saving or logically removing corrections requires separate explicit confirmation. Leaving revision review does not cancel an already requested removal. No media playback, export, rendering or publishing controls.</p>
  </section>;
}
