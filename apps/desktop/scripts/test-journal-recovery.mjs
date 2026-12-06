import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {loadContract} from "./contract-loader.mjs";
const {parseJournalInventory:inventory,parseJournalReview:review,parseJournalReceipt:receipt,validJournalAcknowledgement:valid}=await loadContract(new URL("../src/journalRecoveryContract.ts",import.meta.url));
const {parseMetadataRecovery:metadata,canonicalMetadataValue:canonical}=await loadContract(new URL("../src/metadataAuthoringContract.ts",import.meta.url));
const {parseTranslationRecovery:subtitle}=await loadContract(new URL("../src/subtitleAuthoringContract.ts",import.meta.url));
const hash=async v=>createHash("sha256").update(v).digest("hex");
const envelope=(mode,result)=>({schema_version:1,mode,read_only:mode!=="acknowledge",result,journal_only:true,revision_written:false,write_attempt_verified:false,write_authorized:false,retry_authorized:false,publishing_enabled:false});
const counts={supported_kinds:["metadata","subtitle","draft","reservation","timeline","caption"],inventory:{metadata:1,subtitle:0,draft:0,reservation:0,timeline:0,caption:0},supported_inventory_checked:true,complete_inventory_checked:false};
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
  for(const bad of [{confirmed:1},{reviewed_at:-1},{now:21},{generation:"x"},{kind:"branding"}])assert.equal(valid({...request,...bad}),false);
  const result={kind,generation:"f".repeat(32),acknowledged:true,write_attempt_verified:false,retry_authorized:false,publishing_enabled:false};
  assert.equal(receipt(envelope("acknowledge",result),request).generation,result.generation);
  for(const bad of [{generation:request.generation},{acknowledged:false},{retry_authorized:true},{kind:"draft"}])assert.throws(()=>receipt(envelope("acknowledge",{...result,...bad}),request));
}
console.log("Six-kind journal inventory, review digest and acknowledgement receipt assertions passed");

const {beginJournalInventory,beginJournalReview,beginJournalAcknowledgement,settleJournalInventory,settleJournalReview,settleJournalAcknowledgement}=await loadContract(new URL("../src/journalRecoveryContract.ts",import.meta.url));
const idle={state:"idle"};
const load=beginJournalInventory(idle);
assert.equal(beginJournalInventory(load),null);
const shown=settleJournalInventory(load,load,{metadata:1,subtitle:0,draft:0,reservation:0,timeline:0,caption:0});
assert.equal(beginJournalReview(shown,"subtitle"),null);
const inspect=beginJournalReview(shown,"metadata");
assert.equal(beginJournalReview(inspect,"metadata"),null);
const owner={kind:"metadata",generation:"a".repeat(32),review_sha256:"b".repeat(64),observation:{observed_at:21}};
const selected=settleJournalReview(inspect,inspect,owner);
assert.equal(selected.state,"reviewed");
assert.equal(beginJournalAcknowledgement(selected,{...owner},true),null);
assert.equal(beginJournalAcknowledgement(selected,owner,false),null);
const ack=beginJournalAcknowledgement(selected,owner,true);
assert.equal(ack.request.reviewed_at,21);
assert.equal(beginJournalAcknowledgement(ack,owner,true),null);
assert.equal(settleJournalReview(ack,inspect,owner),ack);
assert.equal(settleJournalInventory(ack,load,{metadata:0,subtitle:0,draft:0,reservation:0,timeline:0,caption:0}),ack);
assert.deepEqual(settleJournalAcknowledgement(ack,ack,null),{state:"unavailable"});
assert.deepEqual(settleJournalAcknowledgement(ack,ack,{kind:"metadata",generation:"c".repeat(32),acknowledged:true}),idle);
assert.equal(settleJournalAcknowledgement(shown,ack,{kind:"metadata",generation:"c".repeat(32),acknowledged:true}),shown);
assert.deepEqual(settleJournalReview(inspect,inspect,{...owner,kind:"subtitle"}),{state:"unavailable"});
assert.deepEqual(settleJournalInventory(load,load,null),{state:"unavailable"});

