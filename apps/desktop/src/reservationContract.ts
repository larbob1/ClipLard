// Exact simulated calendar preparation/receipt projections. No execution authority.
import type {DraftReviewIdentity} from "./draftReviewContract";
type Platform=DraftReviewIdentity["platform"];
export type ReservationSelection={campaign_id:string;draft_id:string;draft_sha256:string;scheduled_at:number;timezone:string;spacing_seconds:number};
export type ReservationPlan=ReservationSelection&{export_provenance_sha256:string;account_id:string;platform:Platform;account_revision:number;local_time:string;daily_post_limit:number;daily_recorded_count:number;calendar_count:number;calendar_sha256:string;plan_sha256:string;observed_at:number};
export type ReservationReceipt={slot:{draft_id:string;campaign_id:string;account_id:string;scheduled_at:number;timezone:string;local_time:string;spacing_seconds:number;created_at:number};draft_sha256:string;plan_sha256:string};
const object=(v:unknown):v is Record<string,unknown>=>typeof v==="object"&&v!==null&&!Array.isArray(v);
const exact=(v:Record<string,unknown>,keys:string[])=>Object.keys(v).length===keys.length&&keys.every(k=>Object.prototype.hasOwnProperty.call(v,k));
const int=(v:unknown,min:number,max:number):v is number=>typeof v==="number"&&Number.isSafeInteger(v)&&v>=min&&v<=max;
const hex=(v:unknown,n:number):v is string=>typeof v==="string"&&v.length===n&&!/[^0-9a-f]/.test(v);
const epoch=4102444800,horizon=2592000;
const selectionKeys=["campaign_id","draft_id","draft_sha256","scheduled_at","timezone","spacing_seconds"] as const;
const planKeys=[...selectionKeys,"export_provenance_sha256","account_id","platform","account_revision","local_time","daily_post_limit","daily_recorded_count","calendar_count","calendar_sha256","plan_sha256","observed_at"];
const platforms=["youtube","instagram","facebook","tiktok","snapchat"] as const;
export function validReservationZone(v:unknown):v is string{
  if(typeof v!=="string"||v.length<1||v.length>100||!/^[A-Za-z0-9_+-]+(?:\/[A-Za-z0-9_+-]+)*$/.test(v)||/[\r\n]/.test(v))return false;
  try{new Intl.DateTimeFormat("en-US",{timeZone:v});return true;}catch{return false;}
}
export function parseUtcReservationTime(v:string):number|null{
  if(typeof v!=="string"||!/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(?::\d{2})?$/.test(v)||/[\r\n]/.test(v))return null;
  const text=v.length===16?v+":00":v;
  const stamp=Date.parse(text+"Z")/1000;
  return int(stamp,0,epoch)&&new Date(stamp*1000).toISOString().slice(0,19)===text?stamp:null;
}
export function validReservationLocalTime(stamp:number,zone:string,value:unknown):value is string{
  if(!int(stamp,0,epoch)||!validReservationZone(zone)||typeof value!=="string"||value.length>28)return false;
  const m=/^(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2})([+-])(\d{2}):(\d{2})(?::(\d{2}))?$/.exec(value);
  if(!m||m[0]!==value)return false;
  const [hours,minutes,seconds]=[Number(m[3]),Number(m[4]),Number(m[5]??"0")];
  if(hours>23||minutes>59||seconds>59)return false;
  const offset=(hours*3600+minutes*60+seconds)*(m[2]==="-"?-1:1);
  if(new Date((stamp+offset)*1000).toISOString().slice(0,19)!==m[1])return false;
  try{
    const parts=new Intl.DateTimeFormat("en-CA",{timeZone:zone,calendar:"gregory",numberingSystem:"latn",year:"numeric",month:"2-digit",day:"2-digit",hour:"2-digit",minute:"2-digit",second:"2-digit",hourCycle:"h23"}).formatToParts(new Date(stamp*1000));
    const f=(name:string)=>parts.find(p=>p.type===name)?.value;
    return f("year")+"-"+f("month")+"-"+f("day")+"T"+f("hour")+":"+f("minute")+":"+f("second")===m[1];
  }catch{return false;}
}
export function validReservationSelection(v:unknown,d:DraftReviewIdentity):v is ReservationSelection{
  return object(v)&&exact(v,[...selectionKeys])&&hex(d.id,32)&&hex(d.campaign_id,32)&&hex(d.payload_sha256,64)&&hex(d.account_id,32)&&platforms.includes(d.platform)&&int(d.created_at,0,epoch)&&
    v.campaign_id===d.campaign_id&&v.draft_id===d.id&&v.draft_sha256===d.payload_sha256&&int(v.scheduled_at,d.created_at,epoch)&&validReservationZone(v.timezone)&&int(v.spacing_seconds,60,86400);
}
export function makeReservationSelection(d:DraftReviewIdentity,utc:string,zone:string,spacing:string):ReservationSelection|null{
  const stamp=parseUtcReservationTime(utc);
  if(stamp===null||typeof spacing!=="string"||!/^[1-9][0-9]{0,4}$/.test(spacing)||/[\r\n]/.test(spacing))return null;
  const result={campaign_id:d.campaign_id,draft_id:d.id,draft_sha256:d.payload_sha256,scheduled_at:stamp,timezone:zone,spacing_seconds:Number(spacing)};
  return validReservationSelection(result,d)?result:null;
}
function planFields(v:Record<string,unknown>,s:ReservationSelection,d:DraftReviewIdentity):v is Record<string,unknown>&ReservationPlan{
  return validReservationSelection(s,d)&&selectionKeys.every(k=>v[k]===s[k])&&v.account_id===d.account_id&&v.platform===d.platform&&
    int(v.account_revision,1,1000000)&&hex(v.export_provenance_sha256,64)&&hex(v.calendar_sha256,64)&&hex(v.plan_sha256,64)&&
    int(v.observed_at,d.created_at,s.scheduled_at)&&s.scheduled_at-v.observed_at<=horizon&&
    int(v.daily_post_limit,1,20)&&int(v.calendar_count,0,999)&&int(v.daily_recorded_count,0,Math.min(v.calendar_count,v.daily_post_limit-1))&&
    validReservationLocalTime(s.scheduled_at,s.timezone,v.local_time);
}
export function parseReservationPlan(v:unknown,s:ReservationSelection,d:DraftReviewIdentity):ReservationPlan{
  if(!object(v)||!exact(v,["schema_version",...planKeys,"read_only","simulated","reservation_written","dispatch_performed","publication_permission_verified","published","publishing_enabled"])||
    v.schema_version!==1||v.read_only!==true||v.simulated!==true||v.reservation_written!==false||v.dispatch_performed!==false||v.publication_permission_verified!==false||v.published!==false||v.publishing_enabled!==false||
    !planFields(v,s,d))throw Error("Invalid reservation plan");
  return {...s,export_provenance_sha256:v.export_provenance_sha256,account_id:v.account_id,platform:v.platform,account_revision:v.account_revision,local_time:v.local_time,daily_post_limit:v.daily_post_limit,daily_recorded_count:v.daily_recorded_count,calendar_count:v.calendar_count,calendar_sha256:v.calendar_sha256,plan_sha256:v.plan_sha256,observed_at:v.observed_at};
}
export function matchesReservationPlan(s:ReservationSelection,d:DraftReviewIdentity,p:ReservationPlan):boolean{
  return object(p)&&exact(p,planKeys)&&planFields(p,s,d);
}
export function canonicalReservationPlan(p:ReservationPlan):string{
  const keys=planKeys.filter(k=>k!=="plan_sha256"&&k!=="observed_at").sort();
  return JSON.stringify(Object.fromEntries(keys.map(k=>[k,p[k as keyof ReservationPlan]])));
}
export function parseReservationReceipt(v:unknown,s:ReservationSelection,d:DraftReviewIdentity,p:ReservationPlan):ReservationReceipt{
  if(!matchesReservationPlan(s,d,p)||!object(v)||!exact(v,["schema_version","slot","draft_sha256","plan_sha256","reservation_written","simulated","dispatch_performed","publication_permission_verified","published","publishing_enabled"])||
    v.schema_version!==1||v.draft_sha256!==s.draft_sha256||v.plan_sha256!==p.plan_sha256||v.reservation_written!==true||v.simulated!==true||v.dispatch_performed!==false||v.publication_permission_verified!==false||v.published!==false||v.publishing_enabled!==false||
    !object(v.slot)||!exact(v.slot,["draft_id","campaign_id","account_id","scheduled_at","timezone","local_time","spacing_seconds","created_at","simulated","published","publishing_enabled"]))throw Error("Invalid reservation receipt");
  const slot=v.slot;
  if(slot.draft_id!==s.draft_id||slot.campaign_id!==s.campaign_id||slot.account_id!==p.account_id||slot.scheduled_at!==s.scheduled_at||slot.timezone!==s.timezone||slot.local_time!==p.local_time||
    slot.spacing_seconds!==s.spacing_seconds||!int(slot.created_at,p.observed_at,s.scheduled_at)||slot.simulated!==true||slot.published!==false||slot.publishing_enabled!==false)throw Error("Unverified reservation receipt");
  return {slot:{draft_id:s.draft_id,campaign_id:s.campaign_id,account_id:p.account_id,scheduled_at:s.scheduled_at,timezone:s.timezone,local_time:p.local_time,spacing_seconds:s.spacing_seconds,created_at:slot.created_at},draft_sha256:s.draft_sha256,plan_sha256:p.plan_sha256};
}

