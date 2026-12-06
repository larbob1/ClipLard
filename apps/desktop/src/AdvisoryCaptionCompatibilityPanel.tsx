import {useEffect,useId,useState} from "react";
import {readAdvisoryCaptionCompatibility} from "./backend";
import {AdvisoryDraftSavePanel} from "./AdvisoryDraftSavePanel";
import {formatTimelineTime as formatTime} from "./highlightTimeline";
import {validateAdvisoryCaptionSelection,type AdvisoryCaptionSettings,type AdvisoryCaptionMode,
  type AdvisoryCaptionCompatibility,type LongHighlightReview,type LongHighlightSettings,type LongClipLineage} from "./longHighlightContract";

type Query={trim:AdvisoryCaptionSettings;expected:string|null};
type Outcome={query:Query;lineage:LongClipLineage;review:LongHighlightReview;settings:LongHighlightSettings;
  proposalSha256:string;configSha256:string;result:AdvisoryCaptionCompatibility|null};
type Draft={start:string;end:string;mode:AdvisoryCaptionMode};
const modes:readonly AdvisoryCaptionMode[]=["segments","words","emphasis"];
const labels={segments:"Segments",words:"Word groups",emphasis:"Individual word emphasis"};

export function AdvisoryCaptionCompatibilityPanel({review,settings,proposalSha256,configSha256,lineage}:{
  review:LongHighlightReview;settings:LongHighlightSettings;proposalSha256:string;configSha256:string;lineage:LongClipLineage}){
  const heading=useId();
  const [draft,setDraft]=useState<Draft>({start:"0",end:String(lineage.clip_audio_ms),mode:"segments"});
  const [query,setQuery]=useState<Query|null>(null);
  const [outcome,setOutcome]=useState<Outcome|null>(null);
  const [invalid,setInvalid]=useState(false);
  useEffect(()=>{
    if(!query)return;
    let cancelled=false;
    const finish=(result:AdvisoryCaptionCompatibility|null)=>{
      if(!cancelled)setOutcome({query,lineage,review,settings,proposalSha256,configSha256,result});
    };
    readAdvisoryCaptionCompatibility(review,settings,proposalSha256,configSha256,lineage,query.trim,query.expected).then(finish,()=>finish(null));
    return ()=>{cancelled=true;};
  },[query,lineage,review,settings,proposalSha256,configSha256]);
  const visible=outcome?.query===query&&outcome?.lineage===lineage&&outcome?.review===review&&
    outcome?.settings===settings&&outcome?.proposalSha256===proposalSha256&&outcome?.configSha256===configSha256?outcome:null;
  const result=visible?.result;
  const loading=query!==null&&visible===null;
  function edit(next:Draft){
    setDraft(next);setQuery(null);setOutcome(null);setInvalid(false);
  }
  function submit(){
    const trim={trim_start_ms:Number(draft.start),trim_end_ms:Number(draft.end),mode:draft.mode};
    try{
      if(![draft.start,draft.end].every(s=>s.length>=1&&s.length<=6&&!/[^0-9]/.test(s)))throw Error("Invalid trim");
      validateAdvisoryCaptionSelection(lineage,trim,null);
    }catch{setInvalid(true);setQuery(null);setOutcome(null);return;}
    setInvalid(false);setQuery({trim,expected:null});
  }
  return <section className="panel" aria-labelledby={heading}>
    <h4 id={heading}>Advisory caption and trim preview</h4>
    <p>Original proposal: {formatTime(lineage.source_start_ms)} – {formatTime(lineage.source_end_ms)}. Enter trim positions relative to the start of this proposal, in whole milliseconds.</p>
    <form className="toolbar task-filters" onSubmit={e=>{e.preventDefault();if(!loading)submit();}}>
      <label>Local start (ms)<input type="number" inputMode="numeric" min={0} max={lineage.clip_audio_ms-1000} step={1} required value={draft.start} onChange={e=>edit({...draft,start:e.target.value})}/></label>
      <label>Local end (ms)<input type="number" inputMode="numeric" min={1000} max={lineage.clip_audio_ms} step={1} required value={draft.end} onChange={e=>edit({...draft,end:e.target.value})}/></label>
      <label>Caption mode<select value={draft.mode} onChange={e=>{const mode=e.target.value as AdvisoryCaptionMode;if(modes.includes(mode))edit({...draft,mode});}}>
        {modes.map(mode=><option key={mode} value={mode}>{labels[mode]}</option>)}
      </select></label>
      <button type="button" onClick={()=>edit({start:"0",end:String(lineage.clip_audio_ms),mode:draft.mode})}>Reset trim</button>
      <button type="submit" disabled={loading}>Preview caption compatibility</button>
    </form>
    {invalid&&<p role="alert">Use whole milliseconds within the proposal, with a trim duration of at least 1000 ms.</p>}
    {loading?<p role="status">Rechecking exact lineage and caption timing…</p>:visible&&!result?<p role="status">Preview unavailable or evidence changed. Check the trim and current lineage before trying again.</p>:result&&<>
      <p role="status">{result.expected_compatibility_matched?"Exact compatibility fingerprint matched.":"Advisory compatibility checked."} {result.srt_compatible?"Non-empty subtitle encoding validated in memory.":"No complete caption cues in this trim."}</p>
      <dl>
        <dt>Original source trim</dt><dd>{formatTime(result.source_start_ms)} – {formatTime(result.source_end_ms)}</dd>
        <dt>Proposal-local trim</dt><dd>{formatTime(result.trim_start_ms)} – {formatTime(result.trim_end_ms)}</dd>
        <dt>Edited clip-local interval</dt><dd>{formatTime(0)} – {formatTime(result.duration_ms)}</dd>
        <dt>Caption mode</dt><dd>{labels[result.mode]}</dd>
        <dt>Caption cues</dt><dd>{result.cue_count}</dd>
        <dt>Caption time coverage</dt><dd><progress aria-label="Caption time coverage" max={result.duration_ms} value={result.cue_coverage_ms}/> {(100*result.cue_coverage_ms/result.duration_ms).toFixed(2)}% ({formatTime(result.cue_coverage_ms)})</dd>
        <dt>Encoded subtitle size</dt><dd>{result.srt_bytes} bytes</dd>
      </dl>
      <button type="button" onClick={()=>{if(query)setQuery({trim:query.trim,expected:result.compatibility_sha256});}}>Recheck exact compatibility</button>
      <details><summary>Compatibility fingerprints</summary>
        <p>Compatibility <code>{result.compatibility_sha256}</code></p>
        <p>Lineage <code>{result.lineage_sha256}</code></p>
        <p>Caption source intervals <code>{result.cue_intervals_sha256}</code></p>
        {result.srt_sha256&&<p>Subtitle bytes <code>{result.srt_sha256}</code></p>}
      </details>
      <AdvisoryDraftSavePanel key={result.compatibility_sha256} review={review} settings={settings}
        proposalSha256={proposalSha256} configSha256={configSha256} lineage={lineage} compatibility={result}/>
    </>}
    <p>Preview and advisory recipe storage only. No caption text, media playback, production edits, subtitle export, production conversion or rendering. Recorded source coverage is not independently verified media duration.</p>
  </section>;
}
