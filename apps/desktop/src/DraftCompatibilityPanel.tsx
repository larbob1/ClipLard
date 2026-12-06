import {useState,useRef,useId} from "react";
import {readDraftReferences,readDraftCompatibility} from "./backend";
import {selectedCompatibilityOptions,validDraftReviewIdentity,type DraftReviewIdentity,type DraftReferences,type DraftCompatibility,type DraftReviewChoice,type DraftReviewOptions} from "./draftReviewContract";

export function DraftCompatibilityPanel({draft}:{draft:DraftReviewIdentity}){
  const [references,setReferences]=useState<DraftReferences|null>(null);
  const [choice,setChoice]=useState<DraftReviewChoice>("none");
  const [target,setTarget]=useState("");
  const [busy,setBusy]=useState<"references"|"review"|null>(null);
  const [error,setError]=useState("");
  const [review,setReview]=useState<{result:DraftCompatibility;options:DraftReviewOptions}|null>(null);
  const lock=useRef(false),hint=useId();
  const options=selectedCompatibilityOptions(draft,references,choice,target);
  const clearReview=()=>{setReview(null);setError("");};
  function reset(){setReferences(null);setChoice("none");setTarget("");clearReview();}
  async function load(){
    if(lock.current||!validDraftReviewIdentity(draft))return;
    lock.current=true;setBusy("references");reset();
    try{setReferences(await readDraftReferences(draft));}
    catch{setError("Recorded references unavailable or draft identity changed. Reload the draft preview or retry.");}
    finally{lock.current=false;setBusy(null);}
  }
  async function check(){
    if(lock.current||!options)return;
    const selected=options;
    lock.current=true;setBusy("review");clearReview();
    try{setReview({result:await readDraftCompatibility(draft,selected),options:selected});}
    catch{reset();setError("Compatibility review unavailable or stale. Reload references; current approval, account readiness, source and export integrity must pass.");}
    finally{lock.current=false;setBusy(null);}
  }
  return <section className="campaign"><h4>Metadata and subtitle compatibility</h4>
    <p>Compare the immutable mock draft with saved approved metadata and optionally reviewed subtitles. No edits, approval, translation generation, uploads or publication.</p>
    <form className="campaign-editor" aria-busy={busy!==null} onSubmit={e=>{e.preventDefault();void check();}}>
      <button type="button" disabled={busy!==null||!validDraftReviewIdentity(draft)} onClick={()=>void load()}>{busy==="references"?"Loading references…":references?"Refresh recorded references":"Load recorded references"}</button>
      {references&&<>
        <p>Observed {new Date(references.observed_at*1000).toISOString()}. Recorded metadata: {references.metadata===null?"No saved revision":"Revision "+references.metadata.revision+(references.metadata.approved_at===null?" — not approved":" — recorded approval")}. Current eligibility and payload integrity are not established by this lookup.</p>
        <label>Review type<select value={choice} disabled={busy!==null} onChange={e=>{setChoice(e.target.value as DraftReviewChoice);setTarget("");clearReview();}}>
          <option value="none">Select a review type</option><option value="metadata">Metadata only</option><option value="subtitles">Metadata and subtitles</option>
        </select></label>
        {choice==="subtitles"&&<label>Saved subtitle language<select value={target} disabled={busy!==null} onChange={e=>{setTarget(e.target.value);clearReview();}}>
          <option value="">Select a language</option>
          {references.translations.map(t=><option key={t.target_language} value={t.target_language} disabled={t.approved_at===null}>{t.target_language} — revision {t.revision}{t.approved_at===null?" (not approved)":" (recorded approval)"}</option>)}
        </select></label>}
        {references.translations_truncated&&<p>Only the first 25 recorded language heads are shown. Use the exact local CLI review for an omitted language.</p>}
        {choice==="subtitles"&&!references.translations.some(t=>t.approved_at!==null)&&<p>No approved latest subtitle revision is listed.</p>}
      </>}
      <p id={hint}>{options?"Exact recorded references selected. Final local checks are still required.":references?.metadata?.approved_at===null?"The latest metadata revision is not approved.":references?.metadata===null?"No metadata revision is saved.":"Load references and explicitly select an approved review."}</p>
      <button type="submit" disabled={busy!==null||!options} aria-describedby={hint}>{busy==="review"?"Checking…":"Run compatibility review"}</button>
    </form>
    <p role="status">{busy==="references"?"Loading recorded revision identities…":busy==="review"?"Checking exact saved revisions and local provenance…":error||(review?"Compatibility review loaded.":"")}</p>
    {review&&<div><h5>Review summary</h5>
      <p>Metadata revision {review.options.metadata_revision}. Draft ID: <code>{draft.id}</code>. Review SHA-256: <code>{review.result.review_sha256}</code>.</p>
      <div className="table-wrap" role="region" aria-label="Draft metadata comparison (scrollable)" tabIndex={0}><table>
        <caption>Immutable draft compared with approved saved metadata</caption>
        <thead><tr><th scope="col">Field</th><th scope="col">Stored draft</th><th scope="col">Reviewed metadata</th><th scope="col">Comparison</th></tr></thead>
        <tbody><tr><th scope="row">Title</th><td>{draft.metadata.title}</td><td>{review.result.proposed_metadata.title}</td><td>{review.result.title_matches?"Matches":"Different"}</td></tr>
        <tr><th scope="row">Description</th><td>{draft.metadata.description||"Empty"}</td><td>{review.result.proposed_metadata.description||"Empty"}</td><td>{review.result.description_matches?"Matches":"Different"}</td></tr></tbody>
      </table></div>
      <p>{review.result.draft_metadata_matches?"Title and description match.":"The stored draft differs from the reviewed metadata. It has not been changed."}</p>
      <p>Reviewed hashtags (not applied): {review.result.reviewed_hashtags.join(" ")||"None"}</p>
      <p>Metadata origin: {review.result.metadata_origin==="manual"?"Manual":"Extractive fixture"}. Exact cue match: {review.result.extractive_match?"Yes":"No"}. Semantic accuracy not verified.</p>
      {review.result.translation&&<><h5>Subtitle compatibility</h5><dl>
        <dt>Target language</dt><dd>{review.result.translation.target_language}</dd>
        <dt>Revision</dt><dd>{review.result.translation.revision}</dd>
        <dt>Cues</dt><dd>{review.result.translation.cue_count}</dd>
        <dt>Duration</dt><dd>{review.result.translation.duration_ms/1000} seconds</dd>
        <dt>Recorded subtitle payload SHA-256</dt><dd><code>{review.result.translation.subtitle_payload_sha256}</code></dd>
      </dl><p>Subtitle-only review. No translation files written or translated title/description generated.</p></>}
      <p>Local source and export checks passed at review time. Publication permission remains unverified. Live publishing disabled.</p>
    </div>}
  </section>;
}
