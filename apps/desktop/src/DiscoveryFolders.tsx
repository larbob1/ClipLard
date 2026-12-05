import {useEffect,useRef,useState,type FormEvent} from "react";
import {readBackendStatus,readDiscoveryFolders,readDiscoveryFolder,saveDiscoveryFolder,readDiscoveryHistory,scanDiscoveryFolder,type DiscoveryRun,
  type BackendStatus,type DiscoveryFolderPage,type DiscoveryFolder,type DiscoveryFolderSave} from "./backend";

function FolderForm({campaign,detail,busy,onSave,onCancel}:{
  campaign:string;detail:DiscoveryFolder|null;busy:boolean;onSave:(p:DiscoveryFolderSave)=>void;onCancel:()=>void;
}){
  const [folder,setFolder]=useState(detail?.folder??"");
  const [include,setInclude]=useState(detail?.include.join("\n")??"");
  const [exclude,setExclude]=useState(detail?.exclude.join("\n")??"");
  const [confirmed,setConfirmed]=useState(false);
  const split=(s:string)=>s.split("\n").map(x=>x.trim()).filter(Boolean);
  function submit(e:FormEvent){
    e.preventDefault();
    if(!confirmed||busy)return;
    const filters={include:split(include),exclude:split(exclude)};
    if(detail)onSave({action:"edit",campaign_id:campaign,id:detail.id,revision:detail.revision,confirmed:true,...filters});
    else onSave({action:"add",campaign_id:campaign,folder,confirmed:true,...filters});
  }
  return <form className="campaign campaign-editor" onSubmit={submit}>
    <h3>{detail?"Edit keyword filters":"Register local folder"}</h3>
    <label>Absolute folder path<input required maxLength={4096} value={folder} disabled={busy||!!detail} onChange={e=>{setFolder(e.target.value);setConfirmed(false);}}/></label>
    <label>Include keywords (one per line)<textarea rows={4} maxLength={5000} value={include} disabled={busy} onChange={e=>{setInclude(e.target.value);setConfirmed(false);}}/></label>
    <label>Exclude keywords (one per line)<textarea rows={4} maxLength={5000} value={exclude} disabled={busy} onChange={e=>{setExclude(e.target.value);setConfirmed(false);}}/></label>
    <p>Filters match filenames, excluding blocked words first. Registration does not scan or grant reuse rights. New sources start disabled.</p>
    <label className="permission-confirm"><input type="checkbox" checked={confirmed} disabled={busy} onChange={e=>setConfirmed(e.target.checked)}/>I confirm this local folder and filter configuration.</label>
    <div className="toolbar"><button type="submit" disabled={busy||!confirmed||!folder.trim()}>Save folder</button><button type="button" disabled={busy} onClick={onCancel}>Back</button></div>
  </form>;
}

