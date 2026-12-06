import {useEffect,useId,useState} from "react";
import {LongClipLineagePanel} from "./LongClipLineagePanel";
import {readLongProposalPreflight} from "./backend";
import {formatTimelineTime} from "./highlightTimeline";
import {type LongHighlightReview,type LongHighlightSettings,type LongProposalPreflight,type ProposalBlocker} from "./longHighlightContract";

const descriptions:Record<ProposalBlocker,string>={
  simulated_run:"Simulated run cannot enter production.",
  attempt_evidence_incomplete:"Complete recorded attempt evidence is missing.",
  legacy_transcript_duration_exceeded:"Recording exceeds the ten-minute legacy transcript limit.",
  runtime_not_verified:"Native inference runtime has not been verified.",
  media_duration_not_verified:"Actual media duration has not been verified.",
  production_lineage_adapter_missing:"Production lineage adapter is not available."
};
type Outcome={review:LongHighlightReview;proposalSha256:string;result:LongProposalPreflight|null};

/** Mounted only after explicit selection in the exact advisory review. */
export function LongProposalPreflightPanel({review,settings,proposalSha256,configSha256}:{review:LongHighlightReview;settings:LongHighlightSettings;proposalSha256:string;configSha256:string}){
  const heading=useId();
  const [outcome,setOutcome]=useState<Outcome|null>(null);
  const [lineageSelection,setLineageSelection]=useState<LongProposalPreflight|null>(null);
  useEffect(()=>{
    let cancelled=false;
    readLongProposalPreflight(review,settings,proposalSha256).then(
      result=>{if(!cancelled)setOutcome({review,proposalSha256,result});},
      ()=>{if(!cancelled)setOutcome({review,proposalSha256,result:null});});
    return ()=>{cancelled=true;};
  },[review,settings,proposalSha256]);
  const visible=outcome?.review===review&&outcome?.proposalSha256===proposalSha256?outcome:null;
  const result=visible?.result;
  return <section className="panel" aria-labelledby={heading}>
    <h3 id={heading}>Proposal production preflight</h3>
    {!visible?<p role="status">Rechecking the exact proposal and local source eligibility…</p>:!result?<p role="status">Preflight unavailable or review changed. Generate a fresh highlight review and inspect the proposal again.</p>:<>
      <p role="status">Production conversion blocked.</p>
      <p>Selected range: {formatTimelineTime(result.proposal.start_ms)} – {formatTimelineTime(result.proposal.end_ms)}.</p>
      <p>Exact review matched. Local source eligibility and journal payload checks passed at inspection. Proposal range is compatible.</p>
      <h4>Remaining requirements</h4>
      <ul>{result.blockers.map(blocker=><li key={blocker}>{descriptions[blocker]}</li>)}</ul>
      <button type="button" aria-expanded={lineageSelection===result} onClick={()=>setLineageSelection(lineageSelection===result?null:result)}>{lineageSelection===result?"Close lineage":"Inspect clip lineage"}</button>
      {lineageSelection===result&&<LongClipLineagePanel key={result.review_sha256+":"+proposalSha256+":"+configSha256} review={review} settings={settings} proposalSha256={proposalSha256} configSha256={configSha256}/>}
      <details><summary>Checked proposal fingerprints</summary><p>Proposal <code>{result.proposal.proposal_sha256}</code></p><p>Review <code>{result.review_sha256}</code></p><p>Journal <code>{result.journal_sha256}</code></p></details>
    </>}
    <p>Read-only point-in-time review, not continuing permission, verified inference, candidate creation or publication authorization.</p>
  </section>;
}
