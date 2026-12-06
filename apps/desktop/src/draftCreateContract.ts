// Strict offline draft creation and inventory projections. No publication authority.
import type {DraftReviewIdentity} from "./draftReviewContract";
import type {Account} from "./mockAccountContract";
type Platform=DraftReviewIdentity["platform"];
export type ExportSelection={id:string;candidate_id:string;output_sha256:string;size_bytes:number;duration_ms:number;width:number;height:number;profile:string;created_at:number};
export type ExportInventory={campaign_id:string;page:number;page_size:25;total:number;capacity:10000;truncated:boolean;items:ExportSelection[]};
export type DraftSelection={campaign_id:string;clip_id:string;account_id:string;output_sha256:string;account_revision:number;platform:Platform;metadata:{title:string;description:string}};
export type DraftPlan=Omit<DraftSelection,"metadata">&{metadata_sha256:string;export_provenance_sha256:string;plan_sha256:string};
export type DraftCreated={draft:DraftReviewIdentity;plan_sha256:string};
const bounds:Record<Platform,[number,number]>={youtube:[100,5000],instagram:[100,2200],facebook:[100,2200],tiktok:[100,2200],snapchat:[80,250]};
const stems=["source","vertical-subject","vertical-subject-outline","vertical-subject-box","vertical-crop","vertical-pad","vertical-crop-loudnorm","vertical-split","vertical-blur","vertical-crop-outline","vertical-pad-box","vertical-crop-word-highlight","vertical-crop-word-pop"];
const profiles=stems.flatMap(p=>[p+"-h264-aac-v1",p+"-nvenc-aac-v1"]);
const object=(v:unknown):v is Record<string,unknown>=>typeof v==="object"&&v!==null&&!Array.isArray(v);
const exact=(v:Record<string,unknown>,keys:string[])=>Object.keys(v).length===keys.length&&keys.every(k=>Object.prototype.hasOwnProperty.call(v,k));
const int=(v:unknown,min:number,max:number):v is number=>typeof v==="number"&&Number.isSafeInteger(v)&&v>=min&&v<=max;
const hex=(v:unknown,n:number):v is string=>typeof v==="string"&&v.length===n&&!/[^0-9a-f]/.test(v);
const platform=(v:unknown):v is Platform=>typeof v==="string"&&Object.prototype.hasOwnProperty.call(bounds,v);
export function validExportInventorySelection(campaign:string,page:number):boolean{return hex(campaign,32)&&int(page,0,399);}
function parseExport(v:unknown):ExportSelection{
  if(!object(v)||!exact(v,["id","candidate_id","output_sha256","size_bytes","duration_ms","width","height","profile","created_at"])||
    !hex(v.id,32)||!hex(v.candidate_id,32)||!hex(v.output_sha256,64)||!int(v.size_bytes,1,268435455)||
    !int(v.duration_ms,1000,120250)||!int(v.width,1,16384)||!int(v.height,1,16384)||
    typeof v.profile!=="string"||!profiles.includes(v.profile)||(!v.profile.startsWith("source-")&&(v.width!==1080||v.height!==1920))||
    !int(v.created_at,0,4102444800))throw Error("Invalid recorded export");
  return {id:v.id,candidate_id:v.candidate_id,output_sha256:v.output_sha256,size_bytes:v.size_bytes,duration_ms:v.duration_ms,width:v.width,height:v.height,profile:v.profile,created_at:v.created_at};
}
export function parseExportInventory(v:unknown,campaign:string,page:number):ExportInventory{
  if(!validExportInventorySelection(campaign,page)||!object(v)||!exact(v,["schema_version","campaign_id","page","page_size","total","capacity","truncated","items","read_only","recorded_only","media_integrity_checked","local_eligibility_checked","publication_permission_verified","publishing_enabled"])||
    v.schema_version!==1||v.campaign_id!==campaign||v.page_size!==25||v.capacity!==10000||!int(v.total,0,10000)||typeof v.truncated!=="boolean"||
    (v.truncated&&v.total!==10000)||v.page!==Math.min(page,Math.max(0,Math.floor((v.total-1)/25)))||
    v.read_only!==true||v.recorded_only!==true||v.media_integrity_checked!==false||v.local_eligibility_checked!==false||v.publication_permission_verified!==false||v.publishing_enabled!==false||!Array.isArray(v.items))throw Error("Invalid export inventory");
  const actual=v.page as number;
  if(v.items.length!==Math.min(25,Math.max(0,v.total-actual*25)))throw Error("Invalid export page length");
  const items=v.items.map(parseExport),seen=new Set<string>();
  let prior:ExportSelection|undefined;
  for(const item of items){
    if(seen.has(item.id)||(prior&&(item.created_at>prior.created_at||item.created_at===prior.created_at&&item.id<=prior.id)))throw Error("Invalid export ordering");
    seen.add(item.id);prior=item;
  }
  return {campaign_id:campaign,page:actual,page_size:25,total:v.total,capacity:10000,truncated:v.truncated,items};
}
export function selectedExport(inventory:ExportInventory|null,campaign:string,id:string):ExportSelection|null{
  if(!inventory||inventory.campaign_id!==campaign||!hex(id,32))return null;
  const matches=inventory.items.filter(item=>item.id===id);
  return matches.length===1?matches[0]:null;
}
function metadataValid(v:unknown,p:Platform):v is DraftSelection["metadata"]{
  if(!object(v)||!exact(v,["title","description"])||typeof v.title!=="string"||typeof v.description!=="string")return false;
  return v.title.trim().length>0&&Array.from(v.title).length<=bounds[p][0]&&Array.from(v.description).length<=bounds[p][1]&&
    !/[\p{Cc}\p{Cf}\p{Cs}]/u.test(v.title)&&!/[\p{Cc}\p{Cf}\p{Cs}]/u.test(v.description.replaceAll("\n",""))&&
    canonicalMetadata(v as DraftSelection["metadata"]).length<=16384;
}
// Match Python's sorted-key ensure_ascii JSON for the two fixed metadata fields.
export function canonicalMetadata(m:DraftSelection["metadata"]):string{
  return JSON.stringify({description:m.description,title:m.title}).replace(/[\u007f-\uffff]/g,c=>"\\u"+c.charCodeAt(0).toString(16).padStart(4,"0"));
}
const scopeKeys=["campaign_id","clip_id","account_id","output_sha256","account_revision","platform"] as const;
export function validDraftSelection(v:unknown):v is DraftSelection{
  return object(v)&&exact(v,[...scopeKeys,"metadata"])&&hex(v.campaign_id,32)&&hex(v.clip_id,32)&&hex(v.account_id,32)&&
    hex(v.output_sha256,64)&&int(v.account_revision,1,1000000)&&platform(v.platform)&&metadataValid(v.metadata,v.platform);
}
export function makeDraftSelection(campaign:string,clip:ExportSelection,account:Account,metadata:DraftSelection["metadata"]):DraftSelection|null{
  if(account.health!=="mock_ready"||account.state!=="authorized"||account.simulated!==true||account.eligibility_verified!==false||account.publishing_enabled!==false)return null;
  const v={campaign_id:campaign,clip_id:clip.id,account_id:account.id,output_sha256:clip.output_sha256,account_revision:account.revision,platform:account.platform,metadata:{...metadata}};
  return validDraftSelection(v)?v:null;
}
export function parseDraftPlan(v:unknown,s:DraftSelection,metadataDigest:string):DraftPlan{
  if(!validDraftSelection(s)||!hex(metadataDigest,64)||!object(v)||!exact(v,["schema_version",...scopeKeys,"metadata_sha256","export_provenance_sha256","plan_sha256","read_only","simulated","draft_written","publication_permission_verified","publishing_enabled"])||
    v.schema_version!==1||!scopeKeys.every(k=>v[k]===s[k])||v.metadata_sha256!==metadataDigest||!hex(v.export_provenance_sha256,64)||!hex(v.plan_sha256,64)||
    v.read_only!==true||v.simulated!==true||v.draft_written!==false||v.publication_permission_verified!==false||v.publishing_enabled!==false)throw Error("Invalid prepared draft");
  return {campaign_id:s.campaign_id,clip_id:s.clip_id,account_id:s.account_id,output_sha256:s.output_sha256,account_revision:s.account_revision,platform:s.platform,metadata_sha256:metadataDigest,export_provenance_sha256:v.export_provenance_sha256,plan_sha256:v.plan_sha256};
}
export function matchesDraftPlan(s:DraftSelection,p:DraftPlan,metadataDigest:string):boolean{
  return validDraftSelection(s)&&object(p)&&exact(p,[...scopeKeys,"metadata_sha256","export_provenance_sha256","plan_sha256"])&&
    scopeKeys.every(k=>p[k]===s[k])&&hex(metadataDigest,64)&&p.metadata_sha256===metadataDigest&&hex(p.export_provenance_sha256,64)&&hex(p.plan_sha256,64);
}
export function parseCreatedDraft(v:unknown,s:DraftSelection,p:DraftPlan,metadataDigest:string):DraftCreated{
  if(!matchesDraftPlan(s,p,metadataDigest)||!object(v)||!exact(v,["schema_version","draft","plan_sha256","draft_written","simulated","publication_permission_verified","published","publishing_enabled"])||
    v.schema_version!==1||v.plan_sha256!==p.plan_sha256||v.draft_written!==true||v.simulated!==true||v.publication_permission_verified!==false||v.published!==false||v.publishing_enabled!==false||
    !object(v.draft)||!exact(v.draft,["id","campaign_id","clip_id","account_id","platform","metadata","payload_sha256","created_at","simulated","publishing_enabled"])||
    !hex(v.draft.id,32)||v.draft.campaign_id!==s.campaign_id||v.draft.clip_id!==s.clip_id||v.draft.account_id!==s.account_id||v.draft.platform!==s.platform||
    v.draft.payload_sha256!==metadataDigest||!int(v.draft.created_at,0,4102444800)||v.draft.simulated!==true||v.draft.publishing_enabled!==false||
    !metadataValid(v.draft.metadata,s.platform)||v.draft.metadata.title!==s.metadata.title||v.draft.metadata.description!==s.metadata.description)throw Error("Unverified draft creation result");
  return {draft:{id:v.draft.id,campaign_id:s.campaign_id,clip_id:s.clip_id,account_id:s.account_id,platform:s.platform,metadata:{...s.metadata},payload_sha256:metadataDigest,created_at:v.draft.created_at},plan_sha256:p.plan_sha256};
}

