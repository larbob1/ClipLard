import {useState,useRef,useId} from "react";
import {CampaignReviewSelector,type CampaignReviewSource} from "./CampaignReviewSelector";
import {validScopedReviewTarget,matchesLibraryReviewTarget,type LibraryReviewTarget} from "./campaignReviewSelection";
import {usableClipReferences,usableBrandingReference,recordedReferenceConflicts,type ClipReferences,type RecordedReferenceConflict} from "./clipReferenceContract";
import {describeClipProfile,profilesForClipReview,retainClipReviewProfile} from "./clipConsistency";
import {readClipReferences,readClipReview,validClipReviewRequest,type ClipReviewMode,type ClipReviewRequest,type ClipReviewResult} from "./backend";
const human=(s:string)=>s.replaceAll("_"," ");
const referenceMessages:Record<RecordedReferenceConflict,string>={
  scope_changed:"Recorded references belong to a different selection. Load the selected candidate again.",
  candidate_not_approved:"The recorded candidate is not approved. Refresh after a separate candidate review.",
  timeline_reference_mismatch:"Timeline reference does not match the recorded latest revision. Use the latest recorded reference if available.",
  caption_reference_mismatch:"Caption reference does not match a recorded approved latest revision. Use the latest approved reference if available.",
  branding_reference_mismatch:"Branding reference does not match a recorded current template. Select a matching template or omit branding."
};
type ReviewProps={source:CampaignReviewSource;pinned?:never}|{source?:never;pinned:LibraryReviewTarget};
export function ClipReviewPanel({source,pinned}:ReviewProps){
  const [mode,setMode]=useState<ClipReviewMode>(pinned?.kind==="export"?"export":"timeline");
  const [campaign,setCampaign]=useState(pinned?.campaignId??""),[target,setTarget]=useState(pinned?.targetId??"");
  const [revision,setRevision]=useState(""),[digest,setDigest]=useState("");
  const [profile,setProfile]=useState("source-h264-aac-v1");
  const [caption,setCaption]=useState(""),[captionDigest,setCaptionDigest]=useState("");
  const [brand,setBrand]=useState(false),[template,setTemplate]=useState(""),[templateRevision,setTemplateRevision]=useState(""),[templateDigest,setTemplateDigest]=useState("");
  const [verify,setVerify]=useState(false),[busy,setBusy]=useState(false),[error,setError]=useState("");
  const [result,setResult]=useState<ClipReviewResult|null>(null);
  const [references,setReferences]=useState<ClipReferences|null>(null);
  const [lookup,setLookup]=useState(false);
  const [lookupError,setLookupError]=useState("");
  const [brandChoice,setBrandChoice]=useState("");
  const lock=useRef(false),hint=useId();
  const clear=()=>{setResult(null);setError("");};
  const req:ClipReviewRequest={mode,campaign_id:campaign,target_id:target,options:mode==="export"?{verify_bytes:verify}:{
    revision:Number(revision),revision_sha256:digest,profile,...(mode==="composition"?{
    caption_revision:Number(caption),caption_sha256:captionDigest,template_id:brand?template:null,
    template_revision:brand?Number(templateRevision):null,template_sha256:brand?templateDigest:null}:{})}};
  const scoped=pinned?matchesLibraryReviewTarget(pinned,mode,campaign,target):!!source&&validScopedReviewTarget(source.status,source.loading,campaign,target);
  const conflicts=recordedReferenceConflicts(references,campaign,target,mode,req.options);
  const valid=scoped&&conflicts.length===0&&validClipReviewRequest(req);
  const usable=usableClipReferences(references,campaign,target,mode);
  const blocked=busy||lookup;
  const chosenBrand=usableBrandingReference(references,campaign,target,mode,brandChoice);
  const availableProfiles=profilesForClipReview(mode);
  const profileInfo=describeClipProfile(profile);
  function clearRevisionFields(){
    setRevision("");setDigest("");setCaption("");setCaptionDigest("");
    setTemplate("");setTemplateRevision("");setTemplateDigest("");setBrandChoice("");
  }
  function clearReferences(){
    setReferences(null);setLookupError("");clearRevisionFields();
    if(!pinned)setTarget("");
    setBrand(false);setVerify(false);clear();
  }
  const field=(label:string,value:string,set:(v:string)=>void,max:number)=><label>{label}<input required maxLength={max} value={value} disabled={blocked} onChange={e=>{set(e.target.value);clear();}}/></label>;
  async function loadReferences(){
    if(lock.current||!scoped||mode==="export")return;
    lock.current=true;setLookup(true);setReferences(null);setLookupError("");setBrandChoice("");clear();
    try{setReferences(await readClipReferences(campaign,target));}
    catch{clearRevisionFields();setLookupError("Recorded references unavailable. Previous revision fields were cleared. Retry or enter exact saved references manually.");}
    finally{lock.current=false;setLookup(false);}
  }
  async function load(){
    if(lock.current||!valid)return;
    lock.current=true;setBusy(true);clear();
    try{setResult(await readClipReview(req));}
    catch{setError("Review unavailable or stale. Check the exact saved references, current local permission, and selected profile. Large file checks may exceed the desktop timeout.");}
    finally{lock.current=false;setBusy(false);}
  }
  return <section className="panel"><h2>Clip revision and export review</h2>
    <p>Advisory summaries only. Load recorded timeline and caption references or enter exact saved identifiers and revision hashes manually. No rendering, editing, approval or publication occurs. Timeline and composition read source bytes; export hashing is optional.</p>
    <form className="campaign-editor" aria-busy={blocked} onSubmit={e=>{e.preventDefault();void load();}}>
      <label>Review<select value={mode} disabled={blocked} onChange={e=>{const next=e.target.value as ClipReviewMode;setMode(next);setProfile(retainClipReviewProfile(next,profile));clearReferences();}}>
        {pinned?.kind!=="export"&&<><option value="timeline">Saved timeline</option><option value="composition">Approved captions and branding</option></>}
        {pinned?.kind!=="candidate"&&<option value="export">Export quality and lineage</option>}</select></label>
      {pinned?<><p>Selected campaign: <code>{campaign}</code></p><p>Selected {pinned.kind}: <code>{target}</code></p>
        <p>Selected from the library record. Current eligibility and exact saved revision references are checked separately.</p></>:source&&<>
        <CampaignReviewSelector source={source} value={campaign} busy={blocked} onChange={id=>{setCampaign(id);clearReferences();}}/>
        {field(mode==="export"?"Export ID":"Candidate ID",target,id=>{clearReferences();setTarget(id);},32)}</>}
      {mode!=="export"&&<div className="campaign"><h3>Saved revision references</h3>
        <p>Recorded latest references only. Current permission, payload integrity and source bytes are not checked by this lookup. Using a reference does not run a review.</p>
        <button type="button" disabled={blocked||!scoped} onClick={()=>void loadReferences()}>{lookup?"Loading references…":"Load recorded references"}</button>
        <p role="status">{lookup?"Loading recorded metadata…":lookupError||(references?"Recorded references loaded.":"")}</p>
        {references&&<><p>Candidate state: {references.candidate_state}. Observed {new Date(references.observed_at*1000).toISOString()}.</p>
          <p>Timeline: {references.timeline?"Revision "+references.timeline.revision:"None saved"}</p>
          <button type="button" disabled={blocked||!usable.timeline} onClick={()=>{if(usable.timeline){setRevision(String(usable.timeline.revision));setDigest(usable.timeline.sha256);clear();}}}>Use recorded timeline reference</button>
          {mode==="composition"&&<><p>Caption: {references.caption?"Revision "+references.caption.revision+(references.caption.approved_at===null?" — not approved":" — recorded approval"):"None saved"}</p>
            <button type="button" disabled={blocked||!usable.caption} onClick={()=>{if(usable.caption){setCaption(String(usable.caption.revision));setCaptionDigest(usable.caption.sha256);clear();}}}>Use recorded approved caption reference</button></>}
        </>}
      </div>}
      {mode!=="export"&&<>{field("Timeline revision",revision,setRevision,5)}{field("Timeline revision SHA-256",digest,setDigest,64)}
        <label>Fixed render profile<select required value={profile} disabled={blocked} onChange={e=>{setProfile(e.target.value);clear();}}><option value="">Select a profile</option>{availableProfiles.map(p=><option key={p} value={p}>{p}</option>)}</select></label>
        {mode==="composition"&&<p>Only caption-enabled profiles are available for composition. Any branding template must use the same caption style.</p>}
        {profileInfo&&<div className="campaign"><h3>Selected profile requirements</h3><dl>
          <dt>Output layout</dt><dd>{profileInfo.vertical?"1080 × 1920 vertical":"Source aspect ratio"}</dd>
          <dt>Caption style</dt><dd>{profileInfo.style??"No captions"}</dd>
          <dt>Encoder</dt><dd>{profileInfo.encoder==="h264_nvenc"?"NVIDIA NVENC H.264":"CPU libx264 H.264"}</dd>
          <dt>Saved crop geometry</dt><dd>{profileInfo.dynamic?"Requires an edited crop plan and keyframes":"Requires no edited crop plan"}</dd>
        </dl><p>Recorded references do not verify crop compatibility, caption timing, branding style or encoder availability. The separate review checks applicable saved records; native render capability remains unverified.</p></div>}</>}
      {mode==="composition"&&<>{field("Approved caption revision",caption,setCaption,5)}{field("Caption revision SHA-256",captionDigest,setCaptionDigest,64)}
        <label><input type="checkbox" checked={brand} disabled={blocked} onChange={e=>{setBrand(e.target.checked);clear();}}/>Include saved branding</label>
        {brand&&<>{references&&<div className="campaign"><h3>Recorded branding templates</h3>
          <p>Current recorded template heads only; names, payloads, caption-style compatibility and logo bytes are not inspected.</p>
          <label>Template reference<select value={brandChoice} disabled={blocked||!scoped||references.branding.length===0}
            onChange={e=>setBrandChoice(e.target.value)}>
            <option value="">Select a recorded template</option>
            {references.branding.map(item=><option key={item.template_id} value={item.template_id}>{item.template_id} — revision {item.revision}</option>)}
          </select></label>
          <button type="button" disabled={blocked||!scoped||!chosenBrand} onClick={()=>{if(chosenBrand){setTemplate(chosenBrand.template_id);setTemplateRevision(String(chosenBrand.revision));setTemplateDigest(chosenBrand.sha256);clear();}}}>Use recorded branding reference</button>
          <p>{references.branding.length===0?"No recorded templates.":references.branding_truncated?"First 25 template IDs shown. Enter other exact references manually.":"All recorded template IDs shown."}</p>
        </div>}{field("Template ID",template,setTemplate,32)}{field("Template revision",templateRevision,setTemplateRevision,5)}{field("Template SHA-256",templateDigest,setTemplateDigest,64)}</>}</>}
      {mode==="export"&&<label><input type="checkbox" checked={verify} disabled={blocked} onChange={e=>{setVerify(e.target.checked);clear();}}/>Verify selected finalized export bytes</label>}
      {conflicts.length>0&&<div className="campaign" role="status"><h3>Recorded reference conflicts</h3>
        <ul>{conflicts.map(code=><li key={code}>{referenceMessages[code]}</li>)}</ul>
        <p>These checks use the last loaded snapshot only. The final review independently verifies current records and eligibility.</p>
      </div>}
      <p id={hint}>{valid?"Ready to submit read-only review (not verified).":!scoped?"Select a campaign and target.":mode!=="export"&&!availableProfiles.includes(profile)?"Select a compatible fixed render profile.":conflicts.length?"Resolve the recorded reference conflicts before submitting.":"Enter the required exact saved revision references."}</p>
      <button aria-describedby={hint} disabled={blocked||!valid} type="submit">{busy?"Checking…":"Review clip"}</button>
    </form>
    <p role="status">{busy?"Checking local records…":error||(result?"Review loaded.":"")}</p>
    {result&&<article className="campaign"><h3>Review summary</h3><p>Campaign ID: <code>{campaign}</code></p><p>{mode==="export"?"Export":"Candidate"} ID: <code>{target}</code></p><p>Source bytes checked: {result.source_bytes_checked?"Yes":"No"}. Native rendering and decoded quality are not verified.</p>
      <dl>{Object.entries(result.summary).map(([k,v])=><div key={k}><dt>{human(k)}</dt><dd>{v===null?"Not available":typeof v==="boolean"?v?"Yes":"No":Array.isArray(v)?v.join(" × "):String(v)}</dd></div>)}</dl>
      <p>Recorded warnings / blockers: {result.notes.map(human).join("; ")||"None reported"}. This is not launch authorization or quality certification.</p></article>}
  </section>;
}
