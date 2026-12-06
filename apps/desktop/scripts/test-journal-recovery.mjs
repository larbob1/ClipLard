import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {loadContract} from "./contract-loader.mjs";
const {parseJournalInventory:inventory,parseJournalReview:review,parseJournalReceipt:receipt,validJournalAcknowledgement:valid}=await loadContract(new URL("../src/journalRecoveryContract.ts",import.meta.url));
const {parseMetadataRecovery:metadata,canonicalMetadataValue:canonical}=await loadContract(new URL("../src/metadataAuthoringContract.ts",import.meta.url));
const {parseTranslationRecovery:subtitle}=await loadContract(new URL("../src/subtitleAuthoringContract.ts",import.meta.url));
const hash=async v=>createHash("sha256").update(v).digest("hex");
const envelope=(mode,result)=>({schema_version:1,mode,read_only:mode!=="acknowledge",result,journal_only:true,revision_written:false,write_attempt_verified:false,write_authorized:false,retry_authorized:false,publishing_enabled:false});
const counts={supported_kinds:["metadata","subtitle"],inventory:{metadata:1,subtitle:0},supported_inventory_checked:true,complete_inventory_checked:false};
assert.deepEqual(inventory(envelope("inventory",counts)),counts.inventory);
for(const bad of [{complete_inventory_checked:true},{supported_kinds:["metadata","metadata"]},{inventory:{metadata:0}},{inventory:{metadata:true,subtitle:0}},{inventory:{metadata:0,subtitle:2}}])assert.throws(()=>inventory(envelope("inventory",{...counts,...bad})));
for(const flag of ["write_authorized","retry_authorized","publishing_enabled","revision_written","write_attempt_verified"])assert.throws(()=>inventory({...envelope("inventory",counts),[flag]:true}));
for(const kind of ["metadata","subtitle"]){
  const ref={campaign_id:"a".repeat(32),...(kind==="metadata"?{candidate_id:"b".repeat(32),platform:"youtube"}:{clip_id:"b".repeat(32),target_language:"es"}),mode:"save",revision:1,sha256:"c".repeat(64),base_sha256:"d".repeat(64)};
  const observation={schema_version:1,reference:ref,observed_at:21,...(kind==="metadata"?{candidate_state:"approved",metadata_disclosed:false}:{export_state:"exported",texts_disclosed:false,export_bytes_checked:false,cue_alignment_checked:false}),target:null,head:null,status:"absent",approval_status:"unknown",read_only:true,recorded_only:true,recorded_payloads_checked:true,source_bytes_checked:false,current_eligibility_checked:false,write_attempt_verified:false,absence_proves_failure:false,revision_written:false,approval_written:false,publishing_enabled:false};
  const body={schema_version:1,kind,generation:"e".repeat(32),phase:"spent",admitted_at:20,reference_sha256:await hash(canonical(ref)),observation};
  const record={...body,review_sha256:await hash(canonical(body))};
  const parse=v=>(kind==="metadata"?metadata:subtitle)(v,v.reference);
  assert.equal((await review(envelope("review",record),kind,parse,hash)).observation.status,"absent");
  for(const bad of [{phase:"idle"},{admitted_at:22},{reference_sha256:"0".repeat(64)},{review_sha256:"0".repeat(64)},{kind:kind==="metadata"?"subtitle":"metadata"},{observation:{...observation,status:"matching"}},{observation:{...observation,observed_at:22}}])await assert.rejects(()=>review(envelope("review",{...record,...bad}),kind,parse,hash));
  const request={mode:"acknowledge",kind,generation:body.generation,reviewed_at:21,review_sha256:record.review_sha256,confirmed:true};
  assert.equal(valid(request),true);
  for(const bad of [{confirmed:1},{reviewed_at:-1},{now:21},{generation:"x"},{kind:"draft"}])assert.equal(valid({...request,...bad}),false);
  const result={kind,generation:"f".repeat(32),acknowledged:true,write_attempt_verified:false,retry_authorized:false,publishing_enabled:false};
  assert.equal(receipt(envelope("acknowledge",result),request).generation,result.generation);
  for(const bad of [{generation:request.generation},{acknowledged:false},{retry_authorized:true},{kind:"draft"}])assert.throws(()=>receipt(envelope("acknowledge",{...result,...bad}),request));
}
console.log("Two-kind journal inventory, review digest and acknowledgement receipt assertions passed");
