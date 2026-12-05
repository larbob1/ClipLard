import {useEffect,useState} from "react";
import {readSourceAudit,sourceFileStates,type SourceAuditPage,type SourceAuditSort} from "./backend";

export function SourceAudit({campaignId,onClose}:{campaignId:string;onClose:()=>void}){
  const [page,setPage]=useState(0);
  const [sort,setSort]=useState<SourceAuditSort>("path");
  const [search,setSearch]=useState("");
  const [query,setQuery]=useState("");
  const [refresh,setRefresh]=useState(0);
  const [data,setData]=useState<SourceAuditPage|null>(null);
  const [loading,setLoading]=useState(true);
  useEffect(()=>{
    let cancelled=false;setLoading(true);
    readSourceAudit(campaignId,page,sort,query).then(v=>{if(!cancelled)setData(v);},()=>{if(!cancelled)setData(null);})
      .finally(()=>{if(!cancelled)setLoading(false);});
    return()=>{cancelled=true;};
  },[campaignId,page,sort,query,refresh]);
  return <div className="campaign">
    <h3>Read-only source refresh preview</h3>
    <p>Checks registered files for this campaign only. No bytes are hashed, no records changed and no new permissions granted. Duplicate groups refer to historical recorded fingerprints, not current verified duplicates.</p>
    <form className="toolbar task-filters" onSubmit={e=>{e.preventDefault();setPage(0);setQuery(search);setRefresh(n=>n+1);setLoading(true);}}>
      <label>Search path<input maxLength={100} value={search} disabled={loading} onChange={e=>setSearch(e.target.value)}/></label>
      <label>Sort<select value={sort} disabled={loading} onChange={e=>{setPage(0);setSort(e.target.value as SourceAuditSort);setLoading(true);}}>
        <option value="path">Path</option><option value="size">Largest first</option><option value="modified">Recorded modification time</option></select></label>
      <button disabled={loading} type="submit">Preview / refresh</button>
      <button type="button" onClick={onClose}>Close</button>
    </form>
    {loading?<p>Checking registered file metadata…</p>:!data?<p role="status">Preview unavailable or timed out. Try again or use the local CLI.</p>:<>
      <p>{data.campaign_name} · {data.total} records · Page {data.page+1} of {Math.max(1,Math.ceil(data.total/25))}</p>
      <p>Current page: {sourceFileStates.map(s=>s.replaceAll("_"," ")+": "+data.counts[s]).join(" · ")}</p>
      <div className="toolbar"><button disabled={data.page===0} onClick={()=>{setLoading(true);setPage(data.page-1);}}>Previous</button>
        <button disabled={data.page>=40000||(data.page+1)*25>=data.total} onClick={()=>{setLoading(true);setPage(data.page+1);}}>Next</button></div>
      <div className="table-wrap" tabIndex={0} role="region" aria-label="Source metadata audit (scrollable)"><table><caption>Source metadata audit</caption><thead><tr><th scope="col">File</th><th scope="col">Recorded size</th><th scope="col">File metadata</th><th scope="col">Recorded duplicate group</th></tr></thead><tbody>
        {data.items.map(item=><tr key={item.id}><td>{item.filename}</td><td>{(item.size_bytes/1048576).toFixed(2)} MiB</td>
          <td>{item.file_state.replaceAll("_"," ")}</td><td>{item.recorded_duplicate_group?<>{item.recorded_duplicate_group.slice(0,12)} · {item.recorded_group_count} records</>:"—"}</td></tr>)}
      </tbody></table></div>
    </>}
    <p>Matching size and modification time do not establish identical bytes. Missing or changed files require separate review. No automatic refresh or merging is performed.</p>
  </div>;
}
