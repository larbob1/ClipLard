import type {MetadataRecoveryResult} from "./metadataAuthoringContract";
import type {TranslationRecoveryResult} from "./subtitleAuthoringContract";
export type JournalKind="metadata"|"subtitle";
export type JournalInventory=Record<JournalKind,0|1>;
export type JournalReview={kind:JournalKind;generation:string;phase:"ready"|"spent";admitted_at:number;reference_sha256:string;review_sha256:string;observation:MetadataRecoveryResult|TranslationRecoveryResult};
export type JournalAcknowledgement={mode:"acknowledge";kind:JournalKind;generation:string;reviewed_at:number;review_sha256:string;confirmed:true};
export type JournalReceipt={kind:JournalKind;generation:string;acknowledged:true};
const obj=(v:unknown):v is Record<string,unknown>=>typeof v==="object"&&v!==null&&!Array.isArray(v);
const exact=(v:Record<string,unknown>,keys:string[])=>Object.keys(v).length===keys.length&&keys.every(k=>Object.hasOwn(v,k));
const hex=(v:unknown,n:number):v is string=>typeof v==="string"&&v.length===n&&/^[0-9a-f]+$/.test(v);
const epoch=(v:unknown):v is number=>typeof v==="number"&&Number.isInteger(v)&&v>=0&&v<=4102444800;
export const validJournalKind=(v:unknown):v is JournalKind=>v==="metadata"||v==="subtitle";
export function validJournalAcknowledgement(v:unknown):v is JournalAcknowledgement{
  return obj(v)&&exact(v,["mode","kind","generation","reviewed_at","review_sha256","confirmed"])&&v.mode==="acknowledge"&&validJournalKind(v.kind)&&hex(v.generation,32)&&epoch(v.reviewed_at)&&hex(v.review_sha256,64)&&v.confirmed===true;
}
function envelope(v:unknown,mode:string):Record<string,unknown>{
  const flags=["revision_written","write_attempt_verified","write_authorized","retry_authorized","publishing_enabled"];
  if(!obj(v)||!exact(v,["schema_version","mode","read_only","result","journal_only",...flags])||v.schema_version!==1||v.mode!==mode||v.read_only!==(mode!=="acknowledge")||v.journal_only!==true||!flags.every(k=>v[k]===false)||!obj(v.result))throw Error("Invalid journal recovery envelope");
  return v.result;
}
export function parseJournalInventory(v:unknown):JournalInventory{
  const r=envelope(v,"inventory");
  if(!exact(r,["supported_kinds","inventory","supported_inventory_checked","complete_inventory_checked"])||!Array.isArray(r.supported_kinds)||r.supported_kinds.length!==2||r.supported_kinds[0]!=="metadata"||r.supported_kinds[1]!=="subtitle"||r.supported_inventory_checked!==true||r.complete_inventory_checked!==false||!obj(r.inventory)||!exact(r.inventory,["metadata","subtitle"]))throw Error("Invalid supported journal inventory");
  const {metadata,subtitle}=r.inventory;
  if((metadata!==0&&metadata!==1)||(subtitle!==0&&subtitle!==1))throw Error("Invalid journal count");
  return {metadata,subtitle};
}
function canonical(v:unknown):string{
  if(Array.isArray(v))return "["+v.map(canonical).join(",")+"]";
  if(obj(v))return "{"+Object.keys(v).sort().map(k=>JSON.stringify(k)+":"+canonical(v[k])).join(",")+"}";
  return JSON.stringify(v)??"null";
}
export async function parseJournalReview(v:unknown,kind:JournalKind,parseObservation:(v:unknown)=>JournalReview["observation"],hash:(v:string)=>Promise<string>):Promise<JournalReview>{
  if(!validJournalKind(kind))throw Error("Invalid journal kind");
  const r=envelope(v,"review");
  if(!exact(r,["schema_version","kind","generation","phase","admitted_at","reference_sha256","observation","review_sha256"])||r.schema_version!==1||r.kind!==kind||!hex(r.generation,32)||(r.phase!=="ready"&&r.phase!=="spent")||!epoch(r.admitted_at)||!hex(r.reference_sha256,64)||!hex(r.review_sha256,64))throw Error("Invalid journal review");
  const observation=parseObservation(r.observation);
  if(observation.observed_at<r.admitted_at||(kind==="metadata"?!("candidate_state" in observation):!("export_state" in observation)))throw Error("Invalid journal observation scope");
  const {review_sha256,...body}=r;
  const result:JournalReview={kind,generation:r.generation,phase:r.phase,admitted_at:r.admitted_at,reference_sha256:r.reference_sha256,review_sha256:r.review_sha256,observation};
  // All nested fields have passed the fixed historical contract; canonical
  // strings contain ASCII identifiers, digests, flags and fixed labels only.
  const reference=canonical(observation.reference),review=canonical(body);
  if(await hash(reference)!==result.reference_sha256||await hash(review)!==result.review_sha256)throw Error("Journal review digest mismatch");
  return result;
}
export function parseJournalReceipt(v:unknown,request:JournalAcknowledgement):JournalReceipt{
  if(!validJournalAcknowledgement(request))throw Error("Invalid journal acknowledgement");
  const r=envelope(v,"acknowledge");
  if(!exact(r,["kind","generation","acknowledged","write_attempt_verified","retry_authorized","publishing_enabled"])||r.kind!==request.kind||!hex(r.generation,32)||r.generation===request.generation||r.acknowledged!==true||r.write_attempt_verified!==false||r.retry_authorized!==false||r.publishing_enabled!==false)throw Error("Invalid journal receipt");
  return {kind:request.kind,generation:r.generation,acknowledged:true};
}


