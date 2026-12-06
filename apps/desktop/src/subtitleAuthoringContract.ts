// Bounded local subtitle contracts; timestamps are never editable.
export type SubtitleScope={campaign_id:string;clip_id:string;target_language:string};
export type SubtitleCue={start_ms:number;end_ms:number;text:string};
export type SubtitleHead={revision:number;sha256:string;base_sha256:string;source_language:string;origin:"manual"|"fixture_v1";texts:string[];created_at:number;approved_at:number|null;stale:boolean;approved:boolean};
type Expected={expected_revision:number;expected_base_sha256:string;expected_head_sha256:string|null};
export type SubtitleRequest=SubtitleScope&({mode:"open"}|({mode:"prepare";texts:string[]}&Expected)|({mode:"save";texts:string[];confirmed:true;plan_sha256:string}&Expected)|({mode:"approve";confirmed:true}&Expected));
export type SubtitlePlan=SubtitleScope&{source_language:string;base_sha256:string;expected_revision:number;expected_head_sha256:string|null;expected_head_approved_at:number|null;next_revision:number;payload_sha256:string;subtitle_payload_sha256:string;cue_count:number;duration_ms:number;origin:"manual";texts:string[];plan_sha256:string};
export type SubtitleResult=SubtitleScope&{mode:SubtitleRequest["mode"];source_language:string;observed_at:number;duration_ms:number;base_sha256:string;source_cues:SubtitleCue[];current:SubtitleHead|null;fixture_texts:string[]|null;plan:SubtitlePlan|null};
const obj=(v:unknown):v is Record<string,unknown>=>typeof v==="object"&&v!==null&&!Array.isArray(v);
const exact=(v:Record<string,unknown>,ks:string[])=>Object.keys(v).length===ks.length&&ks.every(k=>Object.hasOwn(v,k));
const hex=(v:unknown,n:number):v is string=>typeof v==="string"&&v.length===n&&!/[^0-9a-f]/.test(v);
const int=(v:unknown,min:number,max:number):v is number=>typeof v==="number"&&Number.isSafeInteger(v)&&v>=min&&v<=max;
const scopeKeys=["campaign_id","clip_id","target_language"],expectedKeys=["expected_revision","expected_base_sha256","expected_head_sha256"];
const epoch=4102444800;
export function validSubtitleLanguage(v:unknown):v is string{return typeof v==="string"&&/^[a-z]{2,3}(?:-[A-Z]{2})?$/.test(v)&&! /[\r\n]/.test(v)&&v!=="und"&&v!=="zxx";}
function scope(v:Record<string,unknown>):v is Record<string,unknown>&SubtitleScope{return hex(v.campaign_id,32)&&hex(v.clip_id,32)&&validSubtitleLanguage(v.target_language);}
// Python str.isspace()/strip() semantics: notably not U+FEFF.
function hasSubtitleText(text:string):boolean{return text.replace(/[\u0009-\u000d\u001c-\u0020\u0085\u00a0\u1680\u2000-\u200a\u2028\u2029\u202f\u205f\u3000]+/g,"").length>0;}
export function validSubtitleTexts(v:unknown):v is string[]{
  return Array.isArray(v)&&v.length>=1&&v.length<=2000&&Array.from(v).every(t=>typeof t==="string"&&hasSubtitleText(t)&&Array.from(t).length<=500&&!/[\p{Cc}\p{Cf}\p{Cs}]/u.test(t));
}
export function canonicalSubtitleValue(v:unknown):string{
  function sorted(x:unknown):unknown{
    if(Array.isArray(x))return x.map(sorted);
    if(obj(x))return Object.fromEntries(Object.keys(x).sort().map(k=>[k,sorted(x[k])]));
    return x;
  }
  return JSON.stringify(sorted(v)).replace(/[\u007f-\uffff]/g,c=>"\\u"+c.charCodeAt(0).toString(16).padStart(4,"0"));
}
export function validSubtitleRequest(v:unknown):v is SubtitleRequest{
  if(!obj(v)||!scope(v))return false;
  const keys=["mode",...scopeKeys];
  if(v.mode==="open")return exact(v,keys);
  if(v.mode!=="prepare"&&v.mode!=="save"&&v.mode!=="approve")return false;
  if(!int(v.expected_revision,v.mode==="approve"?1:0,v.mode==="approve"?1000:999)||!hex(v.expected_base_sha256,64)||
    (v.expected_revision===0?v.expected_head_sha256!==null:!hex(v.expected_head_sha256,64)))return false;
  const tail=v.mode==="approve"?["confirmed"]:v.mode==="prepare"?["texts"]:["texts","confirmed","plan_sha256"];
  return exact(v,[...keys,...expectedKeys,...tail])&&(v.mode==="approve"||validSubtitleTexts(v.texts))&&
    (v.mode==="prepare"||v.confirmed===true)&&(v.mode!=="save"||hex(v.plan_sha256,64))&&new TextEncoder().encode(JSON.stringify(v)).length<=32768;
}
const sameTexts=(a:readonly string[],b:readonly string[])=>a.length===b.length&&a.every((t,i)=>t===b[i]);
function cues(v:unknown,duration:number):SubtitleCue[]{
  if(!Array.isArray(v)||v.length<1||v.length>2000)throw Error("Invalid source cues");
  const items:SubtitleCue[]=[];
  for(const c of v){
    if(!obj(c)||!exact(c,["start_ms","end_ms","text"])||!int(c.start_ms,items[items.length-1]?.end_ms??0,duration-1)||
      !int(c.end_ms,c.start_ms+1,duration)||typeof c.text!=="string"||!hasSubtitleText(c.text)||Array.from(c.text).length>20000||/[\p{Cc}\p{Cs}]/u.test(c.text))throw Error("Invalid cue timing or text");
    items.push({start_ms:c.start_ms,end_ms:c.end_ms,text:c.text});
  }
  return items;
}
function head(v:unknown,base:string,source:string,count:number,now:number):SubtitleHead|null{
  if(v===null)return null;
  if(!obj(v)||!exact(v,["revision","sha256","base_sha256","source_language","origin","texts","created_at","approved_at","stale","approved"])||
    !int(v.revision,1,1000)||!hex(v.sha256,64)||!hex(v.base_sha256,64)||!validSubtitleLanguage(v.source_language)||
    (v.origin!=="manual"&&v.origin!=="fixture_v1")||!validSubtitleTexts(v.texts)||!int(v.created_at,0,now)||
    !(v.approved_at===null||int(v.approved_at,v.created_at,now))||v.stale!==(v.base_sha256!==base)||
    v.approved!==(!v.stale&&v.approved_at!==null)||(!v.stale&&(v.source_language!==source||v.texts.length!==count)))throw Error("Invalid subtitle head");
  return {revision:v.revision,sha256:v.sha256,base_sha256:v.base_sha256,source_language:v.source_language,origin:v.origin,texts:[...v.texts],
    created_at:v.created_at,approved_at:v.approved_at,stale:v.stale as boolean,approved:v.approved as boolean};
}
const planKeys=[...scopeKeys,"source_language","base_sha256","expected_revision","expected_head_sha256","expected_head_approved_at","next_revision","payload_sha256","subtitle_payload_sha256","cue_count","duration_ms","origin","texts","plan_sha256"];
export function parseSubtitleResult(v:unknown,r:SubtitleRequest):SubtitleResult{
  const negative=["sidecar_written","translation_accuracy_verified","model_inference_performed","platform_contacted","publication_permission_verified","published","publishing_enabled"];
  if(!validSubtitleRequest(r)||!obj(v)||!exact(v,["schema_version","mode",...scopeKeys,"source_language","observed_at","duration_ms","base_sha256","source_cues","current","fixture_texts","plan","read_only","source_and_export_checked","timing_preserved","revision_written","approval_written",...negative])||
    v.schema_version!==1||v.mode!==r.mode||v.campaign_id!==r.campaign_id||v.clip_id!==r.clip_id||v.target_language!==r.target_language||
    !validSubtitleLanguage(v.source_language)||v.source_language.split("-")[0]===r.target_language.split("-")[0]||!int(v.observed_at,0,epoch)||!int(v.duration_ms,1,120000)||!hex(v.base_sha256,64)||
    v.read_only!==(r.mode==="open"||r.mode==="prepare")||v.source_and_export_checked!==true||v.timing_preserved!==true||
    v.revision_written!==(r.mode==="save")||v.approval_written!==(r.mode==="approve")||!negative.every(k=>v[k]===false)||
    (r.mode!=="open"&&v.base_sha256!==r.expected_base_sha256))throw Error("Invalid subtitle editor response");
  const source=cues(v.source_cues,v.duration_ms),current=head(v.current,v.base_sha256,v.source_language,source.length,v.observed_at);
  if(v.fixture_texts!==null&&(!validSubtitleTexts(v.fixture_texts)||v.fixture_texts.length!==source.length))throw Error("Invalid fixture texts");
  let plan:SubtitlePlan|null=null;
  if(r.mode==="prepare"||r.mode==="save"){
    const p=v.plan;
    if(!obj(p)||!exact(p,planKeys)||p.campaign_id!==r.campaign_id||p.clip_id!==r.clip_id||p.target_language!==r.target_language||p.source_language!==v.source_language||
      p.base_sha256!==v.base_sha256||p.expected_revision!==r.expected_revision||p.expected_head_sha256!==r.expected_head_sha256||
      !(p.expected_head_approved_at===null||int(p.expected_head_approved_at,0,v.observed_at))||(r.expected_revision===0&&p.expected_head_approved_at!==null)||
      p.next_revision!==r.expected_revision+1||!hex(p.payload_sha256,64)||!hex(p.subtitle_payload_sha256,64)||!hex(p.plan_sha256,64)||
      p.cue_count!==source.length||p.duration_ms!==v.duration_ms||p.origin!=="manual"||!validSubtitleTexts(p.texts)||p.texts.length!==source.length||!sameTexts(p.texts,r.texts))throw Error("Invalid subtitle plan");
    if(r.mode==="prepare"){
      if((current?.revision??0)!==r.expected_revision||(current?.sha256??null)!==r.expected_head_sha256||(current?.approved_at??null)!==p.expected_head_approved_at)throw Error("Subtitle head changed");
    }else if(p.plan_sha256!==r.plan_sha256||!current||current.revision!==p.next_revision||current.sha256!==p.payload_sha256||current.stale||
      current.origin!=="manual"||current.approved||current.approved_at!==null||current.created_at!==v.observed_at||!sameTexts(current.texts,r.texts))throw Error("Unverified subtitle save");
    plan={campaign_id:r.campaign_id,clip_id:r.clip_id,target_language:r.target_language,source_language:v.source_language,base_sha256:v.base_sha256,
      expected_revision:r.expected_revision,expected_head_sha256:r.expected_head_sha256,expected_head_approved_at:p.expected_head_approved_at,next_revision:r.expected_revision+1,
      payload_sha256:p.payload_sha256,subtitle_payload_sha256:p.subtitle_payload_sha256,cue_count:source.length,duration_ms:v.duration_ms,origin:"manual",texts:[...r.texts],plan_sha256:p.plan_sha256};
  }else{
    if(v.plan!==null)throw Error("Unexpected subtitle plan");
    if(r.mode==="approve"&&(!current||current.revision!==r.expected_revision||current.sha256!==r.expected_head_sha256||current.stale||!current.approved||
      current.approved_at!==v.observed_at||(current.origin==="fixture_v1"&&(!v.fixture_texts||!sameTexts(current.texts,v.fixture_texts)))))throw Error("Unverified subtitle approval");
  }
  return {mode:r.mode,campaign_id:r.campaign_id,clip_id:r.clip_id,target_language:r.target_language,source_language:v.source_language,observed_at:v.observed_at,
    duration_ms:v.duration_ms,base_sha256:v.base_sha256,source_cues:source,current,fixture_texts:v.fixture_texts===null?null:[...v.fixture_texts],plan};
}
export function canonicalSubtitleRevision(v:{base_sha256:string;source_language:string;origin:SubtitleHead["origin"];texts:string[]}):string{
  return canonicalSubtitleValue({schema_version:1,base_sha256:v.base_sha256,source_language:v.source_language,origin:v.origin,texts:v.texts});
}
export function canonicalSubtitlePlan(p:SubtitlePlan):string{const {plan_sha256,...rest}=p;return canonicalSubtitleValue(rest);}
const stamp=(ms:number)=>[Math.floor(ms/3600000),Math.floor(ms/60000)%60,Math.floor(ms/1000)%60].map(v=>String(v).padStart(2,"0")).join(":")+","+String(ms%1000).padStart(3,"0");
// Python captions._clean whitespace and markup normalization, for validated manual text.
function cleanSubtitleText(text:string):string{
  const markup:Record<string,string>={"<":"＜",">":"＞","{":"｛","}":"｝"};
  return text.replace(/[\u0009-\u000d\u001c-\u0020\u0085\u00a0\u1680\u2000-\u200a\u2028\u2029\u202f\u205f\u3000]+/g," ").replace(/^ +| +$/g,"").replace(/[<>{}]/g,t=>markup[t]);
}
export function canonicalSubtitleSrt(source:SubtitleCue[],texts:string[],duration:number):string{
  if(!validSubtitleTexts(texts)||texts.length!==source.length)throw Error("Invalid SRT texts");
  if(!int(duration,1,120000))throw Error("Invalid SRT duration");
  const checked=cues(source,duration);
  const payload=checked.map((c,i)=>{
    const clean=cleanSubtitleText(texts[i]);
    if(!clean)throw Error("Empty subtitle");
    return String(i+1)+"\n"+stamp(c.start_ms)+" --> "+stamp(c.end_ms)+"\n"+clean+"\n\n";
  }).join("");
  if(new TextEncoder().encode(payload).length>1048576)throw Error("Oversized SRT");
  return payload;
}

