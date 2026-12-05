import {useState,useRef,useId} from "react";
import {readClipReview,validClipReviewRequest,clipReviewProfiles,type ClipReviewMode,type ClipReviewRequest,type ClipReviewResult} from "./backend";
const human=(s:string)=>s.replaceAll("_"," ");
export function ClipReviewPanel(){
  const [mode,setMode]=useState<ClipReviewMode>("timeline");
  const [campaign,setCampaign]=useState(""),[target,setTarget]=useState("");
  const [revision,setRevision]=useState(""),[digest,setDigest]=useState("");
  const [profile,setProfile]=useState("source-h264-aac-v1");
  const [caption,setCaption]=useState(""),[captionDigest,setCaptionDigest]=useState("");
  const [brand,setBrand]=useState(false),[template,setTemplate]=useState(""),[templateRevision,setTemplateRevision]=useState(""),[templateDigest,setTemplateDigest]=useState("");
  const [verify,setVerify]=useState(false),[busy,setBusy]=useState(false),[error,setError]=useState("");
  const [result,setResult]=useState<ClipReviewResult|null>(null);
  const lock=useRef(false),hint=useId();
  const clear=()=>{setResult(null);setError("");};
  const req:ClipReviewRequest={mode,campaign_id:campaign,target_id:target,options:mode==="export"?{verify_bytes:verify}:{
    revision:Number(revision),revision_sha256:digest,profile,...(mode==="composition"?{
    caption_revision:Number(caption),caption_sha256:captionDigest,template_id:brand?template:null,
    template_revision:brand?Number(templateRevision):null,template_sha256:brand?templateDigest:null}:{})}};
  const valid=validClipReviewRequest(req);
  const field=(label:string,value:string,set:(v:string)=>void,max:number)=><label>{label}<input required maxLength={max} value={value} disabled={busy} onChange={e=>{set(e.target.value);clear();}}/></label>;
  async function load(){
    if(lock.current||!valid)return;
    lock.current=true;setBusy(true);clear();
    try{setResult(await readClipReview(req));}
    catch{setError("Review unavailable or stale. Check the exact saved references, current local permission, and selected profile. Large file checks may exceed the desktop timeout.");}
    finally{lock.current=false;setBusy(false);}
  }
  return <section className="panel"><h2>Clip revision and export review</h2>
    <p>Advisory summaries only. Use exact saved identifiers and revision hashes from the local review commands. No rendering, editing, approval or publication occurs. Timeline and composition read source bytes; export hashing is optional.</p>
    <form className="campaign-editor" aria-busy={busy} onSubmit={e=>{e.preventDefault();void load();}}>
      <label>Review<select value={mode} disabled={busy} onChange={e=>{setMode(e.target.value as ClipReviewMode);setTarget("");setVerify(false);clear();}}>
        <option value="timeline">Saved timeline</option><option value="composition">Approved captions and branding</option><option value="export">Export quality and lineage</option></select></label>
      {field("Campaign ID",campaign,setCampaign,32)}
      {field(mode==="export"?"Export ID":"Candidate ID",target,setTarget,32)}
      {mode!=="export"&&<>{field("Timeline revision",revision,setRevision,5)}{field("Timeline revision SHA-256",digest,setDigest,64)}
        <label>Fixed render profile<select value={profile} disabled={busy} onChange={e=>{setProfile(e.target.value);clear();}}>{clipReviewProfiles.map(p=><option key={p}>{p}</option>)}</select></label></>}
      {mode==="composition"&&<>{field("Approved caption revision",caption,setCaption,5)}{field("Caption revision SHA-256",captionDigest,setCaptionDigest,64)}
        <label><input type="checkbox" checked={brand} disabled={busy} onChange={e=>{setBrand(e.target.checked);clear();}}/>Include saved branding</label>
        {brand&&<>{field("Template ID",template,setTemplate,32)}{field("Template revision",templateRevision,setTemplateRevision,5)}{field("Template SHA-256",templateDigest,setTemplateDigest,64)}</>}</>}
      {mode==="export"&&<label><input type="checkbox" checked={verify} disabled={busy} onChange={e=>{setVerify(e.target.checked);clear();}}/>Verify selected finalized export bytes</label>}
      <p id={hint}>{valid?"Ready for read-only review.":"Enter exact identifiers and saved revision references."}</p>
      <button disabled={busy||!valid} type="submit">{busy?"Checking…":"Review clip"}</button>
    </form>
    <p role="status">{busy?"Checking local records…":error||(result?"Review loaded.":"")}</p>
    {result&&<article className="campaign"><h3>Review summary</h3><p>Source bytes checked: {result.source_bytes_checked?"Yes":"No"}. Native rendering and decoded quality are not verified.</p>
      <dl>{Object.entries(result.summary).map(([k,v])=><div key={k}><dt>{human(k)}</dt><dd>{v===null?"Not available":typeof v==="boolean"?v?"Yes":"No":Array.isArray(v)?v.join(" × "):String(v)}</dd></div>)}</dl>
      <p>Recorded warnings / blockers: {result.notes.map(human).join("; ")||"None reported"}. This is not launch authorization or quality certification.</p></article>}
  </section>;
}