// App-lifetime presentation state. Inventory is a snapshot, not a write gate.
export type JournalView={state:"unavailable"|"idle"}|{state:"inventory";inventory:JournalInventory}|{state:"reviewed";inventory:JournalInventory;review:JournalReview}|JournalOperation;
export type JournalOperation={state:"loading";action:"inventory"}|{state:"loading";action:"review";kind:JournalKind;inventory:JournalInventory}|{state:"loading";action:"acknowledge";request:JournalAcknowledgement};
export function beginJournalInventory(current:JournalView):JournalOperation|null{
  return current.state==="loading"?null:{state:"loading",action:"inventory"};
}
export function beginJournalReview(current:JournalView,kind:JournalKind):JournalOperation|null{
  if(!validJournalKind(kind)||(current.state!=="inventory"&&current.state!=="reviewed")||current.inventory[kind]!==1)return null;
  return {state:"loading",action:"review",kind,inventory:{...current.inventory}};
}
export function beginJournalAcknowledgement(current:JournalView,owner:JournalReview,confirmed:boolean):JournalOperation|null{
  if(current.state!=="reviewed"||current.review!==owner||confirmed!==true||current.inventory[owner.kind]!==1)return null;
  const request={mode:"acknowledge",kind:owner.kind,generation:owner.generation,reviewed_at:owner.observation.observed_at,review_sha256:owner.review_sha256,confirmed:true} as const;
  return validJournalAcknowledgement(request)?{state:"loading",action:"acknowledge",request}:null;
}
export function settleJournalInventory(current:JournalView,operation:JournalOperation,result:JournalInventory|null):JournalView{
  if(current!==operation||operation.action!=="inventory")return current;
  return result?{state:"inventory",inventory:{...result}}:{state:"unavailable"};
}
export function settleJournalReview(current:JournalView,operation:JournalOperation,result:JournalReview|null):JournalView{
  if(current!==operation||operation.action!=="review")return current;
  return result&&result.kind===operation.kind?{state:"reviewed",inventory:operation.inventory,review:result}:{state:"unavailable"};
}
export function settleJournalAcknowledgement(current:JournalView,operation:JournalOperation,result:JournalReceipt|null):JournalView{
  if(current!==operation||operation.action!=="acknowledge")return current;
  // Never infer a fresh inventory from an acknowledgement receipt.
  return result&&result.kind===operation.request.kind&&result.generation!==operation.request.generation&&result.acknowledged===true?{state:"idle"}:{state:"unavailable"};
}