const {journalEvidenceRows}=await loadContract(new URL("../src/journalRecoveryContract.ts",import.meta.url));
for(const kind of ["metadata","subtitle"]){
  const ref={campaign_id:"a".repeat(32),...(kind==="metadata"?{candidate_id:"b".repeat(32),platform:"youtube"}:{clip_id:"b".repeat(32),target_language:"es"}),mode:"approve",revision:1,sha256:"c".repeat(64),base_sha256:"d".repeat(64)};
  const target={revision:1,sha256:ref.sha256,base_sha256:ref.base_sha256,created_at:0,approved_at:0};
  const head={revision:2,sha256:"1".repeat(64),base_sha256:"2".repeat(64),created_at:10,approved_at:null};
  const observation={reference:ref,observed_at:21,...(kind==="metadata"?{candidate_state:"rejected"}:{export_state:"failed"}),target,head,status:"matching",approval_status:"recorded_approved"};
  const reviewed={kind,generation:"e".repeat(32),phase:"spent",admitted_at:20,reference_sha256:"3".repeat(64),review_sha256:"4".repeat(64),observation};
  const rows=journalEvidenceRows(reviewed);
  const byLabel=Object.fromEntries(rows.map(row=>[row.label,row.value]));
  assert.equal(Object.keys(byLabel).length,rows.length);
  assert.equal(byLabel["Expected base digest"],ref.base_sha256);
  assert.equal(byLabel["Journal generation"],reviewed.generation);
  assert.equal(byLabel["Journal reference digest"],reviewed.reference_sha256);
  assert.equal(byLabel["Journal review digest"],reviewed.review_sha256);
  assert.equal(byLabel[kind==="metadata"?"Recorded candidate state":"Recorded export state"],kind==="metadata"?"rejected":"failed");
  assert.equal(byLabel["Recorded target approved UTC"],"1970-01-01T00:00:00.000Z");
  assert.equal(byLabel["Recorded latest head approved UTC"],"Not recorded");
  assert.equal(byLabel["Recorded latest head base digest"],head.base_sha256);
  assert.equal(byLabel["Recorded latest head payload digest"],head.sha256);
  const absent=Object.fromEntries(journalEvidenceRows({...reviewed,observation:{...observation,target:null,head:null,status:"absent",approval_status:"unknown"}}).map(row=>[row.label,row.value]));
  assert.equal(absent["Recorded target"],"Not recorded");
  assert.equal(absent["Recorded latest head"],"Not recorded");
  assert.equal(absent["Recorded target approved UTC"],undefined);
  const conflict=Object.fromEntries(journalEvidenceRows({...reviewed,observation:{...observation,target:{...target,base_sha256:"5".repeat(64)},status:"conflicting",approval_status:"unknown"}}).map(row=>[row.label,row.value]));
  assert.equal(conflict["Historical result"],"conflicting");
  assert.equal(conflict["Approval classification"],"unknown");
  assert.equal(conflict["Recorded target base digest"],"5".repeat(64));
}
console.log("Complete recorded journal evidence projection assertions passed");

const {journalWriteAvailable,beginJournalWrite}=await loadContract(new URL("../src/journalRecoveryContract.ts",import.meta.url));
const clearInventory={state:"inventory",inventory:{metadata:0,subtitle:0,draft:0,reservation:0,timeline:0,caption:0}};
for(const unavailable of [{state:"idle"},{state:"unavailable"},{state:"loading",action:"inventory"},{state:"reviewed",inventory:clearInventory.inventory,review:{}},{state:"inventory",inventory:{metadata:0}},{state:"inventory",inventory:{metadata:0,subtitle:2}}]){
  for(const kind of ["metadata","subtitle"]){assert.equal(journalWriteAvailable(unavailable,kind),false);assert.equal(beginJournalWrite(unavailable,null,kind),null);}
}
assert.equal(journalWriteAvailable({state:"inventory",inventory:{metadata:1,subtitle:0,draft:0,reservation:0,timeline:0,caption:0}},"metadata"),false);
assert.equal(journalWriteAvailable({state:"inventory",inventory:{metadata:1,subtitle:0,draft:0,reservation:0,timeline:0,caption:0}},"subtitle"),true);
const claim=beginJournalWrite(clearInventory,null,"metadata");
assert.deepEqual(claim,{kind:"metadata"});
assert.equal(beginJournalWrite(clearInventory,claim,"subtitle"),null);
assert.equal(beginJournalWrite({state:"idle"},null,"metadata"),null);
for(const kind of ["metadata","subtitle","draft","reservation"]){
  assert.equal(journalWriteAvailable(clearInventory,kind),true);
  assert.equal(journalWriteAvailable({state:"inventory",inventory:{...clearInventory.inventory,[kind]:1}},kind),false);
  assert.equal(beginJournalWrite(clearInventory,claim,kind),null);
  assert.deepEqual(beginJournalWrite(clearInventory,null,kind),{kind});
}
assert.equal(journalWriteAvailable(clearInventory,"timeline"),false);
assert.equal(journalWriteAvailable({state:"inventory",inventory:null},"draft"),false);
console.log("Supported journal write barrier assertions passed");

for(const kind of ["timeline","caption"]){
  assert.equal(journalWriteAvailable(clearInventory,kind),false);
  assert.equal(beginJournalWrite(clearInventory,null,kind),null);
}
assert.equal(journalWriteAvailable({state:"inventory",inventory:{metadata:0,subtitle:0,draft:0,reservation:0}},"draft"),false);