export type SubtitleWriteRequest=Extract<SubtitleRequest,{mode:"save"|"approve"}>;
export type SubtitleWriteReference=SubtitleScope&{mode:"save"|"approve";base_sha256:string;revision:number;sha256:string};
export type SubtitleWriteSession={state:"idle"}|{state:"pending"|"uncertain"|"verified";reference:SubtitleWriteReference};
export type SubtitleRecovery={state:"idle"}|{state:"checking"|"unavailable";owner:SubtitleWriteSession}|{state:"observed";owner:SubtitleWriteSession;result:TranslationRecoveryResult};
const sameScope=(a:SubtitleScope,b:SubtitleScope)=>a.campaign_id===b.campaign_id&&a.clip_id===b.clip_id&&a.target_language===b.target_language;
export function matchesSubtitleSource(a:SubtitleResult,b:SubtitleResult):boolean{
  return sameScope(a,b)&&a.base_sha256===b.base_sha256&&a.source_language===b.source_language&&a.duration_ms===b.duration_ms&&
    b.observed_at>=a.observed_at&&canonicalSubtitleValue(a.source_cues)===canonicalSubtitleValue(b.source_cues);
}
export function subtitlePreparation(s:SubtitleResult,texts:string[]):Extract<SubtitleRequest,{mode:"prepare"}>|null{
  if(!validSubtitleTexts(texts)||texts.length!==s.source_cues.length)return null;
  const r={mode:"prepare" as const,campaign_id:s.campaign_id,clip_id:s.clip_id,target_language:s.target_language,
    expected_revision:s.current?.revision??0,expected_base_sha256:s.base_sha256,expected_head_sha256:s.current?.sha256??null,texts:[...texts]};
  return validSubtitleRequest(r)?r:null;
}
export function subtitleSaveRequest(s:SubtitleResult,texts:string[],confirmed:boolean):SubtitleWriteRequest|null{
  if(confirmed!==true||s.mode!=="prepare"||!s.plan)return null;
  const r=subtitlePreparation(s,texts),p=s.plan;
  if(!r||!sameScope(r,p)||p.source_language!==s.source_language||p.duration_ms!==s.duration_ms||p.cue_count!==s.source_cues.length||
    r.expected_revision!==p.expected_revision||r.expected_base_sha256!==p.base_sha256||
    r.expected_head_sha256!==p.expected_head_sha256||(s.current?.approved_at??null)!==p.expected_head_approved_at||
    !sameTexts(texts,p.texts))return null;
  const save={...r,mode:"save" as const,confirmed:true as const,plan_sha256:p.plan_sha256};
  return validSubtitleRequest(save)?save:null;
}
export function subtitleApprovalRequest(s:SubtitleResult,confirmed:boolean):SubtitleWriteRequest|null{
  const h=s.current;
  if(confirmed!==true||!h||h.stale||h.approved||h.approved_at!==null||h.base_sha256!==s.base_sha256||
    h.source_language!==s.source_language||h.texts.length!==s.source_cues.length||
    (h.origin==="fixture_v1"&&(!s.fixture_texts||!sameTexts(h.texts,s.fixture_texts))))return null;
  const r={mode:"approve" as const,campaign_id:s.campaign_id,clip_id:s.clip_id,target_language:s.target_language,
    expected_revision:h.revision,expected_base_sha256:s.base_sha256,expected_head_sha256:h.sha256,confirmed:true as const};
  return validSubtitleRequest(r)?r:null;
}
export function beginSubtitleWrite(state:SubtitleWriteSession,r:SubtitleWriteRequest,s:SubtitleResult):SubtitleWriteSession|null{
  if(state.state!=="idle"||!validSubtitleRequest(r)||!sameScope(r,s))return null;
  const expected=r.mode==="save"?subtitleSaveRequest(s,r.texts,true):subtitleApprovalRequest(s,true);
  if(!expected||canonicalSubtitleValue(expected)!==canonicalSubtitleValue(r))return null;
  const revision=r.mode==="save"?s.plan!.next_revision:r.expected_revision;
  const digest=r.mode==="save"?s.plan!.payload_sha256:r.expected_head_sha256;
  if(!hex(digest,64)||!int(revision,1,1000))return null;
  return {state:"pending",reference:{mode:r.mode,campaign_id:r.campaign_id,clip_id:r.clip_id,target_language:r.target_language,
    base_sha256:r.expected_base_sha256,revision,sha256:digest}};
}
function matchesSubtitleOutcome(r:SubtitleWriteReference,result:SubtitleResult):boolean{
  const h=result.current;
  return sameScope(r,result)&&result.base_sha256===r.base_sha256&&!!h&&h.base_sha256===r.base_sha256&&!h.stale&&h.revision===r.revision&&h.sha256===r.sha256&&
    (r.mode==="approve"?h.approved&&h.approved_at!==null:!h.approved&&h.approved_at===null);
}
export function settleSubtitleWrite(state:SubtitleWriteSession,owner:SubtitleWriteSession,result:SubtitleResult|null,snapshot:SubtitleResult):SubtitleWriteSession{
  if(state!==owner||state.state!=="pending")return state;
  return {state:result&&result.mode===state.reference.mode&&matchesSubtitleSource(snapshot,result)&&matchesSubtitleOutcome(state.reference,result)?"verified":"uncertain",reference:state.reference};
}
export function beginSubtitleRecovery(state:SubtitleWriteSession,check:SubtitleRecovery):SubtitleRecovery|null{
  return state.state==="uncertain"&&check.state!=="checking"&&validTranslationRecoveryReference(state.reference)?{state:"checking",owner:state}:null;
}
export function settleSubtitleRecovery(state:SubtitleWriteSession,check:SubtitleRecovery,owner:SubtitleRecovery,result:TranslationRecoveryResult|null):SubtitleRecovery{
  if(check!==owner||check.state!=="checking"||state!==check.owner||state.state!=="uncertain")return check;
  if(!result||canonicalSubtitleValue(result.reference)!==canonicalSubtitleValue(state.reference))return {state:"unavailable",owner:state};
  return {state:"observed",owner:state,result};
}
export function resetSubtitleWrite(state:SubtitleWriteSession,check:SubtitleRecovery,reviewed:boolean):SubtitleWriteSession{
  if(state.state==="verified"&&check.state!=="checking")return {state:"idle"};
  return state.state==="uncertain"&&reviewed===true&&check.state==="observed"&&check.owner===state&&canonicalSubtitleValue(check.result.reference)===canonicalSubtitleValue(state.reference)?{state:"idle"}:state;
}

