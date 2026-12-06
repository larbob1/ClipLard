import {useEffect,useId,useState} from "react";
import {AdvisoryCaptionRevisionSavePanel} from "./AdvisoryCaptionRevisionSavePanel";
import {readAdvisoryCaptionPage,previewAdvisoryCaptionCorrections} from "./backend";
import {formatTimelineTime as formatTime} from "./highlightTimeline";
import {updateAdvisoryCaptionPatch,validAdvisoryCaptionReplacementText,advisoryCaptionPageSize,
  type AdvisoryDraftReplay,type AdvisoryCaptionReplacement,type AdvisoryCaptionTextPage} from "./longHighlightContract";

type Query={page:number;base:string|null;revision:string|null;patches:AdvisoryCaptionReplacement[]};
type Outcome={replay:AdvisoryDraftReplay;query:Query;page:AdvisoryCaptionTextPage|null};
type Edit={index:number;text:string};

/** Mounted only after exact replay. Text is requested explicitly and lives
 * only in component memory. The request object fences asynchronous responses. */
export function AdvisoryCaptionTextPanel({replay}:{replay:AdvisoryDraftReplay}){
  const heading=useId(),guidance=useId();
  const [query,setQuery]=useState<Query|null>(null);
  const [outcome,setOutcome]=useState<Outcome|null>(null);
  const [edit,setEdit]=useState<Edit|null>(null);
  const [error,setError]=useState(false);
  useEffect(()=>{
    if(!query)return;
    let cancelled=false;
    const finish=(page:AdvisoryCaptionTextPage|null)=>{
      if(!cancelled)setOutcome({replay,query,page});
    };
    const request=query.patches.length===0?
      readAdvisoryCaptionPage(replay,query.page,query.base,query.revision):
      query.base===null?Promise.reject(Error("Invalid caption base")):
      previewAdvisoryCaptionCorrections(replay,query.page,query.base,query.patches,query.revision);
    request.then(finish,()=>finish(null));
    return ()=>{cancelled=true;};
  },[replay,query]);
  const visible=outcome?.query===query&&outcome?.replay===replay?outcome:null;
  const page=visible?.page??null;
  function request(next:Query|null){
    setEdit(null);setError(false);setOutcome(null);setQuery(next);
  }
  function navigate(target:number){
    if(!page||!query||edit)return;
    request({page:target,base:page.base_sha256,revision:page.revision_sha256,patches:query.patches});
  }
  function change(index:number,text:string|null){
    if(!page||!query)return;
    try{
      const patches=updateAdvisoryCaptionPatch(page,query.patches,index,text);
      request({page:page.page,base:page.base_sha256,revision:null,patches});
    }catch{setError(true);}
  }
  const reset=()=>request({page:0,base:page?.base_sha256??query?.base??null,revision:null,patches:[]});
  return <section className="panel" aria-labelledby={heading}>
    <h5 id={heading}>Transient caption corrections</h5>
    <p id={guidance}>Private advisory text only. Preview corrections without changing timing or the saved draft. Closing this editor discards unsaved corrections. Saving requires a separate explicit confirmation. Leaving does not cancel a requested save or delete saved revisions. No export.</p>
    {query===null?<button type="button" onClick={()=>request({page:0,base:null,revision:null,patches:[]})}>Load caption text</button>:<>
      <div className="toolbar">
        <button type="button" onClick={()=>request(null)}>Close and discard caption text</button>
        <button type="button" disabled={!visible} onClick={reset}>Discard all corrections and reload first page</button>
      </div>
      {!visible?<p role="status">Checking current eligibility and caption fingerprints…</p>:!page?
        <p role="alert">Caption preview unavailable. Text is hidden. The source, caption evidence or replacement may no longer be valid. Discard and reload the original, or close the editor.</p>:<>
        <p role="status">{page.total} cues · {page.changed_count} previewed corrections · Page {page.page+1} of {Math.max(1,Math.ceil(page.total/advisoryCaptionPageSize))}. Current eligibility checked at preview time.</p>
        <div className="toolbar">
          <button type="button" disabled={page.page===0||edit!==null} onClick={()=>navigate(page.page-1)}>Previous caption page</button>
          <button type="button" disabled={(page.page+1)*advisoryCaptionPageSize>=page.total||edit!==null} onClick={()=>navigate(page.page+1)}>Next caption page</button>
        </div>
        {page.total===0?<p>No complete caption cues to correct.</p>:<div className="campaign-list">
          {page.cues.map(cue=><div className="campaign" key={cue.index}>
            <h6>Cue {cue.index+1} · {cue.manually_changed?"Corrected preview":"Original"}</h6>
            <p>Clip: {formatTime(cue.start_ms)} – {formatTime(cue.end_ms)} · Source: {formatTime(cue.source_start_ms)} – {formatTime(cue.source_end_ms)}</p>
            <p className="transcript-excerpt" dir="auto">{cue.text}</p>
            {edit?.index===cue.index?<form className="campaign-editor" onSubmit={e=>{
              e.preventDefault();if(validAdvisoryCaptionReplacementText(edit.text)&&edit.text!==cue.text)change(cue.index,edit.text);
            }}>
              <label>Replacement text for cue {cue.index+1}
                <textarea rows={3} maxLength={1000} dir="auto" autoComplete="off" spellCheck={false}
                  aria-describedby={guidance} aria-invalid={!validAdvisoryCaptionReplacementText(edit.text)}
                  value={edit.text} onChange={e=>{setEdit({index:cue.index,text:e.target.value});setError(false);}}/>
              </label>
              <p>Plain text, 1–500 Unicode characters. No line breaks, markup or extra whitespace. To restore the original use Reset cue.</p>
              <div className="toolbar">
                <button type="submit" disabled={!validAdvisoryCaptionReplacementText(edit.text)||edit.text===cue.text}>Preview correction</button>
                <button type="button" onClick={()=>{setEdit(null);setError(false);}}>Cancel edit</button>
              </div>
            </form>:<div className="toolbar">
              <button type="button" disabled={edit!==null} onClick={()=>{setEdit({index:cue.index,text:cue.text});setError(false);}}>Edit cue {cue.index+1}</button>
              {cue.manually_changed&&<button type="button" disabled={edit!==null} onClick={()=>change(cue.index,null)}>Reset cue {cue.index+1}</button>}
            </div>}
          </div>)}
        </div>}
        {error&&<p role="alert">Correction not submitted. The text or total request exceeds the supported limits, or the selected cue no longer matches.</p>}
        {query&&edit===null&&page.changed_count>0&&<AdvisoryCaptionRevisionSavePanel key={page.revision_sha256+":"+page.page} replay={replay} preview={page} replacements={query.patches}/>}
        <details><summary>Verified preview fingerprints</summary><dl>
          <dt>Original base</dt><dd><code>{page.base_sha256}</code></dd>
          <dt>Transient revision</dt><dd><code>{page.revision_sha256}</code></dd>
          <dt>In-memory subtitle size</dt><dd>{page.srt_bytes} bytes</dd>
          <dt>In-memory subtitle digest</dt><dd><code>{page.srt_sha256??"No cues"}</code></dd>
        </dl></details>
      </>}
    </>}
  </section>;
}
