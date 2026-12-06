// Recorded metadata only. Logo bytes and paths never cross this boundary.
export type BrandingInventoryRequest={campaign_id:string;page:number};
export type BrandingFont="sans"|"serif"|"mono";
export type BrandingStyle="outline"|"box"|"word-highlight"|"word-pop";
export type BrandingLogo={sha256:string;width:number;height:number};
export type BrandingItem={template_id:string;revision:number;sha256:string;created_at:number;name:string;font:BrandingFont;color:string;caption_style:BrandingStyle;logo:BrandingLogo|null};
export type BrandingInventory={selection:BrandingInventoryRequest;observed_at:number;page:number;page_size:25;page_limit:40000;total:number;browsing_limited:boolean;items:BrandingItem[]};
const obj=(v:unknown):v is Record<string,unknown>=>typeof v==="object"&&v!==null&&!Array.isArray(v);
const exact=(v:Record<string,unknown>,keys:readonly string[])=>Object.keys(v).length===keys.length&&keys.every(k=>Object.hasOwn(v,k));
const int=(v:unknown,min:number,max:number):v is number=>typeof v==="number"&&Number.isSafeInteger(v)&&v>=min&&v<=max;
const hex=(v:unknown,n:number):v is string=>typeof v==="string"&&v.length===n&&!/[^0-9a-f]/.test(v);
export const validBrandingName=(v:unknown):v is string=>typeof v==="string"&&v.length>=1&&v.length<=64&&!!v.trim()&&!/[^A-Za-z0-9 _-]/.test(v);
export const validBrandingFont=(v:unknown):v is BrandingFont=>v==="sans"||v==="serif"||v==="mono";
export const validBrandingStyle=(v:unknown):v is BrandingStyle=>v==="outline"||v==="box"||v==="word-highlight"||v==="word-pop";
export const validBrandingColor=(v:unknown):v is string=>typeof v==="string"&&v.length===7&&v[0]==="#"&&!/[^0-9A-F]/.test(v.slice(1));
export function validBrandingInventoryRequest(v:unknown):v is BrandingInventoryRequest{
  return obj(v)&&exact(v,["campaign_id","page"])&&hex(v.campaign_id,32)&&int(v.page,0,40000);
}
export function parseBrandingInventory(v:unknown,r:BrandingInventoryRequest):BrandingInventory{
  const flags=["logo_bytes_checked","logo_paths_disclosed","revision_written","native_render_verified","rendering_enabled","publishing_enabled"];
  if(!validBrandingInventoryRequest(r)||!obj(v)||!exact(v,["schema_version","campaign_id","observed_at","page","page_size","page_limit","total","browsing_limited","items","read_only","recorded_only","recorded_payloads_checked",...flags])||
    v.schema_version!==1||v.campaign_id!==r.campaign_id||!int(v.observed_at,0,4102444800)||v.page_size!==25||v.page_limit!==40000||
    !int(v.total,0,Number.MAX_SAFE_INTEGER)||!int(v.page,0,40000)||v.page!==Math.min(r.page,Math.max(0,Math.floor((v.total-1)/25)))||
    v.browsing_limited!==(v.total>1000025)||!Array.isArray(v.items)||v.items.length!==Math.min(25,Math.max(0,v.total-v.page*25))||
    v.read_only!==true||v.recorded_only!==true||v.recorded_payloads_checked!==true||!flags.every(k=>v[k]===false))throw Error("Invalid branding inventory");
  const items:BrandingItem[]=[];
  for(const x of v.items){
    if(!obj(x)||!exact(x,["template_id","revision","sha256","created_at","name","font","color","caption_style","logo"])||
      !hex(x.template_id,32)||!int(x.revision,1,10000)||!hex(x.sha256,64)||!int(x.created_at,0,v.observed_at)||
      !validBrandingName(x.name)||!validBrandingFont(x.font)||!validBrandingColor(x.color)||!validBrandingStyle(x.caption_style)||
      (items.length>0&&items[items.length-1].template_id>=x.template_id))throw Error("Invalid recorded branding head");
    let logo:BrandingLogo|null=null;
    if(x.logo!==null){
      if(!obj(x.logo)||!exact(x.logo,["sha256","width","height"])||!hex(x.logo.sha256,64)||!int(x.logo.width,1,1024)||!int(x.logo.height,1,1024))throw Error("Invalid recorded logo metadata");
      logo={sha256:x.logo.sha256,width:x.logo.width,height:x.logo.height};
    }
    items.push({template_id:x.template_id,revision:x.revision,sha256:x.sha256,created_at:x.created_at,name:x.name,font:x.font,color:x.color,caption_style:x.caption_style,logo});
  }
  return {selection:{...r},observed_at:v.observed_at,page:v.page,page_size:25,page_limit:40000,total:v.total,browsing_limited:v.browsing_limited,items};
}
export function visibleBrandingInventory(result:BrandingInventory|null,request:BrandingInventoryRequest,available:boolean):BrandingInventory|null{
  return available&&result&&validBrandingInventoryRequest(request)&&result.selection.campaign_id===request.campaign_id&&result.selection.page===request.page?result:null;
}
export function brandingPageNavigation(result:BrandingInventory|null):{previous:boolean;next:boolean}{
  return {previous:!!result&&result.page>0,next:!!result&&result.page<result.page_limit&&(result.page+1)*result.page_size<result.total};
}