export type SubtitleSidecarFormat="srt"|"vtt";
export type SubtitleSidecarRequest=SubtitleScope&{revision:number;translation_sha256:string;source_sha256:string;approved_at:number;format:SubtitleSidecarFormat};
export type SubtitleSidecarPlan=SubtitleSidecarRequest&{source_language:string;origin:SubtitleHead["origin"];duration_ms:number;cue_count:number;payload_sha256:string;size_bytes:number;plan_sha256:string};
export type SubtitleSidecarResult={selection:SubtitleSidecarRequest;observed_at:number;plan:SubtitleSidecarPlan;translated_cues:SubtitleCue[]};
const sidecarKeys=[...scopeKeys,"revision","translation_sha256","source_sha256","approved_at","format"];
export function validSubtitleSidecarRequest(v:unknown):v is SubtitleSidecarRequest{
  return obj(v)&&scope(v)&&exact(v,sidecarKeys)&&int(v.revision,1,1000)&&hex(v.translation_sha256,64)&&hex(v.source_sha256,64)&&
    int(v.approved_at,0,epoch)&&(v.format==="srt"||v.format==="vtt")&&new TextEncoder().encode(JSON.stringify(v)).length<=2048;
}
export function canonicalSubtitleVtt(source:SubtitleCue[],texts:string[],duration:number):string{
  // Python translation.encode_vtt first performs the same SRT validation.
  canonicalSubtitleSrt(source,texts,duration);
  const payload="WEBVTT\n\n"+source.map((c,i)=>stamp(c.start_ms).replace(",",".")+" --> "+stamp(c.end_ms).replace(",",".")+"\n"+
    cleanSubtitleText(texts[i]).replace(/&/g,"&amp;").replace(/-->/g,"--&gt;")+"\n\n").join("");
  if(new TextEncoder().encode(payload).length>1048576)throw Error("Oversized VTT");
  return payload;
}
export function canonicalSubtitleSidecarPlan(p:SubtitleSidecarPlan):string{
  const {plan_sha256,...body}=p;return canonicalSubtitleValue(body);
}
export function parseSubtitleSidecar(v:unknown,r:SubtitleSidecarRequest):SubtitleSidecarResult{
  const positive=["read_only","source_and_export_checked","timing_preserved","approval_checked"];
  const negative=["destination_selected","sidecar_written","revision_written","approval_written","translation_accuracy_verified","model_inference_performed","platform_contacted","publication_permission_verified","published","publishing_enabled"];
  if(!validSubtitleSidecarRequest(r)||!obj(v)||!exact(v,["schema_version","selection","observed_at","plan","translated_cues",...positive,...negative])||
    v.schema_version!==1||!validSubtitleSidecarRequest(v.selection)||canonicalSubtitleValue(v.selection)!==canonicalSubtitleValue(r)||
    !int(v.observed_at,r.approved_at,epoch)||!positive.every(k=>v[k]===true)||!negative.every(k=>v[k]===false)||!obj(v.plan))
    throw Error("Invalid subtitle sidecar preparation");
  const p=v.plan;
  if(!exact(p,[...sidecarKeys,"source_language","origin","duration_ms","cue_count","payload_sha256","size_bytes","plan_sha256"])||
    !sidecarKeys.every(k=>p[k]===r[k as keyof SubtitleSidecarRequest])||!validSubtitleLanguage(p.source_language)||
    p.source_language.split("-")[0]===r.target_language.split("-")[0]||(p.origin!=="manual"&&p.origin!=="fixture_v1")||
    !int(p.duration_ms,1,120000)||!int(p.cue_count,1,2000)||!int(p.size_bytes,1,1048576)||!hex(p.payload_sha256,64)||!hex(p.plan_sha256,64))
    throw Error("Invalid subtitle sidecar plan");
  const translated=cues(v.translated_cues,p.duration_ms);
  if(translated.length!==p.cue_count||!validSubtitleTexts(translated.map(c=>c.text)))throw Error("Invalid translated sidecar cues");
  const plan:SubtitleSidecarPlan={...r,source_language:p.source_language,origin:p.origin,duration_ms:p.duration_ms,cue_count:p.cue_count,
    payload_sha256:p.payload_sha256,size_bytes:p.size_bytes,plan_sha256:p.plan_sha256};
  return {selection:{...r},observed_at:v.observed_at,plan,translated_cues:translated};
}
export function canonicalSubtitleSidecarPayload(result:SubtitleSidecarResult):string{
  const c=result.translated_cues,texts=c.map(x=>x.text);
  return (result.plan.format==="srt"?canonicalSubtitleSrt:canonicalSubtitleVtt)(c,texts,result.plan.duration_ms);
}
export async function verifySubtitleSidecar(v:unknown,r:SubtitleSidecarRequest,hash:(s:string)=>Promise<string>):Promise<SubtitleSidecarResult>{
  const result=parseSubtitleSidecar(v,r),p=result.plan;
  const revision=canonicalSubtitleRevision({base_sha256:r.source_sha256,source_language:p.source_language,origin:p.origin,texts:result.translated_cues.map(c=>c.text)});
  const payload=canonicalSubtitleSidecarPayload(result);
  if(await hash(revision)!==r.translation_sha256)throw Error("Subtitle sidecar revision digest mismatch");
  if(new TextEncoder().encode(payload).length!==p.size_bytes||await hash(payload)!==p.payload_sha256||
    await hash(canonicalSubtitleSidecarPlan(p))!==p.plan_sha256)throw Error("Subtitle sidecar payload or plan digest mismatch");
  return result;
}
export function subtitleSidecarSelection(s:SubtitleResult,format:SubtitleSidecarFormat):SubtitleSidecarRequest|null{
  const h=s.current;
  if(!h||!h.approved||h.stale||h.approved_at===null||h.base_sha256!==s.base_sha256)return null;
  const r:SubtitleSidecarRequest={campaign_id:s.campaign_id,clip_id:s.clip_id,target_language:s.target_language,revision:h.revision,
    translation_sha256:h.sha256,source_sha256:s.base_sha256,approved_at:h.approved_at,format};
  return validSubtitleSidecarRequest(r)?r:null;
}
export function matchesSubtitleSidecar(result:SubtitleSidecarResult,snapshot:SubtitleResult,format:SubtitleSidecarFormat):boolean{
  const expected=subtitleSidecarSelection(snapshot,format),h=snapshot.current;
  return !!expected&&!!h&&canonicalSubtitleValue(expected)===canonicalSubtitleValue(result.selection)&&result.observed_at>=snapshot.observed_at&&
    result.plan.duration_ms===snapshot.duration_ms&&result.plan.source_language===snapshot.source_language&&result.plan.origin===h.origin&&
    result.translated_cues.length===snapshot.source_cues.length&&result.translated_cues.every((c,i)=>c.start_ms===snapshot.source_cues[i].start_ms&&
      c.end_ms===snapshot.source_cues[i].end_ms&&c.text===h.texts[i]);
}

