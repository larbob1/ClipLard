// Bounded manual short-candidate captions; source eligibility and encoder output remain backend-authoritative.
export type CaptionMode="segments"|"words";
export type CaptionCue={start_ms:number;end_ms:number;text:string};
export type CaptionScope={campaign_id:string;candidate_id:string};
export type CaptionFence={expected_revision:number;expected_head_sha256:string|null;expected_base_sha256:string;expected_approved_at:number|null};
export type CaptionEdit=CaptionFence&{caption_mode:CaptionMode;cues:CaptionCue[]};
export type CaptionRequest=CaptionScope&({mode:"open";caption_mode:CaptionMode}|({mode:"prepare"}&CaptionEdit)|({mode:"save";confirmed:true;plan_sha256:string}&CaptionEdit)|({mode:"approve";confirmed:true}&CaptionFence));
export type CaptionHistory={revision:number;sha256:string;created_at:number;approved_at:number|null};
export type CaptionHead=CaptionHistory&{base_sha256:string};
export type CaptionStyle={style:"box"|"outline"|"word-highlight"|"word-pop";status:"compiled"|"unavailable";sha256:string|null;bytes:number};
export type CaptionPreview={srt_sha256:string;srt_bytes:number;ass_rounding_dropped_cues:number;styles:CaptionStyle[]};
export type CaptionPlan=CaptionScope&{base_sha256:string;expected_revision:number;expected_head_sha256:string|null;expected_approved_at:number|null;next_revision:number;caption_mode:CaptionMode;duration_ms:number;cues:CaptionCue[];payload_sha256:string;preview:CaptionPreview;plan_sha256:string};
export type CaptionResult=CaptionScope&{mode:CaptionRequest["mode"];observed_at:number;duration_ms:number;base_sha256:string;status:"new"|"current"|"stale";caption_mode:CaptionMode;cues:CaptionCue[];head:CaptionHead|null;history:CaptionHistory[];history_truncated:boolean;plan:CaptionPlan|null};
const obj=(v:unknown):v is Record<string,unknown>=>typeof v==="object"&&v!==null&&!Array.isArray(v);
const exact=(v:Record<string,unknown>,keys:readonly string[])=>Object.keys(v).length===keys.length&&keys.every(k=>Object.hasOwn(v,k));
const int=(v:unknown,min:number,max:number):v is number=>typeof v==="number"&&Number.isSafeInteger(v)&&v>=min&&v<=max;
const hex=(v:unknown,n=64):v is string=>typeof v==="string"&&v.length===n&&!/[^0-9a-f]/.test(v);
const mode=(v:unknown):v is CaptionMode=>v==="words"||v==="segments";
const epoch=4102444800;
export function validCaptionCues(v:unknown,duration=120000,allowEmpty=false):v is CaptionCue[]{
  if(!Array.isArray(v)||v.length>100||(!allowEmpty&&!v.length))return false;
  let previous=0;
  for(const c of v){
    if(!obj(c)||!exact(c,["start_ms","end_ms","text"])||!int(c.start_ms,previous,duration-1)||!int(c.end_ms,c.start_ms+1,duration)||
      typeof c.text!=="string"||!c.text.replace(/[\p{Z}\s]/gu,"")||Array.from(c.text).length>500||/[\p{Cc}\p{Cf}\p{Cs}]/u.test(c.text))return false;
    previous=c.end_ms;
  }
  return true;
}
export function validCaptionRequest(v:unknown):v is CaptionRequest{
  if(!obj(v)||!hex(v.campaign_id,32)||!hex(v.candidate_id,32))return false;
  const keys=["mode","campaign_id","candidate_id"];
  if(v.mode==="open")return exact(v,[...keys,"caption_mode"])&&mode(v.caption_mode);
  if(v.mode!=="prepare"&&v.mode!=="save"&&v.mode!=="approve")return false;
  keys.push("expected_revision","expected_head_sha256","expected_base_sha256","expected_approved_at");
  if(v.mode!=="approve")keys.push("caption_mode","cues");
  if(v.mode!=="prepare")keys.push("confirmed");
  if(v.mode==="save")keys.push("plan_sha256");
  return exact(v,keys)&&int(v.expected_revision,v.mode==="approve"?1:0,v.mode==="approve"?10000:9999)&&hex(v.expected_base_sha256)&&
    (v.expected_revision===0?v.expected_head_sha256===null&&v.expected_approved_at===null:hex(v.expected_head_sha256))&&
    (v.expected_approved_at===null||int(v.expected_approved_at,0,epoch))&&
    (v.mode==="approve"?v.expected_approved_at===null:mode(v.caption_mode)&&validCaptionCues(v.cues))&&
    (v.mode==="prepare"||v.confirmed===true)&&(v.mode!=="save"||hex(v.plan_sha256))&&
    new TextEncoder().encode(JSON.stringify(v)).length<=32768;
}
export function canonicalCaptionValue(v:unknown):string{
  function sorted(x:unknown):unknown{
    if(Array.isArray(x))return x.map(sorted);
    if(obj(x))return Object.fromEntries(Object.keys(x).sort().map(k=>[k,sorted(x[k])]));
    return x;
  }
  return JSON.stringify(sorted(v)).replace(/[\u007f-\uffff]/g,c=>"\\u"+c.charCodeAt(0).toString(16).padStart(4,"0"));
}
export function canonicalCaptionRevision(base:string,captionMode:CaptionMode,cues:CaptionCue[]):string{
  return canonicalCaptionValue({base_sha256:base,mode:captionMode,cues});
}
export function canonicalCaptionPlan(plan:CaptionPlan):string{
  const {plan_sha256:_,...rest}=plan;
  return canonicalCaptionValue(rest);
}
function historyRow(v:unknown,now:number,head=false):CaptionHistory{
  if(!obj(v)||!exact(v,head?["revision","sha256","created_at","approved_at","base_sha256"]:["revision","sha256","created_at","approved_at"])||
    !int(v.revision,1,10000)||!hex(v.sha256)||!int(v.created_at,0,now)||
    !(v.approved_at===null||int(v.approved_at,v.created_at,now)))throw Error("Invalid caption history");
  return {revision:v.revision,sha256:v.sha256,created_at:v.created_at,approved_at:v.approved_at};
}
function preview(v:unknown,cues:CaptionCue[]):CaptionPreview{
  const styles=["box","outline","word-highlight","word-pop"] as const;
  if(!obj(v)||!exact(v,["srt_sha256","srt_bytes","ass_rounding_dropped_cues","styles"])||!hex(v.srt_sha256)||
    !int(v.srt_bytes,1,1048576)||v.ass_rounding_dropped_cues!==cues.filter(c=>Math.floor(c.end_ms/10)<=Math.ceil(c.start_ms/10)).length||
    !int(v.ass_rounding_dropped_cues,0,cues.length)||!Array.isArray(v.styles)||v.styles.length!==styles.length)throw Error("Invalid caption encoder diagnostics");
  const entries=v.styles.map((s,i):CaptionStyle=>{
    if(!obj(s)||!exact(s,["style","status","sha256","bytes"])||s.style!==styles[i]||
      (s.status==="compiled"?(!hex(s.sha256)||!int(s.bytes,1,1048576)||v.ass_rounding_dropped_cues===cues.length):
      s.status!=="unavailable"||s.sha256!==null||s.bytes!==0))throw Error("Invalid caption style diagnostic");
    return {style:styles[i],status:s.status as CaptionStyle["status"],sha256:s.sha256 as string|null,bytes:s.bytes as number};
  });
  return {srt_sha256:v.srt_sha256,srt_bytes:v.srt_bytes,ass_rounding_dropped_cues:v.ass_rounding_dropped_cues,styles:entries};
}
export function parseCaptionResult(v:unknown,r:CaptionRequest):CaptionResult{
  const negative=["source_modified","transcript_modified","candidate_approval_modified","style_saved","media_rendered","rendering_enabled","launch_authorized","publishing_enabled"];
  if(!validCaptionRequest(r)||!obj(v)||!exact(v,["schema_version","mode","campaign_id","candidate_id","observed_at","duration_ms","base_sha256","status","caption_mode","cues","head","history","history_truncated","plan","read_only","source_and_permission_checked","revision_written","approval_written",...negative])||
    v.schema_version!==1||v.mode!==r.mode||v.campaign_id!==r.campaign_id||v.candidate_id!==r.candidate_id||!int(v.observed_at,0,epoch)||!int(v.duration_ms,1000,120000)||
    !hex(v.base_sha256)||!mode(v.caption_mode)||!validCaptionCues(v.cues,v.duration_ms,v.status!=="current")||
    v.read_only!==(r.mode==="open"||r.mode==="prepare")||v.source_and_permission_checked!==true||v.revision_written!==(r.mode==="save")||
    v.approval_written!==(r.mode==="approve")||!negative.every(k=>v[k]===false)||!Array.isArray(v.history)||v.history.length>25||
    typeof v.history_truncated!=="boolean"||v.history_truncated&&v.history.length!==25)throw Error("Invalid caption snapshot");
  const now=v.observed_at,duration=v.duration_ms,base=v.base_sha256,cues=v.cues,captionMode=v.caption_mode,status=v.status;
  const history=v.history.map(x=>historyRow(x,now));
  if(history.some((x,i)=>i>0&&(x.revision>=history[i-1].revision||x.created_at>history[i-1].created_at)))throw Error("Invalid caption history order");
  let head:CaptionHead|null=null;
  if(v.head!==null){
    if(!obj(v.head)||!hex(v.head.base_sha256))throw Error("Invalid caption head");
    const h=historyRow(v.head,now,true);
    head={...h,base_sha256:v.head.base_sha256};
    if(!history.length||canonicalCaptionValue(history[0])!==canonicalCaptionValue(h))throw Error("Caption head mismatch");
  }else if(history.length||v.history_truncated)throw Error("Unexpected caption history");
  if((status!=="new"&&status!=="current"&&status!=="stale")||(status==="new")!==(head===null)||
    (status==="current")!==(head!==null&&head.base_sha256===base)||
    (status!=="current"&&r.mode!=="approve"&&captionMode!==r.caption_mode))throw Error("Invalid caption status");
  let plan:CaptionPlan|null=null;
  if(r.mode!=="open"&&base!==r.expected_base_sha256)throw Error("Caption base mismatch");
  if(r.mode==="open"||r.mode==="approve"){
    if(v.plan!==null)throw Error("Unexpected caption plan");
    if(r.mode==="approve"&&(status!=="current"||!head||head.revision!==r.expected_revision||head.sha256!==r.expected_head_sha256||head.approved_at!==now))throw Error("Caption approval receipt mismatch");
  }else{
    const p=v.plan;
    if(!obj(p)||!exact(p,["campaign_id","candidate_id","base_sha256","expected_revision","expected_head_sha256","expected_approved_at","next_revision","caption_mode","duration_ms","cues","payload_sha256","preview","plan_sha256"])||
      p.campaign_id!==r.campaign_id||p.candidate_id!==r.candidate_id||p.base_sha256!==base||p.expected_revision!==r.expected_revision||
      p.expected_head_sha256!==r.expected_head_sha256||p.expected_approved_at!==r.expected_approved_at||p.next_revision!==r.expected_revision+1||
      p.caption_mode!==r.caption_mode||p.duration_ms!==duration||!validCaptionCues(p.cues,duration)||canonicalCaptionValue(p.cues)!==canonicalCaptionValue(r.cues)||
      !hex(p.payload_sha256)||!hex(p.plan_sha256))throw Error("Invalid caption plan");
    plan={campaign_id:r.campaign_id,candidate_id:r.candidate_id,base_sha256:base,expected_revision:r.expected_revision,expected_head_sha256:r.expected_head_sha256,
      expected_approved_at:r.expected_approved_at,next_revision:r.expected_revision+1,caption_mode:r.caption_mode,duration_ms:duration,cues:p.cues,
      payload_sha256:p.payload_sha256,preview:preview(p.preview,p.cues),plan_sha256:p.plan_sha256};
    if(r.mode==="prepare"){
      if((head?.revision??0)!==r.expected_revision||(head?.sha256??null)!==r.expected_head_sha256||(head?.approved_at??null)!==r.expected_approved_at)throw Error("Caption preparation head mismatch");
    }else if(status!=="current"||!head||head.revision!==plan.next_revision||head.sha256!==plan.payload_sha256||head.created_at!==now||head.approved_at!==null||
      captionMode!==plan.caption_mode||canonicalCaptionValue(cues)!==canonicalCaptionValue(plan.cues)||plan.plan_sha256!==r.plan_sha256||
      (r.expected_revision>0?(history[1]?.revision!==r.expected_revision||history[1]?.sha256!==r.expected_head_sha256||history[1]?.approved_at!==r.expected_approved_at):history.length!==1))
      throw Error("Caption save receipt mismatch");
  }
  return {mode:r.mode,campaign_id:r.campaign_id,candidate_id:r.candidate_id,observed_at:now,duration_ms:duration,base_sha256:base,status,caption_mode:captionMode,cues,head,history,history_truncated:v.history_truncated,plan};
}
// Match Python captions._clean and encode_srt for validated desktop cues.
export function canonicalCaptionSrt(cues:CaptionCue[],duration:number):string{
  if(!int(duration,1000,120000)||!validCaptionCues(cues,duration))throw Error("Invalid caption SRT input");
  const stamp=(ms:number)=>[Math.floor(ms/3600000),Math.floor(ms/60000)%60,Math.floor(ms/1000)%60].map(n=>String(n).padStart(2,"0")).join(":")+","+String(ms%1000).padStart(3,"0");
  const markup:Record<string,string>={"<":"＜",">":"＞","{":"｛","}":"｝"};
  const payload=cues.map((c,i)=>{
    const clean=c.text.replace(/[\u0009-\u000d\u001c-\u0020\u0085\u00a0\u1680\u2000-\u200a\u2028\u2029\u202f\u205f\u3000]+/g," ").replace(/^ +| +$/g,"").replace(/[<>{}]/g,t=>markup[t]);
    if(!clean)throw Error("Empty caption SRT");
    return String(i+1)+"\n"+stamp(c.start_ms)+" --> "+stamp(c.end_ms)+"\n"+clean+"\n\n";
  }).join("");
  if(new TextEncoder().encode(payload).length>1048576)throw Error("Oversized caption SRT");
  return payload;
}
export async function verifyCaptionResult(v:unknown,r:CaptionRequest,hash:(s:string)=>Promise<string>):Promise<CaptionResult>{
  const result=parseCaptionResult(v,r);
  if(result.status==="current"&&result.head&&await hash(canonicalCaptionRevision(result.base_sha256,result.caption_mode,result.cues))!==result.head.sha256)
    throw Error("Caption head digest mismatch");
  if(result.plan&&(await hash(canonicalCaptionRevision(result.plan.base_sha256,result.plan.caption_mode,result.plan.cues))!==result.plan.payload_sha256||
    await hash(canonicalCaptionPlan(result.plan))!==result.plan.plan_sha256))throw Error("Caption plan digest mismatch");
  if(result.plan){
    const srt=canonicalCaptionSrt(result.plan.cues,result.plan.duration_ms);
    if(new TextEncoder().encode(srt).length!==result.plan.preview.srt_bytes||await hash(srt)!==result.plan.preview.srt_sha256)
      throw Error("Caption SRT diagnostic mismatch");
  }
  return result;
}