export function draftMetadataLimits(p:Platform):{title:number;description:number}{
  if(!platform(p))throw Error("Invalid fixture platform");
  return {title:bounds[p][0],description:bounds[p][1]};
}
export function sameDraftSelection(a:DraftSelection|null,b:DraftSelection|null):boolean{
  return a!==null&&b!==null&&validDraftSelection(a)&&validDraftSelection(b)&&
    scopeKeys.every(k=>a[k]===b[k])&&a.metadata.title===b.metadata.title&&a.metadata.description===b.metadata.description;
}
export function draftConfirmationReady(current:DraftSelection|null,prepared:DraftSelection|null,plan:DraftPlan|null,confirmed:boolean,blocked:boolean):boolean{
  return !blocked&&confirmed===true&&current!==null&&plan!==null&&sameDraftSelection(current,prepared)&&
    matchesDraftPlan(current,plan,plan.metadata_sha256);
}

export type DraftSessionReference=Pick<DraftPlan,"campaign_id"|"clip_id"|"account_id"|"platform"|"account_revision"|"output_sha256"|"metadata_sha256"|"export_provenance_sha256"|"plan_sha256">;
export type DraftCreationSession={state:"idle"}|{state:"pending"|"uncertain";reference:DraftSessionReference}|{state:"saved";reference:DraftSessionReference;draft_id:string};
export function beginDraftSession(current:DraftCreationSession,s:DraftSelection,p:DraftPlan,confirmed:boolean):DraftCreationSession|null{
  if(current.state!=="idle"||confirmed!==true||!matchesDraftPlan(s,p,p.metadata_sha256))return null;
  const reference={campaign_id:p.campaign_id,clip_id:p.clip_id,account_id:p.account_id,platform:p.platform,
    account_revision:p.account_revision,output_sha256:p.output_sha256,metadata_sha256:p.metadata_sha256,export_provenance_sha256:p.export_provenance_sha256,plan_sha256:p.plan_sha256};
  return {state:"pending",reference};
}
export function settleDraftSession(current:DraftCreationSession,expected:DraftCreationSession,result:DraftCreated|null):DraftCreationSession{
  // Only the exact pending object owns its completion. No new mutation while pending.
  if(current!==expected||current.state!=="pending")return current;
  const reference=current.reference,d=result?.draft;
  if(!result||!d||!hex(d.id,32)||d.campaign_id!==reference.campaign_id||d.clip_id!==reference.clip_id||
    d.account_id!==reference.account_id||d.platform!==reference.platform||d.payload_sha256!==reference.metadata_sha256||
    result.plan_sha256!==reference.plan_sha256)return {state:"uncertain",reference};
  return {state:"saved",reference,draft_id:d.id};
}
export function resetDraftSession(current:DraftCreationSession,check:DraftRecoveryCheck,reviewed:boolean):DraftCreationSession{
  if(current.state==="saved"&&check.state!=="checking")return {state:"idle"};
  return current.state==="uncertain"&&reviewed===true&&check.state==="observed"&&check.owner===current&&matchesDraftRecoveryReference(current,check.result.reference)?{state:"idle"}:current;
}