export function visibleSubtitleSidecar(result:SubtitleSidecarResult|null,snapshot:SubtitleResult|null,format:SubtitleSidecarFormat,available:boolean):SubtitleSidecarResult|null{
  return available&&result&&snapshot&&matchesSubtitleSidecar(result,snapshot,format)?result:null;
}

export type SubtitleExportRequest=SubtitleSidecarRequest&{confirmed:true;plan_sha256:string};
export type SubtitleManagedDestination={kind:"managed_subtitle_exports";directory:"subtitle-exports";filename:string};
export type SubtitleExportReceipt={selection:SubtitleSidecarRequest;plan_sha256:string;payload_sha256:string;size_bytes:number;cue_count:number;observed_at:number;destination:SubtitleManagedDestination};
export function validSubtitleExportRequest(v:unknown):v is SubtitleExportRequest{
  if(!obj(v)||!exact(v,[...sidecarKeys,"confirmed","plan_sha256"])||v.confirmed!==true||!hex(v.plan_sha256,64))return false;
  const {confirmed,plan_sha256,...selection}=v;
  return validSubtitleSidecarRequest(selection)&&new TextEncoder().encode(JSON.stringify(v)).length<=2048;
}
export function subtitleManagedFilename(r:SubtitleSidecarRequest,planDigest:string):string{
  if(!validSubtitleSidecarRequest(r)||!hex(planDigest,64))throw Error("Invalid managed subtitle filename reference");
  return r.campaign_id+"-"+r.clip_id+"-"+r.target_language+"-r"+r.revision+"-"+planDigest+"."+r.format;
}
export function subtitleConfirmedExport(prepared:SubtitleSidecarResult|null,snapshot:SubtitleResult|null,format:SubtitleSidecarFormat,confirmed:boolean):SubtitleExportRequest|null{
  if(confirmed!==true||!prepared||!snapshot||!matchesSubtitleSidecar(prepared,snapshot,format))return null;
  const r:SubtitleExportRequest={...prepared.selection,confirmed:true,plan_sha256:prepared.plan.plan_sha256};
  return validSubtitleExportRequest(r)?r:null;
}
export function parseSubtitleExportReceipt(v:unknown,r:SubtitleExportRequest,prepared:SubtitleSidecarResult):SubtitleExportReceipt{
  if(!validSubtitleExportRequest(r))throw Error("Invalid confirmed subtitle export");
  const {confirmed,plan_sha256,...selection}=r,p=prepared.plan;
  const positive=["sidecar_written","non_overwriting","source_and_export_checked","approval_checked"];
  const negative=["revision_written","approval_written","translation_accuracy_verified","platform_contacted","publication_permission_verified","published","publishing_enabled"];
  if(canonicalSubtitleValue(prepared.selection)!==canonicalSubtitleValue(selection)||p.plan_sha256!==plan_sha256||
    !sidecarKeys.every(k=>p[k]===selection[k as keyof SubtitleSidecarRequest])||
    !obj(v)||!exact(v,["schema_version","selection","plan_sha256","payload_sha256","size_bytes","cue_count","observed_at","destination",...positive,...negative])||
    v.schema_version!==1||!validSubtitleSidecarRequest(v.selection)||canonicalSubtitleValue(v.selection)!==canonicalSubtitleValue(selection)||
    v.plan_sha256!==plan_sha256||!hex(v.payload_sha256,64)||v.payload_sha256!==p.payload_sha256||
    !int(v.size_bytes,1,1048576)||v.size_bytes!==p.size_bytes||!int(v.cue_count,1,2000)||v.cue_count!==p.cue_count||
    !int(v.observed_at,Math.max(selection.approved_at,prepared.observed_at),epoch)||!positive.every(k=>v[k]===true)||!negative.every(k=>v[k]===false)||
    !obj(v.destination)||!exact(v.destination,["kind","directory","filename"])||v.destination.kind!=="managed_subtitle_exports"||
    v.destination.directory!=="subtitle-exports"||v.destination.filename!==subtitleManagedFilename(selection,plan_sha256))
    throw Error("Unverified managed subtitle export receipt");
  return {selection,plan_sha256,payload_sha256:v.payload_sha256,size_bytes:v.size_bytes,cue_count:v.cue_count,observed_at:v.observed_at,
    destination:{kind:"managed_subtitle_exports",directory:"subtitle-exports",filename:subtitleManagedFilename(selection,plan_sha256)}};
}
export async function verifySubtitleExportPreparation(r:SubtitleExportRequest,prepared:SubtitleSidecarResult,hash:(s:string)=>Promise<string>):Promise<void>{
  if(!validSubtitleExportRequest(r))throw Error("Invalid confirmed subtitle export");
  const {confirmed,plan_sha256,...selection}=r,p=prepared.plan;
  if(canonicalSubtitleValue(prepared.selection)!==canonicalSubtitleValue(selection)||p.plan_sha256!==plan_sha256||
    !sidecarKeys.every(k=>p[k]===selection[k as keyof SubtitleSidecarRequest])||
    !int(prepared.observed_at,selection.approved_at,epoch)||!int(p.cue_count,1,2000)||p.cue_count!==prepared.translated_cues.length||
    !validSubtitleLanguage(p.source_language)||p.source_language.split("-")[0]===selection.target_language.split("-")[0]||
    (p.origin!=="manual"&&p.origin!=="fixture_v1"))throw Error("Subtitle export preparation changed");
  const payload=canonicalSubtitleSidecarPayload(prepared);
  const revision=canonicalSubtitleRevision({base_sha256:selection.source_sha256,source_language:p.source_language,origin:p.origin,texts:prepared.translated_cues.map(c=>c.text)});
  if(new TextEncoder().encode(payload).length!==p.size_bytes||await hash(payload)!==p.payload_sha256||
    await hash(revision)!==selection.translation_sha256||await hash(canonicalSubtitleSidecarPlan(p))!==plan_sha256)throw Error("Subtitle export preparation digest mismatch");
}

