import {useEffect,useId,useState} from "react";
import {AdvisoryCaptionRemovalPanel} from "./AdvisoryCaptionRemovalPanel";
import {AdvisoryConversionReviewPanel,type AdvisoryConversionChoice} from "./AdvisoryConversionReviewPanel";
import {readAdvisoryCaptionRevisionHistory,readAdvisoryCaptionRevisionLookup,replayAdvisoryDraft,recoverAdvisoryCaptionRevision} from "./backend";
import {formatTimelineTime as formatTime} from "./highlightTimeline";
import type {AdvisoryLineageItem,AdvisoryDraftItem,AdvisoryCaptionRevisionItem,AdvisoryCaptionRevisionHistory,
  AdvisoryCaptionRevisionLookup,AdvisoryCaptionRevisionRecovery} from "./longHighlightContract";

type Query={kind:"page";page:number}|{kind:"lookup";digest:string};
type Result={kind:"page";value:AdvisoryCaptionRevisionHistory}|{kind:"lookup";value:AdvisoryCaptionRevisionLookup};
type Outcome={parent:AdvisoryLineageItem;draft:AdvisoryDraftItem;query:Query;result:Result|null};
type RecoveryRequest={outcome:Outcome;item:AdvisoryCaptionRevisionItem;page:number};
type RecoveryOutcome={request:RecoveryRequest;result:AdvisoryCaptionRevisionRecovery|null};
type RemovalRequest={outcome:Outcome;item:AdvisoryCaptionRevisionItem};
type ConversionRequest={outcome:Outcome;choice:AdvisoryConversionChoice};
const validDigest=(s:string)=>s.length===64&&!/[^0-9a-f]/.test(s);

/** Metadata browsing needs no current source access. Each text page is a new
 * explicitly selected read with fresh exact draft replay and eligibility. */
