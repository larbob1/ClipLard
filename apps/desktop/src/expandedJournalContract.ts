// Schema 48 pair recovery contracts. No write claim or replay authority.
import type {DraftRecoveryResult} from "./draftCreateContract";
import type {SlotRecoveryResult} from "./reservationContract";
import type {RevisionJournalKind,RevisionJournalReview} from "./journalRecoveryContract";

export const expandedKinds=["metadata","subtitle","draft","reservation"] as const;
export type ExpandedJournalKind=typeof expandedKinds[number];
export type ExpandedJournalInventory=Record<ExpandedJournalKind,0|1>;
type NewKind=Exclude<ExpandedJournalKind,RevisionJournalKind>;
type NewObservation=(DraftRecoveryResult|SlotRecoveryResult)&{observed_at:number};
export type ExpandedJournalReview=RevisionJournalReview|{kind:NewKind;generation:string;phase:"ready"|"spent";admitted_at:number;reference_sha256:string;review_sha256:string;observation:NewObservation};
type Parsers={draft:(v:unknown)=>DraftRecoveryResult;reservation:(v:unknown)=>SlotRecoveryResult};
const obj=(v:unknown):v is Record<string,unknown>=>typeof v==="object"&&v!==null&&!Array.isArray(v);
const exact=(v:Record<string,unknown>,keys:readonly string[])=>Object.keys(v).length===keys.length&&keys.every(k=>Object.hasOwn(v,k));
const hex=(v:unknown,n:number):v is string=>typeof v==="string"&&v.length===n&&!/[^0-9a-f]/.test(v);
const epoch=(v:unknown):v is number=>typeof v==="number"&&Number.isSafeInteger(v)&&v>=0&&v<=4102444800;
export function validExpandedKind(v:unknown):v is ExpandedJournalKind{
  return expandedKinds.some(k=>k===v);
}
function envelope(v:unknown,mode:string):Record<string,unknown>{
  const flags=["revision_written","write_attempt_verified","write_authorized","retry_authorized","publishing_enabled"];
  if(!obj(v)||!exact(v,["schema_version","mode","read_only","result","journal_only",...flags])||v.schema_version!==1||v.mode!==mode||v.read_only!==(mode!=="acknowledge")||v.journal_only!==true||!flags.every(k=>v[k]===false)||!obj(v.result))throw Error("Invalid expanded journal envelope");
  return v.result;
}
export function parseExpandedInventory(v:unknown):ExpandedJournalInventory{
  const r=envelope(v,"inventory");
  if(!exact(r,["supported_kinds","inventory","supported_inventory_checked","complete_inventory_checked"])||
      !Array.isArray(r.supported_kinds)||r.supported_kinds.length!==expandedKinds.length||
      !expandedKinds.every((k,i)=>(r.supported_kinds as unknown[])[i]===k)||
      r.supported_inventory_checked!==true||r.complete_inventory_checked!==false||
      !obj(r.inventory)||!exact(r.inventory,expandedKinds))throw Error("Invalid expanded journal inventory");
  const {metadata,subtitle,draft,reservation}=r.inventory;
  if((metadata!==0&&metadata!==1)||(subtitle!==0&&subtitle!==1)||(draft!==0&&draft!==1)||(reservation!==0&&reservation!==1))
    throw Error("Invalid expanded journal count");
  return {metadata,subtitle,draft,reservation};
}
function canonical(v:unknown):string{
  if(Array.isArray(v))return "["+v.map(canonical).join(",")+"]";
  if(obj(v))return "{"+Object.keys(v).sort().map(k=>JSON.stringify(k)+":"+canonical(v[k])).join(",")+"}";
  return JSON.stringify(v)??"null";
}
/** Validate new-kind observations using the existing strict historical parsers.
 * Hash raw validated evidence (including authority flags), not the projection.
 */
