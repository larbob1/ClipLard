import type {MetadataRecoveryResult} from "./metadataAuthoringContract";
import type {TranslationRecoveryResult} from "./subtitleAuthoringContract";
import type {SixKind,SixJournalReview,SixInventory} from "./sixKindJournalContract";
export type RevisionJournalKind="metadata"|"subtitle";
export type RevisionJournalReview={kind:RevisionJournalKind;generation:string;phase:"ready"|"spent";admitted_at:number;reference_sha256:string;review_sha256:string;observation:MetadataRecoveryResult|TranslationRecoveryResult};
export type JournalKind=SixKind;
export type JournalInventory=SixInventory;
export type JournalReview=SixJournalReview;
export type JournalAcknowledgement={mode:"acknowledge";kind:JournalKind;generation:string;reviewed_at:number;review_sha256:string;confirmed:true};
export type JournalReceipt={kind:JournalKind;generation:string;acknowledged:true};
const obj=(v:unknown):v is Record<string,unknown>=>typeof v==="object"&&v!==null&&!Array.isArray(v);
const exact=(v:Record<string,unknown>,keys:string[])=>Object.keys(v).length===keys.length&&keys.every(k=>Object.hasOwn(v,k));
const hex=(v:unknown,n:number):v is string=>typeof v==="string"&&v.length===n&&/^[0-9a-f]+$/.test(v);
const epoch=(v:unknown):v is number=>typeof v==="number"&&Number.isInteger(v)&&v>=0&&v<=4102444800;
export const validJournalKind=(v:unknown):v is JournalKind=>v==="metadata"||v==="subtitle"||v==="draft"||v==="reservation"||v==="timeline"||v==="caption";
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
  if(!exact(r,["supported_kinds","inventory","supported_inventory_checked","complete_inventory_checked"])||!Array.isArray(r.supported_kinds)||r.supported_kinds.length!==6||r.supported_kinds[0]!=="metadata"||r.supported_kinds[1]!=="subtitle"||r.supported_kinds[2]!=="draft"||r.supported_kinds[3]!=="reservation"||r.supported_kinds[4]!=="timeline"||r.supported_kinds[5]!=="caption"||r.supported_inventory_checked!==true||r.complete_inventory_checked!==false||!obj(r.inventory)||!exact(r.inventory,["metadata","subtitle","draft","reservation","timeline","caption"]))throw Error("Invalid supported journal inventory");
  const {metadata,subtitle,draft,reservation,timeline,caption}=r.inventory;
  if((metadata!==0&&metadata!==1)||(subtitle!==0&&subtitle!==1)||(draft!==0&&draft!==1)||(reservation!==0&&reservation!==1)||(timeline!==0&&timeline!==1)||(caption!==0&&caption!==1))throw Error("Invalid journal count");
  return {metadata,subtitle,draft,reservation,timeline,caption};
}
function canonical(v:unknown):string{
  if(Array.isArray(v))return "["+v.map(canonical).join(",")+"]";
  if(obj(v))return "{"+Object.keys(v).sort().map(k=>JSON.stringify(k)+":"+canonical(v[k])).join(",")+"}";
  return JSON.stringify(v)??"null";
}
export async function parseJournalReview(v:unknown,kind:RevisionJournalKind,parseObservation:(v:unknown)=>RevisionJournalReview["observation"],hash:(v:string)=>Promise<string>):Promise<RevisionJournalReview>{
  if(kind!=="metadata"&&kind!=="subtitle")throw Error("Invalid journal kind");
  const r=envelope(v,"review");
  if(!exact(r,["schema_version","kind","generation","phase","admitted_at","reference_sha256","observation","review_sha256"])||r.schema_version!==1||r.kind!==kind||!hex(r.generation,32)||(r.phase!=="ready"&&r.phase!=="spent")||!epoch(r.admitted_at)||!hex(r.reference_sha256,64)||!hex(r.review_sha256,64))throw Error("Invalid journal review");
  const observation=parseObservation(r.observation);
  if(observation.observed_at<r.admitted_at||(kind==="metadata"?!("candidate_state" in observation):!("export_state" in observation)))throw Error("Invalid journal observation scope");
  const {review_sha256,...body}=r;
  const result:RevisionJournalReview={kind,generation:r.generation,phase:r.phase,admitted_at:r.admitted_at,reference_sha256:r.reference_sha256,review_sha256:r.review_sha256,observation};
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


// App-lifetime presentation state. A checked idle snapshot is a UI barrier only; backend fencing remains authoritative.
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

/** Present the complete recorded evidence bound to a reviewed acknowledgement.
 * Values are already validated by the historical response contracts; no media,
 * submitted content or new authority is derived by this projection.
 */
export function journalEvidenceRows(review:RevisionJournalReview):{label:string;value:string;digest?:true}[]{
  const o=review.observation,r=o.reference;
  const utc=(n:number)=>new Date(n*1000).toISOString();
  const rows:{label:string;value:string;digest?:true}[]=[
    {label:"Campaign",value:r.campaign_id},
    {label:"Scope",value:"candidate_id" in r?r.candidate_id+" / "+r.platform:r.clip_id+" / "+r.target_language},
    {label:"Operation / revision",value:r.mode+" / "+r.revision},
    {label:"Expected payload digest",value:r.sha256,digest:true},
    {label:"Expected base digest",value:r.base_sha256,digest:true},
    {label:"Journal generation",value:review.generation,digest:true},
    {label:"Journal reference digest",value:review.reference_sha256,digest:true},
    {label:"Journal review digest",value:review.review_sha256,digest:true},
    {label:"Journal phase",value:review.phase},
    {label:"Admitted UTC",value:utc(review.admitted_at)},
    {label:"Observed UTC",value:utc(o.observed_at)},
    "candidate_state" in o?{label:"Recorded candidate state",value:o.candidate_state}:{label:"Recorded export state",value:o.export_state},
    {label:"Historical result",value:o.status},
    {label:"Approval classification",value:o.approval_status.replaceAll("_"," ")}
  ];
  for(const [label,record] of [["Recorded target",o.target],["Recorded latest head",o.head]] as const){
    rows.push({label,value:record===null?"Not recorded":String(record.revision)});
    if(record!==null)rows.push(
      {label:label+" payload digest",value:record.sha256,digest:true},
      {label:label+" base digest",value:record.base_sha256,digest:true},
      {label:label+" created UTC",value:utc(record.created_at)},
      {label:label+" approved UTC",value:record.approved_at===null?"Not recorded":utc(record.approved_at)}
    );
  }
  return rows;
}

/** Only the four durably admitted desktop kinds may use this advisory UI clearance.
 * Reviewed, missing, pending and unavailable snapshots fail closed.
 * Never represent these six counts as complete ten-kind coverage.
 */
export function journalWriteAvailable(view:JournalView,kind:JournalKind):boolean{
  return (kind==="metadata"||kind==="subtitle"||kind==="draft"||kind==="reservation")&&view.state==="inventory"&&obj(view.inventory)&&
    exact(view.inventory,["metadata","subtitle","draft","reservation","timeline","caption"])&&
    (view.inventory.timeline===0||view.inventory.timeline===1)&&
    (view.inventory.caption===0||view.inventory.caption===1)&&
    (view.inventory.metadata===0||view.inventory.metadata===1)&&
    (view.inventory.subtitle===0||view.inventory.subtitle===1)&&
    (view.inventory.draft===0||view.inventory.draft===1)&&
    (view.inventory.reservation===0||view.inventory.reservation===1)&&view.inventory[kind]===0;
}
export type JournalWriteClaim={kind:JournalKind};
export function beginJournalWrite(view:JournalView,active:JournalWriteClaim|null,kind:JournalKind):JournalWriteClaim|null{
  return active===null&&journalWriteAvailable(view,kind)?{kind}:null;
}