export type SubtitleExportReference={selection:SubtitleSidecarRequest;plan_sha256:string;payload_sha256:string;size_bytes:number;cue_count:number;prepared_at:number;destination:SubtitleManagedDestination};
export type SubtitleExportSession={state:"idle"}|{state:"pending"|"uncertain";reference:SubtitleExportReference}|{state:"verified";reference:SubtitleExportReference;receipt:SubtitleExportReceipt};
export function beginSubtitleExport(owner:SubtitleExportSession,request:SubtitleExportRequest,prepared:SubtitleSidecarResult,snapshot:SubtitleResult):SubtitleExportSession|null{
  if(owner.state!=="idle"||!validSubtitleExportRequest(request))return null;
  const expected=subtitleConfirmedExport(prepared,snapshot,request.format,true);
  if(!expected||canonicalSubtitleValue(expected)!==canonicalSubtitleValue(request))return null;
  const p=prepared.plan;
  if(!hex(p.payload_sha256,64)||!int(p.size_bytes,1,1048576)||!int(p.cue_count,1,2000)||p.cue_count!==prepared.translated_cues.length||
    !int(prepared.observed_at,request.approved_at,epoch))return null;
  return {state:"pending",reference:{selection:{...prepared.selection},plan_sha256:p.plan_sha256,payload_sha256:p.payload_sha256,
    size_bytes:p.size_bytes,cue_count:p.cue_count,prepared_at:prepared.observed_at,
    destination:{kind:"managed_subtitle_exports",directory:"subtitle-exports",filename:subtitleManagedFilename(prepared.selection,p.plan_sha256)}}};
}
export function settleSubtitleExport(owner:SubtitleExportSession,pending:SubtitleExportSession,receipt:SubtitleExportReceipt|null):SubtitleExportSession{
  if(owner!==pending||pending.state!=="pending")return owner;
  const r=pending.reference;
  const matches=receipt&&canonicalSubtitleValue(receipt.selection)===canonicalSubtitleValue(r.selection)&&receipt.plan_sha256===r.plan_sha256&&
    receipt.payload_sha256===r.payload_sha256&&receipt.size_bytes===r.size_bytes&&receipt.cue_count===r.cue_count&&
    int(receipt.observed_at,r.prepared_at,epoch)&&canonicalSubtitleValue(receipt.destination)===canonicalSubtitleValue(r.destination);
  return matches&&receipt?{state:"verified",reference:r,receipt}:{state:"uncertain",reference:r};
}
export function dismissSubtitleExport(owner:SubtitleExportSession,ack:boolean):SubtitleExportSession{
  return owner.state==="verified"&&ack===true?{state:"idle"}:owner;
}

