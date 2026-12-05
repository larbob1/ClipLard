import {useEffect,useState} from "react";
import {readModels,type LocalModelsPage} from "./backend";

export function LocalModels({refresh}:{refresh:number}){
  const [page,setPage]=useState(0);
  const [revision,setRevision]=useState(0);
  const [data,setData]=useState<LocalModelsPage|null>(null);
  const [loading,setLoading]=useState(true);
  useEffect(()=>{
    let cancelled=false;setLoading(true);
    readModels(page).then(v=>{if(!cancelled)setData(v);},()=>{if(!cancelled)setData(null);})
      .finally(()=>{if(!cancelled)setLoading(false);});
    return()=>{cancelled=true;};
  },[page,revision,refresh]);
  return <section className="panel">
    <h2>Local transcription models</h2>
    <p>Registered fingerprints are historical. This view does not hash files, load models, import inference engines or download anything.</p>
    <button disabled={loading} onClick={()=>{setLoading(true);setRevision(n=>n+1);}}>Refresh inventory</button>
    {loading?<p role="status">Loading local model inventory…</p>:!data?<p role="status">Inventory unavailable.</p>:<>
      <h3>Optional package metadata</h3>
      <div className="table-wrap" tabIndex={0} role="region" aria-label="Recorded dependency installations (scrollable)"><table><caption>Recorded dependency installations</caption><thead><tr><th scope="col">Package</th><th scope="col">Recorded installation</th></tr></thead>
      <tbody>{data.dependencies.map(d=><tr key={d.name}><td>{d.name}</td><td>{d.installed?d.version:"Not detected"}</td></tr>)}</tbody></table></div>
      <p>Package metadata is not proof of importability, GPU support or runtime compatibility.</p>
      <h3>Registered assets</h3><p>{data.total} models · Page {data.page+1} of {Math.max(1,Math.ceil(data.total/25))}</p>
      <div className="toolbar"><button disabled={data.page===0} onClick={()=>{setLoading(true);setPage(data.page-1);}}>Previous</button>
      <button disabled={data.page>=40000||(data.page+1)*25>=data.total} onClick={()=>{setLoading(true);setPage(data.page+1);}}>Next</button></div>
      <div className="table-wrap" tabIndex={0} role="region" aria-label="Registered local models (scrollable)"><table><caption>Registered local models</caption><thead><tr><th scope="col">Model</th><th scope="col">Asset count</th><th scope="col">Recorded size</th><th scope="col">Fingerprint</th></tr></thead>
      <tbody>{data.items.map(m=><tr key={m.id}><td>{m.label}<details><summary>Model ID</summary><code>{m.id}</code></details></td>
        <td>{m.file_count}</td><td>{(m.size_bytes/1073741824).toFixed(2)} GiB</td><td><code>{m.assets_sha256.slice(0,16)}…</code><p>Not checked this session</p></td></tr>)}</tbody></table></div>
      {!data.items.length&&<p>No explicitly registered models.</p>}
    </>}
    <p>Use the local CLI to register trusted installed assets, verify bytes and set campaign preferences. Existing workflows do not automatically adopt these preferences.</p>
  </section>;
}
