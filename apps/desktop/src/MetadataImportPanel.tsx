import {useRef,useState} from "react";
import {CampaignReviewSelector,type CampaignReviewSource} from "./CampaignReviewSelector";
import {reviewSelection} from "./campaignReviewSelection";
import {reviewMetadataImport} from "./backend";
import {validImportRequest,matchesImportPreview,confirmedImportRequest,type ImportProvider,type ImportPreviewRequest,type ImportPreviewSnapshot} from "./metadataImportContract";
import type {MetadataImportController} from "./useMetadataImportSession";

const keywords=(s:string)=>s===""?[]:s.split(",").map(t=>t.trim());
export function MetadataImportPanel({source,controller,onWriteStart}:{source:CampaignReviewSource;controller:MetadataImportController;onWriteStart:()=>void}){
  const [campaign,setCampaign]=useState(""),[provider,setProvider]=useState<ImportProvider>("youtube");
  const [path,setPath]=useState(""),[feed,setFeed]=useState(""),[include,setInclude]=useState(""),[exclude,setExclude]=useState(""),[limit,setLimit]=useState("20");
  const [snapshot,setSnapshot]=useState<ImportPreviewSnapshot|null>(null),[ack,setAck]=useState(false),[busy,setBusy]=useState(false),[error,setError]=useState("");
  const lock=useRef(false);
  const request:ImportPreviewRequest={mode:"preview",campaign_id:campaign,provider,path,feed_id:provider==="rss"?feed:null,include:keywords(include),exclude:keywords(exclude),limit:/^(?:[1-9][0-9]?|100)$/.test(limit)?Number(limit):0};
  const available=campaign!==""&&reviewSelection(source.status,source.loading,campaign).selected===campaign;
  const blocked=busy||controller.state.state!=="idle";
  const selected=matchesImportPreview(snapshot,request,available)&&!busy?snapshot:null;
  const plan=selected?.result.plan;
  const apply=confirmedImportRequest(selected,request,available,ack);
  function clear(){setSnapshot(null);setAck(false);setError("");}
  async function preview(){
    if(lock.current||blocked||!available||!validImportRequest(request))return;
    lock.current=true;setBusy(true);clear();
    const r=structuredClone(request);
    try{setSnapshot({request:r,result:await reviewMetadataImport(r)});}
    catch{setError("Import preview unavailable. Check the selected campaign, exact absolute local path, document format and size. Reduce the record limit if the response is too large.");}
    finally{lock.current=false;setBusy(false);}
  }
  async function commit(){
    if(lock.current||blocked||!apply||!selected)return;
    lock.current=true;onWriteStart();
    try{await controller.submit(apply,selected);clear();}
    finally{lock.current=false;}
  }
  return <section className="panel" aria-label="Offline metadata import">
    <h2>Import local metadata</h2>
    <p>Use an existing metadata-only JSON or video RSS document. Maximum file size 2 MiB; up to 100 parsed entries examined per preview. No URLs are fetched, media downloaded or rights granted.</p>
    <form className="campaign-editor" aria-busy={busy} onSubmit={e=>{e.preventDefault();void preview();}}>
      <CampaignReviewSelector source={source} value={campaign} busy={blocked} onChange={id=>{setCampaign(id);clear();}}/>
      <label>Document format<select value={provider} disabled={blocked} onChange={e=>{setProvider(e.target.value as ImportProvider);setPath("");setFeed("");clear();}}>
        <option value="youtube">YouTube video-resource JSON</option><option value="twitch">Twitch video-metadata JSON</option><option value="rss">Video podcast RSS/XML</option>
      </select></label>
      <label>Absolute local metadata file path<input required value={path} maxLength={4096} disabled={blocked} onChange={e=>{setPath(e.target.value);clear();}}/></label>
      <p>Enter the exact path to an existing local regular file. Linked files and network paths are not supported. A native file picker is not yet available.</p>
      {provider==="rss"&&<label>Stable feed identity<input required value={feed} maxLength={200} disabled={blocked} onChange={e=>{setFeed(e.target.value);clear();}}/></label>}
      <label>Include keywords (comma separated)<input value={include} maxLength={2020} disabled={blocked} onChange={e=>{setInclude(e.target.value);clear();}}/></label>
      <label>Exclude keywords (comma separated)<input value={exclude} maxLength={2020} disabled={blocked} onChange={e=>{setExclude(e.target.value);clear();}}/></label>
      <label>Maximum entries examined<input type="number" min={1} max={100} step={1} required value={limit} disabled={blocked} onChange={e=>{setLimit(e.target.value);clear();}}/></label>
      <button type="submit" disabled={blocked||!available||!validImportRequest(request)}>{busy?"Reading metadata…":"Preview import (read only)"}</button>
    </form>
    <p role="status">{controller.state.state!=="idle"?"An import session must be resolved before another import.":busy?"Validating local document…":error||(plan?"Review the exact import plan below.":"Select a campaign and file to preview.")}</p>
    {plan&&selected&&<div className="campaign">
      <h3>Reviewed import plan</h3>
      <p>Observed {new Date(selected.result.observed_at*1000).toISOString()} · {plan.provider} · {plan.file_bytes.toLocaleString()} bytes · campaign <code>{plan.campaign_id}</code></p>
      <dl><dt>Parsed records</dt><dd>{plan.parsed_count}</dd><dt>Examined records</dt><dd>{plan.examined_count}</dd>
        <dt>Outside examination limit</dt><dd>{plan.parsed_count-plan.examined_count}</dd><dt>Duplicate records skipped</dt><dd>{plan.duplicate_count}</dd>
        <dt>Filtered out</dt><dd>{plan.filtered_count}</dd><dt>Selected</dt><dd>{plan.selected_count}</dd>
        <dt>New metadata</dt><dd>{plan.new_metadata_count}</dd><dt>Existing shared metadata updates</dt><dd>{plan.existing_metadata_count}</dd>
        <dt>New campaign links</dt><dd>{plan.new_link_count}</dd></dl>
      <p>Existing provider metadata is shared across campaigns; an update can change titles and descriptions seen in other campaigns. Descriptions are imported from the exact reviewed document but not displayed here. All reuse rights remain unverified.</p>
      <p>File SHA-256: <code>{plan.file_sha256}</code></p><p>Plan SHA-256: <code>{plan.plan_sha256}</code></p>
      {plan.items.length>0&&<div className="table-wrap" role="region" aria-label="Planned metadata import records (scrollable)" tabIndex={0}><table>
        <caption>Exact selected record identities and metadata titles</caption><thead><tr><th scope="col">Title and identity</th><th scope="col">Creator</th><th scope="col">Duration</th><th scope="col">Metadata action</th><th scope="col">Campaign association</th><th scope="col">Rights</th></tr></thead>
        <tbody>{plan.items.map(row=><tr key={row.source_id}><th scope="row">{row.title}<div><code>{row.source_id}</code></div></th><td>{row.creator_id}</td>
          <td>{row.duration_seconds===null?"Unknown":row.duration_seconds+" s"}</td><td>{row.prior_sha256===null?"Create":"Update shared record"}</td>
          <td>{row.already_linked?"Already linked":"Add link"}</td><td>Unverified</td></tr>)}</tbody></table></div>}
      {plan.selected_count===0?<p>No matching records; nothing can be applied.</p>:<>
        <label><input type="checkbox" checked={ack} disabled={blocked} onChange={e=>setAck(e.target.checked)}/>I reviewed this exact document and selected records, including updates to shared metadata, and confirm metadata-only import.</label>
        <button type="button" disabled={blocked||!apply} onClick={()=>void commit()}>Confirm import</button>
      </>}
      <p>Applying rechecks the file and database state. It does not initiate media processing or publication.</p>
    </div>}
  </section>;
}
export function MetadataImportSessionPanel({controller,onDiscovery,onDismissed}:{controller:MetadataImportController;onDiscovery:()=>void;onDismissed:()=>void}){
  const [ack,setAck]=useState(false),state=controller.state;
  if(state.state==="idle")return null;
  const r=state.reference,check=controller.recovery,checking=check.state==="checking";
  return <section className="panel" aria-label="Local metadata import session">
    <h2>Metadata import — {state.state==="pending"?"pending":state.state==="verified"?"receipt verified":"outcome uncertain"}</h2>
    <p>Campaign: <code>{r.campaign_id}</code> · {r.provider} · {r.selected_count} selected records</p>
    <p>Plan SHA-256: <code>{r.plan_sha256}</code></p><p>File SHA-256: <code>{r.file_sha256}</code></p>
    <p role="status">{state.state==="pending"?"Waiting for exact local receipt.":state.state==="verified"?"The backend returned a matching verified receipt.":"A local write may have occurred. Do not retry. Inspect the retained record references before another import."}</p>
    {state.state==="verified"&&<><p>{state.receipt.created_count} created · {state.receipt.updated_count} updated · {state.receipt.link_created_count} new campaign links</p>
      <label><input type="checkbox" checked={ack} onChange={e=>setAck(e.target.checked)}/>I reviewed the import receipt and understand another import requires a fresh preview.</label>
      <button type="button" disabled={!ack} onClick={()=>{if(controller.dismiss(ack)){setAck(false);onDismissed();}}}>Dismiss verified receipt</button></>}
    {state.state==="uncertain"&&<>
      <button type="button" disabled={checking} onClick={()=>{setAck(false);void controller.inspect();}}>{checking?"Inspecting recorded metadata…":"Inspect recorded metadata (read only)"}</button>
      <p role="status">{checking?"Reading bounded batches of up to ten records.":check.state==="unavailable"?"Complete inspection unavailable; no outcome inferred. Retry the read-only inspection, not the import.":check.state==="observed"?"All retained references inspected. Observations do not prove the original import succeeded or failed.":""}</p>
      {check.state==="observed"&&<>
        <p>Batches are separate database snapshots, not one atomic observation. Shared metadata may change between inspections.</p>
        {check.results.map((batch,i)=><div className="campaign" key={i}>
          <h3>Observation batch {i+1} — {new Date(batch.observed_at*1000).toISOString()}</h3>
          <p>{batch.counts.matching} matching · {batch.counts.unchanged} unchanged · {batch.counts.conflicting} conflicting · {batch.counts.absent} absent</p>
          <div className="table-wrap" tabIndex={0} role="region" aria-label={"Metadata recovery batch "+(i+1)}><table>
            <caption>Recorded metadata and campaign association only</caption>
            <thead><tr><th scope="col">Source identity</th><th scope="col">Observation</th><th scope="col">Campaign link</th><th scope="col">Last seen</th></tr></thead>
            <tbody>{batch.items.map(row=><tr key={row.source_id}><th scope="row"><code>{row.source_id}</code></th><td>{row.state}</td><td>{row.record===null?"No record":row.record.linked?"Linked":"Not linked"}</td><td>{row.record===null?"—":new Date(row.record.last_seen*1000).toISOString()}</td></tr>)}</tbody>
          </table></div>
        </div>)}
        <label><input type="checkbox" checked={ack} onChange={e=>setAck(e.target.checked)}/>I reviewed every observation batch, understand the original import remains uncertain, and will require a fresh preview before any further import.</label>
        <button type="button" disabled={!ack} onClick={()=>{if(controller.dismiss(ack)){setAck(false);onDismissed();}}}>Acknowledge observations and clear session</button>
      </>}
    </>}
    <button type="button" onClick={onDiscovery}>Open Discovery</button>
    <p>Protection is limited to this app session, not restart durable. No automatic retry or publishing.</p>
  </section>;
}
