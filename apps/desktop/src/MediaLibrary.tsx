import {useInlineFocus} from "./useInlineFocus";
import {useEffect,useLayoutEffect,useRef,useState} from "react";
import {readLibrary,libraryStates,previewCandidate,reviewLibraryCandidate,verifyLibraryExport,
  readPermission,changePermission,checkPermission,type PermissionDetail,type LibrarySource,
  type LibraryView,type LibraryPage,type LibraryCandidate,type LibraryExport,type LibraryItem} from "./backend";

import {PermissionEditor} from "./PermissionEditor";
import {SourceAudit} from "./SourceAudit";
import {InspectionHistory} from "./InspectionHistory";
import {ClipReviewPanel} from "./ClipReviewPanel";
import {selectLibraryReviewTarget,selectMetadataCandidate,selectSubtitleExport,type LibraryReviewTarget,type MetadataCandidateTarget,type SubtitleExportTarget} from "./campaignReviewSelection";

function time(ms:number){return (ms/1000).toFixed(2)+" s";}
export function MediaLibrary({initialView,refresh,onChanged,onMetadata,metadataBlocked=false,onSubtitle,subtitleBlocked=false,onTimeline,timelineBlocked=false,onCaption,captionBlocked=false}:{initialView:LibraryView;refresh:number;onChanged:()=>void;onMetadata?:(target:MetadataCandidateTarget)=>void;metadataBlocked?:boolean;onSubtitle?:(target:SubtitleExportTarget)=>void;subtitleBlocked?:boolean;onTimeline?:(target:MetadataCandidateTarget)=>void;timelineBlocked?:boolean;onCaption?:(target:MetadataCandidateTarget)=>void;captionBlocked?:boolean}){
  const [view,setView]=useState(initialView);
  const [state,setState]=useState("all");
  const [search,setSearch]=useState("");
  const [query,setQuery]=useState("");
  const [page,setPage]=useState(0);
  const [result,setResult]=useState<LibraryPage|null>(null);
  const [loading,setLoading]=useState(true);
  const [busy,setBusy]=useState(false);
  const [revision,setRevision]=useState(0);
  const [notice,setNotice]=useState("");
  const [review,setReview]=useState<{item:LibraryCandidate;decision:"approved"|"rejected";excerpt:string;truncated:boolean}|null>(null);
  const [confirmed,setConfirmed]=useState(false);
  const [permission,setPermission]=useState<PermissionDetail|null>(null);
  const [auditCampaign,setAuditCampaign]=useState<string|null>(null);
  const [inspection,setInspection]=useState<LibrarySource|null>(null);
  const [clipReview,setClipReview]=useState<LibraryReviewTarget|null>(null);
  const lock=useRef(false);
  const reviewFocus=useInlineFocus(review!==null||permission!==null||auditCampaign!==null||inspection!==null||clipReview!==null);
  const scope=useRef(0);
  useLayoutEffect(()=>{scope.current++;return()=>{scope.current++;};},[view,page,state,query,revision,refresh]);
  useEffect(()=>{
    let cancelled=false;setLoading(true);setReview(null);setConfirmed(false);setPermission(null);setAuditCampaign(null);setInspection(null);setClipReview(null);
    readLibrary(view,page,state,query).then(v=>{if(!cancelled)setResult(v);},()=>{if(!cancelled)setResult(null);})
      .finally(()=>{if(!cancelled)setLoading(false);});
    return()=>{cancelled=true;};
  },[view,page,state,query,revision,refresh]);
  function switchView(v:LibraryView){setClipReview(null);setLoading(true);setView(v);setState("all");setPage(0);}
  async function startReview(item:LibraryCandidate,decision:"approved"|"rejected"){
    if(lock.current||loading)return;
    lock.current=true;setBusy(true);setNotice("");setConfirmed(false);
    const requestScope=scope.current;
    try{
      const preview=decision==="approved"?await previewCandidate(item):{excerpt:"",truncated:false};
      if(requestScope===scope.current)setReview({item,decision,...preview});
    }catch{if(requestScope===scope.current)setNotice("Preview unavailable or candidate no longer eligible. Refresh before reviewing.");}
    finally{lock.current=false;setBusy(false);}
  }
  async function apply(){
    if(!review||!confirmed||lock.current||loading)return;
    lock.current=true;setBusy(true);
    try{await reviewLibraryCandidate(review.item,review.decision);setNotice("Review saved. No publication permission granted.");}
    catch{setNotice("Review not confirmed. Check refreshed state.");}
    finally{setReview(null);setConfirmed(false);setLoading(true);setRevision(n=>n+1);onChanged();setBusy(false);lock.current=false;}
  }
  async function verify(item:LibraryExport){
    if(lock.current||loading)return;
    lock.current=true;setBusy(true);setNotice("");
    try{const v=await verifyLibraryExport(item);setNotice(item.filename+": "+v.integrity+"; current local processing eligibility: "+(v.local_processing_eligible?"yes":"no"));}
    catch{setNotice("Verification unavailable or timed out. No file was changed.");}
    finally{lock.current=false;setBusy(false);}
  }
  async function editPermission(item:LibrarySource){
    if(lock.current||loading)return;
    lock.current=true;setBusy(true);setNotice("");
    const requestScope=scope.current;
    try{const detail=await readPermission(item);if(requestScope===scope.current)setPermission(detail);}
    catch{if(requestScope===scope.current)setNotice("Source detail unavailable. Refresh or use the local CLI.");}
    finally{lock.current=false;setBusy(false);}
  }
  async function savePermission(action:"record"|"revoke",evidence:string,expiresAt:number|null){
    if(!permission||lock.current||loading)return;
    lock.current=true;setBusy(true);setNotice("");
    try{await changePermission(permission,action,evidence,expiresAt);setNotice("Permission record updated. No publication permission granted.");}
    catch{setNotice("Change not confirmed. Refresh and verify the record before retrying.");}
    finally{setPermission(null);setLoading(true);setRevision(n=>n+1);onChanged();setBusy(false);lock.current=false;}
  }
  async function check(item:LibrarySource){
    if(lock.current||loading)return;
    lock.current=true;setBusy(true);setNotice("");
    try{setNotice(item.filename+": "+await checkPermission(item)+" (point-in-time local check)");}
    catch{setNotice("Source check unavailable or timed out. Use the local CLI for large files.");}
    finally{lock.current=false;setBusy(false);}
  }
  function openClipReview(id:string,button:HTMLButtonElement){
    if(lock.current||busy||loading||review||clipReview||permission||inspection||auditCampaign)return;
    const selected=selectLibraryReviewTarget(result,loading,id);
    if(selected){reviewFocus.remember(button);setClipReview(selected);}
  }
  function openCaption(id:string){
    if(lock.current||busy||loading||review||clipReview||permission||inspection||auditCampaign||captionBlocked||!onCaption)return;
    const target=selectMetadataCandidate(result,loading,id);
    if(target)onCaption(target);
  }
  function openTimeline(id:string){
    if(lock.current||busy||loading||review||clipReview||permission||inspection||auditCampaign||timelineBlocked||!onTimeline)return;
    const target=selectMetadataCandidate(result,loading,id);
    if(target)onTimeline(target);
  }
  function openMetadata(id:string){
    if(lock.current||busy||loading||review||clipReview||permission||inspection||auditCampaign||metadataBlocked||!onMetadata)return;
    const target=selectMetadataCandidate(result,loading,id);
    if(target)onMetadata(target);
  }
  function openSubtitle(id:string){
    if(lock.current||busy||loading||review||clipReview||permission||inspection||auditCampaign||subtitleBlocked||!onSubtitle)return;
    const target=selectSubtitleExport(result,loading,id);
    if(target)onSubtitle(target);
  }
  function details(item:LibraryItem){
    if("start_ms" in item)return <>{time(item.start_ms)} – {time(item.end_ms)} · score {item.score}/100</>;
    if("duration_seconds" in item)return <>{item.width} × {item.height} · {item.duration_seconds.toFixed(2)} s · {item.profile}</>;
    return <>{(item.size_bytes/1024/1024).toFixed(2)} MiB</>;
  }
  return <section className="panel">
    <h2 ref={reviewFocus.fallback} tabIndex={-1}>{view==="sources"?"Local source records":view==="candidates"?"Highlight candidates":"Export history"}</h2>
    {initialView!=="sources"&&<div className="toolbar">
      <button disabled={busy||loading||view==="candidates"} onClick={()=>switchView("candidates")}>Candidates</button>
      <button disabled={busy||loading||view==="exports"} onClick={()=>switchView("exports")}>Exports</button></div>}
    <form className="toolbar task-filters" onSubmit={e=>{e.preventDefault();setClipReview(null);setLoading(true);setPage(0);setQuery(search);setRevision(n=>n+1);}}>
      <label>Campaign or source/export path search<input value={search} maxLength={100} disabled={busy} onChange={e=>setSearch(e.target.value)}/></label>
      <label>State<select value={state} disabled={busy} onChange={e=>{setClipReview(null);setLoading(true);setState(e.target.value);setPage(0);}}>
        {libraryStates[view].map(s=><option key={s} value={s}>{s==="recorded"?"Permission recorded":s}</option>)}</select></label>
      <button type="submit" disabled={busy}>Search</button>
    </form>
    <p role="status">{notice}</p>
    {inspection&&view==="sources"&&<div ref={reviewFocus.region} tabIndex={-1} role="group" aria-label="Inspection history" className="inline-review-focus"><InspectionHistory key={inspection.id} source={inspection} onClose={()=>setInspection(null)}/></div>}
    {auditCampaign&&view==="sources"&&<div ref={reviewFocus.region} tabIndex={-1} role="group" aria-label="Campaign source audit" className="inline-review-focus"><SourceAudit key={auditCampaign} campaignId={auditCampaign} onClose={()=>setAuditCampaign(null)}/></div>}
    {permission&&<div ref={reviewFocus.region} tabIndex={-1} role="group" aria-label="Local permission editor" className="inline-review-focus"><PermissionEditor detail={permission} busy={busy||loading} onSave={(action,evidence,expiresAt)=>void savePermission(action,evidence,expiresAt)} onCancel={()=>setPermission(null)}/></div>}
    {review&&<div ref={reviewFocus.region} tabIndex={-1} role="group" aria-label="Local candidate review confirmation" className="inline-review-focus"><div className="campaign">
      <h3>{review.decision==="approved"?"Approve candidate for local rendering?":"Reject candidate?"}</h3>
      <p>{review.item.filename} · {time(review.item.start_ms)} – {time(review.item.end_ms)}</p>
      {review.decision==="approved"&&<><p>Transcript excerpt (not a video preview){review.truncated?" — truncated":""}</p>
        <p className="transcript-excerpt">{review.excerpt||"No transcript text."}</p></>}
      <label className="check-label"><input type="checkbox" disabled={busy} checked={confirmed} onChange={e=>setConfirmed(e.target.checked)}/>
        {review.decision==="approved"?" I separately reviewed the actual source segment and approve local rendering only.":" I confirm rejection of this candidate."}</label>
      <div className="toolbar"><button disabled={!confirmed||busy||loading} onClick={()=>void apply()}>Confirm review</button>
        <button disabled={busy} onClick={()=>setReview(null)}>Back</button></div>
    </div></div>}
    {clipReview&&!loading&&<div ref={reviewFocus.region} tabIndex={-1} role="group" aria-label="Selected clip review" className="inline-review-focus">
      <div className="toolbar"><button type="button" onClick={()=>setClipReview(null)}>Close selected review</button></div>
      <ClipReviewPanel key={clipReview.kind+":"+clipReview.campaignId+":"+clipReview.targetId} pinned={clipReview}/>
    </div>}
    {loading?<p role="status">Loading library…</p>:!result?<p role="status">Library unavailable.</p>:<>
      <p>{result.total} records · Page {result.page+1} of {Math.max(1,Math.ceil(result.total/25))}</p>
      <div className="toolbar"><button disabled={busy||result.page===0} onClick={()=>{setClipReview(null);setLoading(true);setPage(result.page-1);}}>Previous</button>
        <button disabled={busy||result.page>=40000||(result.page+1)*25>=result.total} onClick={()=>{setClipReview(null);setLoading(true);setPage(result.page+1);}}>Next</button></div>
      <div className="table-wrap" tabIndex={0} role="region" aria-label="Local media library records (scrollable)"><table><caption>Local media library records</caption><thead><tr><th scope="col">Campaign / File</th><th scope="col">State</th><th scope="col">Details</th><th scope="col">Actions</th></tr></thead>
        <tbody>{result.items.map(item=><tr key={item.id}><td>{item.campaign_name}<p>{item.filename}</p><details><summary>Record ID</summary><code>{item.id}</code></details></td>
          <td>{item.state==="recorded"?"Permission recorded":item.state}</td><td>{details(item)}</td><td>
            {"revision" in item?<>{item.state!=="approved"&&<button disabled={busy||!!review||!!clipReview} onClick={e=>{reviewFocus.remember(e.currentTarget);void startReview(item,"approved");}}>Review / approve</button>}
              {item.state!=="rejected"&&<button disabled={busy||!!review||!!clipReview} onClick={e=>{reviewFocus.remember(e.currentTarget);void startReview(item,"rejected");}}>Reject</button>}
              <button type="button" disabled={busy||!!review||!!clipReview} onClick={e=>openClipReview(item.id,e.currentTarget)}>Review revisions</button>{item.state==="approved"&&onTimeline&&<button type="button" disabled={busy||loading||!!review||!!clipReview||timelineBlocked} onClick={()=>openTimeline(item.id)}>Edit timeline</button>}{item.state==="approved"&&onCaption&&<button type="button" disabled={busy||loading||!!review||!!clipReview||captionBlocked} onClick={()=>openCaption(item.id)}>Edit captions</button>}{item.state==="approved"&&onMetadata&&<button type="button" disabled={busy||loading||!!review||!!clipReview||metadataBlocked} onClick={()=>openMetadata(item.id)}>Edit metadata in Publishing</button>}</>:
              "duration_seconds" in item?<><button disabled={busy||!!review||!!clipReview} onClick={()=>void verify(item)}>Verify export</button>
                <button type="button" disabled={busy||!!review||!!clipReview} onClick={e=>openClipReview(item.id,e.currentTarget)}>Review export lineage</button>{item.state==="exported"&&onSubtitle&&<button type="button" disabled={busy||loading||!!review||!!clipReview||subtitleBlocked} onClick={()=>openSubtitle(item.id)}>Edit subtitles in Publishing</button>}</>:<><button disabled={busy||!!permission||!!inspection||!!auditCampaign} onClick={e=>{reviewFocus.remember(e.currentTarget);void editPermission(item);}}>Permission</button><button disabled={busy||!!permission||!!inspection||!!auditCampaign} onClick={()=>void check(item)}>Check file</button><button disabled={busy||!!permission||!!auditCampaign||!!inspection} onClick={e=>{reviewFocus.remember(e.currentTarget);setAuditCampaign(item.campaign_id);}}>Audit campaign</button><button disabled={busy||!!permission||!!auditCampaign||!!inspection} onClick={e=>{reviewFocus.remember(e.currentTarget);setInspection(item);}}>Inspection history</button></>}
          </td></tr>)}</tbody></table></div>
      {result.items.length===0&&<p role="status">No matching records.</p>}
    </>}
    <p>{view==="sources"?"Stored permission records are not current file-byte verification. Use Permission to review or update the registered record; Check file verifies current local eligibility.":"No built-in video playback yet. Export verification is point-in-time, not a publishing grant."}</p>
  </section>;
}