export function DiscoveryFolders({refresh,onChanged}:{refresh:number;onChanged:()=>void}){
  const [campaignPage,setCampaignPage]=useState(0);
  const [campaigns,setCampaigns]=useState<BackendStatus|null>(null);
  const [campaign,setCampaign]=useState("");
  const [page,setPage]=useState(0);
  const [data,setData]=useState<DiscoveryFolderPage|null>(null);
  const [loading,setLoading]=useState(true);
  const [busy,setBusy]=useState(false);
  const [notice,setNotice]=useState("");
  const [detail,setDetail]=useState<DiscoveryFolder|null>(null);
  const [runs,setRuns]=useState<DiscoveryRun[]|null>(null);
  const [confirmScan,setConfirmScan]=useState(false);
  const [editing,setEditing]=useState(false);
  const [adding,setAdding]=useState(false);
  const [revision,setRevision]=useState(0);
  const lock=useRef(false);
  useEffect(()=>{
    let cancelled=false;
    readBackendStatus(campaignPage).then(v=>{
      if(cancelled)return;
      setCampaigns(v);
      setCampaign(current=>v.campaigns.some(c=>c.id===current)?current:v.campaigns[0]?.id??"");
    },()=>{if(!cancelled){setCampaigns(null);setCampaign("");}});
    return()=>{cancelled=true;};
  },[campaignPage,refresh]);
  useEffect(()=>{
    let cancelled=false;setLoading(true);setDetail(null);setEditing(false);setAdding(false);setRuns(null);setConfirmScan(false);
    if(!campaign){setData(null);setLoading(false);return;}
    readDiscoveryFolders(campaign,page).then(v=>{if(!cancelled)setData(v);},()=>{if(!cancelled)setData(null);})
      .finally(()=>{if(!cancelled)setLoading(false);});
    return()=>{cancelled=true;};
  },[campaign,page,revision,refresh]);
  async function open(id:string){
    if(lock.current||loading)return;
    lock.current=true;setBusy(true);setNotice("");
    try{const folder=await readDiscoveryFolder(campaign,id);setDetail(folder);setRuns(await readDiscoveryHistory(folder));}
    catch{setNotice("Folder details unavailable. Refresh and try again.");}
    finally{setBusy(false);lock.current=false;}
  }
  async function save(payload:DiscoveryFolderSave){
    if(lock.current||loading)return;
    lock.current=true;setBusy(true);setNotice("");
    try{await saveDiscoveryFolder(payload);setNotice("Folder configuration saved. No scan started.");}
    catch{setNotice("Change not confirmed. Refresh before retrying; filter edits require a disabled source without active discovery jobs.");}
    finally{setLoading(true);setDetail(null);setAdding(false);setEditing(false);setRevision(n=>n+1);onChanged();setBusy(false);lock.current=false;}
  }
  async function runScan(){
    if(!detail||!confirmScan||lock.current||loading)return;
    lock.current=true;setBusy(true);setConfirmScan(false);setNotice("");
    try{
      const result=await scanDiscoveryFolder(detail);
      setNotice(result.deferred?"Scan deferred: "+result.reasons.join(", "):
        result.run?.outcome==="completed"?"Scan completed; "+result.run.matched+" matching files registered or refreshed.":
        "Scan failed; new metadata rolled back. "+result.reasons.join(", "));
      setRuns(await readDiscoveryHistory(detail));
      // Keep detail open for inspection; global refresh is explicit.
    }catch{setNotice("Scan result not confirmed. Refresh history before retrying.");}
    finally{setBusy(false);lock.current=false;}
  }
  const blocked=busy||loading||adding||editing||!!detail;
  return <section className="panel">
    <h2>Local discovery folders</h2>
    <p role="status">{notice}</p>
    {campaigns?<div className="toolbar task-filters">
      <label>Campaign<select value={campaign} disabled={blocked} onChange={e=>{setLoading(true);setPage(0);setCampaign(e.target.value);}}>
        {campaigns.campaigns.map(c=><option key={c.id} value={c.id}>{c.name}</option>)}</select></label>
      <button disabled={blocked||campaigns.page===0} onClick={()=>{setPage(0);setCampaignPage(campaigns.page-1);}}>Previous campaigns</button>
      <button disabled={blocked||campaigns.page>=40000||(campaigns.page+1)*25>=campaigns.campaign_count} onClick={()=>{setPage(0);setCampaignPage(campaigns.page+1);}}>Next campaigns</button>
    </div>:<p>Campaigns unavailable.</p>}
    {campaign&&<button disabled={blocked} onClick={()=>setAdding(true)}>Register folder</button>}
    {(adding||editing)&&<FolderForm key={detail?.id??"new"} campaign={campaign} detail={editing?detail:null} busy={busy||loading} onSave={p=>void save(p)} onCancel={()=>{setAdding(false);setEditing(false);setDetail(null);}}/>}
    {detail&&!editing&&<div className="campaign">
      <h3>Registered folder</h3><p className="transcript-excerpt">{detail.folder}</p>
      <p>Include: {detail.include.join(", ")||"All supported video names"}</p><p>Exclude: {detail.exclude.join(", ")||"None"}</p>
      <p>{detail.enabled?"Enabled":"Disabled"} · enabling permits future configured discovery jobs, not immediate execution.</p>
      <div className="toolbar"><button disabled={busy||loading||detail.enabled} onClick={()=>setEditing(true)}>Edit filters</button>
        <button disabled={busy||loading} onClick={()=>{if(window.confirm((detail.enabled?"Disable":"Enable")+" this registered discovery folder?"))void save({action:"state",campaign_id:campaign,id:detail.id,revision:detail.revision,enabled:!detail.enabled,confirmed:true});}}>{detail.enabled?"Disable":"Enable"}</button>
        <button disabled={busy||loading||!detail.enabled||data?.campaign_paused!==false||confirmScan} onClick={()=>setConfirmScan(true)}>Scan folder</button>
        <button disabled={busy} onClick={()=>{setDetail(null);setRuns(null);setConfirmScan(false);}}>Close</button></div>
      {confirmScan&&<div className="campaign"><p>Scan this registered folder for supported video metadata? Limit: 5,000 entries and a cooperative five-second budget. No processing permission is granted.</p>
        <div className="toolbar"><button disabled={busy||loading} onClick={()=>void runScan()}>Confirm scan</button>
          <button disabled={busy} onClick={()=>setConfirmScan(false)}>Back</button></div></div>}
      <h3>Recent scan history</h3>
      {runs===null?<p role="status">History unavailable.</p>:runs.length===0?<p>No recorded scans.</p>:
        <div className="table-wrap" tabIndex={0} role="region" aria-label="Recent discovery scan history (scrollable)"><table><caption>Recent discovery scan history</caption><thead><tr><th scope="col">Started</th><th scope="col">Outcome</th><th scope="col">Matched</th></tr></thead><tbody>
          {runs.map(run=><tr key={run.id}><td>{new Date(run.started_at*1000).toLocaleString()}</td><td>{run.outcome}</td><td>{run.matched}</td></tr>)}
        </tbody></table></div>}
    </div>}
    {loading?<p role="status">Loading folders…</p>:data?<>
      <p>{data.total} registered folders · Campaign {data.campaign_paused?"paused":"resumed"}</p>
      <div className="toolbar"><button disabled={blocked||data.page===0} onClick={()=>{setLoading(true);setPage(data.page-1);}}>Previous</button><button disabled={blocked||data.page>=40000||(data.page+1)*25>=data.total} onClick={()=>{setLoading(true);setPage(data.page+1);}}>Next</button></div>
      <div className="table-wrap" tabIndex={0} role="region" aria-label="Registered discovery folders (scrollable)"><table><caption>Registered discovery folders</caption><thead><tr><th scope="col">Folder</th><th scope="col">State</th><th scope="col">Action</th></tr></thead><tbody>
        {data.items.map(item=><tr key={item.id}><td>{item.name}</td><td>{item.enabled?"Enabled":"Disabled"}</td><td><button disabled={blocked} onClick={()=>void open(item.id)}>Details</button></td></tr>)}
      </tbody></table></div>{data.items.length===0&&<p role="status">No registered folders.</p>}
    </>:<p>Select a campaign or refresh.</p>}
    <p>Manual scans require an enabled folder, resumed campaign and available resources. History is limited to the latest 100 runs. Refresh the dashboard to update global counts.</p>
  </section>;
}