export type ReservationSessionReference=ReservationSelection&{export_provenance_sha256:string;account_id:string;platform:Platform;account_revision:number;local_time:string;plan_sha256:string};
export type ReservationSession={state:"idle"}|{state:"pending"|"uncertain";reference:ReservationSessionReference}|{state:"saved";reference:ReservationSessionReference;created_at:number};
export function reservationConfirmationReady(s:ReservationSelection|null,d:DraftReviewIdentity,p:ReservationPlan|null,confirmed:boolean,blocked:boolean):boolean{
  return !blocked&&confirmed===true&&s!==null&&p!==null&&matchesReservationPlan(s,d,p);
}
export function beginReservationSession(current:ReservationSession,s:ReservationSelection,d:DraftReviewIdentity,p:ReservationPlan,confirmed:boolean):ReservationSession|null{
  if(current.state!=="idle"||!reservationConfirmationReady(s,d,p,confirmed,false))return null;
  const reference={...s,export_provenance_sha256:p.export_provenance_sha256,account_id:p.account_id,platform:p.platform,account_revision:p.account_revision,local_time:p.local_time,plan_sha256:p.plan_sha256};
  return {state:"pending",reference};
}
export function settleReservationSession(current:ReservationSession,expected:ReservationSession,receipt:ReservationReceipt|null):ReservationSession{
  if(current!==expected||current.state!=="pending")return current;
  const r=current.reference,s=receipt?.slot;
  if(!receipt||!s||receipt.draft_sha256!==r.draft_sha256||receipt.plan_sha256!==r.plan_sha256||
    s.campaign_id!==r.campaign_id||s.draft_id!==r.draft_id||s.account_id!==r.account_id||s.scheduled_at!==r.scheduled_at||
    s.timezone!==r.timezone||s.spacing_seconds!==r.spacing_seconds||s.local_time!==r.local_time||!int(s.created_at,0,r.scheduled_at))
    return {state:"uncertain",reference:r};
  return {state:"saved",reference:r,created_at:s.created_at};
}
export function resetReservationSession(current:ReservationSession,check:SlotRecoveryCheck,reviewed:boolean):ReservationSession{
  if(current.state==="saved"&&check.state!=="checking")return {state:"idle"};
  return current.state==="uncertain"&&reviewed===true&&check.state==="observed"&&check.owner===current&&matchesSlotRecoveryReference(current,check.result.reference)?{state:"idle"}:current;
}