export type CaptionPrepareRequest=Extract<CaptionRequest,{mode:"prepare"}>;
export type CaptionWriteRequest=Extract<CaptionRequest,{mode:"save"|"approve"}>;
function captionFence(s:CaptionResult):CaptionScope&CaptionFence{
  return {campaign_id:s.campaign_id,candidate_id:s.candidate_id,expected_base_sha256:s.base_sha256,
    expected_revision:s.head?.revision??0,expected_head_sha256:s.head?.sha256??null,expected_approved_at:s.head?.approved_at??null};
}
export function captionPreparation(s:CaptionResult,m:CaptionMode,cues:CaptionCue[]):CaptionPrepareRequest|null{
  if(!validCaptionCues(cues,s.duration_ms))return null;
  const r:CaptionPrepareRequest={...captionFence(s),mode:"prepare",caption_mode:m,cues:structuredClone(cues)};
  return validCaptionRequest(r)?r:null;
}
export function sameCaptionSnapshot(a:CaptionResult,b:CaptionResult):boolean{
  return a.campaign_id===b.campaign_id&&a.candidate_id===b.candidate_id&&a.base_sha256===b.base_sha256&&
    a.duration_ms===b.duration_ms&&b.observed_at>=a.observed_at&&a.status===b.status&&a.caption_mode===b.caption_mode&&
    canonicalCaptionValue(a.head)===canonicalCaptionValue(b.head)&&canonicalCaptionValue(a.cues)===canonicalCaptionValue(b.cues);
}
export function captionSaveRequest(s:CaptionResult,m:CaptionMode,cues:CaptionCue[],confirmed:boolean):CaptionWriteRequest|null{
  const p=s.plan,r=captionPreparation(s,m,cues);
  if(!confirmed||s.mode!=="prepare"||!p||!r||p.campaign_id!==r.campaign_id||p.candidate_id!==r.candidate_id||
    p.base_sha256!==r.expected_base_sha256||p.expected_revision!==r.expected_revision||p.expected_head_sha256!==r.expected_head_sha256||
    p.expected_approved_at!==r.expected_approved_at||p.caption_mode!==m||p.duration_ms!==s.duration_ms||
    canonicalCaptionValue(p.cues)!==canonicalCaptionValue(cues))return null;
  const save:CaptionWriteRequest={...r,mode:"save",confirmed:true,plan_sha256:p.plan_sha256};
  return validCaptionRequest(save)?save:null;
}
export function captionApprovalRequest(s:CaptionResult,m:CaptionMode,cues:CaptionCue[],confirmed:boolean):CaptionWriteRequest|null{
  if(!confirmed||s.mode!=="open"||s.status!=="current"||!s.head||s.head.approved_at!==null||m!==s.caption_mode||
    canonicalCaptionValue(cues)!==canonicalCaptionValue(s.cues))return null;
  const r:CaptionWriteRequest={...captionFence(s),mode:"approve",confirmed:true};
  return validCaptionRequest(r)?r:null;
}
export type CaptionWriteReference=CaptionScope&{operation:"save"|"approve";revision:number;sha256:string;base_sha256:string;plan_sha256:string|null};
export type CaptionWriteSession={state:"idle"}|{state:"pending"|"verified"|"uncertain";reference:CaptionWriteReference};
export function beginCaptionWrite(state:CaptionWriteSession,r:CaptionWriteRequest,s:CaptionResult):CaptionWriteSession|null{
  if(state.state!=="idle")return null;
  const expected=r.mode==="save"?captionSaveRequest(s,r.caption_mode,r.cues,true):captionApprovalRequest(s,s.caption_mode,s.cues,true);
  if(!expected||canonicalCaptionValue(expected)!==canonicalCaptionValue(r))return null;
  const revision=r.mode==="save"?s.plan?.next_revision:s.head?.revision,sha=r.mode==="save"?s.plan?.payload_sha256:s.head?.sha256;
  if(revision===undefined||sha===undefined)return null;
  return {state:"pending",reference:{campaign_id:r.campaign_id,candidate_id:r.candidate_id,operation:r.mode,revision,sha256:sha,
    base_sha256:s.base_sha256,plan_sha256:r.mode==="save"?r.plan_sha256:null}};
}
export function settleCaptionWrite(current:CaptionWriteSession,pending:CaptionWriteSession,result:CaptionResult|null,s:CaptionResult):CaptionWriteSession{
  if(current!==pending||pending.state!=="pending")return current;
  const r=pending.reference;
  const matched=result?.mode===r.operation&&result.campaign_id===r.campaign_id&&result.candidate_id===r.candidate_id&&result.status==="current"&&
    result.base_sha256===r.base_sha256&&result.head?.revision===r.revision&&result.head.sha256===r.sha256&&result.observed_at>=s.observed_at&&
    (r.operation==="save"?result.head.approved_at===null&&result.plan?.plan_sha256===r.plan_sha256&&canonicalCaptionValue(result.plan)===canonicalCaptionValue(s.plan):
      result.head.approved_at===result.observed_at&&result.plan===null);
  return {state:matched?"verified":"uncertain",reference:r};
}
export function dismissCaptionWrite(state:CaptionWriteSession,ack:boolean):CaptionWriteSession{
  return state.state==="verified"&&ack===true?{state:"idle"}:state;
}