export type SubtitleExportRecoveryReference=Omit<SubtitleExportReference,"destination">;
export type SubtitleExportObservation={reference:SubtitleExportRecoveryReference;observed_at:number;destination:SubtitleManagedDestination;file:{size_bytes:number;sha256:string}|null;status:"matching"|"conflicting"|"absent"};
export type SubtitleExportRecovery={state:"idle"}|{state:"checking"|"unavailable";owner:SubtitleExportSession}|{state:"observed";owner:SubtitleExportSession;observation:SubtitleExportObservation};
const exportRecoveryKeys=["selection","plan_sha256","payload_sha256","size_bytes","cue_count","prepared_at"];
export function validSubtitleExportRecoveryReference(v:unknown):v is SubtitleExportRecoveryReference{
  return obj(v)&&exact(v,exportRecoveryKeys)&&validSubtitleSidecarRequest(v.selection)&&hex(v.plan_sha256,64)&&hex(v.payload_sha256,64)&&
    int(v.size_bytes,1,1048576)&&int(v.cue_count,1,2000)&&int(v.prepared_at,v.selection.approved_at,epoch)&&
    new TextEncoder().encode(JSON.stringify(v)).length<=2048;
}
export function subtitleExportRecoveryReference(owner:SubtitleExportSession):SubtitleExportRecoveryReference|null{
  if(owner.state!=="uncertain")return null;
  const {destination,...reference}=owner.reference;
  if(!validSubtitleExportRecoveryReference(reference))return null;
  const expected={kind:"managed_subtitle_exports",directory:"subtitle-exports",filename:subtitleManagedFilename(reference.selection,reference.plan_sha256)};
  return canonicalSubtitleValue(destination)===canonicalSubtitleValue(expected)?reference:null;
}
export function parseSubtitleExportObservation(v:unknown,r:SubtitleExportRecoveryReference):SubtitleExportObservation{
  const negative=["file_contents_disclosed","absolute_path_disclosed","database_checked","source_and_export_checked","approval_checked","write_attempt_verified","absence_proves_failure","sidecar_written","revision_written","publishing_enabled"];
  if(!validSubtitleExportRecoveryReference(r)||!obj(v)||!exact(v,["schema_version","reference","observed_at","destination","file","status","read_only","file_bytes_checked",...negative])||
    v.schema_version!==1||!validSubtitleExportRecoveryReference(v.reference)||canonicalSubtitleValue(v.reference)!==canonicalSubtitleValue(r)||
    !int(v.observed_at,r.prepared_at,epoch)||v.read_only!==true||!negative.every(k=>v[k]===false)||
    !obj(v.destination)||!exact(v.destination,["kind","directory","filename"])||v.destination.kind!=="managed_subtitle_exports"||
    v.destination.directory!=="subtitle-exports"||v.destination.filename!==subtitleManagedFilename(r.selection,r.plan_sha256))
    throw Error("Invalid managed subtitle recovery observation");
  let file:SubtitleExportObservation["file"]=null;
  if(v.file!==null){
    if(!obj(v.file)||!exact(v.file,["size_bytes","sha256"])||!int(v.file.size_bytes,0,1048576)||!hex(v.file.sha256,64))throw Error("Invalid observed subtitle file");
    file={size_bytes:v.file.size_bytes,sha256:v.file.sha256};
  }
  const status=file===null?"absent":file.size_bytes===r.size_bytes&&file.sha256===r.payload_sha256?"matching":"conflicting";
  if(v.status!==status||v.file_bytes_checked!==(file!==null))throw Error("Invalid subtitle recovery classification");
  return {reference:{...r,selection:{...r.selection}},observed_at:v.observed_at,destination:{kind:"managed_subtitle_exports",directory:"subtitle-exports",filename:subtitleManagedFilename(r.selection,r.plan_sha256)},file,status};
}
export function beginSubtitleExportRecovery(owner:SubtitleExportSession,previous:SubtitleExportRecovery):SubtitleExportRecovery|null{
  return previous.state!=="checking"&&subtitleExportRecoveryReference(owner)?{state:"checking",owner}:null;
}
export function settleSubtitleExportRecovery(owner:SubtitleExportSession,current:SubtitleExportRecovery,checking:SubtitleExportRecovery,observation:SubtitleExportObservation|null):SubtitleExportRecovery{
  if(current!==checking||checking.state!=="checking"||checking.owner!==owner||owner.state!=="uncertain")return current;
  const reference=subtitleExportRecoveryReference(owner);
  const matches=reference&&observation&&canonicalSubtitleValue(reference)===canonicalSubtitleValue(observation.reference)&&
    canonicalSubtitleValue(owner.reference.destination)===canonicalSubtitleValue(observation.destination)&&int(observation.observed_at,reference.prepared_at,epoch);
  return matches&&observation?{state:"observed",owner,observation}:{state:"unavailable",owner};
}
export function acknowledgeSubtitleExport(owner:SubtitleExportSession,recovery:SubtitleExportRecovery,ack:boolean):SubtitleExportSession{
  if(owner.state==="verified")return dismissSubtitleExport(owner,ack);
  if(owner.state!=="uncertain"||recovery.state!=="observed"||recovery.owner!==owner||ack!==true)return owner;
  const reference=subtitleExportRecoveryReference(owner),observation=recovery.observation;
  return reference&&validSubtitleExportRecoveryReference(observation.reference)&&canonicalSubtitleValue(reference)===canonicalSubtitleValue(observation.reference)&&
    canonicalSubtitleValue(owner.reference.destination)===canonicalSubtitleValue(observation.destination)&&int(observation.observed_at,reference.prepared_at,epoch)?{state:"idle"}:owner;
}