export async function parseExpandedPairReview(v:unknown,kind:NewKind,parsers:Parsers,hash:(v:string)=>Promise<string>):Promise<Extract<ExpandedJournalReview,{kind:NewKind}>>{
  if(kind!=="draft"&&kind!=="reservation")throw Error("Invalid expanded pair kind");
  const r=envelope(v,"review");
  if(!exact(r,["schema_version","kind","generation","phase","admitted_at","reference_sha256","observation","review_sha256"])||
      r.schema_version!==1||r.kind!==kind||!hex(r.generation,32)||(r.phase!=="ready"&&r.phase!=="spent")||
      !epoch(r.admitted_at)||!hex(r.reference_sha256,64)||!hex(r.review_sha256,64)||!obj(r.observation))
    throw Error("Invalid expanded journal review");
  const {observed_at,...historical}=r.observation;
  if(!epoch(observed_at)||observed_at<r.admitted_at)throw Error("Invalid journal observation time");
  const parsed=kind==="draft"?parsers.draft(historical):parsers.reservation(historical);
  if(kind==="draft"?!("clip_id" in parsed.reference):!("draft_id" in parsed.reference))throw Error("Invalid journal observation scope");
  if(parsed.record){
    const created="slot" in parsed.record?parsed.record.slot.created_at:parsed.record.created_at;
    if(created>observed_at)throw Error("Recorded result postdates observation");
  }
  const {review_sha256,...body}=r;
  if(await hash(canonical(parsed.reference))!==r.reference_sha256||await hash(canonical(body))!==review_sha256)
    throw Error("Expanded journal review digest mismatch");
  return {kind,generation:r.generation,phase:r.phase,admitted_at:r.admitted_at,reference_sha256:r.reference_sha256,
    review_sha256:r.review_sha256,observation:{...parsed,observed_at}};
}
export type ExpandedAcknowledgement={mode:"acknowledge";kind:ExpandedJournalKind;generation:string;reviewed_at:number;review_sha256:string;confirmed:true};
export function validExpandedAcknowledgement(v:unknown):v is ExpandedAcknowledgement{
  return obj(v)&&exact(v,["mode","kind","generation","reviewed_at","review_sha256","confirmed"])&&
    v.mode==="acknowledge"&&validExpandedKind(v.kind)&&hex(v.generation,32)&&epoch(v.reviewed_at)&&hex(v.review_sha256,64)&&v.confirmed===true;
}
export function parseExpandedReceipt(v:unknown,request:ExpandedAcknowledgement){
  if(!validExpandedAcknowledgement(request))throw Error("Invalid expanded acknowledgement");
  const r=envelope(v,"acknowledge");
  if(!exact(r,["kind","generation","acknowledged","write_attempt_verified","retry_authorized","publishing_enabled"])||
    r.kind!==request.kind||!hex(r.generation,32)||r.generation===request.generation||r.acknowledged!==true||
    r.write_attempt_verified!==false||r.retry_authorized!==false||r.publishing_enabled!==false)throw Error("Invalid expanded journal receipt");
  return {kind:request.kind,generation:r.generation,acknowledged:true as const};
}

/** Complete display projection for validated draft/reservation evidence.
 * Recorded values are historical only; no current eligibility or retry claim.
 */
export function expandedPairEvidenceRows(review:Extract<ExpandedJournalReview,{kind:NewKind}>):{label:string;value:string;digest?:true}[]{
  const o=review.observation,r=o.reference;
  const utc=(n:number)=>new Date(n*1000).toISOString();
  const rows:{label:string;value:string;digest?:true}[]=[
    {label:"Campaign",value:r.campaign_id},
    {label:"Account",value:r.account_id},
    {label:"Expected platform",value:r.platform},
    {label:"Expected export provenance digest",value:r.export_provenance_sha256,digest:true},
    {label:"Journal generation",value:review.generation,digest:true},
    {label:"Journal reference digest",value:review.reference_sha256,digest:true},
    {label:"Journal review digest",value:review.review_sha256,digest:true},
    {label:"Journal phase",value:review.phase},
    {label:"Admitted UTC",value:utc(review.admitted_at)},
    {label:"Observed UTC",value:utc(o.observed_at)},
    {label:"Historical result",value:o.state},
    {label:"Recorded result",value:o.record===null?"Not recorded":"Recorded"},
    {label:"Execution scope",value:"Simulated local records only"}
  ];
  if("clip_id" in r){
    rows.push({label:"Export",value:r.clip_id},{label:"Expected metadata digest",value:r.metadata_sha256,digest:true});
    if(o.record!==null&&"id" in o.record){
      const d=o.record;
      rows.push({label:"Recorded draft",value:d.id},{label:"Recorded platform",value:d.platform},
        {label:"Recorded payload digest",value:d.payload_sha256,digest:true},
        {label:"Recorded export provenance digest",value:d.export_provenance_sha256,digest:true},
        {label:"Recorded created UTC",value:utc(d.created_at)});
    }
  }else{
    rows.push({label:"Draft",value:r.draft_id},{label:"Expected draft digest",value:r.draft_sha256,digest:true},
      {label:"Expected scheduled UTC",value:utc(r.scheduled_at)},{label:"Expected timezone",value:r.timezone},
      {label:"Expected spacing (seconds)",value:String(r.spacing_seconds)});
    if(o.record!==null&&"slot" in o.record){
      const d=o.record,s=d.slot;
      rows.push({label:"Recorded campaign",value:s.campaign_id},{label:"Recorded draft",value:s.draft_id},
        {label:"Recorded account",value:s.account_id},{label:"Recorded platform",value:d.platform},
        {label:"Recorded draft digest",value:d.draft_sha256,digest:true},
        {label:"Recorded export provenance digest",value:d.export_provenance_sha256,digest:true},
        {label:"Recorded scheduled UTC",value:utc(s.scheduled_at)},{label:"Recorded timezone",value:s.timezone},
        {label:"Recorded local time",value:s.local_time},{label:"Recorded spacing (seconds)",value:String(s.spacing_seconds)},
        {label:"Recorded created UTC",value:utc(s.created_at)});
    }
  }
  return rows;
}

export function isPairJournalReview(review:ExpandedJournalReview):review is Extract<ExpandedJournalReview,{kind:NewKind}>{
  return review.kind==="draft"||review.kind==="reservation";
}