export type CaptionRecoveryResult={reference:CaptionWriteReference;observed_at:number;candidate_state:"pending"|"approved"|"rejected";target:CaptionHead|null;head:CaptionHead|null;status:"matching"|"conflicting"|"absent";approval_status:"recorded_approved"|"recorded_unapproved"|"unknown"};
export type CaptionRecoverySession={state:"idle"}|{state:"checking"|"unavailable";owner:CaptionWriteSession}|{state:"observed";owner:CaptionWriteSession;result:CaptionRecoveryResult};
export function validCaptionRecoveryReference(v:unknown):v is CaptionWriteReference{
  return obj(v)&&exact(v,["campaign_id","candidate_id","operation","revision","sha256","base_sha256","plan_sha256"])&&
    hex(v.campaign_id,32)&&hex(v.candidate_id,32)&&int(v.revision,1,10000)&&hex(v.sha256)&&hex(v.base_sha256)&&
    (v.operation==="save"?hex(v.plan_sha256):v.operation==="approve"&&v.plan_sha256===null);
}
export function parseCaptionRecovery(v:unknown,r:CaptionWriteReference):CaptionRecoveryResult{
  const flags=["source_bytes_checked","current_eligibility_checked","write_attempt_verified","absence_proves_failure","revision_written","approval_written","rendering_enabled","launch_authorized","publishing_enabled"];
  if(!validCaptionRecoveryReference(r)||!obj(v)||!exact(v,["schema_version","reference","observed_at","candidate_state","target","head","status","approval_status","read_only","recorded_only","recorded_payloads_checked",...flags])||
    v.schema_version!==1||!validCaptionRecoveryReference(v.reference)||canonicalCaptionValue(v.reference)!==canonicalCaptionValue(r)||
    !int(v.observed_at,0,epoch)||v.read_only!==true||v.recorded_only!==true||v.recorded_payloads_checked!==true||
    !flags.every(k=>v[k]===false)||(v.candidate_state!=="pending"&&v.candidate_state!=="approved"&&v.candidate_state!=="rejected"))throw Error("Invalid caption recovery response");
  const now=v.observed_at;
  function reference(x:unknown):CaptionHead|null{
    if(x===null)return null;
    if(!obj(x)||!hex(x.base_sha256))throw Error("Invalid caption recovery head");
    return {...historyRow(x,now,true),base_sha256:x.base_sha256};
  }
  const target=reference(v.target),head=reference(v.head);
  if(target&&(target.revision!==r.revision||!head||head.revision<target.revision||head.created_at<target.created_at||
    head.revision>target.revision&&head.created_at<Math.max(target.created_at,target.approved_at??0)||
    head.revision===target.revision&&canonicalCaptionValue(head)!==canonicalCaptionValue(target))||
    !target&&head?.revision===r.revision)throw Error("Inconsistent recorded caption references");
  const status=target===null?"absent":target.sha256===r.sha256&&target.base_sha256===r.base_sha256?"matching":"conflicting";
  const approval_status=status!=="matching"?"unknown":target?.approved_at===null?"recorded_unapproved":"recorded_approved";
  if(v.status!==status||v.approval_status!==approval_status)throw Error("Caption recovery classification mismatch");
  return {reference:{...r},observed_at:now,candidate_state:v.candidate_state,target,head,status,approval_status};
}
export function beginCaptionRecovery(owner:CaptionWriteSession,previous:CaptionRecoverySession):CaptionRecoverySession|null{
  return owner.state==="uncertain"&&previous.state!=="checking"&&validCaptionRecoveryReference(owner.reference)?{state:"checking",owner}:null;
}
export function settleCaptionRecovery(owner:CaptionWriteSession,current:CaptionRecoverySession,checking:CaptionRecoverySession,result:CaptionRecoveryResult|null):CaptionRecoverySession{
  if(current!==checking||checking.state!=="checking"||checking.owner!==owner||owner.state!=="uncertain")return current;
  return result&&canonicalCaptionValue(result.reference)===canonicalCaptionValue(owner.reference)?{state:"observed",owner,result}:{state:"unavailable",owner};
}
export function dismissCaptionSession(owner:CaptionWriteSession,recovery:CaptionRecoverySession,ack:boolean):CaptionWriteSession{
  if(owner.state==="verified")return dismissCaptionWrite(owner,ack);
  return owner.state==="uncertain"&&recovery.state==="observed"&&recovery.owner===owner&&ack===true&&validCaptionRecoveryReference(recovery.result.reference)&&canonicalCaptionValue(recovery.result.reference)===canonicalCaptionValue(owner.reference)?{state:"idle"}:owner;
}
