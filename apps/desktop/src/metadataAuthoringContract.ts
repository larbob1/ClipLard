// Strict local metadata revision contract. No publication or draft mutation.
export type MetadataPlatform="youtube"|"instagram"|"facebook"|"tiktok"|"snapchat";
export type MetadataScope={campaign_id:string;candidate_id:string;platform:MetadataPlatform};
export type ManualMetadata={title:string;description:string;hashtags:string[]};
export type MetadataHead={revision:number;sha256:string;base_sha256:string;origin:"manual"|"extractive_fixture_v1";metadata:ManualMetadata;stale:boolean;extractive_match:boolean;approved:boolean;created_at:number;approved_at:number|null};
type Expected={expected_revision:number;expected_base_sha256:string;expected_head_sha256:string|null};
export type MetadataRequest=MetadataScope&({mode:"open"}|({mode:"prepare";metadata:ManualMetadata}&Expected)|({mode:"save";metadata:ManualMetadata;confirmed:true;plan_sha256:string}&Expected)|({mode:"approve";confirmed:true}&Expected));
export type MetadataPlan=MetadataScope&{base_sha256:string;expected_revision:number;expected_head_sha256:string|null;expected_head_approved_at:number|null;next_revision:number;payload_sha256:string;metadata:ManualMetadata;origin:"manual";extractive_match:boolean;plan_sha256:string};
export type MetadataEditorResult=MetadataScope&{mode:MetadataRequest["mode"];observed_at:number;base_sha256:string;current:MetadataHead|null;plan:MetadataPlan|null};
const obj=(v:unknown):v is Record<string,unknown>=>typeof v==="object"&&v!==null&&!Array.isArray(v);
const exact=(v:Record<string,unknown>,ks:string[])=>Object.keys(v).length===ks.length&&ks.every(k=>Object.hasOwn(v,k));
const hex=(v:unknown,n:number):v is string=>typeof v==="string"&&v.length===n&&!/[^0-9a-f]/.test(v);
const int=(v:unknown,min:number,max:number):v is number=>typeof v==="number"&&Number.isSafeInteger(v)&&v>=min&&v<=max;
const bounds:Record<MetadataPlatform,[number,number]>={youtube:[100,5000],instagram:[100,2200],facebook:[100,2200],tiktok:[100,2200],snapchat:[80,250]};
const platform=(v:unknown):v is MetadataPlatform=>typeof v==="string"&&Object.hasOwn(bounds,v);
const scopeKeys=["campaign_id","candidate_id","platform"];
const expectedKeys=["expected_revision","expected_base_sha256","expected_head_sha256"];
const planKeys=[...scopeKeys,"base_sha256","expected_revision","expected_head_sha256","expected_head_approved_at","next_revision","payload_sha256","metadata","origin","extractive_match","plan_sha256"];
const epoch=4102444800;
function scope(v:Record<string,unknown>):v is Record<string,unknown>&MetadataScope{return hex(v.campaign_id,32)&&hex(v.candidate_id,32)&&platform(v.platform);}
export function validManualMetadata(v:unknown,p:MetadataPlatform):v is ManualMetadata{
  return platform(p)&&obj(v)&&exact(v,["title","description","hashtags"])&&typeof v.title==="string"&&typeof v.description==="string"&&
    v.title.trim().length>0&&Array.from(v.title).length<=bounds[p][0]&&Array.from(v.description).length<=bounds[p][1]&&
    !/[\p{Cc}\p{Cf}\p{Cs}]/u.test(v.title)&&!/[\p{Cc}\p{Cf}\p{Cs}]/u.test(v.description.replaceAll("\n",""))&&
    Array.isArray(v.hashtags)&&v.hashtags.length<=10&&Array.from(v.hashtags).every(t=>typeof t==="string"&&/^#[A-Za-z0-9_]{1,40}$/.test(t)&&!/[\r\n]/.test(t))&&
    new Set(v.hashtags.map(t=>t.toLowerCase())).size===v.hashtags.length;
}
export function canonicalMetadataValue(v:unknown):string{
  function sorted(x:unknown):unknown{
    if(Array.isArray(x))return x.map(sorted);
    if(obj(x))return Object.fromEntries(Object.keys(x).sort().map(k=>[k,sorted(x[k])]));
    return x;
  }
  return JSON.stringify(sorted(v)).replace(/[\u007f-\uffff]/g,c=>"\\u"+c.charCodeAt(0).toString(16).padStart(4,"0"));
}
export function validMetadataRequest(v:unknown):v is MetadataRequest{
  if(!obj(v)||!scope(v))return false;
  const keys=["mode",...scopeKeys];
  if(v.mode==="open")return exact(v,keys);
  if(v.mode!=="prepare"&&v.mode!=="save"&&v.mode!=="approve")return false;
  if(!int(v.expected_revision,v.mode==="approve"?1:0,v.mode==="approve"?1000:999)||!hex(v.expected_base_sha256,64)||
    (v.expected_revision===0?v.expected_head_sha256!==null:!hex(v.expected_head_sha256,64)))return false;
  const tail=v.mode==="approve"?["confirmed"]:v.mode==="prepare"?["metadata"]:["metadata","confirmed","plan_sha256"];
  return exact(v,[...keys,...expectedKeys,...tail])&&(v.mode==="approve"||validManualMetadata(v.metadata,v.platform))&&
    (v.mode==="prepare"||v.confirmed===true)&&(v.mode!=="save"||hex(v.plan_sha256,64))&&new TextEncoder().encode(JSON.stringify(v)).length<=16384;
}
function metadataCopy(m:ManualMetadata):ManualMetadata{return {title:m.title,description:m.description,hashtags:[...m.hashtags]};}
function head(v:unknown,p:MetadataPlatform,base:string,now:number):MetadataHead|null{
  if(v===null)return null;
  if(!obj(v)||!exact(v,["revision","sha256","base_sha256","origin","metadata","stale","extractive_match","approved","publishing_enabled","created_at","approved_at"])||
    !int(v.revision,1,1000)||!hex(v.sha256,64)||!hex(v.base_sha256,64)||(v.origin!=="manual"&&v.origin!=="extractive_fixture_v1")||
    !validManualMetadata(v.metadata,p)||!int(v.created_at,0,now)||!(v.approved_at===null||int(v.approved_at,v.created_at,now))||
    v.stale!==(v.base_sha256!==base)||typeof v.extractive_match!=="boolean"||(v.stale&&v.extractive_match)||
    v.approved!==(!v.stale&&v.approved_at!==null)||v.publishing_enabled!==false)throw Error("Invalid metadata head");
  return {revision:v.revision,sha256:v.sha256,base_sha256:v.base_sha256,origin:v.origin,metadata:metadataCopy(v.metadata),stale:v.stale as boolean,extractive_match:v.extractive_match,approved:v.approved as boolean,created_at:v.created_at,approved_at:v.approved_at};
}
export function parseMetadataEditorResult(v:unknown,r:MetadataRequest):MetadataEditorResult{
  const negative=["draft_written","semantic_accuracy_verified","platform_contacted","publication_permission_verified","published","publishing_enabled"];
  if(!validMetadataRequest(r)||!obj(v)||!exact(v,["schema_version","mode",...scopeKeys,"observed_at","base_sha256","current","plan","read_only","local_candidate_checked","revision_written","approval_written",...negative])||
    v.schema_version!==1||v.mode!==r.mode||v.campaign_id!==r.campaign_id||v.candidate_id!==r.candidate_id||v.platform!==r.platform||
    !int(v.observed_at,0,epoch)||!hex(v.base_sha256,64)||v.read_only!==(r.mode==="open"||r.mode==="prepare")||v.local_candidate_checked!==true||
    v.revision_written!==(r.mode==="save")||v.approval_written!==(r.mode==="approve")||!negative.every(k=>v[k]===false)||
    (r.mode!=="open"&&v.base_sha256!==r.expected_base_sha256))throw Error("Invalid metadata editor response");
  const current=head(v.current,r.platform,v.base_sha256,v.observed_at);
  let plan:MetadataPlan|null=null;
  if(r.mode==="prepare"||r.mode==="save"){
    const p=v.plan;
    if(!obj(p)||!exact(p,planKeys)||p.campaign_id!==r.campaign_id||p.candidate_id!==r.candidate_id||p.platform!==r.platform||p.base_sha256!==v.base_sha256||
      p.expected_revision!==r.expected_revision||p.expected_head_sha256!==r.expected_head_sha256||
      !(p.expected_head_approved_at===null||int(p.expected_head_approved_at,0,v.observed_at))||(r.expected_revision===0&&p.expected_head_approved_at!==null)||
      p.next_revision!==r.expected_revision+1||!hex(p.payload_sha256,64)||!hex(p.plan_sha256,64)||p.origin!=="manual"||
      typeof p.extractive_match!=="boolean"||!validManualMetadata(p.metadata,r.platform)||canonicalMetadataValue(p.metadata)!==canonicalMetadataValue(r.metadata))throw Error("Invalid metadata plan");
    if(r.mode==="prepare"){
      if((current?.revision??0)!==r.expected_revision||(current?.sha256??null)!==r.expected_head_sha256||(current?.approved_at??null)!==p.expected_head_approved_at)throw Error("Metadata head changed");
    }else if(p.plan_sha256!==r.plan_sha256||!current||current.revision!==p.next_revision||current.sha256!==p.payload_sha256||current.base_sha256!==v.base_sha256||
      current.origin!=="manual"||current.stale||current.approved||current.approved_at!==null||current.created_at!==v.observed_at||current.extractive_match!==p.extractive_match||
      canonicalMetadataValue(current.metadata)!==canonicalMetadataValue(r.metadata))throw Error("Unverified metadata save");
    plan={campaign_id:r.campaign_id,candidate_id:r.candidate_id,platform:r.platform,base_sha256:v.base_sha256,expected_revision:r.expected_revision,expected_head_sha256:r.expected_head_sha256,
      expected_head_approved_at:p.expected_head_approved_at,next_revision:r.expected_revision+1,payload_sha256:p.payload_sha256,metadata:metadataCopy(r.metadata),origin:"manual",extractive_match:p.extractive_match,plan_sha256:p.plan_sha256};
  }else{
    if(v.plan!==null)throw Error("Unexpected metadata plan");
    if(r.mode==="approve"&&(!current||current.revision!==r.expected_revision||current.sha256!==r.expected_head_sha256||current.stale||!current.approved||
      current.approved_at!==v.observed_at||(current.origin==="extractive_fixture_v1"&&!current.extractive_match)))throw Error("Unverified metadata approval");
  }
  return {mode:r.mode,campaign_id:r.campaign_id,candidate_id:r.candidate_id,platform:r.platform,observed_at:v.observed_at,base_sha256:v.base_sha256,current,plan};
}
export function canonicalRevisionPayload(v:{base_sha256:string;origin:MetadataHead["origin"];metadata:ManualMetadata}):string{
  return canonicalMetadataValue({schema_version:1,base_sha256:v.base_sha256,origin:v.origin,metadata:v.metadata});
}
export function canonicalMetadataPlan(p:MetadataPlan):string{
  const {plan_sha256,...rest}=p;
  return canonicalMetadataValue(rest);
}

export type MetadataWriteRequest=Extract<MetadataRequest,{mode:"save"|"approve"}>;
export type MetadataWriteReference=MetadataScope&{mode:"save"|"approve";base_sha256:string;revision:number;sha256:string};
export type MetadataWriteSession={state:"idle"}|{state:"pending"|"uncertain"|"verified";reference:MetadataWriteReference};
export type MetadataRecovery={state:"idle"}|{state:"checking"|"unavailable";owner:MetadataWriteSession}|{state:"observed";owner:MetadataWriteSession;result:MetadataRecoveryResult};
const sameScope=(a:MetadataScope,b:MetadataScope)=>a.campaign_id===b.campaign_id&&a.candidate_id===b.candidate_id&&a.platform===b.platform;
export function metadataPreparation(snapshot:MetadataEditorResult,metadata:ManualMetadata):Extract<MetadataRequest,{mode:"prepare"}>|null{
  const r={mode:"prepare" as const,campaign_id:snapshot.campaign_id,candidate_id:snapshot.candidate_id,platform:snapshot.platform,
    expected_revision:snapshot.current?.revision??0,expected_base_sha256:snapshot.base_sha256,expected_head_sha256:snapshot.current?.sha256??null,metadata:metadataCopy(metadata)};
  return validMetadataRequest(r)?r:null;
}
export function metadataSaveRequest(snapshot:MetadataEditorResult,metadata:ManualMetadata,confirmed:boolean):MetadataWriteRequest|null{
  if(confirmed!==true||snapshot.mode!=="prepare"||!snapshot.plan)return null;
  const r=metadataPreparation(snapshot,metadata),p=snapshot.plan;
  if(!r||!sameScope(r,p)||r.expected_revision!==p.expected_revision||r.expected_base_sha256!==p.base_sha256||
    r.expected_head_sha256!==p.expected_head_sha256||(snapshot.current?.approved_at??null)!==p.expected_head_approved_at||
    canonicalMetadataValue(metadata)!==canonicalMetadataValue(p.metadata))return null;
  const save={...r,mode:"save" as const,confirmed:true as const,plan_sha256:p.plan_sha256};
  return validMetadataRequest(save)?save:null;
}
export function metadataApprovalRequest(snapshot:MetadataEditorResult,confirmed:boolean):MetadataWriteRequest|null{
  const h=snapshot.current;
  if(confirmed!==true||!h||h.stale||h.approved||h.approved_at!==null||h.base_sha256!==snapshot.base_sha256||
    (h.origin==="extractive_fixture_v1"&&!h.extractive_match))return null;
  const r={mode:"approve" as const,campaign_id:snapshot.campaign_id,candidate_id:snapshot.candidate_id,platform:snapshot.platform,
    expected_revision:h.revision,expected_head_sha256:h.sha256,expected_base_sha256:snapshot.base_sha256,confirmed:true as const};
  return validMetadataRequest(r)?r:null;
}
export function beginMetadataWrite(state:MetadataWriteSession,r:MetadataWriteRequest,snapshot:MetadataEditorResult):MetadataWriteSession|null{
  if(state.state!=="idle"||!validMetadataRequest(r)||!sameScope(r,snapshot))return null;
  const expected=r.mode==="save"?metadataSaveRequest(snapshot,r.metadata,true):metadataApprovalRequest(snapshot,true);
  if(!expected||canonicalMetadataValue(expected)!==canonicalMetadataValue(r))return null;
  const revision=r.mode==="save"?snapshot.plan!.next_revision:r.expected_revision;
  const digest=r.mode==="save"?snapshot.plan!.payload_sha256:r.expected_head_sha256;
  if(!hex(digest,64)||!int(revision,1,1000))return null;
  return {state:"pending",reference:{mode:r.mode,campaign_id:r.campaign_id,candidate_id:r.candidate_id,platform:r.platform,base_sha256:r.expected_base_sha256,revision,sha256:digest}};
}
function matchesMetadataOutcome(r:MetadataWriteReference,result:MetadataEditorResult):boolean{
  const h=result.current;
  return sameScope(r,result)&&result.base_sha256===r.base_sha256&&!!h&&h.base_sha256===r.base_sha256&&!h.stale&&h.revision===r.revision&&h.sha256===r.sha256&&
    (r.mode==="approve"?h.approved&&h.approved_at!==null:!h.approved&&h.approved_at===null);
}
export function settleMetadataWrite(state:MetadataWriteSession,owner:MetadataWriteSession,result:MetadataEditorResult|null):MetadataWriteSession{
  if(state!==owner||state.state!=="pending")return state;
  return {state:result&&result.mode===state.reference.mode&&matchesMetadataOutcome(state.reference,result)?"verified":"uncertain",reference:state.reference};
}
export function beginMetadataRecovery(state:MetadataWriteSession,check:MetadataRecovery):MetadataRecovery|null{
  return state.state==="uncertain"&&check.state!=="checking"&&validMetadataRecoveryReference(state.reference)?{state:"checking",owner:state}:null;
}
export function settleMetadataRecovery(state:MetadataWriteSession,check:MetadataRecovery,owner:MetadataRecovery,result:MetadataRecoveryResult|null):MetadataRecovery{
  if(check!==owner||check.state!=="checking"||state!==check.owner||state.state!=="uncertain")return check;
  if(!result||canonicalMetadataValue(result.reference)!==canonicalMetadataValue(state.reference))return {state:"unavailable",owner:state};
  return {state:"observed",owner:state,result};
}
export function resetMetadataWrite(state:MetadataWriteSession,check:MetadataRecovery,reviewed:boolean):MetadataWriteSession{
  if(state.state==="verified"&&check.state!=="checking")return {state:"idle"};
  return state.state==="uncertain"&&reviewed===true&&check.state==="observed"&&check.owner===state&&canonicalMetadataValue(check.result.reference)===canonicalMetadataValue(state.reference)?{state:"idle"}:state;
}

export type MetadataBrowseRequest=MetadataScope&Expected&({mode:"history";page:number}|{mode:"suggest"});
export type MetadataHistory={page:number;page_size:5;total:number;items:MetadataHead[]};
export type MetadataSuggestion={metadata:ManualMetadata|null;reason:"no_supported_cue"|null};
type BrowseScope=MetadataScope&{observed_at:number;base_sha256:string;head_revision:number;head_sha256:string|null};
export type MetadataBrowseResult=BrowseScope&({mode:"history";history:MetadataHistory;suggestion:null}|{mode:"suggest";history:null;suggestion:MetadataSuggestion});
export function validMetadataBrowseRequest(v:unknown):v is MetadataBrowseRequest{
  return obj(v)&&scope(v)&&(v.mode==="history"||v.mode==="suggest")&&
    exact(v,["mode",...scopeKeys,...expectedKeys,...(v.mode==="history"?["page"]:[])])&&
    int(v.expected_revision,0,1000)&&hex(v.expected_base_sha256,64)&&
    (v.expected_revision===0?v.expected_head_sha256===null:hex(v.expected_head_sha256,64))&&
    (v.mode==="suggest"||int(v.page,0,199));
}
export function metadataBrowseRequest(s:MetadataEditorResult,mode:"history"|"suggest",page=0):MetadataBrowseRequest|null{
  const base={campaign_id:s.campaign_id,candidate_id:s.candidate_id,platform:s.platform,expected_revision:s.current?.revision??0,
    expected_base_sha256:s.base_sha256,expected_head_sha256:s.current?.sha256??null};
  const request=mode==="history"?{...base,mode,page}:{...base,mode};
  return validMetadataBrowseRequest(request)?request:null;
}
export function matchesMetadataBrowse(s:MetadataEditorResult,v:MetadataBrowseResult):boolean{
  return sameScope(s,v)&&s.base_sha256===v.base_sha256&&(s.current?.revision??0)===v.head_revision&&
    (s.current?.sha256??null)===v.head_sha256&&v.observed_at>=s.observed_at;
}
export function parseMetadataBrowseResult(v:unknown,r:MetadataBrowseRequest):MetadataBrowseResult{
  const negative=["revision_written","approval_written","draft_written","semantic_accuracy_verified","platform_contacted","publication_permission_verified","published","publishing_enabled"];
  if(!validMetadataBrowseRequest(r)||!obj(v)||!exact(v,["schema_version","mode",...scopeKeys,"observed_at","base_sha256","head_revision","head_sha256","history","suggestion","read_only","local_candidate_checked",...negative])||
    v.schema_version!==1||v.mode!==r.mode||v.campaign_id!==r.campaign_id||v.candidate_id!==r.candidate_id||v.platform!==r.platform||
    !int(v.observed_at,0,epoch)||v.base_sha256!==r.expected_base_sha256||v.head_revision!==r.expected_revision||v.head_sha256!==r.expected_head_sha256||
    v.read_only!==true||v.local_candidate_checked!==true||!negative.every(k=>v[k]===false))throw Error("Invalid metadata browse response");
  const shared={campaign_id:r.campaign_id,candidate_id:r.candidate_id,platform:r.platform,observed_at:v.observed_at,
    base_sha256:r.expected_base_sha256,head_revision:r.expected_revision,head_sha256:r.expected_head_sha256};
  if(r.mode==="history"){
    const h=v.history,total=r.expected_revision,page=Math.min(r.page,Math.max(0,Math.ceil(total/5)-1));
    if(v.suggestion!==null||!obj(h)||!exact(h,["page","page_size","total","items"])||h.total!==total||h.page!==page||h.page_size!==5||
      !Array.isArray(h.items)||h.items.length!==Math.min(5,Math.max(0,total-page*5)))throw Error("Invalid metadata history page");
    const items:MetadataHead[]=[];
    for(const raw of h.items){
      const item=head(raw,r.platform,shared.base_sha256,shared.observed_at),newer=items[items.length-1];
      if(!item||item.revision!==total-page*5-items.length||
        (page===0&&items.length===0&&item.sha256!==r.expected_head_sha256)||
        (newer&&newer.created_at<Math.max(item.created_at,item.approved_at??0)))throw Error("Invalid metadata history order");
      items.push(item);
    }
    return {...shared,mode:"history",history:{page,page_size:5,total,items},suggestion:null};
  }
  const s=v.suggestion;
  if(v.history!==null||!obj(s)||!exact(s,["base_sha256","method","requires_review","publishing_enabled","metadata","reason"])||
    s.base_sha256!==shared.base_sha256||s.method!=="extractive_fixture_v1"||s.requires_review!==true||s.publishing_enabled!==false)throw Error("Invalid metadata suggestion");
  if(s.metadata===null){
    if(s.reason!=="no_supported_cue")throw Error("Invalid missing suggestion reason");
    return {...shared,mode:"suggest",history:null,suggestion:{metadata:null,reason:"no_supported_cue"}};
  }
  if(s.reason!==null||!validManualMetadata(s.metadata,r.platform)||s.metadata.hashtags.length!==0||
    s.metadata.description!==s.metadata.title)throw Error("Invalid exact cue suggestion");
  return {...shared,mode:"suggest",history:null,suggestion:{metadata:metadataCopy(s.metadata),reason:null}};
}

// Historical observation contains no metadata text or current eligibility verdict.
export type MetadataRecoveryHead={revision:number;sha256:string;base_sha256:string;created_at:number;approved_at:number|null};
export type MetadataRecoveryResult={reference:MetadataWriteReference;observed_at:number;candidate_state:"pending"|"approved"|"rejected";target:MetadataRecoveryHead|null;head:MetadataRecoveryHead|null;status:"matching"|"conflicting"|"absent";approval_status:"recorded_approved"|"recorded_unapproved"|"unknown"};
export function validMetadataRecoveryReference(v:unknown):v is MetadataWriteReference{
  return obj(v)&&exact(v,[...scopeKeys,"mode","revision","sha256","base_sha256"])&&scope(v)&&
    (v.mode==="save"||v.mode==="approve")&&int(v.revision,1,1000)&&hex(v.sha256,64)&&hex(v.base_sha256,64);
}
export function parseMetadataRecovery(v:unknown,r:MetadataWriteReference):MetadataRecoveryResult{
  const flags=["metadata_disclosed","source_bytes_checked","current_eligibility_checked","write_attempt_verified","absence_proves_failure","revision_written","approval_written","publishing_enabled"];
  if(!validMetadataRecoveryReference(r)||!obj(v)||!exact(v,["schema_version","reference","observed_at","candidate_state","target","head","status","approval_status","read_only","recorded_only","recorded_payloads_checked",...flags])||
    v.schema_version!==1||!validMetadataRecoveryReference(v.reference)||canonicalMetadataValue(v.reference)!==canonicalMetadataValue(r)||
    !int(v.observed_at,0,epoch)||v.read_only!==true||v.recorded_only!==true||v.recorded_payloads_checked!==true||
    !flags.every(k=>v[k]===false)||(v.candidate_state!=="pending"&&v.candidate_state!=="approved"&&v.candidate_state!=="rejected"))throw Error("Invalid metadata recovery response");
  const now=v.observed_at;
  function recorded(x:unknown):MetadataRecoveryHead|null{
    if(x===null)return null;
    if(!obj(x)||!exact(x,["revision","sha256","base_sha256","created_at","approved_at"])||
      !int(x.revision,1,1000)||!hex(x.sha256,64)||!hex(x.base_sha256,64)||!int(x.created_at,0,now)||
      !(x.approved_at===null||int(x.approved_at,x.created_at,now)))throw Error("Invalid recorded metadata reference");
    return {revision:x.revision,sha256:x.sha256,base_sha256:x.base_sha256,created_at:x.created_at,approved_at:x.approved_at};
  }
  const target=recorded(v.target),head=recorded(v.head);
  if(target&&(target.revision!==r.revision||!head||head.revision<target.revision||
    (head.revision===target.revision?canonicalMetadataValue(head)!==canonicalMetadataValue(target):
    head.created_at<Math.max(target.created_at,target.approved_at??0)))||
    !target&&head?.revision===r.revision)throw Error("Inconsistent historical metadata references");
  const status=target===null?"absent":target.sha256===r.sha256&&target.base_sha256===r.base_sha256?"matching":"conflicting";
  const approval_status=status!=="matching"?"unknown":target?.approved_at===null?"recorded_unapproved":"recorded_approved";
  if(v.status!==status||v.approval_status!==approval_status)throw Error("Metadata recovery classification mismatch");
  return {reference:{...r},observed_at:now,candidate_state:v.candidate_state,target,head,status,approval_status};
}
