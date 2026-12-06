import {useState,useRef} from "react";
import {CampaignReviewSelector,type CampaignReviewSource} from "./CampaignReviewSelector";
import {validScopedReviewTarget,reviewSelection} from "./campaignReviewSelection";
import {readTranscriptQuality,readTranscriptInventory} from "./backend";
import {validTranscriptQualitySelection,matchesQualitySelection,qualityCodes,qualityLabels,qualityBreakdown,qualityIndicatorView,qualityTime,selectTranscriptInventory,type TranscriptInventory,type TranscriptQualitySelection,type TranscriptQualityResult,type QualityCode} from "./transcriptQualityContract";

export function TranscriptQualityPanel({source}:{source:CampaignReviewSource}){
  const [mode,setMode]=useState<TranscriptQualitySelection["mode"]>("transcript");
  const [campaign,setCampaign]=useState(""),[record,setRecord]=useState("");
  const [result,setResult]=useState<TranscriptQualityResult|null>(null);
  const [inventory,setInventory]=useState<TranscriptInventory|null>(null),[inventoryBusy,setInventoryBusy]=useState(false),[inventoryError,setInventoryError]=useState("");
  const [entry,setEntry]=useState<"inventory"|"manual">("inventory");
  const [filter,setFilter]=useState<QualityCode|"all">("all");
  const [busy,setBusy]=useState(false),[error,setError]=useState("");
  const lock=useRef(false);
  const selection:TranscriptQualitySelection={mode,campaign_id:campaign,record_id:record};
  const campaignAvailable=reviewSelection(source.status,source.loading,campaign).selected===campaign&&campaign!=="";
  const blocked=busy||inventoryBusy;
  const page=campaignAvailable&&!inventoryBusy&&inventory?.mode===mode&&inventory.campaign_id===campaign?inventory:null;
  const scoped=validScopedReviewTarget(source.status,source.loading,campaign,record)&&validTranscriptQualitySelection(selection)&&
    (entry==="manual"||!!selectTranscriptInventory(page,mode,campaign,record,campaignAvailable));
  const current=matchesQualitySelection(result,selection,scoped)&&!busy?result:null;
  const q=current?.quality;
  const metrics=q?qualityBreakdown(q):null;
  const view=q?qualityIndicatorView(q,filter):null;
  function clear(){setResult(null);setFilter("all");setError("");}
  function resetInventory(){setInventory(null);setInventoryError("");setRecord("");clear();}
  async function loadInventory(page:number){
    if(lock.current||blocked||!campaignAvailable||entry!=="inventory")return;
    lock.current=true;setInventoryBusy(true);resetInventory();
    try{setInventory(await readTranscriptInventory({mode,campaign_id:campaign,page}));}
    catch{setInventoryError("Recorded inventory unavailable. Retry or select manual entry.");}
    finally{lock.current=false;setInventoryBusy(false);}
  }
  function choose(id:string){
    if(blocked||entry!=="inventory")return;
    const chosen=selectTranscriptInventory(page,mode,campaign,id,campaignAvailable);
    clear();setRecord(chosen?.record_id??"");
  }
  async function load(){
    if(lock.current||blocked||!scoped)return;
    lock.current=true;setBusy(true);clear();
    try{setResult(await readTranscriptQuality(selection));}
    catch{setError("Timing review unavailable. Check the exact record ID, local source eligibility, and whether the long run is complete. Large source or run checks may exceed the desktop timeout.");}
    finally{lock.current=false;setBusy(false);}
  }
  return <section className="panel" aria-label="Transcript timing quality"><h2>Transcript timing quality review</h2>
    <p>Read-only diagnostics for recorded transcripts or complete long-transcription runs. These indicators describe saved timing data, not speech recognition accuracy, silence, translation accuracy or readiness to publish.</p>
    <form className="campaign-editor" aria-busy={blocked} onSubmit={e=>{e.preventDefault();void load();}}>
      <label>Record type<select value={mode} disabled={blocked} onChange={e=>{setMode(e.target.value as TranscriptQualitySelection["mode"]);resetInventory();}}>
        <option value="transcript">Recorded transcript</option><option value="long_run">Complete long-transcription run</option>
      </select></label>
      <CampaignReviewSelector source={source} value={campaign} busy={blocked} onChange={id=>{setCampaign(id);resetInventory();}}/>
      <label>Record selection<select value={entry} disabled={blocked} onChange={e=>{setEntry(e.target.value as "inventory"|"manual");resetInventory();}}>
        <option value="inventory">Recorded inventory</option><option value="manual">Enter exact ID manually</option>
      </select></label>
      {entry==="inventory"?<div className="campaign">
        <p>Recorded metadata only. Current eligibility, payload integrity, and media are checked separately by the timing review.</p>
        <button type="button" disabled={blocked||!campaignAvailable} onClick={()=>void loadInventory(page?.page??0)}>{inventoryBusy?"Loading records…":"Load recorded inventory"}</button>
        <p role="status">{inventoryBusy?"Reading metadata…":inventoryError||(page?String(page.total)+(page.truncated?"+ (capped inventory)":"")+" recorded entries. Select one explicitly.":"")}</p>
        {page&&<><label>Recorded {mode==="transcript"?"transcript":"long run"}<select required value={record} disabled={blocked||page.items.length===0} onChange={e=>choose(e.target.value)}>
          <option value="">Select a recorded entry</option>
          {page.items.map(row=><option key={row.id} value={row.id}>{row.id} · {qualityTime(row.duration_ms)} · {new Date(row.created_at*1000).toISOString()}{row.simulated?" · simulated":""}{row.recorded_completed_windows===null?"":" · "+row.recorded_completed_windows+" recorded completed windows"}</option>)}
        </select></label>
        <p>Page {page.page+1} of {Math.max(1,Math.ceil(page.total/25))} · observed {new Date(page.observed_at*1000).toISOString()}</p>
        <div className="toolbar" role="group" aria-label="Transcript inventory pagination">
          <button type="button" disabled={blocked||page.page===0} onClick={()=>void loadInventory(page.page-1)}>Previous records</button>
          <button type="button" disabled={blocked||(page.page+1)*25>=page.total} onClick={()=>void loadInventory(page.page+1)}>Next records</button>
        </div></>}
      </div>:<label>{mode==="transcript"?"Transcript ID":"Long-run ID"}<input required maxLength={32} value={record} disabled={blocked} onChange={e=>{setRecord(e.target.value);clear();}}/></label>}
      <button type="submit" disabled={blocked||!scoped}>{busy?"Reviewing recorded timing…":"Load timing quality report"}</button>
    </form>
    <p role="status">{busy?"Checking selected local records…":error||(current?"Timing snapshot loaded.":"Select an exact record to review.")}</p>
    {current&&q&&metrics&&view&&<div className="campaign">
      <h3>Recorded timing snapshot</h3>
      <p>Observed {new Date(current.observed_at*1000).toISOString()} · {current.simulated?"Simulated record":"Non-simulated record (not independently verified inference)"}</p>
      <p>Campaign: <code>{current.campaign_id}</code> · Record: <code>{current.record_id}</code></p>
      {current.journal_sha256&&<p>Long-run journal SHA-256: <code>{current.journal_sha256}</code></p>}
      <h3>Timing coverage</h3>
      <p>{(q.segment_coverage_ms/q.audio_ms*100).toFixed(2)}% of recorded audio duration falls within recorded segment timestamps.</p>
      <progress aria-label="Recorded segment timing coverage" value={q.segment_coverage_ms} max={q.audio_ms}/>
      <dl>
        <dt>Recorded audio duration</dt><dd>{qualityTime(q.audio_ms)}</dd>
        <dt>Within recorded word timestamps</dt><dd>{qualityTime(metrics.word_ms)}</dd>
        <dt>Within segments but outside word timestamps</dt><dd>{qualityTime(metrics.segment_only_ms)}</dd>
        <dt>Outside all recorded segments</dt><dd>{qualityTime(metrics.uncovered_ms)}</dd>
        <dt>Largest uncovered interval</dt><dd>{qualityTime(q.largest_untranscribed_gap_ms)}</dd>
        <dt>Recorded segments</dt><dd>{q.segments}</dd>
        <dt>Segments with word timestamps</dt><dd>{q.segments_with_word_timing}</dd>
        <dt>Segments without word timestamps</dt><dd>{metrics.untimed_segments}</dd>
        <dt>Recorded word timestamps</dt><dd>{q.words}</dd>
        <dt>Recorded language</dt><dd>{q.language}</dd>
        <dt>Recorded language confidence</dt><dd>{q.language_confidence===null?"Not recorded":(q.language_confidence*100).toFixed(1)+"% (language classification only)"}</dd>
      </dl>
      <p>Uncovered intervals may include silence, omitted speech or other audio. A segment with some word timestamps may still have unmarked words. Neither coverage nor language confidence measures transcript accuracy.</p>
      {current.mode==="long_run"&&<><h3>Recorded merge diagnostics</h3><dl><dt>Overlapping segments discarded</dt><dd>{q.merge_conflicts}</dd><dt>Context segments discarded</dt><dd>{q.context_segments_discarded}</dd></dl>
        <p>Merge counters describe the deterministic recorded merge, not missing speech or recognition errors.</p></>}
      <h3>Review indicators</h3>
      <p>{metrics.total_indicators} total indicators across all categories. At most the first 100 are retained in the report; counts include omitted indicators. No indicators does not prove accurate transcription.</p>
      <div className="table-wrap" tabIndex={0} role="region" aria-label="Timing indicator counts (scrollable)"><table><caption>Recorded review counts</caption>
        <thead><tr><th scope="col">Timing or text heuristic</th><th scope="col">Count</th></tr></thead><tbody>
          {qualityCodes.map(code=><tr key={code}><th scope="row">{qualityLabels[code]}</th><td>{q.review_counts[code]}</td></tr>)}
        </tbody></table></div>
      <label>Filter retained indicators<select value={filter} onChange={e=>setFilter(e.target.value as QualityCode|"all")}>
        <option value="all">All indicators</option>{qualityCodes.map(code=><option key={code} value={code}>{qualityLabels[code]}</option>)}
      </select></label>
      <p role="status">Showing {view.items.length} of {view.total} matching indicators. {view.omitted} not retained in the bounded report.</p>
      {view.items.length>0&&<div className="table-wrap" tabIndex={0} role="region" aria-label="Timestamped timing indicators (scrollable)"><table>
        <caption>Recorded indicator locations (relative to transcript or run start)</caption><thead><tr><th scope="col">Indicator</th><th scope="col">Start</th><th scope="col">End</th></tr></thead>
        <tbody>{view.items.map((item,i)=><tr key={i}><th scope="row">{qualityLabels[item.code]}</th>
          <td>{item.start_ms===null?"Whole record":qualityTime(item.start_ms)}</td><td>{item.end_ms===null?"—":qualityTime(item.end_ms)}</td></tr>)}</tbody>
      </table></div>}
      <p>No text is rewritten, no model is run, and no publication action is performed.</p>
    </div>}
  </section>;
}
