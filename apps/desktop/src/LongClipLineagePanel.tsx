import {useEffect,useId,useState} from "react";
import {readLongClipLineage} from "./backend";
import {AdvisoryLineageSavePanel} from "./AdvisoryLineageSavePanel";
import {AdvisoryCaptionCompatibilityPanel} from "./AdvisoryCaptionCompatibilityPanel";
import {formatTimelineTime as formatTime} from "./highlightTimeline";
import {type LongHighlightReview,type LongHighlightSettings,type LongClipLineage} from "./longHighlightContract";

type Query={expected:string|null};
type Outcome={query:Query;review:LongHighlightReview;settings:LongHighlightSettings;proposalSha256:string;configSha256:string;result:LongClipLineage|null};
/** Explicit inspection; saving requires a separate confirmed action. */
export function LongClipLineagePanel({review,settings,proposalSha256,configSha256}:{review:LongHighlightReview;settings:LongHighlightSettings;proposalSha256:string;configSha256:string}){
  const heading=useId();
  const [query,setQuery]=useState<Query>({expected:null});
  const [outcome,setOutcome]=useState<Outcome|null>(null);
  const [captionSelection,setCaptionSelection]=useState<LongClipLineage|null>(null);
  useEffect(()=>{
    let cancelled=false;
    readLongClipLineage(review,settings,proposalSha256,configSha256,query.expected).then(
      result=>{if(!cancelled)setOutcome({query,review,settings,proposalSha256,configSha256,result});},
      ()=>{if(!cancelled)setOutcome({query,review,settings,proposalSha256,configSha256,result:null});});
    return ()=>{cancelled=true;};
  },[query,review,settings,proposalSha256,configSha256]);
  const visible=outcome?.query===query&&outcome?.review===review&&outcome?.settings===settings&&outcome?.proposalSha256===proposalSha256&&outcome?.configSha256===configSha256?outcome:null;
  const result=visible?.result;
  return <section className="panel" aria-labelledby={heading}>
    <h3 id={heading}>Advisory clip lineage</h3>
    {!visible?<p role="status">Checking exact clip projection…</p>:!result?<p role="status">Lineage unavailable or changed. Generate a fresh highlight review and inspect the proposal again.</p>:<>
      <p role="status">{result.expected_lineage_matched?"Exact lineage fingerprint matched at recheck.":"Advisory projection reconstructed."}</p>
      <p>{result.simulated?"Simulated fixture":"Experimental non-simulated record"} · {result.all_completed_windows_have_evidence?"Complete recorded attempt evidence":"Incomplete recorded attempt evidence"}</p>
      <dl>
        <dt>Original recording duration</dt><dd>{formatTime(result.source_audio_ms)}</dd>
        <dt>Source interval</dt><dd>{formatTime(result.source_start_ms)} – {formatTime(result.source_end_ms)}</dd>
        <dt>Clip-local interval</dt><dd>{formatTime(0)} – {formatTime(result.clip_audio_ms)}</dd>
        <dt>Projected transcript</dt><dd>{result.segment_count} segments · {result.word_count} words</dd>
      </dl>
      <button type="button" onClick={()=>setQuery({expected:result.lineage_sha256})}>Recheck exact lineage</button>
      <AdvisoryLineageSavePanel key={result.lineage_sha256} review={review} settings={settings} proposalSha256={proposalSha256} configSha256={configSha256} lineage={result}/>
      <button type="button" aria-expanded={captionSelection===result} onClick={()=>setCaptionSelection(captionSelection===result?null:result)}>{captionSelection===result?"Close caption and trim preview":"Review caption and trim compatibility"}</button>
      {captionSelection===result&&<AdvisoryCaptionCompatibilityPanel key={result.lineage_sha256} review={review} settings={settings} proposalSha256={proposalSha256} configSha256={configSha256} lineage={result}/>}
      <details><summary>Lineage fingerprints</summary>
        <p>Lineage <code>{result.lineage_sha256}</code></p><p>Clip transcript <code>{result.clip_transcript_sha256}</code></p>
        <p>Configuration <code>{result.config_sha256}</code></p><p>Permission record <code>{result.permission_sha256}</code></p>
        <p>Journal <code>{result.journal_sha256}</code></p><p>Review <code>{result.review_sha256}</code></p>
        <p>Proposal <code>{result.proposal_sha256}</code></p><p>Attempt evidence <code>{result.attempt_evidence_sha256}</code></p>
      </details>
    </>}
    <p>Metadata only. No independent runtime or media duration verification, legacy transcript insertion, production conversion or publishing authorization.</p>
  </section>;
}
