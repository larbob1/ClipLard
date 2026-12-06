import {useEffect,useId,useState} from "react";
import {replayAdvisoryDraft,readAdvisoryCaptionPage,readAdvisoryConversionReview} from "./backend";
import {formatTimelineTime as formatTime} from "./highlightTimeline";
import type {AdvisoryLineageItem,AdvisoryDraftItem,AdvisoryCaptionRevisionItem,
  AdvisoryConversionSelection,AdvisoryConversionReview} from "./longHighlightContract";

export type AdvisoryConversionChoice={kind:"original"}|{kind:"saved_revision";item:AdvisoryCaptionRevisionItem};
type Query={parent:AdvisoryLineageItem;draft:AdvisoryDraftItem;choice:AdvisoryConversionChoice;expected:string|null};
type Outcome={query:Query;result:AdvisoryConversionReview|null};
type Checkpoint={query:Query;digest:string};
const descriptions:Record<string,string>={
  native_runtime_provenance_unverified:"Native inference provenance is not verified.",
  native_media_duration_and_seek_unverified:"Actual media duration and source seek behavior are not verified.",
  production_coordinate_adapter_not_implemented:"Production coordinate adapter is not implemented.",
  production_authorization_not_implemented:"Separate production authorization is not implemented.",
  simulated_run:"The selected run is simulated.",
  incomplete_recorded_attempt_evidence:"Recorded attempt evidence is incomplete.",
  no_complete_caption_cues:"There are no complete caption cues."
};

/** Explicit metadata-only review; original verification reads one private cue
 * page transiently but never displays or retains its text in component state. */
export function AdvisoryConversionReviewPanel({parent,draft,choice,onClose}:{
  parent:AdvisoryLineageItem;draft:AdvisoryDraftItem;choice:AdvisoryConversionChoice;onClose:()=>void}){
  const heading=useId();
  const [query,setQuery]=useState<Query|null>(null);
  const [outcome,setOutcome]=useState<Outcome|null>(null);
  const [checkpoint,setCheckpoint]=useState<Checkpoint|null>(null);
  const sameScope=(q:Query)=>q.parent===parent&&q.draft===draft&&q.choice===choice;
  const active=query&&sameScope(query)?query:null;
  const visible=outcome?.query===active?outcome:null;
  const result=visible?.result??null;
  const prior=checkpoint&&sameScope(checkpoint.query)?checkpoint.digest:null;
  const busy=active!==null&&visible===null;
  useEffect(()=>{
    if(!active)return;
    let cancelled=false;
    async function run(){
      try{
        const replay=await replayAdvisoryDraft(active!.parent,active!.draft);
        if(cancelled)return;
        const selection:AdvisoryConversionSelection=active!.choice.kind==="original"?
          {kind:"original",page:await readAdvisoryCaptionPage(replay,0)}:
          {kind:"saved_revision",item:active!.choice.item};
        if(cancelled)return;
        const reviewed=await readAdvisoryConversionReview(replay,selection,active!.expected);
        if(!cancelled){
          setOutcome({query:active!,result:reviewed});
          setCheckpoint({query:active!,digest:reviewed.review_sha256});
        }
      }catch{
        if(!cancelled)setOutcome({query:active!,result:null});
      }
    }
    void run();
    return ()=>{cancelled=true;};
  },[active]);
  function request(expected:string|null){
    if(busy)return;
    if(expected===null)setCheckpoint(null);
    setOutcome(null);setQuery({parent,draft,choice,expected});
  }
  return <section className="panel" aria-labelledby={heading} aria-busy={busy}>
    <h6 id={heading}>Production conversion prerequisite review</h6>
    <p>Selected draft <code>{draft.draft_sha256}</code>.</p>
    <p>{choice.kind==="original"?"Explicit selection: unchanged original captions. Verification reads one private caption page temporarily without displaying or storing its text.":
      "Explicit selection: one saved caption correction. No unsaved patches or automatic fallback."}</p>
    {choice.kind==="saved_revision"&&<p>Selected record <code>{choice.item.record_sha256}</code> · {choice.item.changed_count} of {choice.item.cue_count} cues corrected.</p>}
    <p>This read-only report reconstructs exact evidence and lists missing prerequisites. It is not production approval, a render token or proof of native runtime verification.</p>
    <div className="toolbar">
      <button type="button" disabled={busy} onClick={()=>request(null)}>{active?"Start a new review":"Review selected captions"}</button>
      {prior&&<button type="button" disabled={busy} onClick={()=>request(prior)}>Recheck exact prior review</button>}
      <button type="button" onClick={onClose}>Close conversion review</button>
    </div>
    {busy&&<p role="status">Rechecking exact draft, caption selection and current eligibility…</p>}
    {visible&&!result&&<p role="alert">Review unavailable or evidence changed. No prior result is displayed. No conversion was attempted. Recheck the exact prior fingerprint or explicitly start a new review.</p>}
    {prior&&<p>Last verified review fingerprint (not current permission): <code>{prior}</code></p>}
    {result&&<>
      <p role="status">{result.expected_review_matched?"Exact prior review matched.":"New review verified."} Production conversion remains unavailable.</p>
      <dl>
        <dt>Original source interval</dt><dd>{formatTime(result.source_start_ms)} – {formatTime(result.source_end_ms)}</dd>
        <dt>Clip-local duration</dt><dd>{formatTime(result.duration_ms)} (starts at zero)</dd>
        <dt>Coordinate preparation</dt><dd>Absolute source seek and trim-relative caption arithmetic checked; native seek unverified.</dd>
        <dt>Recorded source coverage</dt><dd>{formatTime(result.source_audio_ms)} (not verified media duration)</dd>
        <dt>Caption cues</dt><dd>{result.cue_count} · {result.changed_count} saved corrections</dd>
        <dt>In-memory subtitle bytes</dt><dd>{result.srt_bytes}</dd>
        <dt>Recorded attempts</dt><dd>{result.all_completed_windows_have_evidence?"All completed windows have recorded evidence":"Incomplete recorded evidence"}</dd>
      </dl>
      <h6>Outstanding prerequisites</h6>
      <ul>{result.blockers.map(blocker=><li key={blocker}>{descriptions[blocker]??blocker}</li>)}</ul>
      <details><summary>Exact review identities</summary><dl>
        <dt>Review fingerprint</dt><dd><code>{result.review_sha256}</code></dd>
        <dt>Coordinate manifest fingerprint</dt><dd><code>{result.coordinate_manifest_sha256}</code></dd>
        <dt>Database generation</dt><dd><code>{result.generation}</code></dd>
        <dt>Caption base</dt><dd><code>{result.base_sha256}</code></dd>
        <dt>Caption revision</dt><dd><code>{result.revision_sha256}</code></dd>
        <dt>Subtitle digest</dt><dd><code>{result.srt_sha256??"No cues"}</code></dd>
        <dt>Journal fingerprint</dt><dd><code>{result.journal_sha256}</code></dd>
      </dl></details>
      <p>Eligibility was checked at review time only. Generation rotation or changed evidence invalidates exact rechecks. No media playback, candidate creation, export, rendering or publishing is available.</p>
    </>}
  </section>;
}