export function AdvisoryCaptionRevisionHistoryPanel({parent,draft}:{parent:AdvisoryLineageItem;draft:AdvisoryDraftItem}){
  const heading=useId();
  const [query,setQuery]=useState<Query>({kind:"page",page:0});
  const [digest,setDigest]=useState("");
  const [outcome,setOutcome]=useState<Outcome|null>(null);
  const [request,setRequest]=useState<RecoveryRequest|null>(null);
  const [recovered,setRecovered]=useState<RecoveryOutcome|null>(null);
  const [removal,setRemoval]=useState<RemovalRequest|null>(null);
  const [conversion,setConversion]=useState<ConversionRequest|null>(null);
  useEffect(()=>{
    let cancelled=false;
    const finish=(result:Result|null)=>{if(!cancelled)setOutcome({parent,draft,query,result});};
    if(query.kind==="page")readAdvisoryCaptionRevisionHistory(parent,draft,query.page)
      .then(value=>finish({kind:"page",value}),()=>finish(null));
    else readAdvisoryCaptionRevisionLookup(parent,draft,query.digest)
      .then(value=>finish({kind:"lookup",value}),()=>finish(null));
    return ()=>{cancelled=true;};
  },[parent,draft,query]);
  const visible=outcome?.parent===parent&&outcome?.draft===draft&&outcome?.query===query?outcome:null;
  const result=visible?.result;
  const removalActive=removal&&removal.outcome===visible?removal:null;
  const conversionActive=conversion&&conversion.outcome===visible&&!removalActive?conversion:null;
  const active=request&&request.outcome===visible&&!removalActive&&!conversionActive?request:null;
  useEffect(()=>{
    if(!active)return;
    let cancelled=false;
    const finish=(result:AdvisoryCaptionRevisionRecovery|null)=>{if(!cancelled)setRecovered({request:active,result});};
    replayAdvisoryDraft(active.outcome.parent,active.outcome.draft).then(replay=>{
      if(cancelled)return;
      return recoverAdvisoryCaptionRevision(replay,active.item,active.page).then(finish);
    }).catch(()=>finish(null));
    return ()=>{cancelled=true;};
  },[active]);
  const recovery=recovered?.request===active?recovered:null;
  const page=recovery?.result?.caption_page??null;
  function navigate(next:Query){
    setConversion(null);setRemoval(null);setRequest(null);setRecovered(null);setOutcome(null);setQuery(next);
  }
  function open(item:AdvisoryCaptionRevisionItem,target=0){
    if(!visible?.result||removalActive||conversionActive)return;
    setRecovered(null);setRequest({outcome:visible,item,page:target});
  }
  function openRemoval(item:AdvisoryCaptionRevisionItem){
    if(!visible?.result||removalActive||conversionActive)return;
    setRequest(null);setRecovered(null);setRemoval({outcome:visible,item});
  }
  function openConversion(choice:AdvisoryConversionChoice){
    if(!visible?.result||removalActive||conversionActive)return;
    setRequest(null);setRecovered(null);setConversion({outcome:visible,choice});
  }
  const items=result?.kind==="page"?result.value.items:result?.kind==="lookup"&&result.value.item?[result.value.item]:[];
  return <section className="panel" aria-labelledby={heading}>
    <h5 id={heading}>Saved caption revisions</h5>
    <p>Draft <code>{draft.draft_sha256}</code>. Historical metadata only; current permission is checked separately before caption text is shown. Saved replacement text is unencrypted in the local database and its backups.</p>
    {removalActive?<AdvisoryCaptionRemovalPanel key={removalActive.item.record_sha256} parent={removalActive.outcome.parent}
      draft={removalActive.outcome.draft} item={removalActive.item} onRefresh={()=>navigate({kind:"page",page:0})}/>:conversionActive?
      <AdvisoryConversionReviewPanel key={conversionActive.choice.kind==="original"?"original":conversionActive.choice.item.record_sha256}
        parent={conversionActive.outcome.parent} draft={conversionActive.outcome.draft} choice={conversionActive.choice}
        onClose={()=>setConversion(null)}/>:<>
    <button type="button" onClick={()=>navigate({kind:"page",page:0})}>Refresh revision history</button>
    <form className="toolbar task-filters" onSubmit={e=>{e.preventDefault();if(validDigest(digest))navigate({kind:"lookup",digest});}}>
      <label>Exact record fingerprint<input value={digest} maxLength={64} pattern="[0-9a-f]{64}" required onChange={e=>setDigest(e.target.value)}/></label>
      <button type="submit" disabled={!validDigest(digest)}>Find saved revision</button>
    </form>
    {!visible?<p role="status">Reading revision metadata…</p>:!result?<p role="alert">Revision metadata unavailable. Refresh and try again.</p>:<>
      {result.kind==="page"?<>
        <p role="status">{result.value.total} of 25 revisions saved for this draft · Page {result.value.page+1} of {Math.max(1,Math.ceil(result.value.total/10))}.</p>
        <p>Each page is a separate database snapshot. Refresh after changes.</p>
        <div className="toolbar">
          <button type="button" disabled={result.value.page===0} onClick={()=>navigate({kind:"page",page:result.value.page-1})}>Previous revision page</button>
          <button type="button" disabled={result.value.page>=2||(result.value.page+1)*10>=result.value.total} onClick={()=>navigate({kind:"page",page:result.value.page+1})}>Next revision page</button>
        </div>
        {items.length===0&&<p>No saved caption revisions for this draft.</p>}
      </>:<p role="status">{result.value.found?"Exact revision found.":"No matching revision at lookup time. This does not prove an earlier save failed."}</p>}
      <button type="button" onClick={()=>openConversion({kind:"original"})}>Review conversion prerequisites with original captions</button>
      {items.length>0&&<div className="table-wrap" role="region" tabIndex={0} aria-label="Saved caption revision metadata (scrollable)">
        <table><caption>Saved revision metadata</caption><thead><tr><th scope="col">Saved at (UTC)</th><th scope="col">Corrections</th><th scope="col">Details and recovery</th></tr></thead>
          <tbody>{items.map(item=><tr key={item.record_sha256}>
            <td>{new Date(item.recorded_at*1000).toISOString()}</td>
            <td>{item.changed_count} of {item.cue_count} cues</td>
            <td><details><summary>Revision fingerprints</summary><dl>
              <dt>Record</dt><dd><code>{item.record_sha256}</code></dd>
              <dt>Base</dt><dd><code>{item.base_sha256}</code></dd>
              <dt>Revision</dt><dd><code>{item.revision_sha256}</code></dd>
              <dt>Subtitle digest</dt><dd><code>{item.srt_sha256}</code></dd>
            </dl></details>
            <button type="button" onClick={()=>open(item)}>Recover saved caption text</button>
            <button type="button" onClick={()=>openConversion({kind:"saved_revision",item})}>Review conversion prerequisites for this revision</button>
            <button type="button" onClick={()=>openRemoval(item)}>Review logical removal</button></td>
          </tr>)}</tbody>
        </table>
      </div>}
      {active&&<section className="panel">
        <h6>Read-only recovered revision</h6>
        <p>Record <code>{active.item.record_sha256}</code></p>
        <button type="button" onClick={()=>{setRequest(null);setRecovered(null);}}>Close recovered text</button>
        {!recovery?<p role="status">Rechecking exact evidence and source eligibility…</p>:!page?<p role="alert">Recovery unavailable. Text is hidden. Source eligibility or stored evidence may have changed.</p>:<>
          <p role="status">{page.total} cues · {page.changed_count} saved corrections · Page {page.page+1} of {Math.ceil(page.total/8)}. Eligibility checked at recovery time.</p>
          <div className="toolbar">
            <button type="button" disabled={page.page===0} onClick={()=>open(active.item,page.page-1)}>Previous recovered caption page</button>
            <button type="button" disabled={(page.page+1)*8>=page.total} onClick={()=>open(active.item,page.page+1)}>Next recovered caption page</button>
          </div>
          <div className="campaign-list">{page.cues.map(cue=><div className="campaign" key={cue.index}>
            <h6>Cue {cue.index+1} · {cue.manually_changed?"Saved correction":"Original"}</h6>
            <p>Clip: {formatTime(cue.start_ms)} – {formatTime(cue.end_ms)} · Source: {formatTime(cue.source_start_ms)} – {formatTime(cue.source_end_ms)}</p>
            <p className="transcript-excerpt" dir="auto">{cue.text}</p>
          </div>)}</div>
          <p>Backend exact reconstruction verified. This page does not independently prove the complete correction list. No editing or export.</p>
        </>}
      </section>}
    </>}
    </>}
  </section>;
}
