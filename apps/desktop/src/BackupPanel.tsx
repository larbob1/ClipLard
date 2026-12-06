import {useRef,useState} from "react";
import {readBackupPreview,type BackupPreview} from "./backend";

const mib=(bytes:number)=>(bytes/1048576).toLocaleString(undefined,{maximumFractionDigits:2})+" MiB";
export function BackupPanel(){
  const [mode,setMode]=useState<"backup"|"restore">("backup");
  const [source,setSource]=useState("");
  const [destination,setDestination]=useState("");
  const [trusted,setTrusted]=useState(false);
  const [result,setResult]=useState<BackupPreview|null>(null);
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState("");
  const lock=useRef(false);
  function clear(){setResult(null);setError("");}
  const valid=destination.length>0&&(mode==="backup"||source.length>0&&trusted);
  async function load(){
    if(lock.current||!valid)return;
    lock.current=true;setBusy(true);clear();
    try{setResult(await readBackupPreview({mode,destination,source:mode==="restore"?source:null,
                                           trusted_source:mode==="restore"&&trusted}));}
    catch{setError("Preview unavailable. Check trusted local paths, database schema and the new destination. No backup or restore was requested.");}
    finally{setBusy(false);lock.current=false;}
  }
  return <section className="panel"><h2>Backup and recovery preview</h2>
    <p>Database records only. Media, exported files, AI model files and credentials are not included. Stop workers before executing a backup or restore.</p>
    <form className="campaign-editor" aria-busy={busy} onSubmit={e=>{e.preventDefault();void load();}}>
      <label>Operation<select value={mode} disabled={busy} onChange={e=>{setMode(e.target.value==="restore"?"restore":"backup");setTrusted(false);setDestination("");clear();}}>
        <option value="backup">Preview backup</option><option value="restore">Preview restoration</option></select></label>
      {mode==="restore"&&<>
        <label>Trusted snapshot absolute path<input value={source} maxLength={4096} disabled={busy} onChange={e=>{setSource(e.target.value);setTrusted(false);clear();}}/></label>
        <label className="check-label"><input type="checkbox" checked={trusted} disabled={busy} onChange={e=>{setTrusted(e.target.checked);clear();}}/> I trust the source of this local backup.</label>
      </>}
      <label>{mode==="backup"?"New snapshot file":"New restore directory"} absolute path
        <input value={destination} maxLength={4096} disabled={busy} onChange={e=>{setDestination(e.target.value);clear();}}/></label>
      <button type="submit" disabled={busy||!valid}>{busy?"Checking…":"Preview only"}</button>
    </form>
    <p role="status" aria-live="polite">{error|| (busy?"Checking backup preview…":"")}</p>
    {result&&<article className="campaign" aria-live="polite">
      <h3>{result.execution_eligible?(result.manifest.observation_audit.status==="complete"?"Preflight checks passed":"Copy eligible — receipt audit incomplete"):"Preflight checks blocked"}</h3>
      <dl><dt>Database schema</dt><dd>{result.manifest.database_schema}</dd>
        <dt>Estimated minimum size</dt><dd>{mib(result.estimated_minimum_bytes)}</dd>
        <dt>Available space</dt><dd>{mib(result.available_bytes)}</dd>
        <dt>Space check</dt><dd>{result.space_check_passed?"Passed":"Insufficient"}</dd>
        <dt>Scheduler</dt><dd>{result.manifest.scheduler_state}</dd>
        <dt>Unpaused campaigns</dt><dd>{result.manifest.unpaused_campaigns}</dd>
        <dt>Recorded receipt audit</dt><dd>{result.manifest.observation_audit.status==="complete"?"Complete":"Incomplete — audit budget reached"}</dd>
        <dt>Receipts checked</dt><dd>{result.manifest.observation_audit.checked_observations}</dd>
        {Object.entries(result.manifest.record_counts).map(([key,value])=><div className="count-row" key={key}><dt>{key.replaceAll("_"," ")}</dt><dd>{value}</dd></div>)}
        {Object.entries(result.manifest.active_records).map(([key,value])=><div className="count-row" key={key}><dt>{key.replaceAll("_"," ")}</dt><dd>{value}</dd></div>)}</dl>
      {result.requires_stopped_worker_review&&<p>Stop and review recorded active workers and scheduler state before execution.</p>}
      {result.requires_paused_campaign_snapshot&&<p>Restore requires a snapshot with all campaigns paused.</p>}
      {result.manifest.observation_audit.status==="budget_exceeded"&&<p>Some historical receipts were not checked. Copying is allowed for recovery, not proof of integrity or permission to process.</p>}
      <p>No destination is reserved and backup authenticity is not verified. Re-run the CLI preview before confirmed execution.</p>
    </article>}
    <p>Actual backup and restore remain CLI-only. A restored database is never automatically activated.</p>
  </section>;
}