// Historical observation contains no subtitle text or current eligibility verdict.
export type TranslationRecoveryHead={revision:number;sha256:string;base_sha256:string;created_at:number;approved_at:number|null};
export type TranslationRecoveryResult={reference:SubtitleWriteReference;observed_at:number;export_state:"prepared"|"exported"|"failed";target:TranslationRecoveryHead|null;head:TranslationRecoveryHead|null;status:"matching"|"conflicting"|"absent";approval_status:"recorded_approved"|"recorded_unapproved"|"unknown"};
export function validTranslationRecoveryReference(v:unknown):v is SubtitleWriteReference{
  return obj(v)&&exact(v,[...scopeKeys,"mode","revision","sha256","base_sha256"])&&scope(v)&&
    (v.mode==="save"||v.mode==="approve")&&int(v.revision,1,1000)&&hex(v.sha256,64)&&hex(v.base_sha256,64);
}
export function parseTranslationRecovery(v:unknown,r:SubtitleWriteReference):TranslationRecoveryResult{
  const flags=["texts_disclosed","source_bytes_checked","export_bytes_checked","current_eligibility_checked","cue_alignment_checked","write_attempt_verified","absence_proves_failure","revision_written","approval_written","publishing_enabled"];
  if(!validTranslationRecoveryReference(r)||!obj(v)||!exact(v,["schema_version","reference","observed_at","export_state","target","head","status","approval_status","read_only","recorded_only","recorded_payloads_checked",...flags])||
    v.schema_version!==1||!validTranslationRecoveryReference(v.reference)||canonicalSubtitleValue(v.reference)!==canonicalSubtitleValue(r)||
    !int(v.observed_at,0,epoch)||v.read_only!==true||v.recorded_only!==true||v.recorded_payloads_checked!==true||
    !flags.every(k=>v[k]===false)||(v.export_state!=="prepared"&&v.export_state!=="exported"&&v.export_state!=="failed"))throw Error("Invalid translation recovery response");
  const now=v.observed_at;
  function recorded(x:unknown):TranslationRecoveryHead|null{
    if(x===null)return null;
    if(!obj(x)||!exact(x,["revision","sha256","base_sha256","created_at","approved_at"])||
      !int(x.revision,1,1000)||!hex(x.sha256,64)||!hex(x.base_sha256,64)||!int(x.created_at,0,now)||
      !(x.approved_at===null||int(x.approved_at,x.created_at,now)))throw Error("Invalid recorded translation reference");
    return {revision:x.revision,sha256:x.sha256,base_sha256:x.base_sha256,created_at:x.created_at,approved_at:x.approved_at};
  }
  const target=recorded(v.target),head=recorded(v.head);
  if(target&&(target.revision!==r.revision||!head||head.revision<target.revision||
    (head.revision===target.revision?canonicalSubtitleValue(head)!==canonicalSubtitleValue(target):
    head.created_at<Math.max(target.created_at,target.approved_at??0)))||
    !target&&head?.revision===r.revision)throw Error("Inconsistent historical translation references");
  const status=target===null?"absent":target.sha256===r.sha256&&target.base_sha256===r.base_sha256?"matching":"conflicting";
  const approval_status=status!=="matching"?"unknown":target?.approved_at===null?"recorded_unapproved":"recorded_approved";
  if(v.status!==status||v.approval_status!==approval_status)throw Error("Translation recovery classification mismatch");
  return {reference:{...r},observed_at:now,export_state:v.export_state,target,head,status,approval_status};
}