export type BrandingSettings={name:string;font:BrandingFont;color:string;caption_style:BrandingStyle};
export type BrandingConfig=BrandingSettings&{schema_version:1;logo:null};
export type BrandingHead=BrandingItem&{logo:null};
export type BrandingFence={campaign_id:string;template_id:string;expected_revision:number;expected_head_sha256:string|null};
export type BrandingPrepareRequest=BrandingFence&BrandingSettings&{mode:"prepare"};
export type BrandingSaveRequest=BrandingFence&BrandingSettings&{mode:"save";confirmed:true;plan_sha256:string};
export type BrandingEditorRequest=BrandingPrepareRequest|BrandingSaveRequest;
export type BrandingPlan=BrandingFence&{next_revision:number;config:BrandingConfig;payload_sha256:string;plan_sha256:string};
export type BrandingEditorResult={mode:BrandingEditorRequest["mode"];campaign_id:string;template_id:string;observed_at:number;previous_head:BrandingHead|null;head:BrandingHead|null;plan:BrandingPlan};
function settings(v:Record<string,unknown>):BrandingSettings{
  if(!validBrandingName(v.name)||!validBrandingFont(v.font)||!validBrandingColor(v.color)||!validBrandingStyle(v.caption_style))throw Error("Invalid branding settings");
  return {name:v.name,font:v.font,color:v.color,caption_style:v.caption_style};
}
export function validBrandingEditorRequest(v:unknown):v is BrandingEditorRequest{
  if(!obj(v)||(v.mode!=="prepare"&&v.mode!=="save"))return false;
  const keys=["mode","campaign_id","template_id","expected_revision","expected_head_sha256","name","font","color","caption_style"];
  if(v.mode==="save")keys.push("confirmed","plan_sha256");
  return exact(v,keys)&&hex(v.campaign_id,32)&&hex(v.template_id,32)&&int(v.expected_revision,0,9999)&&
    (v.expected_revision===0?v.expected_head_sha256===null:hex(v.expected_head_sha256,64))&&
    validBrandingName(v.name)&&validBrandingFont(v.font)&&validBrandingColor(v.color)&&validBrandingStyle(v.caption_style)&&
    (v.mode==="prepare"||v.confirmed===true&&hex(v.plan_sha256,64))&&new TextEncoder().encode(JSON.stringify(v)).length<=2048;
}
// All validated branding fields and keys are ASCII; sorted JSON matches Python.
export function canonicalBrandingValue(v:unknown):string{
  function sorted(x:unknown):unknown{
    if(Array.isArray(x))return x.map(sorted);
    if(obj(x))return Object.fromEntries(Object.keys(x).sort().map(k=>[k,sorted(x[k])]));
    return x;
  }
  return JSON.stringify(sorted(v));
}
export function canonicalBrandingConfig(v:BrandingSettings):string{
  return canonicalBrandingValue({schema_version:1,name:v.name,font:v.font,color:v.color,caption_style:v.caption_style,logo:null});
}
export function canonicalBrandingPlan(p:BrandingPlan):string{
  const {plan_sha256:_,...body}=p;
  return canonicalBrandingValue(body);
}
function editorHead(v:unknown,tid:string,now:number):BrandingHead|null{
  if(v===null)return null;
  if(!obj(v)||!exact(v,["template_id","revision","sha256","created_at","name","font","color","caption_style","logo"])||
    v.template_id!==tid||!int(v.revision,1,10000)||!hex(v.sha256,64)||!int(v.created_at,0,now)||v.logo!==null)throw Error("Invalid logo-free branding head");
  return {template_id:tid,revision:v.revision,sha256:v.sha256,created_at:v.created_at,...settings(v),logo:null};
}
export function parseBrandingEditor(v:unknown,r:BrandingEditorRequest):BrandingEditorResult{
  const flags=["logo_bytes_checked","logo_paths_disclosed","logo_changed","media_rendered","native_render_verified","rendering_enabled","publishing_enabled"];
  if(!validBrandingEditorRequest(r)||!obj(v)||!exact(v,["schema_version","mode","campaign_id","template_id","observed_at","previous_head","head","plan","read_only","revision_written","metadata_only",...flags])||
    v.schema_version!==1||v.mode!==r.mode||v.campaign_id!==r.campaign_id||v.template_id!==r.template_id||
    !int(v.observed_at,0,4102444800)||v.read_only!==(r.mode==="prepare")||v.revision_written!==(r.mode==="save")||
    v.metadata_only!==true||!flags.every(k=>v[k]===false)||!obj(v.plan))throw Error("Invalid branding editor response");
  const before=editorHead(v.previous_head,r.template_id,v.observed_at),head=editorHead(v.head,r.template_id,v.observed_at);
  if((before?.revision??0)!==r.expected_revision||(before?.sha256??null)!==r.expected_head_sha256)throw Error("Branding previous head mismatch");
  const p=v.plan;
  if(!exact(p,["campaign_id","template_id","expected_revision","expected_head_sha256","next_revision","config","payload_sha256","plan_sha256"])||
    p.campaign_id!==r.campaign_id||p.template_id!==r.template_id||p.expected_revision!==r.expected_revision||
    p.expected_head_sha256!==r.expected_head_sha256||p.next_revision!==r.expected_revision+1||!hex(p.payload_sha256,64)||!hex(p.plan_sha256,64)||
    !obj(p.config)||!exact(p.config,["schema_version","name","font","color","caption_style","logo"])||p.config.schema_version!==1||p.config.logo!==null)
    throw Error("Invalid branding preparation plan");
  const config:BrandingConfig={schema_version:1,...settings(p.config),logo:null};
  if(canonicalBrandingConfig(config)!==canonicalBrandingConfig(r))throw Error("Branding configuration mismatch");
  const plan:BrandingPlan={campaign_id:r.campaign_id,template_id:r.template_id,expected_revision:r.expected_revision,expected_head_sha256:r.expected_head_sha256,
    next_revision:r.expected_revision+1,config,payload_sha256:p.payload_sha256,plan_sha256:p.plan_sha256};
  if(r.mode==="prepare"){
    if(canonicalBrandingValue(before)!==canonicalBrandingValue(head))throw Error("Preparation changed branding head");
  }else if(!head||head.revision!==plan.next_revision||head.sha256!==plan.payload_sha256||head.created_at!==v.observed_at||
    canonicalBrandingConfig(head)!==canonicalBrandingConfig(config)||plan.plan_sha256!==r.plan_sha256)throw Error("Branding save receipt mismatch");
  return {mode:r.mode,campaign_id:r.campaign_id,template_id:r.template_id,observed_at:v.observed_at,previous_head:before,head,plan};
}
export async function verifyBrandingEditor(v:unknown,r:BrandingEditorRequest,hash:(s:string)=>Promise<string>):Promise<BrandingEditorResult>{
  const result=parseBrandingEditor(v,r);
  for(const head of [result.previous_head,result.head]){
    if(head&&await hash(canonicalBrandingConfig(head))!==head.sha256)throw Error("Branding head digest mismatch");
  }
  if(await hash(canonicalBrandingConfig(result.plan.config))!==result.plan.payload_sha256||
    await hash(canonicalBrandingPlan(result.plan))!==result.plan.plan_sha256)throw Error("Branding plan digest mismatch");
  return result;
}
export function brandingConfirmedSave(prepared:BrandingEditorResult,request:BrandingPrepareRequest,confirmed:boolean):BrandingSaveRequest|null{
  if(!confirmed||prepared.mode!=="prepare"||!validBrandingEditorRequest(request)||request.mode!=="prepare")return null;
  const p=prepared.plan;
  if(prepared.campaign_id!==request.campaign_id||prepared.template_id!==request.template_id||
    p.campaign_id!==request.campaign_id||p.template_id!==request.template_id||p.expected_revision!==request.expected_revision||
    p.expected_head_sha256!==request.expected_head_sha256||p.next_revision!==request.expected_revision+1||
    canonicalBrandingConfig(p.config)!==canonicalBrandingConfig(request))return null;
  const save:BrandingSaveRequest={...request,mode:"save",confirmed:true,plan_sha256:p.plan_sha256};
  return validBrandingEditorRequest(save)?save:null;
}

