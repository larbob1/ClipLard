import {useEffect,useState} from "react";
import {readInspectionHistory,type LibrarySource,type InspectionPage,type InspectionError} from "./backend";

const errors:Record<InspectionError,string>={
  inspection_failed:"Probe failed or timed out",
  source_changed:"Source or permission changed",
  invalid_result:"Invalid probe metadata",
};
const when=(value:number)=>new Date(value*1000).toLocaleString();

export function InspectionHistory({source,onClose}:{source:LibrarySource;onClose:()=>void}){
  const [page,setPage]=useState(0);
  const [revision,setRevision]=useState(0);
  const [result,setResult]=useState<InspectionPage|null>(null);
  const [loading,setLoading]=useState(true);
  useEffect(()=>{
    let cancelled=false;
    setLoading(true);
    readInspectionHistory(source,page).then(v=>{if(!cancelled)setResult(v);},()=>{if(!cancelled)setResult(null);})
      .finally(()=>{if(!cancelled)setLoading(false);});
    return()=>{cancelled=true;};
  },[source,page,revision]);
  return <div className="campaign">
    <h3>Inspection history — {source.filename}</h3>
    <p>{source.campaign_name} · Stored results only. Opening or refreshing this view does not read video bytes, run a probe or grant permission.</p>
    <div className="toolbar">
      <button disabled={loading} onClick={()=>{setLoading(true);setRevision(n=>n+1);}}>Refresh history</button>
      <button onClick={onClose}>Close</button>
    </div>
    {loading?<p role="status">Loading inspection history…</p>:!result?<p role="status">Inspection history unavailable. Refresh or use the local CLI.</p>:<>
      <p>{result.state_counts.completed} completed · {result.state_counts.failed} failed · {result.state_counts.running} running records (not confirmed live).</p>
      <p>{result.total} runs · Page {result.page+1} of {Math.max(1,Math.ceil(result.total/25))}</p>
      <div className="toolbar">
        <button disabled={result.page===0} onClick={()=>{setLoading(true);setPage(result.page-1);}}>Previous</button>
        <button disabled={result.page>=40000||(result.page+1)*25>=result.total} onClick={()=>{setLoading(true);setPage(result.page+1);}}>Next</button>
      </div>
      {result.items.length===0?<p>No recorded inspection runs. New inspections require the authorized local CLI.</p>:
        <div className="table-wrap" tabIndex={0} role="region" aria-label="Stored inspection history (scrollable)"><table><caption>Stored inspection history</caption><thead><tr><th scope="col">Started / finished</th><th scope="col">Recorded state</th><th scope="col">Duration</th><th scope="col">Resolution</th><th scope="col">FPS</th><th scope="col">Audio</th><th scope="col">Diagnostic</th></tr></thead>
        <tbody>{result.items.map(r=><tr key={r.id}>
          <td>{when(r.started_at)}<p>{r.finished_at===null?"Not recorded":when(r.finished_at)}</p></td>
          <td>{r.state==="running"?"Running record (not confirmed live)":r.state}</td>
          <td>{r.duration_seconds===null?"—":r.duration_seconds.toFixed(2)+" s"}</td>
          <td>{r.width===null?"—":r.width+" × "+r.height}</td>
          <td>{r.frame_rate===null?(r.state==="completed"?"Unknown":"—"):r.frame_rate.toFixed(2)}</td>
          <td>{r.has_audio===null?"—":r.has_audio?"Present":"None"}</td>
          <td>{r.error_code===null?"—":errors[r.error_code]}</td>
        </tr>)}</tbody></table></div>}
    </>}
    <p>Historical metadata may be stale after modification, renewal or revocation. A running record may belong to an interrupted process. No recovery, retries or probe execution are available from this view.</p>
  </div>;
}
