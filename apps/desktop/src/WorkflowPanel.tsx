import {useEffect,useRef,useState} from "react";
import {readWorkflows,saveWorkflow,validWorkflowPolicy,workflowStages,type WorkflowSnapshot,type WorkflowPolicy,type WorkflowStage} from "./backend";

const names={transcription:"Transcription",highlights:"Highlight selection",render:"Rendering",crop:"Crop generation"};
const previewText={campaign_inactive:"Campaign paused or manual",policy_disabled:"Policy disabled",eligible_to_check:"Enabled; requires eligibility and resource checks"};
export function WorkflowPanel({campaignId,refresh,onChanged}:{campaignId:string;refresh:number;onChanged:()=>void}){
  const [data,setData]=useState<WorkflowSnapshot|null>(null);
  const [stage,setStage]=useState<WorkflowStage>("transcription");
  const [draft,setDraft]=useState<WorkflowPolicy|null>(null);
  const [confirmed,setConfirmed]=useState(false);
  const [busy,setBusy]=useState(true);
  const [request,setRequest]=useState(0);
  const [notice,setNotice]=useState("");
  const lock=useRef(false);
  useEffect(()=>{
    let cancelled=false;lock.current=true;setBusy(true);setConfirmed(false);
    readWorkflows(campaignId).then(v=>{if(!cancelled){setData(v);setDraft({...v.policies[stage].settings});}},
      ()=>{if(!cancelled){setData(null);setDraft(null);setNotice("Workflow settings unavailable. Refresh to retry.");}})
      .finally(()=>{if(!cancelled){lock.current=false;setBusy(false);}});
    return()=>{cancelled=true;};
  },[campaignId,stage,request,refresh]);
  const dirty=!!data&&!!draft&&JSON.stringify(draft)!==JSON.stringify(data.policies[stage].settings);
  const chosen=draft&&"profile" in draft?data?.profiles.find(p=>p.id===draft.profile):undefined;
  function update(values:Partial<WorkflowPolicy>){
    if(!draft||busy)return;
    setDraft({...draft,...values} as WorkflowPolicy);setConfirmed(false);
  }
  async function persist(){
    if(lock.current||!draft||!data||!confirmed||!validWorkflowPolicy(stage,draft))return;
    lock.current=true;setBusy(true);setNotice("");
    try{await saveWorkflow(campaignId,stage,data.policies[stage].revision,draft,confirmed);
      setNotice("Saved. Refreshing recorded policy.");onChanged();}
    catch{setNotice("Save could not be confirmed. Check refreshed policy before retrying.");}
    finally{setRequest(n=>n+1);}
  }
  return <section className="panel"><h2>Workflow settings</h2>
    <p>These policies affect future local automation only. Saving does not run a worker, resume the campaign, approve media or publish. Preview is read-only.</p>
    <p role="status">{notice}</p>
    <div className="toolbar">
      {workflowStages.map(s=><button key={s} disabled={busy||dirty||stage===s} onClick={()=>{setBusy(true);setStage(s);}}>{names[s]}</button>)}
      <button disabled={busy||dirty} onClick={()=>{setBusy(true);setRequest(n=>n+1);}}>Refresh preview</button>
      {dirty&&<button disabled={busy} onClick={()=>{if(data)setDraft({...data.policies[stage].settings});setConfirmed(false);}}>Discard edits</button>}
    </div>
    {!draft?<p role="status">{busy?"Loading…":"Settings unavailable."}</p>:<form className="campaign-editor" aria-busy={busy} onSubmit={e=>{e.preventDefault();void persist();}}>
      <label className="permission-confirm"><input type="checkbox" checked={draft.enabled} disabled={busy} onChange={e=>update({enabled:e.target.checked})}/>Enable {names[stage].toLowerCase()} policy</label>
      {"seconds" in draft&&<>
        <label>Maximum transcription seconds<input type="number" min={1} max={600} required step={1} disabled={busy||!draft.enabled} value={Number.isFinite(draft.seconds)?draft.seconds:""} onChange={e=>update({seconds:e.target.valueAsNumber})}/></label>
        <label>Device<select value={draft.device} disabled={busy||!draft.enabled} onChange={e=>update({device:e.target.value as "cpu"|"cuda"})}><option value="cpu">CPU</option><option value="cuda">CUDA</option></select></label>
      </>}
      {"min_ms" in draft&&<>
        {([["min_ms","Minimum clip duration (ms)"],["target_ms","Target duration (ms)"],["max_ms","Maximum duration (ms)"],["limit","Maximum candidates"]] as const).map(([k,label])=><label key={k}>{label}<input type="number" min={k==="limit"?1:1000} max={k==="limit"?50:120000} step={1} required disabled={busy} value={Number.isFinite(draft[k])?draft[k]:""} onChange={e=>update({[k]:e.target.valueAsNumber})}/></label>)}
        <p>Minimum ≤ target ≤ maximum. Generated candidates still require review.</p>
      </>}
      {"profile" in draft&&<>
        <label>Existing absolute output directory<input value={draft.folder} maxLength={2048} required={draft.enabled} disabled={busy||!draft.enabled} onChange={e=>update({folder:e.target.value})}/></label>
        <label>Render profile<select disabled={busy||!draft.enabled} value={draft.profile} onChange={e=>update({profile:e.target.value,allow_cpu_fallback:false})}>{data?.profiles.map(p=><option key={p.id} value={p.id}>{p.id}</option>)}</select></label>
        {chosen?.dynamic&&<p>Subject tracking profile: explicitly uses an existing verified crop plan; no fixed crop fallback.</p>}
        <label className="permission-confirm"><input type="checkbox" checked={draft.allow_cpu_fallback} disabled={busy||!draft.enabled||!chosen?.gpu} onChange={e=>update({allow_cpu_fallback:e.target.checked})}/>Allow compatible CPU encoder fallback</label>
      </>}
      <label className="permission-confirm"><input type="checkbox" checked={confirmed} disabled={busy||!dirty} onChange={e=>setConfirmed(e.target.checked)}/>Confirm future local policy changes{chosen?.dynamic&&draft.enabled?", including existing crop-plan rendering":""}</label>
      <p>{!validWorkflowPolicy(stage,draft)?"Review the policy ranges and required fields.":!dirty?"No unsaved policy changes.":!confirmed?"Review and check the confirmation above.":"Policy change ready to save."}</p>
      <div className="toolbar"><button type="submit" disabled={busy||!dirty||!confirmed||!validWorkflowPolicy(stage,draft)}>Save policy</button></div>
    </form>}
    {data&&<><h3>Saved workflow preview</h3>
      <p>{data.progress.paused?"Paused":data.progress.automation_mode.replaceAll("_"," ")} · stored records only, no processing or admission guarantee.</p>
      <dl>{([...workflowStages,"crop"] as const).map(s=><div className="count-row" key={s}><dt>{names[s]}</dt><dd>{previewText[data.preview[s]]}</dd></div>)}
        <dt>Production transcripts</dt><dd>{data.progress.production_transcripts}</dd>
        <dt>Highlight runs</dt><dd>{data.progress.highlight_runs}</dd>
        <dt>Pending review</dt><dd>{data.progress.candidates.pending}</dd>
        <dt>Approved candidates</dt><dd>{data.progress.candidates.approved}</dd>
        <dt>Queued transcription</dt><dd>{data.progress.media_tasks.transcribe.queued}</dd>
        <dt>Queued crop</dt><dd>{data.progress.crop_tasks.queued}</dd>
        <dt>Queued render</dt><dd>{data.progress.media_tasks.render.queued}</dd>
        <dt>Exported clips</dt><dd>{data.progress.clips.exported}</dd>
      </dl></>}
  </section>;
}