export type BrandingWriteReference={campaign_id:string;template_id:string;revision:number;sha256:string;plan_sha256:string};
export type BrandingWriteSession={state:"idle"}|{state:"pending"|"verified"|"uncertain";reference:BrandingWriteReference};
export function brandingPreparation(campaign:string,template:string,head:BrandingItem|null,settings:BrandingSettings):BrandingPrepareRequest|null{
  if(head&&(head.template_id!==template||head.logo!==null))return null;
  const r:BrandingPrepareRequest={mode:"prepare",campaign_id:campaign,template_id:template,expected_revision:head?.revision??0,
    expected_head_sha256:head?.sha256??null,name:settings.name,font:settings.font,color:settings.color,caption_style:settings.caption_style};
  return validBrandingEditorRequest(r)?r:null;
}
export function matchesBrandingPreparation(result:BrandingEditorResult,request:BrandingPrepareRequest,head:BrandingItem|null,observed:number):boolean{
  return result.observed_at>=observed&&canonicalBrandingValue(result.previous_head)===canonicalBrandingValue(head)&&
    brandingConfirmedSave(result,request,true)!==null;
}
export function beginBrandingWrite(owner:BrandingWriteSession,request:BrandingSaveRequest,prepared:BrandingEditorResult):BrandingWriteSession|null{
  if(owner.state!=="idle"||!validBrandingEditorRequest(request)||request.mode!=="save")return null;
  const {confirmed,plan_sha256,...rest}=request;
  const expected=brandingConfirmedSave(prepared,{...rest,mode:"prepare"},confirmed);
  if(!expected||canonicalBrandingValue(expected)!==canonicalBrandingValue(request))return null;
  return {state:"pending",reference:{campaign_id:request.campaign_id,template_id:request.template_id,revision:prepared.plan.next_revision,
    sha256:prepared.plan.payload_sha256,plan_sha256}};
}
export function settleBrandingWrite(owner:BrandingWriteSession,pending:BrandingWriteSession,result:BrandingEditorResult|null,prepared:BrandingEditorResult):BrandingWriteSession{
  if(owner!==pending||pending.state!=="pending")return owner;
  const r=pending.reference;
  const matched=result?.mode==="save"&&result.campaign_id===r.campaign_id&&result.template_id===r.template_id&&
    result.observed_at>=prepared.observed_at&&result.head?.revision===r.revision&&result.head.sha256===r.sha256&&
    result.head.created_at===result.observed_at&&result.head.logo===null&&
    canonicalBrandingConfig(result.head)===canonicalBrandingConfig(prepared.plan.config)&&
    canonicalBrandingValue(result.previous_head)===canonicalBrandingValue(prepared.previous_head)&&
    result.plan.plan_sha256===r.plan_sha256&&canonicalBrandingValue(result.plan)===canonicalBrandingValue(prepared.plan);
  return {state:matched?"verified":"uncertain",reference:r};
}
export function dismissBrandingWrite(owner:BrandingWriteSession,ack:boolean):BrandingWriteSession{
  return owner.state==="verified"&&ack===true?{state:"idle"}:owner;
}