export type SlotRecoveryReference=ReservationSelection&{account_id:string;platform:Platform;export_provenance_sha256:string};
export type SlotRecoveryRecord={draft_sha256:string;export_provenance_sha256:string;platform:Platform;slot:ReservationReceipt["slot"]};
export type SlotRecoveryResult={reference:SlotRecoveryReference}&({state:"absent";record:null}|{state:"matching"|"conflicting";record:SlotRecoveryRecord});
const recoveryKeys=[...selectionKeys,"account_id","platform","export_provenance_sha256"] as const;
export function validSlotRecoveryReference(v:unknown):v is SlotRecoveryReference{
  return object(v)&&exact(v,[...recoveryKeys])&&hex(v.campaign_id,32)&&hex(v.draft_id,32)&&hex(v.account_id,32)&&
    hex(v.draft_sha256,64)&&hex(v.export_provenance_sha256,64)&&platforms.includes(v.platform as Platform)&&
    int(v.scheduled_at,0,epoch)&&validReservationZone(v.timezone)&&int(v.spacing_seconds,60,86400);
}
export function slotRecoveryReference(r:ReservationSessionReference):SlotRecoveryReference{
  const v={campaign_id:r.campaign_id,draft_id:r.draft_id,draft_sha256:r.draft_sha256,scheduled_at:r.scheduled_at,
    timezone:r.timezone,spacing_seconds:r.spacing_seconds,account_id:r.account_id,platform:r.platform,export_provenance_sha256:r.export_provenance_sha256};
  if(!validSlotRecoveryReference(v))throw Error("Invalid recovery reference");
  return v;
}
function matchesSlotRecoveryReference(owner:ReservationSession,reference:unknown):boolean{
  if(owner.state!=="uncertain"||!validSlotRecoveryReference(reference))return false;
  try{
    const expected=slotRecoveryReference(owner.reference);
    return recoveryKeys.every(k=>expected[k]===reference[k]);
  }catch{return false;}
}
export function parseSlotRecovery(v:unknown,r:SlotRecoveryReference):SlotRecoveryResult{
  if(!validSlotRecoveryReference(r)||!object(v)||!exact(v,["schema_version","reference","state","record","read_only","simulated","draft_payload_integrity_checked",
    "reservation_attempt_verified","absence_proves_failure","media_integrity_checked","local_eligibility_checked","account_readiness_checked","attempt_history_checked",
    "reservation_written","dispatch_performed","publication_permission_verified","published","publishing_enabled"])||
    v.schema_version!==1||!validSlotRecoveryReference(v.reference)||!recoveryKeys.every(k=>r[k]===(v.reference as SlotRecoveryReference)[k])||
    v.read_only!==true||v.simulated!==true||v.draft_payload_integrity_checked!==true||v.reservation_attempt_verified!==false||
    v.absence_proves_failure!==false||v.media_integrity_checked!==false||v.local_eligibility_checked!==false||v.account_readiness_checked!==false||
    v.attempt_history_checked!==false||v.reservation_written!==false||v.dispatch_performed!==false||v.publication_permission_verified!==false||
    v.published!==false||v.publishing_enabled!==false)throw Error("Invalid reservation recovery response");
  if(v.state==="absent"){
    if(v.record!==null)throw Error("Invalid absent slot");
    return {reference:{...r},state:"absent",record:null};
  }
  const record=v.record;
  if((v.state!=="matching"&&v.state!=="conflicting")||!object(record)||!exact(record,["draft_sha256","export_provenance_sha256","platform","slot"])||
    !hex(record.draft_sha256,64)||!hex(record.export_provenance_sha256,64)||!platforms.includes(record.platform as Platform)||
    !object(record.slot)||!exact(record.slot,["draft_id","campaign_id","account_id","scheduled_at","timezone","local_time","spacing_seconds","created_at","simulated","published","publishing_enabled"]))throw Error("Invalid recorded reservation");
  const s=record.slot;
  if(s.campaign_id!==r.campaign_id||s.draft_id!==r.draft_id||s.account_id!==r.account_id||!int(s.scheduled_at,0,epoch)||!validReservationZone(s.timezone)||
    !validReservationLocalTime(s.scheduled_at,s.timezone,s.local_time)||!int(s.spacing_seconds,60,86400)||!int(s.created_at,0,s.scheduled_at)||
    s.simulated!==true||s.published!==false||s.publishing_enabled!==false)throw Error("Invalid recorded slot");
  const matches=record.draft_sha256===r.draft_sha256&&record.export_provenance_sha256===r.export_provenance_sha256&&record.platform===r.platform&&
    s.scheduled_at===r.scheduled_at&&s.timezone===r.timezone&&s.spacing_seconds===r.spacing_seconds;
  if((v.state==="matching")!==matches)throw Error("Inconsistent reservation comparison");
  return {reference:{...r},state:v.state,record:{draft_sha256:record.draft_sha256,export_provenance_sha256:record.export_provenance_sha256,platform:record.platform as Platform,
    slot:{campaign_id:r.campaign_id,draft_id:r.draft_id,account_id:r.account_id,scheduled_at:s.scheduled_at,timezone:s.timezone,local_time:s.local_time,spacing_seconds:s.spacing_seconds,created_at:s.created_at}}};
}
export type SlotRecoveryCheck={state:"idle"}|{state:"checking"|"unavailable";owner:ReservationSession}|{state:"observed";owner:ReservationSession;result:SlotRecoveryResult};
export function beginSlotRecovery(current:ReservationSession,check:SlotRecoveryCheck):SlotRecoveryCheck|null{
  return current.state==="uncertain"&&check.state!=="checking"?{state:"checking",owner:current}:null;
}
export function settleSlotRecovery(current:ReservationSession,check:SlotRecoveryCheck,expected:SlotRecoveryCheck,result:SlotRecoveryResult|null):SlotRecoveryCheck{
  if(check!==expected||check.state!=="checking"||current!==check.owner||current.state!=="uncertain")return check;
  return result&&matchesSlotRecoveryReference(current,result.reference)?{state:"observed",owner:current,result}:{state:"unavailable",owner:current};
}

