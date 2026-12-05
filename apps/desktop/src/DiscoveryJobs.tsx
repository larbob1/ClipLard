import {useInlineFocus} from "./useInlineFocus";
import {useEffect,useRef,useState} from "react";
import {readDiscoveryJobs,cancelDiscoveryJob,jobStates,type DiscoveryJobState,type DiscoveryJobPage,type DiscoveryJob,type DiscoveryReadiness} from "./backend";

const labels:Record<DiscoveryReadiness,string>={
  lease_active:"Lease active",lease_expired:"Lease expired — awaiting recovery",policy_blocked:"Blocked by source/campaign policy",
  attempt_limit:"Attempt limit reached",waiting:"Retry delay / not yet available",
  eligible_to_claim:"Eligible by time and policy",terminal:"Finished",
};
const when=(seconds:number)=>new Date(seconds*1000).toLocaleString();

export function DiscoveryJobs({refresh,onChanged}:{refresh:number;onChanged:()=>void}){
  const [search,setSearch]=useState("");
  const [query,setQuery]=useState("");
  const [state,setState]=useState<DiscoveryJobState|"all">("all");
  const [page,setPage]=useState(0);
  const [data,setData]=useState<DiscoveryJobPage|null>(null);
  const [loading,setLoading]=useState(true);
  const [busy,setBusy]=useState(false);
  const [notice,setNotice]=useState("");
  const [selected,setSelected]=useState<DiscoveryJob|null>(null);
  const [revision,setRevision]=useState(0);
  const lock=useRef(false);
  const reviewFocus=useInlineFocus(selected!==null);
  useEffect(()=>{
    let cancelled=false;
    setLoading(true);setSelected(null);
    readDiscoveryJobs(page,state,query).then(v=>{if(!cancelled)setData(v);},()=>{if(!cancelled)setData(null);})
      .finally(()=>{if(!cancelled)setLoading(false);});
    return()=>{cancelled=true;};
  },[page,state,query,revision,refresh]);
  async function cancel(){
    if(!selected||loading||lock.current)return;
    const job=selected;
    lock.current=true;setBusy(true);setNotice("");setSelected(null);
    try{await cancelDiscoveryJob(job);setNotice("Queued discovery job cancelled. Existing metadata preserved.");}
    catch{setNotice("Cancellation not confirmed. Review refreshed state before retrying.");}
    finally{setLoading(true);setRevision(n=>n+1);onChanged();lock.current=false;setBusy(false);}
  }
  const blocked=loading||busy;
  return <section className="panel">
    <h2 ref={reviewFocus.fallback} tabIndex={-1}>Discovery queue and recovery status</h2>
    <form className="toolbar task-filters" onSubmit={e=>{e.preventDefault();setSelected(null);setLoading(true);setPage(0);setQuery(search);setRevision(n=>n+1);}}>
      <label>Campaign name or ID<input value={search} maxLength={100} disabled={busy} onChange={e=>setSearch(e.target.value)}/></label>
      <label>Job state<select value={state} disabled={busy} onChange={e=>{setSelected(null);setLoading(true);setPage(0);setState(e.target.value as DiscoveryJobState|"all");}}>
        <option value="all">All states</option>{jobStates.map(s=><option key={s} value={s}>{s}</option>)}
      </select></label>
      <button type="submit" disabled={busy}>Search</button>
      <button type="button" disabled={blocked} onClick={()=>{setLoading(true);setRevision(n=>n+1);}}>Refresh jobs</button>
    </form>
    <p role="status">{notice}</p>
    {selected&&<div ref={reviewFocus.region} tabIndex={-1} role="group" aria-label="Discovery job cancellation confirmation" className="inline-review-focus"><div className="campaign"><h3>Cancel this queued job?</h3>
      <p>{selected.campaign_name} · {selected.folder_name}</p>
      <p>Only this queue record is cancelled. Future scheduling may create another job if the source is still enabled and due. No files are deleted.</p>
      <div className="toolbar"><button disabled={blocked} onClick={()=>void cancel()}>Confirm cancellation</button>
        <button disabled={busy} onClick={()=>setSelected(null)}>Back</button></div></div></div>}
    {loading?<p role="status">Loading discovery jobs…</p>:!data?<p role="status">Queue unavailable.</p>:<>
      <p>{data.total} records · Snapshot {when(data.observed_at)} · Page {data.page+1} of {Math.max(1,Math.ceil(data.total/25))}</p>
      <div className="toolbar"><button disabled={blocked||data.page===0} onClick={()=>{setLoading(true);setPage(data.page-1);}}>Previous</button>
        <button disabled={blocked||data.page>=40000||(data.page+1)*25>=data.total} onClick={()=>{setLoading(true);setPage(data.page+1);}}>Next</button></div>
      <div className="table-wrap" tabIndex={0} role="region" aria-label="Discovery job queue (scrollable)"><table><caption>Discovery job queue</caption><thead><tr><th scope="col">Campaign / folder</th><th scope="col">State</th><th scope="col">Readiness / lease</th><th scope="col">Attempts</th><th scope="col">Priority</th><th scope="col">Action</th></tr></thead>
        <tbody>{data.items.map(job=><tr key={job.id}><td>{job.campaign_name}<p>{job.folder_name}</p><details><summary>Job details</summary><code>{job.id}</code><p>Created {when(job.created_at)}</p><p>Available {when(job.available_at)}</p></details></td>
          <td>{job.state}</td><td>{labels[job.readiness]}{job.lease_until!==null&&<p>Expires {when(job.lease_until)}</p>}</td>
          <td>{job.attempts}/{job.max_attempts}</td><td>{job.priority}</td><td>{job.state==="queued"?<button disabled={blocked||!!selected} onClick={e=>{reviewFocus.remember(e.currentTarget);setSelected(job);}}>Cancel</button>:"—"}</td>
        </tr>)}</tbody></table></div>{!data.items.length&&<p role="status">No matching discovery jobs.</p>}
    </>}
    <p>Readiness describes stored policy and timing, not resource admission. An active lease is not proof of a live process. Expired leases are recovered by the existing worker or CLI; viewing this page never changes them.</p>
  </section>;
}
