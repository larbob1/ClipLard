// Exact aggregate contract; recorded observations are not native attestation.
export interface ExecutionObservationInventory {
  schema_version:1;kind:"long-execution-observation-inventory-v1";campaign_id:string;run_id:string;
  inventory_sha256:string;window_count:number;completed_window_count:number;recorded_observation_count:number;
  missing_completed_observation_count:number;all_windows_observed:boolean;expected_inventory_matched:boolean;
  read_only:true;recorded_observation_checks_passed:true;current_eligibility_checked:true;
  trusted_producer_verified:false;runtime_verified:false;native_seek_verified:false;pcm_recomputed:false;
  admission_allowed:false;cache_authorized:false;rendering_enabled:false;publishing_enabled:false;
}
const hex=(v:unknown,n:number):v is string=>typeof v==="string"&&v.length===n&&!/[^0-9a-f]/.test(v);
const bounded=(v:unknown):v is number=>typeof v==="number"&&Number.isSafeInteger(v)&&v>=0&&v<=256;
const object=(v:unknown):v is Record<string,unknown>=>typeof v==="object"&&v!==null&&!Array.isArray(v);
const trueFlags=["read_only","recorded_observation_checks_passed","current_eligibility_checked"] as const;
const falseFlags=["trusted_producer_verified","runtime_verified","native_seek_verified","pcm_recomputed",
  "admission_allowed","cache_authorized","rendering_enabled","publishing_enabled"] as const;
const keys=["schema_version","kind","campaign_id","run_id","inventory_sha256","window_count",
  "completed_window_count","recorded_observation_count","missing_completed_observation_count",
  "all_windows_observed","expected_inventory_matched",...trueFlags,...falseFlags];
export function validateObservationSelection(campaignId:string,runId:string,expected:string|null):void{
  if(!hex(campaignId,32)||!hex(runId,32)||(expected!==null&&!hex(expected,64)))
    throw Error("Invalid observation selection");
}
export function parseExecutionObservationInventory(v:unknown,campaignId:string,runId:string,expected:string|null):ExecutionObservationInventory{
  validateObservationSelection(campaignId,runId,expected);
  if(!object(v)||Object.keys(v).length!==keys.length||!keys.every(k=>Object.hasOwn(v,k))||
    v.schema_version!==1||v.kind!=="long-execution-observation-inventory-v1"||
    v.campaign_id!==campaignId||v.run_id!==runId||!hex(v.inventory_sha256,64)||
    (expected!==null&&v.inventory_sha256!==expected)||v.expected_inventory_matched!==(expected!==null)||
    !bounded(v.window_count)||v.window_count===0||!bounded(v.completed_window_count)||
    !bounded(v.recorded_observation_count)||!bounded(v.missing_completed_observation_count)||
    v.completed_window_count>v.window_count||v.recorded_observation_count>v.completed_window_count||
    v.missing_completed_observation_count!==v.completed_window_count-v.recorded_observation_count||
    v.all_windows_observed!==(v.recorded_observation_count===v.window_count)||
    !trueFlags.every(k=>v[k]===true)||!falseFlags.every(k=>v[k]===false))
    throw Error("Invalid execution observation response");
  return v as unknown as ExecutionObservationInventory;
}
