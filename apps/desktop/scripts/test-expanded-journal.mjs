import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {loadContract} from "./contract-loader.mjs";
const {parseExpandedInventory,parseExpandedPairReview,validExpandedAcknowledgement,parseExpandedReceipt,expandedPairEvidenceRows}=await loadContract(new URL("../src/expandedJournalContract.ts",import.meta.url));
const {parseDraftRecovery}=await loadContract(new URL("../src/draftCreateContract.ts",import.meta.url));
const {parseSlotRecovery}=await loadContract(new URL("../src/reservationContract.ts",import.meta.url));
const {canonicalMetadataValue:canonical}=await loadContract(new URL("../src/metadataAuthoringContract.ts",import.meta.url));
const hash=async v=>createHash("sha256").update(v).digest("hex");
const envelope=(mode,result)=>({schema_version:1,mode,read_only:mode!=="acknowledge",result,journal_only:true,revision_written:false,write_attempt_verified:false,write_authorized:false,retry_authorized:false,publishing_enabled:false});
const counts={supported_kinds:["metadata","subtitle","draft","reservation"],inventory:{metadata:0,subtitle:1,draft:1,reservation:0},supported_inventory_checked:true,complete_inventory_checked:false};
assert.deepEqual(parseExpandedInventory(envelope("inventory",counts)),counts.inventory);
for(const bad of [{supported_kinds:["metadata","subtitle"]},{supported_kinds:["metadata","subtitle","reservation","draft"]},{inventory:{metadata:0,subtitle:0}},{inventory:{...counts.inventory,draft:2}},{complete_inventory_checked:true}])
  assert.throws(()=>parseExpandedInventory(envelope("inventory",{...counts,...bad})));
const common={campaign_id:"a".repeat(32),account_id:"b".repeat(32),platform:"youtube",export_provenance_sha256:"e".repeat(64)};
const draft={...common,clip_id:"c".repeat(32),metadata_sha256:"d".repeat(64)};
const reservation={...common,draft_id:"c".repeat(32),draft_sha256:"d".repeat(64),scheduled_at:600,timezone:"UTC",spacing_seconds:60};
const parsers={draft:v=>parseDraftRecovery(v,v.reference),reservation:v=>parseSlotRecovery(v,v.reference)};
const flags={read_only:true,simulated:true,absence_proves_failure:false,media_integrity_checked:false,local_eligibility_checked:false,account_readiness_checked:false,publication_permission_verified:false,publishing_enabled:false};
for(const [kind,reference] of [["draft",draft],["reservation",reservation]]){
  const operationFlags=kind==="draft"?{payload_integrity_checked:false,creation_attempt_verified:false,draft_written:false}:{draft_payload_integrity_checked:true,reservation_attempt_verified:false,attempt_history_checked:false,reservation_written:false,dispatch_performed:false,published:false};
  const observation={schema_version:1,reference,state:"absent",record:null,observed_at:21,...flags,...operationFlags};
  const body={schema_version:1,kind,generation:"f".repeat(32),phase:"spent",admitted_at:20,reference_sha256:await hash(canonical(reference)),observation};
  const review=async b=>parseExpandedPairReview(envelope("review",{...b,review_sha256:await hash(canonical(b))}),kind,parsers,hash);
  assert.equal((await review(body)).observation.state,"absent");
  for(const bad of [{observed_at:19},{observed_at:true},{write_authorized:true},{publishing_enabled:true},{state:"matching"},{reference:{...reference,private:"fixture"}}])
    await assert.rejects(()=>review({...body,observation:{...observation,...bad}}));
  await assert.rejects(()=>review({...body,reference_sha256:"0".repeat(64)}));
  await assert.rejects(()=>parseExpandedPairReview(envelope("review",{...body,review_sha256:"0".repeat(64)}),kind,parsers,hash));
  const matching=kind==="draft"?{...observation,state:"matching",payload_integrity_checked:true,record:{id:"1".repeat(32),platform:"youtube",payload_sha256:reference.metadata_sha256,export_provenance_sha256:reference.export_provenance_sha256,created_at:20}}:{...observation,state:"matching",record:{draft_sha256:reference.draft_sha256,export_provenance_sha256:reference.export_provenance_sha256,platform:"youtube",slot:{draft_id:reference.draft_id,campaign_id:reference.campaign_id,account_id:reference.account_id,scheduled_at:600,timezone:"UTC",local_time:"1970-01-01T00:10:00+00:00",spacing_seconds:60,created_at:20,simulated:true,published:false,publishing_enabled:false}}};
  const verified=await review({...body,observation:matching});
  assert.equal(verified.observation.state,"matching");
  const rows=expandedPairEvidenceRows(verified);
  const shown=Object.fromEntries(rows.map(row=>[row.label,row.value]));
  assert.equal(Object.keys(shown).length,rows.length);
  assert.equal(shown["Expected export provenance digest"],reference.export_provenance_sha256);
  assert.equal(shown["Recorded export provenance digest"],reference.export_provenance_sha256);
  assert.equal(shown["Journal review digest"],verified.review_sha256);
  assert.equal(shown["Recorded created UTC"],"1970-01-01T00:00:20.000Z");
  assert.equal(shown["Historical result"],"matching");
  const absent=Object.fromEntries(expandedPairEvidenceRows(await review(body)).map(row=>[row.label,row.value]));
  assert.equal(absent["Recorded result"],"Not recorded");
  assert.equal(absent["Recorded created UTC"],undefined);
  const conflict=structuredClone(matching);
  conflict.state="conflicting";
  conflict.record.export_provenance_sha256="9".repeat(64);
  if(kind==="draft"){
    assert.equal(shown["Export"],reference.clip_id);
    assert.equal(shown["Expected metadata digest"],reference.metadata_sha256);
    assert.equal(shown["Recorded payload digest"],reference.metadata_sha256);
  }else{
    assert.equal(shown["Draft"],reference.draft_id);
    assert.equal(shown["Expected scheduled UTC"],"1970-01-01T00:10:00.000Z");
    assert.equal(shown["Recorded local time"],matching.record.slot.local_time);
    assert.equal(shown["Recorded spacing (seconds)"],"60");
    conflict.record.slot.spacing_seconds=120;
  }
  const changed=Object.fromEntries(expandedPairEvidenceRows(await review({...body,observation:conflict})).map(row=>[row.label,row.value]));
  assert.equal(changed["Historical result"],"conflicting");
  assert.equal(changed["Recorded export provenance digest"],"9".repeat(64));
  if(kind==="reservation")assert.equal(changed["Recorded spacing (seconds)"],"120");
  const future=structuredClone(matching);
  if(kind==="draft")future.record.created_at=22;else future.record.slot.created_at=22;
  await assert.rejects(()=>review({...body,observation:future}));
  const request={mode:"acknowledge",kind,generation:body.generation,reviewed_at:21,review_sha256:await hash(canonical(body)),confirmed:true};
  assert.equal(validExpandedAcknowledgement(request),true);
  assert.equal(validExpandedAcknowledgement({...request,confirmed:1}),false);
  const receipt={kind,generation:"2".repeat(32),acknowledged:true,write_attempt_verified:false,retry_authorized:false,publishing_enabled:false};
  assert.equal(parseExpandedReceipt(envelope("acknowledge",receipt),request).generation,receipt.generation);
  for(const bad of [{generation:request.generation},{retry_authorized:true},{kind:"metadata"}])assert.throws(()=>parseExpandedReceipt(envelope("acknowledge",{...receipt,...bad}),request));
}
console.log("Expanded journal inventory, pair evidence and acknowledgement contracts passed");
