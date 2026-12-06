// Non-destructive revision authoring; backend source eligibility remains authoritative.
export type TimelineFrame={time_ms:number;x:number;y:number};
export type TimelineDecision={start_ms:number;end_ms:number;crop_plan_id:string|null;crop_plan_sha256:string|null;keyframes:TimelineFrame[]};
export type TimelineGeometry={id:string;sha256:string;source_width:number;source_height:number;width:number;height:number;initial_x:number;initial_y:number};
export type TimelineScope={campaign_id:string;candidate_id:string};
export type TimelineEdit={expected_revision:number;expected_base_sha256:string;expected_head_sha256:string|null;decision:TimelineDecision};
export type TimelineRequest=TimelineScope&({mode:"open"}|({mode:"prepare"}&TimelineEdit)|({mode:"save";confirmed:true;plan_sha256:string}&TimelineEdit));
export type TimelineHistory={revision:number;sha256:string;created_at:number};
export type TimelineHead=TimelineHistory&{base_sha256:string};
export type TimelinePlan=TimelineScope&{base_sha256:string;expected_revision:number;expected_head_sha256:string|null;next_revision:number;payload_sha256:string;decision:TimelineDecision;geometry:TimelineGeometry|null;duration_ms:number;plan_sha256:string};
export type TimelineResult=TimelineScope&{mode:TimelineRequest["mode"];observed_at:number;candidate_start_ms:number;candidate_end_ms:number;base_sha256:string;head:TimelineHead|null;status:"new"|"current"|"stale";decision:TimelineDecision;history:TimelineHistory[];history_truncated:boolean;crop_plans:TimelineGeometry[];invalid_crop_plans:number;crop_plans_truncated:boolean;active_geometry:TimelineGeometry|null;plan:TimelinePlan|null};
const obj=(v:unknown):v is Record<string,unknown>=>typeof v==="object"&&v!==null&&!Array.isArray(v);
const exact=(v:Record<string,unknown>,keys:readonly string[])=>Object.keys(v).length===keys.length&&keys.every(k=>Object.hasOwn(v,k));
const int=(v:unknown,min:number,max:number):v is number=>typeof v==="number"&&Number.isSafeInteger(v)&&v>=min&&v<=max;
const hex=(v:unknown,n=64):v is string=>typeof v==="string"&&v.length===n&&!/[^0-9a-f]/.test(v);
const id=(v:unknown):v is string=>typeof v==="string"&&!!v.trim()&&Array.from(v).length<=128&&!/[\p{Cc}\p{Cf}\p{Cs}]/u.test(v);
export function validTimelineDecision(v:unknown):v is TimelineDecision{
  if(!obj(v)||!exact(v,["start_ms","end_ms","crop_plan_id","crop_plan_sha256","keyframes"])||
    !int(v.start_ms,0,599000)||!int(v.end_ms,v.start_ms+1000,600000)||!Array.isArray(v.keyframes)||v.keyframes.length>120||
    (v.crop_plan_id===null?(v.crop_plan_sha256!==null||v.keyframes.length!==0):(!id(v.crop_plan_id)||!hex(v.crop_plan_sha256)||v.keyframes.length===0)))return false;
  let previous=-1;
  for(const f of v.keyframes){
    if(!obj(f)||!exact(f,["time_ms","x","y"])||!int(f.time_ms,previous+1,v.end_ms-v.start_ms-1)||
      (previous===-1&&f.time_ms!==0)||!int(f.x,0,16384)||!int(f.y,0,16384)||f.x%2!==0||f.y%2!==0)return false;
    previous=f.time_ms;
  }
  return true;
}
export function validTimelineRequest(v:unknown):v is TimelineRequest{
  if(!obj(v)||!hex(v.campaign_id,32)||!hex(v.candidate_id,32))return false;
  const keys=["mode","campaign_id","candidate_id"];
  if(v.mode==="open")return exact(v,keys);
  if(v.mode!=="prepare"&&v.mode!=="save")return false;
  keys.push("expected_revision","expected_base_sha256","expected_head_sha256","decision");
  if(v.mode==="save")keys.push("confirmed","plan_sha256");
  return exact(v,keys)&&int(v.expected_revision,0,9999)&&hex(v.expected_base_sha256)&&
    (v.expected_revision===0?v.expected_head_sha256===null:hex(v.expected_head_sha256))&&validTimelineDecision(v.decision)&&
    (v.mode==="prepare"||v.confirmed===true&&hex(v.plan_sha256))&&new TextEncoder().encode(JSON.stringify(v)).length<=16384;
}
export function canonicalTimelineValue(v:unknown):string{
  function sorted(x:unknown):unknown{
    if(Array.isArray(x))return x.map(sorted);
    if(obj(x))return Object.fromEntries(Object.keys(x).sort().map(k=>[k,sorted(x[k])]));
    return x;
  }
  return JSON.stringify(sorted(v)).replace(/[\u007f-\uffff]/g,c=>"\\u"+c.charCodeAt(0).toString(16).padStart(4,"0"));
}
export function canonicalTimelineRevision(base:string,decision:TimelineDecision):string{
  return canonicalTimelineValue({base_sha256:base,decision});
}
export function canonicalTimelinePlan(plan:TimelinePlan):string{
  const {plan_sha256:_,...rest}=plan;
  return canonicalTimelineValue(rest);
}
function geometry(v:unknown):TimelineGeometry{
  if(!obj(v)||!exact(v,["id","sha256","source_width","source_height","width","height","initial_x","initial_y"])||
    !id(v.id)||!hex(v.sha256)||!int(v.source_width,32,16384)||!int(v.source_height,32,16384)||
    !int(v.width,18,v.source_width)||!int(v.height,32,v.source_height)||
    v.width!==18*Math.min(Math.floor(v.source_width/18),Math.floor(v.source_height/32))||v.height!==v.width/18*32||
    !int(v.initial_x,0,v.source_width-v.width)||!int(v.initial_y,0,v.source_height-v.height)||v.initial_x%2||v.initial_y%2)throw Error("Invalid timeline geometry");
  return {id:v.id,sha256:v.sha256,source_width:v.source_width,source_height:v.source_height,width:v.width,height:v.height,initial_x:v.initial_x,initial_y:v.initial_y};
}
export function timelineDecisionFits(d:TimelineDecision,start:number,end:number,g:TimelineGeometry|null):boolean{
  return validTimelineDecision(d)&&d.start_ms>=start&&d.end_ms<=end&&
    (g===null?d.crop_plan_id===null:d.crop_plan_id===g.id&&d.crop_plan_sha256===g.sha256&&
      d.keyframes.every(k=>k.x<=g.source_width-g.width&&k.y<=g.source_height-g.height));
}
function historyRow(v:unknown,now:number,head=false):TimelineHistory{
  if(!obj(v)||!exact(v,head?["revision","sha256","created_at","base_sha256"]:["revision","sha256","created_at"])||
    !int(v.revision,1,10000)||!hex(v.sha256)||!int(v.created_at,0,now))throw Error("Invalid timeline history");
  return {revision:v.revision,sha256:v.sha256,created_at:v.created_at};
}
export function parseTimelineResult(v:unknown,r:TimelineRequest):TimelineResult{
  const write=r.mode==="save",negative=["source_modified","approval_modified","media_rendered","rendering_enabled","launch_authorized","publishing_enabled"];
  if(!validTimelineRequest(r)||!obj(v)||!exact(v,["schema_version","mode","campaign_id","candidate_id","observed_at","candidate_start_ms","candidate_end_ms","base_sha256","head","status","decision","history","history_truncated","crop_plans","invalid_crop_plans","crop_plans_truncated","active_geometry","plan","read_only","source_and_permission_checked","revision_written",...negative])||
    v.schema_version!==1||v.mode!==r.mode||v.campaign_id!==r.campaign_id||v.candidate_id!==r.candidate_id||!int(v.observed_at,0,4102444800)||
    !int(v.candidate_start_ms,0,599000)||!int(v.candidate_end_ms,v.candidate_start_ms+1000,600000)||v.candidate_end_ms-v.candidate_start_ms>120000||
    !hex(v.base_sha256)||!validTimelineDecision(v.decision)||v.read_only!==!write||v.source_and_permission_checked!==true||
    v.revision_written!==write||!negative.every(k=>v[k]===false)||!Array.isArray(v.history)||v.history.length>25||
    typeof v.history_truncated!=="boolean"||v.history_truncated&&v.history.length!==25||!Array.isArray(v.crop_plans)||v.crop_plans.length>25||
    !int(v.invalid_crop_plans,0,25-v.crop_plans.length)||typeof v.crop_plans_truncated!=="boolean"||
    v.crop_plans_truncated&&v.crop_plans.length+v.invalid_crop_plans!==25)throw Error("Invalid timeline snapshot");
  const now=v.observed_at,start=v.candidate_start_ms,end=v.candidate_end_ms,base=v.base_sha256,decision=v.decision;
  const history=v.history.map(x=>historyRow(x,now));
  if(history.some((x,i)=>i>0&&(x.revision>=history[i-1].revision||x.created_at>history[i-1].created_at)))throw Error("Invalid timeline history order");
  let head:TimelineHead|null=null;
  if(v.head!==null){
    if(!obj(v.head)||!hex(v.head.base_sha256))throw Error("Invalid timeline head");
    head={...historyRow(v.head,now,true),base_sha256:v.head.base_sha256};
    if(!history.length||canonicalTimelineValue(history[0])!==canonicalTimelineValue({revision:head.revision,sha256:head.sha256,created_at:head.created_at}))throw Error("Timeline head mismatch");
  }else if(history.length||v.history_truncated)throw Error("Unexpected timeline history");
  const status=v.status;
  if((status!=="new"&&status!=="current"&&status!=="stale")||(status==="new")!==(head===null)||
    status==="current"&&head?.base_sha256!==base||
    status!=="current"&&(decision.start_ms!==start||decision.end_ms!==end||decision.crop_plan_id!==null))throw Error("Invalid timeline status");
  const plans=v.crop_plans.map(geometry),truncated=v.crop_plans_truncated;
  if(new Set(plans.map(g=>g.id)).size!==plans.length||new Set(plans.map(g=>g.sha256)).size!==plans.length)throw Error("Duplicate crop geometry");
  function consistent(g:TimelineGeometry|null){
    if(!g)return;
    const found=plans.find(x=>x.id===g.id||x.sha256===g.sha256);
    if(found&&canonicalTimelineValue(found)!==canonicalTimelineValue(g))throw Error("Conflicting crop geometry");
    if(!found&&!truncated)throw Error("Unlisted crop geometry");
  }
  const active=v.active_geometry===null?null:geometry(v.active_geometry);
  consistent(active);
  if(!timelineDecisionFits(decision,start,end,active))throw Error("Timeline decision outside bounds");
  let plan:TimelinePlan|null=null;
  if(r.mode==="open"){
    if(v.plan!==null)throw Error("Unexpected timeline plan");
  }else{
    const p=v.plan;
    if(!obj(p)||!exact(p,["campaign_id","candidate_id","base_sha256","expected_revision","expected_head_sha256","next_revision","payload_sha256","decision","geometry","duration_ms","plan_sha256"])||
      p.campaign_id!==r.campaign_id||p.candidate_id!==r.candidate_id||p.base_sha256!==base||base!==r.expected_base_sha256||
      p.expected_revision!==r.expected_revision||p.expected_head_sha256!==r.expected_head_sha256||p.next_revision!==r.expected_revision+1||
      !hex(p.payload_sha256)||!hex(p.plan_sha256)||!validTimelineDecision(p.decision)||
      canonicalTimelineValue(p.decision)!==canonicalTimelineValue(r.decision)||p.duration_ms!==p.decision.end_ms-p.decision.start_ms)throw Error("Invalid timeline plan");
    const g=p.geometry===null?null:geometry(p.geometry);
    consistent(g);
    if(!timelineDecisionFits(p.decision,start,end,g))throw Error("Prepared timeline outside bounds");
    plan={campaign_id:r.campaign_id,candidate_id:r.candidate_id,base_sha256:base,expected_revision:r.expected_revision,
      expected_head_sha256:r.expected_head_sha256,next_revision:r.expected_revision+1,payload_sha256:p.payload_sha256,
      decision:p.decision,geometry:g,duration_ms:p.decision.end_ms-p.decision.start_ms,plan_sha256:p.plan_sha256};
    if(r.mode==="prepare"){
      if((head?.revision??0)!==r.expected_revision||(head?.sha256??null)!==r.expected_head_sha256)throw Error("Timeline preparation head mismatch");
    }else if(status!=="current"||!head||head.revision!==plan.next_revision||head.sha256!==plan.payload_sha256||head.created_at!==now||
      plan.plan_sha256!==r.plan_sha256||canonicalTimelineValue(decision)!==canonicalTimelineValue(plan.decision)||
      canonicalTimelineValue(active)!==canonicalTimelineValue(g)||
      (r.expected_revision>0&&(history[1]?.revision!==r.expected_revision||history[1]?.sha256!==r.expected_head_sha256)))throw Error("Timeline save receipt mismatch");
  }
  return {mode:r.mode,campaign_id:r.campaign_id,candidate_id:r.candidate_id,observed_at:now,candidate_start_ms:start,candidate_end_ms:end,
    base_sha256:base,head,status,decision,history,history_truncated:v.history_truncated,crop_plans:plans,invalid_crop_plans:v.invalid_crop_plans,
    crop_plans_truncated:truncated,active_geometry:active,plan};
}

