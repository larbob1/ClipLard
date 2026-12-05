import {useEffect,useState} from "react";
import {readActivity,activitySeverities,type ActivitySeverity,type ActivityPage} from "./backend";

export function ActivityPanel(){
  const [severity,setSeverity]=useState<ActivitySeverity>("all");
  const [category,setCategory]=useState("all");
  const [before,setBefore]=useState<number|null>(null);
  const [data,setData]=useState<ActivityPage|null>(null);
  const [categories,setCategories]=useState<string[]>([]);
  const [busy,setBusy]=useState(true);
  const [request,setRequest]=useState(0);
  useEffect(()=>{
    let ignore=false;setBusy(true);setData(null);
    readActivity(severity,category,before).then(v=>{if(!ignore){setData(v);setCategories(v.categories);}},
      ()=>{if(!ignore)setData(null);}).finally(()=>{if(!ignore)setBusy(false);});
    return()=>{ignore=true;};
  },[severity,category,before,request]);
  return <section className="panel"><h2>Recent activity</h2>
    <p>Up to 1,000 local command events; the oldest diagnostic record is replaced when capacity is reached. No raw command arguments, paths or exception details are stored. These are command outcomes, not proof of successful media processing.</p>
    <div className="toolbar"><label>Severity <select value={severity} disabled={busy} onChange={e=>{setSeverity(e.target.value as ActivitySeverity);setBefore(null);}}>
      {activitySeverities.map(s=><option key={s}>{s}</option>)}</select></label>
      <label>Category <select value={category} disabled={busy} onChange={e=>{setCategory(e.target.value);setBefore(null);}}>
        {["all",...categories].map(c=><option key={c}>{c}</option>)}</select></label>
      <button disabled={busy} onClick={()=>{setBefore(null);setRequest(n=>n+1);}}>Refresh newest</button>
      <button disabled={busy||!data||data.next_before===null} onClick={()=>setBefore(data?.next_before??null)}>Older events</button></div>
    {busy?<p role="status">Loading activity…</p>:!data?<p role="status">Activity unavailable. Refresh to retry.</p>:data.items.length===0?<p role="status">No matching activity.</p>:
      <div className="table-wrap" tabIndex={0} role="region" aria-label="Local diagnostic activity (scrollable)"><table><caption>Local diagnostic activity</caption><thead><tr><th scope="col">Time (local)</th><th scope="col">Severity</th><th scope="col">Category</th><th scope="col">Event</th></tr></thead>
        <tbody>{data.items.map(e=><tr key={e.sequence}><td>{new Date(e.timestamp*1000).toLocaleString()}</td><td>{e.severity}</td><td>{e.category}</td><td>{e.event}</td></tr>)}</tbody>
      </table></div>}
    <p>Diagnostic JSON export is available through the local CLI. It never overwrites an existing file.</p>
  </section>;
}
