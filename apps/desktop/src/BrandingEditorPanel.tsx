import {useRef,useState} from "react";
import {reviewBrandingEdit} from "./backend";
import {brandingPreparation,matchesBrandingPreparation,brandingConfirmedSave,validBrandingColor,validBrandingFont,validBrandingStyle,type BrandingItem,type BrandingSettings,type BrandingEditorResult} from "./brandingInventoryContract";
import type {BrandingWriteController} from "./useBrandingWriteSession";
export type BrandingSelection={campaign_id:string;template_id:string;head:BrandingItem|null;observed_at:number};
const defaults:BrandingSettings={name:"New template",font:"sans",color:"#FFFFFF",caption_style:"outline"};
const fonts={sans:"sans-serif",serif:"serif",mono:"monospace"};
export function BrandingEditorPanel({selection,available,controller,onClose,onWriteStart}:{selection:BrandingSelection;available:boolean;controller:BrandingWriteController;onClose:()=>void;onWriteStart:()=>void}){
  const [settings,setSettings]=useState<BrandingSettings>(selection.head?{name:selection.head.name,font:selection.head.font,color:selection.head.color,caption_style:selection.head.caption_style}:defaults);
  const [prepared,setPrepared]=useState<BrandingEditorResult|null>(null),[ack,setAck]=useState(false),[busy,setBusy]=useState(false),[error,setError]=useState("");
  const lock=useRef(false);
  const blocked=busy||!available||controller.state.state!=="idle";
  const request=brandingPreparation(selection.campaign_id,selection.template_id,selection.head,settings);
  const visible=available&&request&&prepared&&matchesBrandingPreparation(prepared,request,selection.head,selection.observed_at)?prepared:null;
  const save=visible&&request?brandingConfirmedSave(visible,request,ack):null;
  function edit(next:BrandingSettings){if(lock.current||blocked)return;setSettings(next);setPrepared(null);setAck(false);setError("");}
  async function prepare(){
    if(lock.current||blocked||!request)return;
    lock.current=true;setBusy(true);setPrepared(null);setAck(false);setError("");
    try{
      const result=await reviewBrandingEdit(request);
      if(!matchesBrandingPreparation(result,request,selection.head,selection.observed_at))throw Error("Branding head changed");
      setPrepared(result);
    }catch{setError("Preparation unavailable or recorded head changed. Close the editor and refresh the inventory before another attempt.");}
    finally{lock.current=false;setBusy(false);}
  }
  async function submit(){
    if(lock.current||blocked||!visible||!save)return;
    lock.current=true;onWriteStart();setBusy(true);setPrepared(null);setAck(false);
    try{await controller.submit(save,visible);}
    finally{lock.current=false;setBusy(false);}
  }
  return <section className="campaign" aria-label="Metadata-only branding editor">
    <h3>{selection.head?"Edit recorded branding template":"Create logo-free branding template"}</h3>
    <p>Template <code>{selection.template_id}</code> · revision {selection.head?.revision??0}.</p>
    <p>Saving appends a revision. No logo selection, font installation, actual media rendering or publishing is performed.</p>
    <form className="campaign-editor" aria-busy={busy} onSubmit={e=>{e.preventDefault();void prepare();}}>
      <label>Template name<input required maxLength={64} value={settings.name} disabled={blocked} onChange={e=>edit({...settings,name:e.target.value})}/></label>
      <p>Use 1–64 letters A–Z, numbers, spaces, underscores or hyphens.</p>
      <label>Font<select value={settings.font} disabled={blocked} onChange={e=>{if(validBrandingFont(e.target.value))edit({...settings,font:e.target.value});}}>
        <option value="sans">Sans (DejaVu Sans preset)</option><option value="serif">Serif (DejaVu Serif preset)</option><option value="mono">Monospace (DejaVu Sans Mono preset)</option></select></label>
      <label>Caption color (uppercase RGB)<input required maxLength={7} value={settings.color} disabled={blocked} onChange={e=>edit({...settings,color:e.target.value.toUpperCase()})}/></label>
      <label>Choose color<input type="color" value={validBrandingColor(settings.color)?settings.color.toLowerCase():"#ffffff"} disabled={blocked} onChange={e=>edit({...settings,color:e.target.value.toUpperCase()})}/></label>
      <label>Caption style<select value={settings.caption_style} disabled={blocked} onChange={e=>{if(validBrandingStyle(e.target.value))edit({...settings,caption_style:e.target.value});}}>
        <option value="outline">Outline</option><option value="box">Box</option><option value="word-highlight">Word highlight</option><option value="word-pop">Word pop</option></select></label>
      <button type="submit" disabled={blocked||!request}>Prepare exact branding revision (read only)</button>
      <button type="button" disabled={busy} onClick={onClose}>Close editor</button>
    </form>
    <p role="status">{busy?"Checking local branding records…":error||(!available?"Campaign selection changed. Close and reload.":!request?"Enter valid template settings.":visible?"Exact plan verified. Review before saving.":"No prepared revision.")}</p>
    <h4>Illustrative caption sample</h4>
    <div role="img" aria-label="Static example caption on a portrait background" style={{aspectRatio:"9 / 16",maxWidth:180,background:"#292c35",display:"flex",alignItems:"flex-end",justifyContent:"center",padding:"16px 8px 36px",boxSizing:"border-box"}}>
      <span style={{color:validBrandingColor(settings.color)?settings.color:"#FFFFFF",fontFamily:fonts[settings.font],fontWeight:700,background:settings.caption_style==="box"?"#101010":"transparent",textShadow:"1px 1px 2px black,-1px -1px 2px black",textAlign:"center"}}>{settings.caption_style==="word-pop"?"Example": "Example caption"}</span>
    </div>
    <p>Browser font fallback and static styling only; not actual ASS glyphs, animation or video.</p>
    {visible&&<div className="campaign">
      <h4>Prepared revision {visible.plan.next_revision}</h4>
      <p>{visible.plan.config.name} · {visible.plan.config.font} · {visible.plan.config.color} · {visible.plan.config.caption_style} · No logo.</p>
      <p>Payload SHA-256: <code>{visible.plan.payload_sha256}</code></p><p>Plan SHA-256: <code>{visible.plan.plan_sha256}</code></p>
      <label><input type="checkbox" checked={ack} disabled={blocked} onChange={e=>setAck(e.target.checked)}/>I reviewed these exact settings and confirm saving this local revision.</label>
      <button type="button" disabled={blocked||!save} onClick={()=>void submit()}>Confirm branding save</button>
    </div>}
  </section>;
}
export function BrandingWriteSessionPanel({controller,onClips,onDismissed}:{controller:BrandingWriteController;onClips:()=>void;onDismissed:()=>void}){
  const [ack,setAck]=useState(false),s=controller.state;
  if(s.state==="idle")return null;
  const check=controller.recovery,checking=check.state==="checking";
  return <section className="panel" aria-label="Branding write session">
    <h2>Branding save — {s.state}</h2>
    <p>Campaign <code>{s.reference.campaign_id}</code> · Template <code>{s.reference.template_id}</code> · Revision {s.reference.revision}.</p>
    <p>Expected payload SHA-256: <code>{s.reference.sha256}</code></p>
    <p role="status">{s.state==="pending"?"Waiting for exact save receipt.":s.state==="verified"?"Exact receipt verified. Refresh the inventory before editing again.":"The save may have written locally. Do not retry. Inspect the exact historical record before further branding writes."}</p>
    {s.state==="verified"&&<><label><input type="checkbox" checked={ack} onChange={e=>setAck(e.target.checked)}/>I reviewed the verified receipt.</label><button type="button" disabled={!ack} onClick={()=>{if(controller.dismiss(ack)){setAck(false);onDismissed();}}}>Dismiss receipt and require fresh inventory</button></>}
    {s.state==="uncertain"&&<>
      <button type="button" disabled={checking} onClick={()=>{setAck(false);void controller.inspect();}}>{checking?"Inspecting branding history…":"Inspect exact historical revision (read only)"}</button>
      <p role="status">{checking?"Checking stored revision payload integrity.":check.state==="unavailable"?"Inspection unavailable; no outcome inferred. Retry only the read-only inspection.":check.state==="observed"?"Recorded observation available; original save remains uncertain.":""}</p>
      {check.state==="observed"&&<>
        <p>Observed {new Date(check.result.observed_at*1000).toISOString()} · {check.result.status}.</p>
        <p>Target revision: {check.result.target?.revision??"Absent"} · <code>{check.result.target?.sha256??"No digest"}</code></p>
        {check.result.target&&<p>Target created {new Date(check.result.target.created_at*1000).toISOString()} · {check.result.target.logo_present?"Logo recorded":"No logo recorded"}.</p>}
        <p>Latest recorded head: {check.result.head?.revision??"None"} · <code>{check.result.head?.sha256??"No digest"}</code></p>
        {check.result.head&&<p>Head created {new Date(check.result.head.created_at*1000).toISOString()} · {check.result.head.logo_present?"Logo recorded":"No logo recorded"}.</p>}
        <p>Recorded payloads were checked, not logo bytes or native compatibility. The plan digest is an echoed reference, not a stored receipt. A matching record does not prove which save created it; absence does not prove failure.</p>
        <label><input type="checkbox" checked={ack} onChange={e=>setAck(e.target.checked)}/>I reviewed this observation and understand the original save remains uncertain.</label>
        <button type="button" disabled={!ack} onClick={()=>{if(controller.dismiss(ack)){setAck(false);onDismissed();}}}>Acknowledge observation and require fresh inventory</button>
      </>}
    </>}
    <button type="button" onClick={onClips}>Open Clips</button>
    <p>App-session guard only, not restart durable. No automatic retry or publishing.</p>
  </section>;
}