export type TimelinePrepareRequest=Extract<TimelineRequest,{mode:"prepare"}>;
export type TimelineSaveRequest=Extract<TimelineRequest,{mode:"save"}>;
export function timelineGeometryChoices(s:TimelineResult):TimelineGeometry[]{
  return s.active_geometry&&!s.crop_plans.some(g=>g.id===s.active_geometry?.id)?[...s.crop_plans,s.active_geometry]:s.crop_plans;
}
export function timelineGeometryFor(s:TimelineResult,d:TimelineDecision):TimelineGeometry|null{
  return timelineGeometryChoices(s).find(g=>g.id===d.crop_plan_id&&g.sha256===d.crop_plan_sha256)??null;
}
export function timelinePreparation(s:TimelineResult,d:TimelineDecision):TimelinePrepareRequest|null{
  if(s.mode==="save"||!timelineDecisionFits(d,s.candidate_start_ms,s.candidate_end_ms,timelineGeometryFor(s,d)))return null;
  const r:TimelinePrepareRequest={mode:"prepare",campaign_id:s.campaign_id,candidate_id:s.candidate_id,expected_revision:s.head?.revision??0,
    expected_head_sha256:s.head?.sha256??null,expected_base_sha256:s.base_sha256,decision:structuredClone(d)};
  return validTimelineRequest(r)?r:null;
}
export function sameTimelineBase(a:TimelineResult,b:TimelineResult):boolean{
  return a.campaign_id===b.campaign_id&&a.candidate_id===b.candidate_id&&a.base_sha256===b.base_sha256&&
    a.candidate_start_ms===b.candidate_start_ms&&a.candidate_end_ms===b.candidate_end_ms&&a.status===b.status&&
    canonicalTimelineValue(a.head)===canonicalTimelineValue(b.head)&&canonicalTimelineValue(a.decision)===canonicalTimelineValue(b.decision);
}
export function timelineSaveRequest(s:TimelineResult,d:TimelineDecision,confirmed:boolean):TimelineSaveRequest|null{
  const p=s.plan,r=timelinePreparation(s,d);
  if(!confirmed||s.mode!=="prepare"||!p||!r||p.campaign_id!==r.campaign_id||p.candidate_id!==r.candidate_id||
    p.base_sha256!==r.expected_base_sha256||p.expected_revision!==r.expected_revision||p.expected_head_sha256!==r.expected_head_sha256||
    p.next_revision!==r.expected_revision+1||canonicalTimelineValue(p.decision)!==canonicalTimelineValue(d)||
    canonicalTimelineValue(p.geometry)!==canonicalTimelineValue(timelineGeometryFor(s,d)))return null;
  const save:TimelineSaveRequest={...r,mode:"save",confirmed:true,plan_sha256:p.plan_sha256};
  return validTimelineRequest(save)?save:null;
}
export function nextTimelineFrame(d:TimelineDecision,g:TimelineGeometry|null):TimelineFrame|null{
  if(!g||!timelineDecisionFits(d,0,600000,g)||d.keyframes.length>=120)return null;
  const last=d.keyframes[d.keyframes.length-1];
  if(!last||last.time_ms+1>=d.end_ms-d.start_ms)return null;
  return {...last,time_ms:Math.min(d.end_ms-d.start_ms-1,last.time_ms+1000)};
}
export type TimelineWriteReference=TimelineScope&{revision:number;sha256:string;base_sha256:string;plan_sha256:string};
export type TimelineWriteSession={state:"idle"}|{state:"pending"|"uncertain"|"verified";reference:TimelineWriteReference};
export function beginTimelineWrite(state:TimelineWriteSession,r:TimelineSaveRequest,s:TimelineResult):TimelineWriteSession|null{
  const expected=timelineSaveRequest(s,r.decision,true);
  if(state.state!=="idle"||!expected||!s.plan||canonicalTimelineValue(expected)!==canonicalTimelineValue(r))return null;
  return {state:"pending",reference:{campaign_id:r.campaign_id,candidate_id:r.candidate_id,revision:s.plan.next_revision,
    sha256:s.plan.payload_sha256,base_sha256:s.base_sha256,plan_sha256:r.plan_sha256}};
}
export function settleTimelineWrite(current:TimelineWriteSession,pending:TimelineWriteSession,result:TimelineResult|null,s:TimelineResult):TimelineWriteSession{
  if(current!==pending||pending.state!=="pending")return current;
  const r=pending.reference;
  const matched=result?.mode==="save"&&result.campaign_id===r.campaign_id&&result.candidate_id===r.candidate_id&&
    result.status==="current"&&result.base_sha256===r.base_sha256&&result.head?.revision===r.revision&&result.head.sha256===r.sha256&&
    result.observed_at>=s.observed_at&&result.plan?.plan_sha256===r.plan_sha256&&canonicalTimelineValue(result.plan)===canonicalTimelineValue(s.plan);
  return {state:matched?"verified":"uncertain",reference:r};
}
export function dismissTimelineWrite(state:TimelineWriteSession,ack:boolean):TimelineWriteSession{
  return state.state==="verified"&&ack===true?{state:"idle"}:state;
}

