import assert from "node:assert/strict";
import {loadContract} from "./contract-loader.mjs";
const {parseExecutionObservationInventory:P,validateObservationSelection:V}=await loadContract(new URL("../src/executionObservationContract.ts",import.meta.url));
const campaign="a".repeat(32),run="b".repeat(32),digest="c".repeat(64);
const base={schema_version:1,kind:"long-execution-observation-inventory-v1",campaign_id:campaign,run_id:run,inventory_sha256:digest,window_count:3,completed_window_count:2,recorded_observation_count:1,missing_completed_observation_count:1,all_windows_observed:false,expected_inventory_matched:false,read_only:true,recorded_observation_checks_passed:true,current_eligibility_checked:true,trusted_producer_verified:false,runtime_verified:false,native_seek_verified:false,pcm_recomputed:false,admission_allowed:false,cache_authorized:false,rendering_enabled:false,publishing_enabled:false};
let assertions=0;
const ok=(v,e=null)=>{assert.deepEqual(P(v,campaign,run,e),v);assertions++;};
const bad=(v,e=null)=>{assert.throws(()=>P(v,campaign,run,e),/Invalid/);assertions++;};
ok(base);
ok({...base,completed_window_count:0,recorded_observation_count:0,missing_completed_observation_count:0});
ok({...base,recorded_observation_count:0,missing_completed_observation_count:2});
ok({...base,completed_window_count:3,recorded_observation_count:3,missing_completed_observation_count:0,all_windows_observed:true});
ok({...base,expected_inventory_matched:true},digest);
bad(base,digest);bad({...base,expected_inventory_matched:true},"d".repeat(64));
for(const patch of [{schema_version:2},{kind:"unknown"},{campaign_id:run},{run_id:campaign},{inventory_sha256:"bad"},{inventory_sha256:digest+"\n"},{window_count:0},{window_count:257},{window_count:1.5},{completed_window_count:4},{recorded_observation_count:3},{recorded_observation_count:-1},{missing_completed_observation_count:0},{all_windows_observed:true},{expected_inventory_matched:true},{source_path:"private"},{payload_json:"private"},{pcm_sha256:digest}])bad({...base,...patch});
for(const key of ["read_only","recorded_observation_checks_passed","current_eligibility_checked","trusted_producer_verified","runtime_verified","native_seek_verified","pcm_recomputed","admission_allowed","cache_authorized","rendering_enabled","publishing_enabled"]){
  bad({...base,[key]:!base[key]});const missing={...base};delete missing[key];bad(missing);
}
for(const args of [["x",run,null],[campaign,"x",null],[campaign,run,"x"],[campaign,run,undefined]]){
  assert.throws(()=>V(...args),/Invalid/);assertions++;
}
console.log(assertions+" execution observation contract assertions passed");
