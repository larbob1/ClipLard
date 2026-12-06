import {useRef,useState} from "react";
import {CampaignReviewSelector,type CampaignReviewSource} from "./CampaignReviewSelector";
import {reviewSelection} from "./campaignReviewSelection";
import {readMetadataLibrary} from "./backend";
import {validMetadataLibraryRequest,metadataCutoffUtc,visibleMetadataInventory,visibleMetadataRetention,metadataPageNavigation,type MetadataLibraryScope,type MetadataInventoryRequest,type MetadataRetentionRequest,type MetadataInventory,type MetadataRetention} from "./metadataLibraryContract";

const stamp=(seconds:number)=>new Date(seconds*1000).toISOString();
export function MetadataLibraryPanel({source,importPending}:{source:CampaignReviewSource;importPending:boolean}){
  const [campaign,setCampaign]=useState(""),[provider,setProvider]=useState<MetadataLibraryScope["provider"]>("all");
  const [creator,setCreator]=useState(""),[search,setSearch]=useState(""),[cutoff,setCutoff]=useState("");
  const [page,setPage]=useState(0),[inventory,setInventory]=useState<MetadataInventory|null>(null),[retention,setRetention]=useState<MetadataRetention|null>(null);
  const [busy,setBusy]=useState<"inventory"|"retention"|null>(null);
  const [inventoryError,setInventoryError]=useState(""),[retentionError,setRetentionError]=useState("");
  const lock=useRef(false),inventoryHeading=useRef<HTMLHeadingElement>(null),retentionHeading=useRef<HTMLHeadingElement>(null);
  const available=campaign!==""&&reviewSelection(source.status,source.loading,campaign).selected===campaign&&!importPending;
  const blocked=busy!==null||source.loading||importPending;
  const request:MetadataInventoryRequest={mode:"inventory",campaign_id:campaign,provider,creator,search,page};
  const before=metadataCutoffUtc(cutoff);
  const retentionRequest:MetadataRetentionRequest={mode:"retention",campaign_id:campaign,provider,before:before??-1};
  const selected=visibleMetadataInventory(inventory,request,available&&busy!=="inventory");
  const retained=visibleMetadataRetention(retention,retentionRequest,available&&busy!=="retention");
  const nav=metadataPageNavigation(selected);
  function clearInventory(){setInventory(null);setInventoryError("");setPage(0);}
  function clearRetention(){setRetention(null);setRetentionError("");}
  function clearScope(){clearInventory();clearRetention();}
  async function loadInventory(nextPage:number){
    const r:MetadataInventoryRequest={...request,page:nextPage};
    if(lock.current||blocked||!available||!validMetadataLibraryRequest(r))return;
    lock.current=true;inventoryHeading.current?.focus();setBusy("inventory");setPage(nextPage);setInventory(null);setInventoryError("");
    try{
      const result=await readMetadataLibrary(r);
      if(!("items" in result))throw Error("Wrong library response mode");
      setInventory(result);
    }catch{setInventoryError("Metadata inventory unavailable. Check the campaign and filters, or narrow the filters if the response is too large.");}
    finally{lock.current=false;setBusy(null);}
  }
  async function previewRetention(){
    if(lock.current||blocked||!available||before===null||!validMetadataLibraryRequest(retentionRequest))return;
    lock.current=true;retentionHeading.current?.focus();setBusy("retention");setRetention(null);setRetentionError("");
    try{
      const result=await readMetadataLibrary(retentionRequest);
      if(!("providers" in result))throw Error("Wrong retention response mode");
      setRetention(result);
    }catch{setRetentionError("Retention preview unavailable. Check the campaign and UTC cutoff; future cutoffs are not supported.");}
    finally{lock.current=false;setBusy(null);}
  }
  return <section className="panel" aria-label="External metadata library">
    <h2 ref={inventoryHeading} tabIndex={-1}>Recorded external metadata</h2>
    <p>Browse locally recorded metadata associated with a campaign. Provider records can be shared across campaigns. No descriptions, media URLs or local file paths are loaded by this library.</p>
    <form className="campaign-editor" aria-busy={busy==="inventory"} onSubmit={e=>{e.preventDefault();void loadInventory(0);}}>
      <CampaignReviewSelector source={source} value={campaign} busy={blocked} onChange={id=>{setCampaign(id);clearScope();}}/>
      <label>Metadata provider<select value={provider} disabled={blocked} onChange={e=>{setProvider(e.target.value as MetadataLibraryScope["provider"]);clearScope();}}>
        <option value="all">All providers</option><option value="youtube">YouTube</option><option value="twitch">Twitch</option><option value="rss">Video RSS</option>
      </select></label>
      <label>Exact creator identity<input maxLength={512} value={creator} disabled={blocked} onChange={e=>{setCreator(e.target.value);clearInventory();}}/></label>
      <label>Title contains or exact source identity<input maxLength={100} value={search} disabled={blocked} onChange={e=>{setSearch(e.target.value);clearInventory();}}/></label>
      <p>Title matching uses SQLite's case-insensitive ASCII comparison. Source identities and creator filters are exact; descriptions are not searched.</p>
      <button type="submit" disabled={blocked||!available||!validMetadataLibraryRequest({...request,page:0})}>{busy==="inventory"?"Loading metadata…":"Load or refresh metadata"}</button>
    </form>
    <p role="status">{importPending?"An import is pending. Reload metadata after the write settles.":busy==="inventory"?"Reading local metadata…":inventoryError||(selected?selected.total.toLocaleString()+" matching campaign records.":"Select a campaign and load recorded metadata. After an import, load a fresh snapshot.")}</p>
    {selected&&<div className="campaign">
      <p>Observed {stamp(selected.observed_at)} · Page {selected.page+1} of {Math.max(1,Math.min(selected.page_limit+1,Math.ceil(selected.total/selected.page_size)))}</p>
      {selected.browsing_limited&&<p>The recorded count exceeds the supported browsing range. Narrow the provider, creator or title filters to inspect additional records.</p>}
      <p>Each page is a separate snapshot. Shared records may change between reads. Reload to inspect current state.</p>
      {selected.items.length>0?<div className="table-wrap" role="region" aria-label="Recorded metadata inventory (scrollable)" tabIndex={0}><table>
        <caption>Campaign-linked metadata, newest recorded observation first</caption><thead><tr><th scope="col">Provider</th><th scope="col">Title and source identity</th><th scope="col">Creator</th><th scope="col">Duration</th><th scope="col">First seen (UTC)</th><th scope="col">Last seen (UTC)</th><th scope="col">Rights</th></tr></thead>
        <tbody>{selected.items.map(row=><tr key={row.provider+":"+row.source_id}><td>{row.provider}</td>
          <th scope="row">{row.title}{row.title_truncated&&<small> (truncated display)</small>}<div><code>{row.source_id}</code></div></th>
          <td><code>{row.creator_id}</code></td><td>{row.duration_seconds===null?"Unknown":row.duration_seconds.toLocaleString()+" s"}</td>
          <td>{stamp(row.first_seen)}</td><td>{stamp(row.last_seen)}</td><td>Unverified</td></tr>)}</tbody></table></div>:<p>No matching recorded metadata.</p>}
      <div className="toolbar" role="group" aria-label="Metadata inventory pagination">
        <button type="button" disabled={blocked||!nav.previous} onClick={()=>void loadInventory(selected.page-1)}>Previous records</button>
        <button type="button" disabled={blocked||!nav.next} onClick={()=>void loadInventory(selected.page+1)}>Next records</button>
        <button type="button" disabled={blocked} onClick={()=>void loadInventory(selected.page)}>Refresh current page</button>
      </div>
    </div>}
    <h3 ref={retentionHeading} tabIndex={-1} className="inline-review-focus">Stale metadata retention preview</h3>
    <p>Counts campaign links whose shared metadata was last observed strictly before the selected UTC midnight. Uses the selected campaign and provider only; creator and title filters above do not apply. No records are deleted.</p>
    <form className="campaign-editor" aria-busy={busy==="retention"} onSubmit={e=>{e.preventDefault();void previewRetention();}}>
      <label>Cutoff date (UTC midnight)<input type="date" min="1970-01-01" max={new Date().toISOString().slice(0,10)} required value={cutoff} disabled={blocked} onChange={e=>{setCutoff(e.target.value);clearRetention();}}/></label>
      <button type="submit" disabled={blocked||!available||before===null||!validMetadataLibraryRequest(retentionRequest)}>{busy==="retention"?"Reading retention counts…":"Preview retention (read only)"}</button>
    </form>
    <p role="status">{busy==="retention"?"Reading recorded stale links…":retentionError||(retained?"Retention snapshot loaded; no deletion performed.":"Choose a cutoff date to inspect stale links.")}</p>
    {retained&&<div className="campaign">
      <p>Observed {stamp(retained.observed_at)} · Before {stamp(retained.selection.before)}</p>
      <p>{retained.stale_links.toLocaleString()} stale campaign links · {retained.shared_records.toLocaleString()} records also linked to other campaigns · 0 deleted</p>
      {retained.providers.length>0?<div className="table-wrap" role="region" aria-label="Retention preview by provider" tabIndex={0}><table>
        <caption>Stale campaign links by provider</caption><thead><tr><th scope="col">Provider</th><th scope="col">Stale links</th><th scope="col">Shared records</th></tr></thead>
        <tbody>{retained.providers.map(row=><tr key={row.provider}><th scope="row">{row.provider}</th><td>{row.stale_links.toLocaleString()}</td><td>{row.shared_records.toLocaleString()}</td></tr>)}</tbody></table></div>:<p>No stale links match this cutoff.</p>}
      <p>These are diagnostic counts, not an approved deletion plan. Other campaigns may depend on shared records.</p>
    </div>}
    <p>All recorded metadata has unverified reuse rights. Nothing in this library enables acquisition, processing or publication.</p>
  </section>;
}
