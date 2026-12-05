import { useState, useId, type FormEvent } from "react";
import type { CampaignDetail, CampaignSave } from "./backend";

export type EditorSpec = {action:"create"} | {action:"edit"|"duplicate"; detail:CampaignDetail};

export function CampaignEditor({spec,busy,onSave,onCancel}: {
  spec:EditorSpec; busy:boolean; onSave:(request:CampaignSave)=>void; onCancel:()=>void;
}) {
  const detail=spec.action==="create" ? null : spec.detail;
  const [name,setName]=useState(spec.action==="duplicate" ? Array.from(detail!.name+" copy").slice(0,100).join("") : detail?.name ?? "");
  const [topic,setTopic]=useState(detail?.topic ?? "");
  const [mode,setMode]=useState<CampaignDetail["automation_mode"]>(detail?.automation_mode ?? "manual");
  const [limit,setLimit]=useState(String(detail?.daily_post_limit ?? 1));
  const [interval,setInterval]=useState(String(detail?.discovery_interval_minutes ?? 60));
  const hintId=useId();
  const nameInvalid=!name.trim();
  const intervalInvalid=spec.action==="edit"&&(!interval.trim()||!Number.isInteger(Number(interval))||Number(interval)<5||Number(interval)>1440);
  const limitInvalid=spec.action==="edit"&&(!limit.trim()||!Number.isInteger(Number(limit))||Number(limit)<1||Number(limit)>20);
  const valid=!nameInvalid&&!intervalInvalid&&!limitInvalid;
  function submit(event:FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy || !valid) return;
    if (spec.action==="create") onSave({action:"create",name,topic});
    else if (spec.action==="duplicate") onSave({action:"duplicate",id:spec.detail.id,revision:spec.detail.revision,name});
    else onSave({action:"edit",id:spec.detail.id,revision:spec.detail.revision,name,topic,
      automation_mode:mode,daily_post_limit:Number(limit),discovery_interval_minutes:Number(interval)});
  }
  return <form className="campaign campaign-editor" aria-busy={busy} onSubmit={submit}>
    <h3>{spec.action==="create" ? "New campaign" : spec.action==="duplicate" ? "Duplicate campaign" : "Edit campaign"}</h3>
    <label>Name<input required maxLength={100} aria-invalid={nameInvalid} aria-describedby={hintId} value={name} onChange={e=>setName(e.target.value)} disabled={busy}/></label>
    {spec.action!=="duplicate" && <label>Topic<input maxLength={500} value={topic} onChange={e=>setTopic(e.target.value)} disabled={busy}/></label>}
    {spec.action==="edit" && <>
      <label>Automation mode<select value={mode} onChange={e=>setMode(e.target.value as CampaignDetail["automation_mode"])} disabled={busy}>
        <option value="manual">Manual</option><option value="semi_automatic">Semi-automatic</option><option value="autonomous">Autonomous (local only)</option>
      </select></label>
      <label>Discovery interval (minutes)<input type="number" required min={5} max={1440} step={1} aria-invalid={intervalInvalid} aria-describedby={hintId} value={interval} onChange={e=>setInterval(e.target.value)} disabled={busy}/></label>
      <label>Future daily publication limit (inactive)<input type="number" required min={1} max={20} step={1} aria-invalid={limitInvalid} aria-describedby={hintId} value={limit} onChange={e=>setLimit(e.target.value)} disabled={busy}/></label>
      {mode!==detail?.automation_mode && <p>Changing automation mode pauses this campaign. Resume separately when ready.</p>}
    </>}
    {spec.action!=="edit" && <p>New campaigns start manual and paused. Copies do not include source permissions, media tasks, workflow policies or account connections.</p>}
    <p id={hintId}>{nameInvalid?"Enter a nonblank campaign name.":intervalInvalid?"Discovery interval must be a whole number from 5 to 1440.":limitInvalid?"Publication limit must be a whole number from 1 to 20.":"Campaign fields are ready for review."}</p>
    <div className="toolbar"><button type="submit" disabled={busy || !valid}>Save campaign</button>
      <button type="button" onClick={onCancel} disabled={busy}>Cancel</button></div>
  </form>;
}