export type RecordedAttemptState="pending"|"ambiguous"|"accepted"|"not_found"|"rate_limited"|"rejected";
export type RecordedAttempt={attempt:number;state:RecordedAttemptState;started_at:number;updated_at:number;retry_at:number|null};
export type RecordedAttemptDetail={reference:SlotRecoveryReference;slot:ReservationReceipt["slot"];as_of:number;attempts:RecordedAttempt[];attempt_count:number;state:RecordedAttemptState|"not_started";clock_regressed:boolean;requires_reconciliation:boolean};
const recordedState=(v:unknown):v is RecordedAttemptState=>v==="pending"||v==="ambiguous"||v==="accepted"||v==="not_found"||v==="rate_limited"||v==="rejected";
const cooldownState=(v:unknown)=>v==="not_found"||v==="rate_limited";
export function parseRecordedAttemptDetail(v:unknown,r:SlotRecoveryReference):RecordedAttemptDetail{
  const trueFlags=["read_only","simulated","attempt_history_checked","draft_payload_integrity_checked"];
  const falseFlags=["media_integrity_checked","account_readiness_checked","local_eligibility_checked","retry_authorized","reconciliation_performed","dispatch_performed","platform_contacted","publication_permission_verified","published","publishing_enabled"];
  if(!validSlotRecoveryReference(r)||!object(v)||!exact(v,["schema_version","reference","slot","as_of","attempts","attempt_count","state","clock_regressed","requires_reconciliation",...trueFlags,...falseFlags])||
    v.schema_version!==1||!validSlotRecoveryReference(v.reference)||!recoveryKeys.every(k=>r[k]===(v.reference as SlotRecoveryReference)[k])||
    !trueFlags.every(k=>v[k]===true)||!falseFlags.every(k=>v[k]===false)||!int(v.as_of,0,epoch)||!Array.isArray(v.attempts)||v.attempts.length>3||v.attempt_count!==v.attempts.length)
    throw Error("Invalid recorded attempt detail");
  const s=v.slot;
  if(!object(s)||!exact(s,["draft_id","campaign_id","account_id","scheduled_at","timezone","local_time","spacing_seconds","created_at","simulated","published","publishing_enabled"])||
    s.draft_id!==r.draft_id||s.campaign_id!==r.campaign_id||s.account_id!==r.account_id||s.scheduled_at!==r.scheduled_at||s.timezone!==r.timezone||
    s.spacing_seconds!==r.spacing_seconds||!validReservationLocalTime(r.scheduled_at,r.timezone,s.local_time)||!int(s.created_at,0,r.scheduled_at)||
    s.simulated!==true||s.published!==false||s.publishing_enabled!==false)throw Error("Invalid recorded attempt slot");
  const items:RecordedAttempt[]=[];
  for(const a of v.attempts){
    if(!object(a)||!exact(a,["attempt","state","started_at","updated_at","retry_at"])||a.attempt!==items.length+1||!recordedState(a.state)||
      !int(a.started_at,r.scheduled_at,epoch)||!int(a.updated_at,a.started_at,epoch))throw Error("Invalid recorded attempt");
    const retry=a.retry_at;
    if(cooldownState(a.state)?!int(retry,a.updated_at+60,Math.min(epoch,a.updated_at+86400)):retry!==null)throw Error("Invalid recorded cooldown");
    const prior=items[items.length-1];
    if(prior&&(prior.retry_at===null||!cooldownState(prior.state)||a.started_at<prior.retry_at))throw Error("Invalid recorded attempt sequence");
    items.push({attempt:items.length+1,state:a.state,started_at:a.started_at,updated_at:a.updated_at,retry_at:retry as number|null});
  }
  const last=items[items.length-1],state=last?.state??"not_started";
  const regressed=v.as_of<Math.max(s.created_at,last?.updated_at??0),reconcile=state==="pending"||state==="ambiguous";
  if(v.state!==state||v.clock_regressed!==regressed||v.requires_reconciliation!==reconcile)throw Error("Inconsistent recorded attempt summary");
  return {reference:{campaign_id:r.campaign_id,draft_id:r.draft_id,draft_sha256:r.draft_sha256,account_id:r.account_id,platform:r.platform,export_provenance_sha256:r.export_provenance_sha256,scheduled_at:r.scheduled_at,timezone:r.timezone,spacing_seconds:r.spacing_seconds},
    slot:{draft_id:r.draft_id,campaign_id:r.campaign_id,account_id:r.account_id,scheduled_at:r.scheduled_at,timezone:r.timezone,spacing_seconds:r.spacing_seconds,local_time:s.local_time,created_at:s.created_at},
    as_of:v.as_of,attempts:items,attempt_count:items.length,state,clock_regressed:regressed,requires_reconciliation:reconcile};
}

/** Bind a detail request to the exact valid calendar row, not a free-form ID. */
export function calendarAttemptReference(campaign:string,item:unknown):SlotRecoveryReference|null{
  if(!object(item)||item.state==="invalid_record"||!validSlotRecoveryReference(item.attempt_reference))return null;
  const r=item.attempt_reference;
  if(r.campaign_id!==campaign||r.draft_id!==item.draft_id||r.platform!==item.platform||
    r.scheduled_at!==item.scheduled_at||r.timezone!==item.timezone||!validReservationLocalTime(r.scheduled_at,r.timezone,item.local_time))return null;
  return {campaign_id:r.campaign_id,draft_id:r.draft_id,account_id:r.account_id,platform:r.platform,
    draft_sha256:r.draft_sha256,export_provenance_sha256:r.export_provenance_sha256,
    scheduled_at:r.scheduled_at,timezone:r.timezone,spacing_seconds:r.spacing_seconds};
}
