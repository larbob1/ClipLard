// Recorded metadata only; neither digest syntax nor counts attest to runtime or payload integrity.
export type AttemptState="running"|"completed"|"failed"|"interrupted";
export interface AttemptEvidence {
  window_index:number;attempt:number;config_sha256:string;review_sha256:string;started_at:number;
  state:AttemptState;payload_sha256:string|null;error_code:"window_failed"|"source_changed"|"interrupted"|null;
}
export interface AttemptEvidencePage {
  schema_version:2;campaign_id:string;run_id:string;simulated:boolean;attempt_evidence_sha256:string;snapshot_sha256:string;
  recorded_attempts:number;unrecorded_attempts:number;completed_windows:number;completed_windows_with_evidence:number;
  all_completed_windows_have_evidence:boolean;page:number;page_size:25;attempts:AttemptEvidence[];
  read_only:true;permission_verified:false;payload_integrity_verified:false;runtime_verified:false;
  candidate_creation_authorized:false;cache_authorized:false;publishing_enabled:false;
}
const object=(v:unknown):v is Record<string,unknown>=>typeof v==="object"&&v!==null&&!Array.isArray(v);
const bounded=(v:unknown,max:number):v is number=>typeof v==="number"&&Number.isSafeInteger(v)&&v>=0&&v<=max;
const hex=(v:unknown,n:number):v is string=>typeof v==="string"&&v.length===n&&!/[^0-9a-f]/.test(v);
const exact=(v:Record<string,unknown>,keys:readonly string[])=>Object.keys(v).length===keys.length&&keys.every(k=>Object.hasOwn(v,k));
export function validateAttemptSelection(campaignId:string,runId:string,page:number,expected:string|null):void{
  if(!hex(campaignId,32)||!hex(runId,32)||!bounded(page,30)||(expected!==null&&!hex(expected,64))||
    (page>0&&expected===null))throw Error("Invalid attempt evidence selection");
}
export function parseAttemptEvidence(v:unknown,campaignId:string,runId:string,page:number,expected:string|null):AttemptEvidencePage{
  validateAttemptSelection(campaignId,runId,page,expected);
  if(!object(v)||!exact(v,["schema_version","campaign_id","run_id","simulated","attempt_evidence_sha256","snapshot_sha256","recorded_attempts",
    "unrecorded_attempts","completed_windows","completed_windows_with_evidence","all_completed_windows_have_evidence","page","page_size","attempts",
    "read_only","permission_verified","payload_integrity_verified","runtime_verified","candidate_creation_authorized","cache_authorized","publishing_enabled"])||
    v.schema_version!==2||v.campaign_id!==campaignId||v.run_id!==runId||typeof v.simulated!=="boolean"||
    !hex(v.attempt_evidence_sha256,64)||!hex(v.snapshot_sha256,64)||(expected!==null&&v.snapshot_sha256!==expected)||
    !bounded(v.recorded_attempts,768)||!bounded(v.unrecorded_attempts,768)||v.recorded_attempts+v.unrecorded_attempts>768||
    !bounded(v.completed_windows,256)||!bounded(v.completed_windows_with_evidence,256)||
    v.completed_windows_with_evidence>v.completed_windows||v.completed_windows_with_evidence>v.recorded_attempts||
    typeof v.all_completed_windows_have_evidence!=="boolean"||
    (v.all_completed_windows_have_evidence&&(v.completed_windows===0||v.completed_windows!==v.completed_windows_with_evidence))||
    (v.simulated&&(v.recorded_attempts!==0||v.all_completed_windows_have_evidence))||
    !bounded(v.page,30)||v.page_size!==25||v.page!==Math.min(page,Math.max(0,Math.floor((v.recorded_attempts-1)/25)))||
    !Array.isArray(v.attempts)||v.attempts.length!==Math.max(0,Math.min(25,v.recorded_attempts-v.page*25))||
    v.read_only!==true||v.permission_verified!==false||v.payload_integrity_verified!==false||v.runtime_verified!==false||
    v.candidate_creation_authorized!==false||v.cache_authorized!==false||v.publishing_enabled!==false)throw Error("Invalid attempt evidence response");
  let previous:AttemptEvidence|undefined;
  let completed=0,running=0;
  for(const item of v.attempts){
    if(!object(item)||!exact(item,["window_index","attempt","config_sha256","review_sha256","started_at","state","payload_sha256","error_code"])||
      !bounded(item.window_index,255)||!bounded(item.attempt,3)||item.attempt===0||
      !hex(item.config_sha256,64)||!hex(item.review_sha256,64)||!bounded(item.started_at,Number.MAX_SAFE_INTEGER)||
      !(item.state==="running"||item.state==="completed"||item.state==="failed"||item.state==="interrupted")||
      (item.state==="completed"?!hex(item.payload_sha256,64):item.payload_sha256!==null)||
      ((item.state==="running"||item.state==="completed")&&item.error_code!==null)||
      (item.state==="failed"&&item.error_code!=="window_failed"&&item.error_code!=="source_changed")||
      (item.state==="interrupted"&&item.error_code!=="interrupted")||
      (previous!==undefined&&(item.config_sha256!==previous.config_sha256||item.window_index<previous.window_index||
        (item.window_index===previous.window_index&&(item.attempt<=previous.attempt||previous.state==="completed"||previous.state==="running")))))
      throw Error("Invalid attempt evidence item");
    if(item.state==="completed")completed++;
    if(item.state==="running")running++;
    previous=item as unknown as AttemptEvidence;
  }
  if(running>1||completed>v.completed_windows_with_evidence||
    (v.recorded_attempts<=25&&completed!==v.completed_windows_with_evidence))throw Error("Invalid attempt evidence totals");
  return v as unknown as AttemptEvidencePage;
}