export type BrandingRecordedReference={template_id:string;revision:number;sha256:string;created_at:number;logo_present:boolean};
export type BrandingRecoveryResult={reference:BrandingWriteReference;observed_at:number;target:BrandingRecordedReference|null;head:BrandingRecordedReference|null;status:"matching"|"conflicting"|"absent"};
export type BrandingRecoverySession={state:"idle"}|{state:"checking"|"unavailable";owner:BrandingWriteSession}|{state:"observed";owner:BrandingWriteSession;result:BrandingRecoveryResult};
export function validBrandingRecoveryReference(v:unknown):v is BrandingWriteReference{
  return obj(v)&&exact(v,["campaign_id","template_id","revision","sha256","plan_sha256"])&&hex(v.campaign_id,32)&&hex(v.template_id,32)&&
    int(v.revision,1,10000)&&hex(v.sha256,64)&&hex(v.plan_sha256,64);
}
export function parseBrandingRecovery(v:unknown,r:BrandingWriteReference):BrandingRecoveryResult{
  const flags=["logo_bytes_checked","logo_paths_disclosed","settings_disclosed","write_attempt_verified","absence_proves_failure","revision_written","rendering_enabled","publishing_enabled"];
  if(!validBrandingRecoveryReference(r)||!obj(v)||!exact(v,["schema_version","reference","observed_at","target","head","status","read_only","recorded_only","recorded_payloads_checked",...flags])||
    v.schema_version!==1||!validBrandingRecoveryReference(v.reference)||canonicalBrandingValue(v.reference)!==canonicalBrandingValue(r)||
    !int(v.observed_at,0,4102444800)||v.read_only!==true||v.recorded_only!==true||v.recorded_payloads_checked!==true||!flags.every(k=>v[k]===false))
    throw Error("Invalid branding recovery response");
  const now=v.observed_at;
  function row(x:unknown):BrandingRecordedReference|null{
    if(x===null)return null;
    if(!obj(x)||!exact(x,["template_id","revision","sha256","created_at","logo_present"])||x.template_id!==r.template_id||
      !int(x.revision,1,10000)||!hex(x.sha256,64)||!int(x.created_at,0,now)||typeof x.logo_present!=="boolean")throw Error("Invalid recorded branding reference");
    return {template_id:r.template_id,revision:x.revision,sha256:x.sha256,created_at:x.created_at,logo_present:x.logo_present};
  }
  const target=row(v.target),head=row(v.head);
  if(target&&(target.revision!==r.revision||!head||head.revision<target.revision||head.created_at<target.created_at||
    head.revision===target.revision&&canonicalBrandingValue(head)!==canonicalBrandingValue(target))||
    !target&&head?.revision===r.revision)throw Error("Inconsistent recorded branding head");
  const status=target===null?"absent":target.sha256===r.sha256&&!target.logo_present?"matching":"conflicting";
  if(v.status!==status)throw Error("Branding recovery classification mismatch");
  return {reference:{...r},observed_at:now,target,head,status};
}
export function beginBrandingRecovery(owner:BrandingWriteSession,previous:BrandingRecoverySession):BrandingRecoverySession|null{
  return owner.state==="uncertain"&&previous.state!=="checking"&&validBrandingRecoveryReference(owner.reference)?{state:"checking",owner}:null;
}
export function settleBrandingRecovery(owner:BrandingWriteSession,current:BrandingRecoverySession,checking:BrandingRecoverySession,result:BrandingRecoveryResult|null):BrandingRecoverySession{
  if(current!==checking||checking.state!=="checking"||checking.owner!==owner||owner.state!=="uncertain")return current;
  return result&&canonicalBrandingValue(result.reference)===canonicalBrandingValue(owner.reference)?{state:"observed",owner,result}:{state:"unavailable",owner};
}
export function dismissBrandingSession(owner:BrandingWriteSession,recovery:BrandingRecoverySession,ack:boolean):BrandingWriteSession{
  if(owner.state==="verified")return dismissBrandingWrite(owner,ack);
  return owner.state==="uncertain"&&recovery.state==="observed"&&recovery.owner===owner&&ack===true&&validBrandingRecoveryReference(recovery.result.reference)&&canonicalBrandingValue(recovery.result.reference)===canonicalBrandingValue(owner.reference)?{state:"idle"}:owner;
}
