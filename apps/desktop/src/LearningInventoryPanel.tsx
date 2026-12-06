import {useRef,useState} from "react";
import {CampaignReviewSelector,type CampaignReviewSource} from "./CampaignReviewSelector";
import {reviewSelection} from "./campaignReviewSelection";
import {readLearningInventory} from "./backend";
import {validLearningInventoryRequest,visibleLearningInventory,learningPageNavigation,type LearningInventory} from "./learningInventoryContract";

export function LearningInventoryPanel({source}:{source:CampaignReviewSource}){
  const [campaign,setCampaign]=useState(""),[page,setPage]=useState(0),[inventory,setInventory]=useState<LearningInventory|null>(null);
  const [busy,setBusy]=useState(false),[error,setError]=useState("");
  const lock=useRef(false);
  const available=campaign!==""&&reviewSelection(source.status,source.loading,campaign).selected===campaign;
  const blocked=busy||source.loading;
  const request={campaign_id:campaign,page};
  const selected=visibleLearningInventory(inventory,request,available&&!busy);
  const nav=learningPageNavigation(selected);
  function changeScope(id:string){
    if(lock.current||blocked)return;
    setCampaign(id);setPage(0);setInventory(null);setError("");
  }
  async function load(nextPage:number){
    const r={campaign_id:campaign,page:nextPage};
    if(lock.current||blocked||!available||!validLearningInventoryRequest(r))return;
    lock.current=true;setBusy(true);setInventory(null);setError("");setPage(nextPage);
    try{setInventory(await readLearningInventory(r));}
    catch{setError("Learning inventory unavailable. Check the selected campaign and recorded history integrity.");}
    finally{lock.current=false;setBusy(false);}
  }
  return <section className="panel" aria-label="Synthetic learning preferences">
    <h2>Synthetic learning preferences</h2>
    <p>Inspect campaign-specific recorded ranking weights and history. These weights belong to the offline synthetic evaluation system only. They do not affect production clip rankings, train a model or use live analytics.</p>
    <form className="campaign-editor" aria-busy={busy} onSubmit={e=>{e.preventDefault();void load(0);}}>
      <CampaignReviewSelector source={source} value={campaign} busy={blocked} onChange={changeScope}/>
      <button type="submit" disabled={blocked||!available}>Load or refresh learning history</button>
    </form>
    <p role="status">{busy?"Reading recorded learning history…":error||(selected?selected.total.toLocaleString()+" recorded revisions.":"Select a campaign and load its learning history.")}</p>
    {selected&&<div className="campaign">
      <h3>Current recorded weights — revision {selected.revision}</h3>
      <dl><dt>Heuristic weight</dt><dd>{selected.heuristic}%</dd><dt>Semantic weight</dt><dd>{selected.semantic}%</dd><dt>Default weights</dt><dd>60% heuristic / 40% semantic</dd></dl>
      <p>Observed {new Date(selected.observed_at*1000).toISOString()} · Page {selected.selection.page+1} · {selected.total} revisions.</p>
      <p>Each page is a separate recorded snapshot. Evidence digests identify recorded evidence; the desktop does not receive the raw evidence or independently rerun training.</p>
      {selected.items.length?<div className="table-wrap" role="region" aria-label="Recorded learning revision history" tabIndex={0}><table>
        <caption>Recorded synthetic learning revisions, newest first</caption>
        <thead><tr><th scope="col">Revision</th><th scope="col">Action</th><th scope="col">Heuristic</th><th scope="col">Semantic</th><th scope="col">Created UTC</th><th scope="col">Evidence SHA-256</th></tr></thead>
        <tbody>{selected.items.map(item=><tr key={item.revision}><th scope="row">{item.revision}</th><td>{item.action==="apply"?"Reviewed proposal applied":"Reset to defaults"}</td><td>{item.heuristic}%</td><td>{item.semantic}%</td><td>{new Date(item.created_at*1000).toISOString()}</td><td><code style={{overflowWrap:"anywhere"}}>{item.evidence_sha256}</code></td></tr>)}</tbody>
      </table></div>:<p>{selected.total===0?"No recorded revisions; default weights remain in effect for synthetic evaluation.":"No recorded revisions on this page."}</p>}
      <div className="toolbar" role="group" aria-label="Learning history pagination">
        <button type="button" disabled={blocked||!nav.previous} onClick={()=>void load(selected.selection.page-1)}>Previous revisions</button>
        <button type="button" disabled={blocked||!nav.next} onClick={()=>void load(selected.selection.page+1)}>Next revisions</button>
        <button type="button" disabled={blocked} onClick={()=>void load(selected.selection.page)}>Refresh current page</button>
      </div>
    </div>}
    <p>No proposal execution, revision changes, production ranking changes or publishing occurs in this browser.</p>
  </section>;
}
