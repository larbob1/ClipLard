// Schema 49 recovery contracts: no writer authority.
import type {ExpandedJournalReview} from "./expandedJournalContract";
import type {TimelineRecoveryResult} from "./timelineEditorContract";
import type {CaptionRecoveryResult} from "./captionEditorContract";
export const sixKinds=["metadata","subtitle","draft","reservation","timeline","caption"] as const;
export type SixKind=typeof sixKinds[number];
export type SixInventory=Record<SixKind,0|1>;
type AuthoringKind="timeline"|"caption";
export type AuthoringJournalReview={kind:AuthoringKind;generation:string;phase:"ready"|"spent";admitted_at:number;reference_sha256:string;review_sha256:string;observation:TimelineRecoveryResult|CaptionRecoveryResult};
export type SixJournalReview=ExpandedJournalReview|AuthoringJournalReview;
type Parsers={timeline:(v:unknown)=>TimelineRecoveryResult;caption:(v:unknown)=>CaptionRecoveryResult};
const obj=(v:unknown):v is Record<string,unknown>=>typeof v==="object"&&v!==null&&!Array.isArray(v);
const exact=(v:Record<string,unknown>,keys:readonly string[])=>Object.keys(v).length===keys.length&&keys.every(k=>Object.hasOwn(v,k));
const hex=(v:unknown,n:number):v is string=>typeof v==="string"&&v.length===n&&!/[^0-9a-f]/.test(v);
const epoch=(v:unknown):v is number=>typeof v==="number"&&Number.isSafeInteger(v)&&v>=0&&v<=4102444800;
export function validSixKind(v:unknown):v is SixKind{return sixKinds.some(k=>k===v);}
function envelope(v:unknown,mode:string):Record<string,unknown>{
  const flags=["revision_written","write_attempt_verified","write_authorized","retry_authorized","publishing_enabled"];
  if(!obj(v)||!exact(v,["schema_version","mode","read_only","result","journal_only",...flags])||v.schema_version!==1||v.mode!==mode||v.read_only!==(mode!=="acknowledge")||v.journal_only!==true||!flags.every(k=>v[k]===false)||!obj(v.result))throw Error("Invalid six-kind journal envelope");
  return v.result;
}
export function parseSixInventory(v:unknown):SixInventory{
  const r=envelope(v,"inventory");
  if(!exact(r,["supported_kinds","inventory","supported_inventory_checked","complete_inventory_checked"])||
    !Array.isArray(r.supported_kinds)||r.supported_kinds.length!==sixKinds.length||
    !sixKinds.every((k,i)=>(r.supported_kinds as unknown[])[i]===k)||
    r.supported_inventory_checked!==true||r.complete_inventory_checked!==false||
    !obj(r.inventory)||!exact(r.inventory,sixKinds))throw Error("Invalid six-kind inventory");
  const counts=r.inventory;
  const {metadata,subtitle,draft,reservation,timeline,caption}=counts;
  if((metadata!==0&&metadata!==1)||(subtitle!==0&&subtitle!==1)||(draft!==0&&draft!==1)||
    (reservation!==0&&reservation!==1)||(timeline!==0&&timeline!==1)||(caption!==0&&caption!==1))
    throw Error("Invalid six-kind journal count");
  return {metadata,subtitle,draft,reservation,timeline,caption};
}
function canonical(v:unknown):string{
  if(Array.isArray(v))return "["+v.map(canonical).join(",")+"]";
  if(obj(v))return "{"+Object.keys(v).sort().map(k=>JSON.stringify(k)+":"+canonical(v[k])).join(",")+"}";
  return JSON.stringify(v)??"null";
}
export async function parseAuthoringJournalReview(v:unknown,kind:AuthoringKind,parsers:Parsers,hash:(v:string)=>Promise<string>):Promise<AuthoringJournalReview>{
  if(kind!=="timeline"&&kind!=="caption")throw Error("Invalid authoring journal kind");
  const r=envelope(v,"review");
  if(!exact(r,["schema_version","kind","generation","phase","admitted_at","reference_sha256","observation","review_sha256"])||
    r.schema_version!==1||r.kind!==kind||!hex(r.generation,32)||(r.phase!=="ready"&&r.phase!=="spent")||
    !epoch(r.admitted_at)||!hex(r.reference_sha256,64)||!hex(r.review_sha256,64)||!obj(r.observation))
    throw Error("Invalid authoring journal review");
  const observation=parsers[kind](r.observation);
  if(!epoch(observation.observed_at)||observation.observed_at<r.admitted_at||
    (kind==="caption")!==("operation" in observation.reference)||
    (kind==="caption")!==("approval_status" in observation))throw Error("Invalid authoring journal observation");
  const {review_sha256,...body}=r;
  if(await hash(canonical(observation.reference))!==r.reference_sha256||await hash(canonical(body))!==review_sha256)
    throw Error("Authoring journal digest mismatch");
  return {kind,generation:r.generation,phase:r.phase,admitted_at:r.admitted_at,reference_sha256:r.reference_sha256,
    review_sha256:r.review_sha256,observation};
}
export type SixAcknowledgement={mode:"acknowledge";kind:SixKind;generation:string;reviewed_at:number;review_sha256:string;confirmed:true};
export function validSixAcknowledgement(v:unknown):v is SixAcknowledgement{
  return obj(v)&&exact(v,["mode","kind","generation","reviewed_at","review_sha256","confirmed"])&&
    v.mode==="acknowledge"&&validSixKind(v.kind)&&hex(v.generation,32)&&epoch(v.reviewed_at)&&hex(v.review_sha256,64)&&v.confirmed===true;
}
export function parseSixReceipt(v:unknown,request:SixAcknowledgement){
  if(!validSixAcknowledgement(request))throw Error("Invalid six-kind acknowledgement");
  const r=envelope(v,"acknowledge");
  if(!exact(r,["kind","generation","acknowledged","write_attempt_verified","retry_authorized","publishing_enabled"])||
    r.kind!==request.kind||!hex(r.generation,32)||r.generation===request.generation||r.acknowledged!==true||
    r.write_attempt_verified!==false||r.retry_authorized!==false||r.publishing_enabled!==false)
    throw Error("Invalid six-kind receipt");
  return {kind:request.kind,generation:r.generation,acknowledged:true as const};
}
export function authoringJournalEvidenceRows(review:AuthoringJournalReview):{label:string;value:string;digest?:true}[]{
  const o=review.observation,r=o.reference;
  const utc=(n:number)=>new Date(n*1000).toISOString();
  const rows:{label:string;value:string;digest?:true}[]=[
    {label:"Campaign",value:r.campaign_id},{label:"Candidate",value:r.candidate_id},
    {label:"Expected operation",value:"operation" in r?r.operation:"save"},
    {label:"Expected revision",value:String(r.revision)},
    {label:"Expected payload digest",value:r.sha256,digest:true},
    {label:"Expected base digest",value:r.base_sha256,digest:true},
    {label:"Expected plan digest (not verified)",value:r.plan_sha256??"Not applicable",...(r.plan_sha256===null?{}:{digest:true as const})},
    {label:"Journal generation",value:review.generation,digest:true},
    {label:"Journal reference digest",value:review.reference_sha256,digest:true},
    {label:"Journal review digest",value:review.review_sha256,digest:true},
    {label:"Journal phase",value:review.phase},
    {label:"Admitted UTC",value:utc(review.admitted_at)},
    {label:"Observed UTC",value:utc(o.observed_at)},
    {label:"Recorded candidate state",value:o.candidate_state},
    {label:"Historical result",value:o.status}
  ];
  if("approval_status" in o)rows.push({label:"Approval classification",value:o.approval_status});
  for(const [label,record] of [["Recorded target",o.target],["Recorded latest head",o.head]] as const){
    rows.push({label,value:record===null?"Not recorded":String(record.revision)});
    if(record!==null){
      rows.push({label:label+" payload digest",value:record.sha256,digest:true},
        {label:label+" base digest",value:record.base_sha256,digest:true},
        {label:label+" created UTC",value:utc(record.created_at)});
      if("approved_at" in record)rows.push({label:label+" approved UTC",value:record.approved_at===null?"Not recorded":utc(record.approved_at)});
    }
  }
  return rows;
}

export function isAuthoringJournalReview(review:SixJournalReview):review is AuthoringJournalReview{
  return review.kind==="timeline"||review.kind==="caption";
}
