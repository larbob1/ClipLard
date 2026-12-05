import {useEffect,useRef,useState,useId} from "react";
import {readResources,saveResources,resourceModes,resourceRanges,validResourceSettings,type ResourceSettings,type ResourceSnapshot} from "./backend";

const modes={eco:"Eco — low CPU activity, one worker",balanced:"Balanced — moderate resource limits",
  performance:"Performance — no CPU utilization gate",idle_only:"Idle only — confirmed idle required",gaming:"Gaming — block new local jobs"};
const reasons:Record<string,string>={
  worker_limit:"All available worker slots are occupied.",gaming:"Gaming policy blocks new jobs.",
  idle_not_confirmed:"Idle status has not been confirmed.",disk_unknown:"Free disk space is unknown.",disk_low:"Free disk space is below your minimum.",
  ram_unknown:"Available RAM is unknown.",ram_low:"Available RAM is below your minimum.",cpu_unknown:"CPU utilization is unknown.",
  cpu_busy:"CPU utilization is above the mode limit.",gpu_unknown:"GPU utilization is unknown.",gpu_busy:"GPU utilization is above your threshold.",
  vram_unknown:"Available GPU memory is unknown.",vram_low:"Available GPU memory is below the configured minimum.",temperature_unknown:"GPU temperature is unknown.",temperature_high:"GPU temperature is above the requested limit."
};
const fields=[["max_local_jobs","Maximum local workers"],["min_free_disk_gb","Minimum free disk (GiB)"],
  ["min_free_ram_gb","Minimum free RAM (GiB)"],["gpu_busy_percent","GPU busy threshold (%)"],["min_free_vram_gb","Minimum free VRAM (GiB)"]] as const;
const gib=(v:number|null)=>v===null?"Unknown":(v/1073741824).toFixed(2)+" GiB";
const pct=(v:number|null)=>v===null?"Unknown":v.toFixed(1)+"%";
export function ResourceSettingsPanel(){
  const [data,setData]=useState<ResourceSnapshot|null>(null);
  const [draft,setDraft]=useState<ResourceSettings|null>(null);
  const [busy,setBusy]=useState(true);
  const [notice,setNotice]=useState("");
  const [refresh,setRefresh]=useState(0);
  const lock=useRef(false);
  const hintId=useId();
  useEffect(()=>{
    let ignore=false;lock.current=true;setBusy(true);
    readResources().then(v=>{if(!ignore){setData(v);setDraft({...v.settings});}},()=>{
      if(!ignore){setData(null);setDraft(null);setNotice("Resource status unavailable. Refresh to retry.");}
    }).finally(()=>{if(!ignore){lock.current=false;setBusy(false);}});
    return()=>{ignore=true;};
  },[refresh]);
  const dirty=!!data&&!!draft&&Object.keys(draft).some(k=>draft[k as keyof ResourceSettings]!==data.settings[k as keyof ResourceSettings]);
  async function save(){
    if(lock.current||!data||!draft||!validResourceSettings(draft))return;
    lock.current=true;setBusy(true);setNotice("");
    try{await saveResources(draft,data.revision);setNotice("Saved. Refreshing current admission status.");}
    catch{setNotice("Save could not be confirmed. Check refreshed settings before retrying.");}
    finally{setRefresh(n=>n+1);}
  }
  return <><section className="panel"><h2>Local processing preferences</h2>
    <p>Changes affect future job admission. Running work is not stopped. GPU memory has a configurable admission floor; GPU telemetry requires separately configured trusted tooling. This page does not infer gaming or idle activity.</p>
    <p role="status">{notice}</p>
    <div className="toolbar"><button disabled={busy||dirty} onClick={()=>{setNotice("");setBusy(true);setRefresh(n=>n+1);}}>Refresh settings and resources</button>
      {dirty&&<button disabled={busy} onClick={()=>data&&setDraft({...data.settings})}>Discard unsaved changes</button>}</div>
    {!draft?<p role="status">{busy?"Loading preferences…":"Preferences unavailable."}</p>:<form className="campaign-editor" aria-busy={busy} onSubmit={e=>{e.preventDefault();void save();}}>
      <label>Resource mode<select disabled={busy} value={draft.resource_mode} onChange={e=>setDraft({...draft,resource_mode:e.target.value as ResourceSettings["resource_mode"]})}>
        {resourceModes.map(m=><option key={m} value={m}>{modes[m]}</option>)}</select></label>
      {fields.map(([key,label])=><label key={key}>{label}<input type="number" required step={1} min={resourceRanges[key][0]} max={resourceRanges[key][1]}
        aria-invalid={!Number.isInteger(draft[key])||draft[key]<resourceRanges[key][0]||draft[key]>resourceRanges[key][1]} aria-describedby={hintId}
        disabled={busy} value={Number.isFinite(draft[key])?draft[key]:""} onChange={e=>setDraft({...draft,[key]:e.target.valueAsNumber})}/></label>)}
      <label className="permission-confirm"><input type="checkbox" checked={draft.pause_while_gaming} disabled={busy} onChange={e=>setDraft({...draft,pause_while_gaming:e.target.checked})}/>Pause new work when gaming is reported</label>
      <p id={hintId}>{!validResourceSettings(draft)?"Enter whole numbers within the displayed minimum and maximum values.":!dirty?"No unsaved changes.":"Preferences are ready to save."}</p>
      <div className="toolbar"><button type="submit" disabled={busy||!dirty||!validResourceSettings(draft)}>Save preferences</button></div>
    </form>}
  </section><section className="panel"><h2>Current resource snapshot</h2>
    <p>Point-in-time measurements using saved settings, not unsaved form values.</p>
    {busy?<p role="status">Refreshing resources…</p>:data?<><dl>
      <dt>Free disk</dt><dd>{gib(data.measurements.free_disk_bytes)}</dd>
      <dt>Available RAM</dt><dd>{gib(data.measurements.free_ram_bytes)}</dd>
      <dt>CPU load</dt><dd>{pct(data.measurements.cpu_percent)}</dd>
      <dt>GPU load</dt><dd>{pct(data.measurements.gpu_percent)}</dd>
      <dt>Free VRAM</dt><dd>{gib(data.measurements.gpu_free_vram_bytes)}</dd>
      <dt>GPU temperature</dt><dd>{data.measurements.gpu_temperature_c===null?"Unknown":data.measurements.gpu_temperature_c.toFixed(1)+" °C"}</dd>
      <dt>Active reservations</dt><dd>{data.running}</dd>
    </dl>{(["cpu","gpu"] as const).map(k=>{const a=k==="cpu"?data.cpu_admission:data.gpu_admission;return <div className="campaign" key={k}><h3>{k.toUpperCase()} — {a.allowed?"Eligible for admission":"Deferred"}</h3>
      <p>Effective worker limit: {a.worker_limit}</p>{a.reasons.length>0&&<ul>{a.reasons.map(r=><li key={r}>{reasons[r]??"Unknown reason"}</li>)}</ul>}</div>;})}</>:<p role="status">Resource snapshot unavailable.</p>}
  </section></>;
}
