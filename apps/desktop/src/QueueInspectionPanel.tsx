import {useEffect,useState} from "react";
import {readQueueInspection} from "./backend";
import {type QueueKind,type QueueDevice,type QueueInspectionPage} from "./queueContract";

const descriptions:Record<string,string>={
  campaign_paused:"Campaign paused",attempt_limit:"Attempt limit reached",
  automatic_campaign_manual:"Automatic task in manual campaign",automatic_policy_disabled:"Automatic policy disabled",
  render_policy_changed:"Rendering policy changed",request_or_policy_invalid:"Invalid request or policy",
  device_mismatch:"Different processing device"
};

export function QueueInspectionPanel({refresh}:{refresh:number}){
  const [campaignId,setCampaignId]=useState("");
  const [kind,setKind]=useState<QueueKind>("all");
  const [device,setDevice]=useState<QueueDevice>("all");
  const [query,setQuery]=useState<{id:string;kind:QueueKind;device:QueueDevice;page:number;revision:number}|null>(null);
  const [result,setResult]=useState<QueueInspectionPage|null>(null);
  const [loading,setLoading]=useState(false);
  const [failed,setFailed]=useState(false);
  useEffect(()=>{
    if(!query)return;
    let cancelled=false;
    setLoading(true);setResult(null);setFailed(false);
    readQueueInspection(query.id,query.page,query.kind,query.device)
      .then(v=>{if(!cancelled)setResult(v);},()=>{if(!cancelled)setFailed(true);})
      .finally(()=>{if(!cancelled)setLoading(false);});
    return ()=>{cancelled=true;};
  },[query,refresh]);
  function navigate(page:number){
    if(query){setLoading(true);setResult(null);setQuery({...query,page});}
  }
  return <section className="panel">
    <h2>Queued task inspection</h2>
    <p>Inspect stored blockers for a campaign. Copy its ID from task history. No files, permissions, resource admission, or worker liveness are verified here.</p>
    <form className="toolbar task-filters" onSubmit={e=>{e.preventDefault();setLoading(true);setResult(null);
      setQuery({id:campaignId,kind,device,page:0,revision:(query?.revision??0)+1});}}>
      <label>Campaign ID<input value={campaignId} maxLength={32} required pattern="[0-9a-f]{32}" onChange={e=>setCampaignId(e.target.value)}/></label>
      <label>Kind<select value={kind} onChange={e=>setKind(e.target.value as QueueKind)}>
        <option value="all">All kinds</option><option value="transcribe">Transcription</option><option value="render">Rendering</option>
      </select></label>
      <label>Compare device<select value={device} onChange={e=>setDevice(e.target.value as QueueDevice)}>
        <option value="all">Both devices</option><option value="cpu">CPU</option><option value="cuda">GPU (CUDA)</option>
      </select></label>
      <button type="submit" disabled={loading||!/^[0-9a-f]{32}$/.test(campaignId)}>Inspect queue</button>
    </form>
    {loading?<p role="status">Inspecting stored tasks…</p>:failed?<p role="status">Queue inspection unavailable. Check the campaign ID and try again.</p>:result&&<>
      <p>{result.total} queued tasks · Page {result.page+1} · Campaign <code>{result.campaign_id}</code> · {result.kind} · {result.device??"both devices"}</p>
      <div className="toolbar"><button disabled={result.page===0} onClick={()=>navigate(result.page-1)}>Previous</button>
        <button disabled={result.page>=40000||(result.page+1)*25>=result.total} onClick={()=>navigate(result.page+1)}>Next</button></div>
      {result.items.length===0?<p role="status">No queued records in this selection.</p>:<div className="table-wrap" role="region" tabIndex={0} aria-label="Queued task inspection (scrollable)">
        <table><caption>Stored queue blockers</caption><thead><tr><th scope="col">Task</th><th scope="col">Kind / device</th><th scope="col">Attempts / priority</th><th scope="col">Recorded status</th></tr></thead>
          <tbody>{result.items.map(item=><tr key={item.id}><td><code>{item.id}</code><p>{item.automatic?"Automatic":"Manual"}</p></td>
            <td>{item.kind} / {item.required_device??"Unknown"}</td><td>{item.attempts}/3 · {item.priority}</td>
            <td>{item.status==="eligible_to_check"?"Eligible to check — not launch approval":<ul>{item.reasons.map(reason=><li key={reason}>{descriptions[reason]}</li>)}</ul>}</td>
          </tr>)}</tbody></table></div>}
    </>}
    <p>Read-only diagnostics. To change a task, use the separate confirmed controls in task history. No automatic recovery or worker launch.</p>
  </section>;
}