export type TimelineRecoveryResult={reference:TimelineWriteReference;observed_at:number;candidate_state:"pending"|"approved"|"rejected";target:TimelineHead|null;head:TimelineHead|null;status:"matching"|"conflicting"|"absent"};
export type TimelineRecoverySession={state:"idle"}|{state:"checking"|"unavailable";owner:TimelineWriteSession}|{state:"observed";owner:TimelineWriteSession;result:TimelineRecoveryResult};
export function validTimelineRecoveryReference(v:unknown):v is TimelineWriteReference{
  return obj(v)&&exact(v,["campaign_id","candidate_id","revision","sha256","base_sha256","plan_sha256"])&&
    hex(v.campaign_id,32)&&hex(v.candidate_id,32)&&int(v.revision,1,10000)&&hex(v.sha256)&&hex(v.base_sha256)&&hex(v.plan_sha256);
}
export function parseTimelineRecovery(v:unknown,r:TimelineWriteReference):TimelineRecoveryResult{
  const flags=["source_bytes_checked","current_eligibility_checked","save_attempt_verified","absence_proves_failure","revision_written","rendering_enabled","launch_authorized","publishing_enabled"];
  if(!validTimelineRecoveryReference(r)||!obj(v)||!exact(v,["schema_version","reference","observed_at","candidate_state","target","head","status","read_only","recorded_only","recorded_payloads_checked",...flags])||
    v.schema_version!==1||!validTimelineRecoveryReference(v.reference)||canonicalTimelineValue(v.reference)!==canonicalTimelineValue(r)||
    !int(v.observed_at,0,4102444800)||v.read_only!==true||v.recorded_only!==true||v.recorded_payloads_checked!==true||
    !flags.every(k=>v[k]===false)||(v.candidate_state!=="pending"&&v.candidate_state!=="approved"&&v.candidate_state!=="rejected"))throw Error("Invalid timeline recovery response");
  const now=v.observed_at;
  function reference(x:unknown):TimelineHead|null{
    if(x===null)return null;
    if(!obj(x)||!hex(x.base_sha256))throw Error("Invalid timeline recovery head");
    return {...historyRow(x,now,true),base_sha256:x.base_sha256};
  }
  const target=reference(v.target),head=reference(v.head);
  if(target&&(target.revision!==r.revision||!head||head.revision<target.revision||head.created_at<target.created_at||
    head.revision===target.revision&&canonicalTimelineValue(head)!==canonicalTimelineValue(target))||
    !target&&head?.revision===r.revision)throw Error("Inconsistent recorded timeline references");
  const status=target===null?"absent":target.sha256===r.sha256&&target.base_sha256===r.base_sha256?"matching":"conflicting";
  if(v.status!==status)throw Error("Timeline recovery classification mismatch");
  return {reference:{...r},observed_at:now,candidate_state:v.candidate_state,target,head,status};
}
export function beginTimelineRecovery(owner:TimelineWriteSession,previous:TimelineRecoverySession):TimelineRecoverySession|null{
  return owner.state==="uncertain"&&previous.state!=="checking"&&validTimelineRecoveryReference(owner.reference)?{state:"checking",owner}:null;
}
export function settleTimelineRecovery(owner:TimelineWriteSession,current:TimelineRecoverySession,checking:TimelineRecoverySession,result:TimelineRecoveryResult|null):TimelineRecoverySession{
  if(current!==checking||checking.state!=="checking"||checking.owner!==owner||owner.state!=="uncertain")return current;
  return result&&canonicalTimelineValue(result.reference)===canonicalTimelineValue(owner.reference)?{state:"observed",owner,result}:{state:"unavailable",owner};
}
export function dismissTimelineSession(owner:TimelineWriteSession,recovery:TimelineRecoverySession,ack:boolean):TimelineWriteSession{
  if(owner.state==="verified")return dismissTimelineWrite(owner,ack);
  return owner.state==="uncertain"&&recovery.state==="observed"&&recovery.owner===owner&&ack===true&&validTimelineRecoveryReference(recovery.result.reference)&&canonicalTimelineValue(recovery.result.reference)===canonicalTimelineValue(owner.reference)?{state:"idle"}:owner;
}
