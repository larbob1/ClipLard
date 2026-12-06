import assert from "node:assert/strict";
import {loadContract} from "./contract-loader.mjs";
const {validMetadataRecoveryReference:valid,parseMetadataRecovery:parse,beginMetadataRecovery:begin,settleMetadataRecovery:settle,resetMetadataWrite:reset}=await loadContract(new URL("../src/metadataAuthoringContract.ts",import.meta.url));
const ref={campaign_id:"a".repeat(32),candidate_id:"b".repeat(32),platform:"youtube",mode:"approve",revision:2,sha256:"c".repeat(64),base_sha256:"d".repeat(64)};
const target={revision:2,sha256:ref.sha256,base_sha256:ref.base_sha256,created_at:10,approved_at:12};
const head={...target,revision:3,sha256:"e".repeat(64),created_at:15,approved_at:null};
const obs={schema_version:1,reference:ref,observed_at:20,candidate_state:"rejected",target,head,status:"matching",approval_status:"recorded_approved",read_only:true,recorded_only:true,recorded_payloads_checked:true,metadata_disclosed:false,source_bytes_checked:false,current_eligibility_checked:false,write_attempt_verified:false,absence_proves_failure:false,revision_written:false,approval_written:false,publishing_enabled:false};
assert.equal(valid(ref),true);
assert.equal(valid({...ref,mode:"save"}),true);
for(const bad of [{revision:true},{revision:0},{revision:1001},{platform:["youtube"]},{mode:"open"},{sha256:"x"},{base_sha256:"D".repeat(64)},{metadata:{}}])assert.equal(valid({...ref,...bad}),false);
assert.equal(parse(obs,ref).status,"matching");
assert.equal(parse({...obs,target:{...target,approved_at:null},approval_status:"recorded_unapproved"},ref).approval_status,"recorded_unapproved");
assert.equal(parse({...obs,target:{...target,sha256:head.sha256},status:"conflicting",approval_status:"unknown"},ref).status,"conflicting");
assert.equal(parse({...obs,target:null,status:"absent",approval_status:"unknown"},ref).status,"absent");
assert.equal(parse({...obs,target:null,head:null,status:"absent",approval_status:"unknown"},ref).status,"absent");
for(const bad of [{reference:{...ref,platform:"tiktok"}},{observed_at:11},{candidate_state:["rejected"]},{metadata_disclosed:true},{write_attempt_verified:true},{current_eligibility_checked:true},{source_bytes_checked:true},{absence_proves_failure:true},{publishing_enabled:true},{read_only:false},{recorded_payloads_checked:false},{target:{...target,metadata:{}}},{target:{...target,revision:1}},{target:{...target,approved_at:9}},{head:null},{head:{...head,created_at:11}},{head:{...head,revision:2}},{head:{...head,revision:1}},{status:"conflicting"},{approval_status:"unknown"},{target:null,status:"absent",approval_status:"unknown",head:target},{schema_version:true}])assert.throws(()=>parse({...obs,...bad},ref));
console.log("Historical metadata request, integrity classification and negative-authority assertions passed");

const owner={state:"uncertain",reference:ref},idle={state:"idle"};
const check=begin(owner,idle);
assert.equal(check.state,"checking");
assert.equal(begin(owner,check),null);
const observed=settle(owner,check,check,parse(obs,ref));
assert.equal(observed.result.target.revision,2);
assert.equal(observed.result.head.revision,3);
assert.equal(reset(owner,observed,false),owner);
assert.deepEqual(reset(owner,observed,true),idle);
const failed=settle(owner,check,check,null);
assert.equal(reset(owner,failed,true),owner);
assert.equal(reset(owner,check,true),owner);
assert.equal(reset(owner,idle,true),owner);
assert.equal(reset({...owner},observed,true).state,"uncertain");
assert.equal(settle(owner,{...check},check,parse(obs,ref)).state,"checking");
const mismatch=settle(owner,check,check,{...parse(obs,ref),reference:{...ref,revision:1}});
assert.equal(mismatch.state,"unavailable");
assert.equal(reset(owner,mismatch,true),owner);
for(const input of [{...obs,target:null,status:"absent",approval_status:"unknown"},{...obs,target:{...target,sha256:head.sha256},status:"conflicting",approval_status:"unknown"}]){
  const result=settle(owner,check,check,parse(input,ref));
  assert.equal(result.state,"observed");
  assert.equal(reset(owner,result,false),owner);
  assert.deepEqual(reset(owner,result,true),idle);
}
assert.equal(owner.state,"uncertain");
console.log("Historical metadata session ownership, unavailable inspection block and acknowledgement assertions passed");

// Historical approval must precede creation of a superseding head.
assert.throws(()=>parse({...obs,target:{...target,approved_at:16}},ref));
assert.throws(()=>parse({...obs,target:{...target,base_sha256:head.sha256}},ref));
assert.throws(()=>parse({...obs,head:{...head,revision:1001}},ref));
