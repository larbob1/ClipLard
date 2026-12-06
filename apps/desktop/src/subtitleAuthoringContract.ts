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
export function validSubtitleTexts(v:unknown):v is string[]{
  return Array.isArray(v)&&v.length>=1&&v.length<=2000&&v.every(t=>typeof t==="string"&&t.trim().length>0&&Array.from(t).length<=500&&!/[\p{Cc}\p{Cf}\p{Cs}]/u.test(t));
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
      !int(c.end_ms,c.start_ms+1,duration)||typeof c.text!=="string"||!c.text.trim()||Array.from(c.text).length>20000||/[\p{Cc}\p{Cs}]/u.test(c.text))throw Error("Invalid cue timing or text");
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
export function canonicalSubtitleSrt(source:SubtitleCue[],texts:string[],duration:number):string{
  if(!validSubtitleTexts(texts)||texts.length!==source.length)throw Error("Invalid SRT texts");
  const checked=cues(source,duration),markup:Record<string,string>={"<":"＜",">":"＞","{":"｛","}":"｝"};
  const payload=checked.map((c,i)=>{
    const clean=texts[i].replace(/[\u0009-\u000d\u001c-\u0020\u0085\u00a0\u1680\u2000-\u200a\u2028\u2029\u202f\u205f\u3000]+/g," ").trim().replace(/[<>{}]/g,t=>markup[t]);
    if(!clean)throw Error("Empty subtitle");
    return String(i+1)+"\n"+stamp(c.start_ms)+" --> "+stamp(c.end_ms)+"\n"+clean+"\n\n";
  }).join("");
  if(new TextEncoder().encode(payload).length>1048576)throw Error("Oversized SRT");
  return payload;
}

export type SubtitleWriteRequest=Extract<SubtitleRequest,{mode:"save"|"approve"}>;
export type SubtitleWriteReference=SubtitleScope&{mode:"save"|"approve";base_sha256:string;revision:number;sha256:string};
export type SubtitleWriteSession={state:"idle"}|{state:"pending"|"uncertain"|"verified";reference:SubtitleWriteReference};
export type SubtitleRecovery={state:"idle"}|{state:"checking"|"unavailable";owner:SubtitleWriteSession}|{state:"observed";owner:SubtitleWriteSession;revision:number|null;sha256:string|null;approved:boolean;matches:boolean};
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
  return state.state==="uncertain"&&check.state!=="checking"?{state:"checking",owner:state}:null;
}
export function settleSubtitleRecovery(state:SubtitleWriteSession,check:SubtitleRecovery,owner:SubtitleRecovery,result:SubtitleResult|null):SubtitleRecovery{
  if(check!==owner||check.state!=="checking"||state!==check.owner||state.state!=="uncertain")return check;
  if(!result||result.mode!=="open"||!sameScope(state.reference,result))return {state:"unavailable",owner:state};
  return {state:"observed",owner:state,revision:result.current?.revision??null,sha256:result.current?.sha256??null,approved:result.current?.approved??false,matches:matchesSubtitleOutcome(state.reference,result)};
}
export function resetSubtitleWrite(state:SubtitleWriteSession,check:SubtitleRecovery,reviewed:boolean):SubtitleWriteSession{
  if(state.state==="pending"||check.state==="checking"||(state.state==="uncertain"&&(!reviewed||check.state==="idle")))return state;
  return {state:"idle"};
}