export type DraftRecoveryReference=Pick<DraftSessionReference,"campaign_id"|"clip_id"|"account_id"|"platform"|"metadata_sha256"|"export_provenance_sha256">;
export type DraftRecoveryRecord={id:string;platform:Platform;payload_sha256:string;export_provenance_sha256:string;created_at:number};
export type DraftRecoveryResult={reference:DraftRecoveryReference}&({state:"absent";record:null}|{state:"matching"|"conflicting";record:DraftRecoveryRecord});
const recoveryKeys=["campaign_id","clip_id","account_id","platform","metadata_sha256","export_provenance_sha256"] as const;
export function validDraftRecoveryReference(v:unknown):v is DraftRecoveryReference{
  return object(v)&&exact(v,[...recoveryKeys])&&hex(v.campaign_id,32)&&hex(v.clip_id,32)&&hex(v.account_id,32)&&platform(v.platform)&&hex(v.metadata_sha256,64)&&hex(v.export_provenance_sha256,64);
}
export function recoveryReference(v:DraftSessionReference):DraftRecoveryReference{
  const result={campaign_id:v.campaign_id,clip_id:v.clip_id,account_id:v.account_id,platform:v.platform,
    metadata_sha256:v.metadata_sha256,export_provenance_sha256:v.export_provenance_sha256};
  if(!validDraftRecoveryReference(result))throw Error("Invalid recovery reference");
  return result;
}
function matchesDraftRecoveryReference(owner:DraftCreationSession,reference:unknown):boolean{
  if(owner.state!=="uncertain"||!validDraftRecoveryReference(reference))return false;
  try{
    const expected=recoveryReference(owner.reference);
    return recoveryKeys.every(k=>expected[k]===reference[k]);
  }catch{return false;}
}
export function parseDraftRecovery(v:unknown,r:DraftRecoveryReference):DraftRecoveryResult{
  if(!validDraftRecoveryReference(r)||!object(v)||!exact(v,["schema_version","reference","state","record","read_only","simulated","payload_integrity_checked","creation_attempt_verified","absence_proves_failure","media_integrity_checked","local_eligibility_checked","account_readiness_checked","publication_permission_verified","draft_written","publishing_enabled"])||
    v.schema_version!==1||!validDraftRecoveryReference(v.reference)||!recoveryKeys.every(k=>r[k]===(v.reference as DraftRecoveryReference)[k])||
    v.read_only!==true||v.simulated!==true||v.creation_attempt_verified!==false||v.absence_proves_failure!==false||v.media_integrity_checked!==false||
    v.local_eligibility_checked!==false||v.account_readiness_checked!==false||v.publication_permission_verified!==false||v.draft_written!==false||v.publishing_enabled!==false)throw Error("Invalid draft recovery response");
  if(v.state==="absent"){
    if(v.record!==null||v.payload_integrity_checked!==false)throw Error("Invalid absent recovery record");
    return {reference:{...r},state:"absent",record:null};
  }
  const record=v.record;
  if((v.state!=="matching"&&v.state!=="conflicting")||v.payload_integrity_checked!==true||!object(record)||
    !exact(record,["id","platform","payload_sha256","export_provenance_sha256","created_at"])||
    !hex(record.id,32)||!platform(record.platform)||!hex(record.payload_sha256,64)||!hex(record.export_provenance_sha256,64)||!int(record.created_at,0,4102444800))throw Error("Invalid recovered draft");
  const matches=record.platform===r.platform&&record.payload_sha256===r.metadata_sha256&&record.export_provenance_sha256===r.export_provenance_sha256;
  if((v.state==="matching")!==matches)throw Error("Inconsistent recovery comparison");
  return {reference:{...r},state:v.state,record:{id:record.id,platform:record.platform,payload_sha256:record.payload_sha256,export_provenance_sha256:record.export_provenance_sha256,created_at:record.created_at}};
}
export type DraftRecoveryCheck={state:"idle"}|{state:"checking"|"unavailable";owner:DraftCreationSession}|{state:"observed";owner:DraftCreationSession;result:DraftRecoveryResult};
export function beginDraftRecovery(current:DraftCreationSession,check:DraftRecoveryCheck):DraftRecoveryCheck|null{
  return current.state==="uncertain"&&check.state!=="checking"?{state:"checking",owner:current}:null;
}
export function settleDraftRecovery(current:DraftCreationSession,check:DraftRecoveryCheck,expected:DraftRecoveryCheck,result:DraftRecoveryResult|null):DraftRecoveryCheck{
  if(check!==expected||check.state!=="checking"||current!==check.owner||current.state!=="uncertain")return check;
  return result&&matchesDraftRecoveryReference(current,result.reference)?{state:"observed",owner:current,result}:{state:"unavailable",owner:current};
}
