import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {readFileSync} from "node:fs";
import {loadContract} from "./contract-loader.mjs";
const {validLearningInventoryRequest:valid,parseLearningInventory:parse,visibleLearningInventory:visible,learningPageNavigation:nav}=await loadContract(new URL("../src/learningInventoryContract.ts",import.meta.url));
const cid="a".repeat(32),sha="b".repeat(64),emptyHash=createHash("sha256").update("{}").digest("hex"),req={campaign_id:cid,page:0};
const first={revision:1,semantic:45,heuristic:55,action:"apply",created_at:10,evidence_sha256:sha};
const second={revision:2,semantic:40,heuristic:60,action:"reset",created_at:11,evidence_sha256:emptyHash};
const raw={schema_version:1,selection:req,observed_at:20,revision:2,semantic:40,heuristic:60,default_semantic:40,page_size:25,page_limit:39,total:2,items:[second,first],simulated:true,read_only:true,recorded_history_checked:true,evidence_payloads_disclosed:false,proposal_executed:false,revision_written:false,automatic_apply:false,production_enabled:false,platform_contacted:false,publishing_enabled:false};
assert.equal(valid(req),true);
for(const bad of [{page:true},{page:-1},{page:40},{campaign_id:cid.toUpperCase()},{extra:1}])assert.equal(valid({...req,...bad}),false);
const parsed=parse(raw,req);
assert.deepEqual(parsed.items,[second,first]);
assert.equal(visible(parsed,req,true),parsed);
assert.equal(visible(parsed,{...req,page:1},true),null);
assert.equal(visible(parsed,{...req,campaign_id:"c".repeat(32)},true),null);
assert.equal(visible(parsed,req,false),null);
assert.deepEqual(nav(parsed),{previous:false,next:false});
assert.deepEqual(nav(null),{previous:false,next:false});
const empty=parse({...raw,revision:0,total:0,items:[]},req);
assert.equal(empty.semantic,40);
const page1={...req,page:1};
assert.deepEqual(nav(parse({...raw,selection:page1,items:[]},page1)),{previous:true,next:false});
const records=Array.from({length:25},(_,i)=>({...second,revision:27-i}));
assert.deepEqual(nav(parse({...raw,total:27,revision:27,items:records},req)),{previous:false,next:true});
assert.deepEqual(nav(parse({...raw,total:27,revision:27,selection:page1,items:[second,first]},page1)),{previous:true,next:false});
for(const bad of [{selection:{...req,page:1}},{revision:3},{total:3},{semantic:45,heuristic:55},{heuristic:61},{default_semantic:45},{items:[first,second]},{items:[second]},{items:[{...second,evidence_sha256:sha},first]},{items:[second,{...first,semantic:50,heuristic:50}]},{items:[second,{...first,created_at:12}]},{items:[second,{...first,revision:2}]},{items:[second,{...first,evidence:{}}]},{production_enabled:true},{automatic_apply:true},{proposal_executed:true},{recorded_history_checked:false},{evidence_payloads_disclosed:true},{extra:true}])assert.throws(()=>parse({...raw,...bad},req));
const adjacent={...raw,semantic:50,heuristic:50,items:[{...first,revision:2,semantic:50,heuristic:50,created_at:11},first]};
assert.equal(parse(adjacent,req).semantic,50);
assert.throws(()=>parse({...adjacent,semantic:55,heuristic:45,items:[{...adjacent.items[0],semantic:55,heuristic:45},first]},req));
console.log("Synthetic learning inventory scope, weights, ordered history and read-only flags assertions passed");

const {LEARNING_FIXTURES:fixtures,validLearningProposalRequest:validProposal,canonicalLearningValue:canonical,learningFixturePartitions:partitions,evaluateLearningFixture:evaluate,expectedLearningEvidence:evidenceFor,canonicalLearningProposal:proposalCanonical,verifyLearningProposal:verifyProposal,learningProposalSelection:selectProposal,matchesLearningProposal:matchesProposal}=await loadContract(new URL("../src/learningInventoryContract.ts",import.meta.url));
const hash=s=>createHash("sha256").update(s).digest("hex");
const cases=[
 ["review_proposal",45,230400000,193600000,230400000,193600000],
 ["review_proposal",35,102400000,78400000,102400000,78400000],
 ["no_training_gain",35,160000000,160000000,null,null],
 ["holdout_rejected",45,230400000,193600000,102400000,129600000],
 ["insufficient_samples",null,null,null,null,null]
];
for(const [i,id] of fixtures.entries()){
  const [kind,candidate,t0,t1,h0,h1]=cases[i];
  const p=evaluate(id,40);
  assert.equal(p.status,kind);assert.equal(p.evaluated_semantic,candidate);
  assert.deepEqual(p.training_loss,t0===null?null:{baseline_sum:t0,candidate_sum:t1});
  assert.deepEqual(p.holdout_loss,h0===null?null:{baseline_sum:h0,candidate_sum:h1});
  assert.equal(p.proposed_semantic,kind==="review_proposal"?candidate:null);
  const groups=partitions(id);
  assert.equal(new Set([...groups.training,...groups.holdout].map(x=>x.source_group)).size,groups.training.length+groups.holdout.length);
}
assert.equal(evaluate("semantic_gain_v1",100).status,"no_training_gain");
assert.equal(evaluate("heuristic_gain_v1",0).status,"no_training_gain");
const selection=selectProposal(parsed,"semantic_gain_v1");
assert.equal(validProposal(selection),true);
assert.equal(selectProposal(null,"semantic_gain_v1"),null);
for(const bad of [{expected_revision:true},{expected_revision:1001},{expected_semantic:41},{fixture_id:"unknown"},{extra:1},{campaign_id:"bad"}])assert.equal(validProposal({...selection,...bad}),false);
async function observation(r){
  const evidence=await evidenceFor(r,hash);
  return {schema_version:1,selection:r,observed_at:21,revision:r.expected_revision,semantic:r.expected_semantic,heuristic:100-r.expected_semantic,default_semantic:40,evidence,evidence_sha256:hash(canonical(evidence)),proposal_sha256:hash(proposalCanonical(r,evidence)),can_review_apply:r.expected_revision<1000&&evidence.report.status==="review_proposal",simulated:true,read_only:true,recorded_history_checked:true,fixture_generated:true,fixture_rows_disclosed:false,revision_written:false,automatic_apply:false,production_enabled:false,model_training_performed:false,live_metrics_used:false,platform_contacted:false,publishing_enabled:false};
}
for(let base=0;base<=100;base+=5)for(const fixture_id of fixtures){
  const r={...selection,expected_semantic:base,fixture_id};
  const v=await observation(r),verified=await verifyProposal(v,r,hash);
  assert.deepEqual(verified.evidence.report,evaluate(fixture_id,base));
  assert.equal(verified.can_review_apply,verified.evidence.report.status==="review_proposal");
  if(verified.can_review_apply)assert.equal(Math.abs(verified.evidence.report.proposed_semantic-base),5);
}
const full={...selection,expected_revision:1000};
assert.equal((await verifyProposal(await observation(full),full,hash)).can_review_apply,false);
const good=await observation(selection),verified=await verifyProposal(good,selection,hash);
assert.equal(matchesProposal(verified,parsed,selection.fixture_id),true);
assert.equal(matchesProposal(verified,parsed,"flat_scores_v1"),false);
assert.equal(matchesProposal(verified,{...parsed,observed_at:22},selection.fixture_id),false);
assert.equal(matchesProposal(verified,{...parsed,revision:3},selection.fixture_id),false);
for(const bad of [{evidence_sha256:sha},{proposal_sha256:sha},{selection:{...selection,expected_revision:3}},{can_review_apply:false},{production_enabled:true},{live_metrics_used:true},{fixture_rows_disclosed:true},{model_training_performed:true},{automatic_apply:true},{extra:1}])await assert.rejects(()=>verifyProposal({...good,...bad},selection,hash));
const forgedEvidence={...good.evidence,report:{...good.evidence.report,proposed_semantic:50}};
await assert.rejects(()=>verifyProposal({...good,evidence:forgedEvidence,evidence_sha256:hash(canonical(forgedEvidence)),proposal_sha256:hash(proposalCanonical(selection,forgedEvidence))},selection,hash));
console.log("Synthetic fixture evaluation, all 105 baseline/scenario combinations, canonical digests and forged proposal rejection assertions passed");

const {visibleLearningProposal:visibleProposal,learningProposalReviewStatus:reviewStatus}=await loadContract(new URL("../src/learningInventoryContract.ts",import.meta.url));
assert.equal(visibleProposal(verified,parsed,selection.fixture_id,true),verified);
assert.equal(visibleProposal(verified,parsed,selection.fixture_id,false),null);
assert.equal(visibleProposal(verified,null,selection.fixture_id,true),null);
assert.equal(visibleProposal(null,parsed,selection.fixture_id,true),null);
assert.equal(visibleProposal(verified,parsed,"flat_scores_v1",true),null);
assert.equal(visibleProposal(verified,{...parsed,revision:3},selection.fixture_id,true),null);
assert.equal(visibleProposal(verified,{...parsed,selection:{...parsed.selection,campaign_id:"d".repeat(32)}},selection.fixture_id,true),null);
assert.equal(visibleProposal(verified,{...parsed,observed_at:22},selection.fixture_id,true),null);
assert.match(reviewStatus(verified),/Eligible for separate review/);
const fullProposal=await verifyProposal(await observation(full),full,hash);
assert.match(reviewStatus(fullProposal),/revision capacity is exhausted/);
for(const fixture_id of ["flat_scores_v1","holdout_conflict_v1","insufficient_samples_v1"]){
  const r={...selection,fixture_id},p=await verifyProposal(await observation(r),r,hash);
  assert.match(reviewStatus(p),/^Rejected:/);
  assert.equal(p.evidence.report.proposed_semantic,null);
}
console.log("Synthetic proposal review visibility, rejection labels and revision capacity assertions passed");

const {validLearningChangeRequest:validChange,expectedLearningChangePlan:changePlan,verifyLearningChange:verifyChange,learningResetSelection:selectReset,matchesLearningChangeBaseline:matchesBaseline,learningConfirmedApply:confirmApply,learningConfirmedReset:confirmReset}=await loadContract(new URL("../src/learningInventoryContract.ts",import.meta.url));
const applyRequest=confirmApply(verified,parsed,selection.fixture_id,true);
assert.equal(validChange(applyRequest),true);
assert.equal(confirmApply(verified,parsed,selection.fixture_id,false),null);
assert.equal(confirmApply(verified,parsed,"flat_scores_v1",true),null);
assert.equal(confirmApply(fullProposal,parsed,selection.fixture_id,true),null);
const rejectedSelection={...selection,fixture_id:"holdout_conflict_v1"};
assert.equal(confirmApply(await verifyProposal(await observation(rejectedSelection),rejectedSelection,hash),parsed,rejectedSelection.fixture_id,true),null);
for(const bad of [{confirmed:false},{expected_revision:1000},{expected_semantic:41},{fixture_id:"unknown"},{extra:1},{mode:"reset"}])assert.equal(validChange({...applyRequest,...bad}),false);
const applyPlan=await changePlan(applyRequest,hash);
assert.equal(applyPlan.next_semantic,45);
assert.equal(applyPlan.next_revision,3);
const appliedHead={revision:3,semantic:45,heuristic:55,action:"apply",created_at:22,evidence_sha256:applyRequest.evidence_sha256};
const changeRaw={schema_version:1,selection:applyRequest,observed_at:22,previous_head:second,head:appliedHead,plan:applyPlan,simulated:true,read_only:false,recorded_history_checked:true,revision_written:true,automatic_apply:false,production_enabled:false,model_training_performed:false,live_metrics_used:false,platform_contacted:false,publishing_enabled:false};
const applied=await verifyChange(changeRaw,applyRequest,hash);
assert.deepEqual(applied.head,appliedHead);
assert.equal(matchesBaseline(applied,parsed),true);
assert.equal(matchesBaseline(applied,{...parsed,observed_at:23}),false);
assert.equal(matchesBaseline(applied,{...parsed,items:[{...second,created_at:12},first]}),false);
for(const bad of [{proposal_sha256:sha},{evidence_sha256:sha},{fixture_id:"heuristic_gain_v1"}])await assert.rejects(()=>changePlan({...applyRequest,...bad},hash));
for(const bad of [{plan:{...applyPlan,next_semantic:50}},{head:{...appliedHead,created_at:21}},{head:{...appliedHead,evidence_sha256:sha}},{head:null},{previous_head:null},{revision_written:false},{read_only:true},{production_enabled:true},{selection:{...applyRequest,confirmed:false}},{extra:1}])await assert.rejects(()=>verifyChange({...changeRaw,...bad},applyRequest,hash));
const resetPreparation=selectReset(parsed);
assert.equal(validChange(resetPreparation),true);
assert.equal(selectReset(null),null);
assert.equal(selectReset({...parsed,revision:1000}),null);
const resetPlan=await changePlan(resetPreparation,hash);
assert.equal(resetPlan.next_semantic,40);
assert.equal(resetPlan.evidence_sha256,emptyHash);
const resetRaw={...changeRaw,selection:resetPreparation,head:second,plan:resetPlan,read_only:true,revision_written:false};
const preparedReset=await verifyChange(resetRaw,resetPreparation,hash);
assert.equal(confirmReset(preparedReset,parsed,false),null);
assert.equal(confirmReset(preparedReset,{...parsed,revision:3},true),null);
const resetRequest=confirmReset(preparedReset,parsed,true);
assert.equal(validChange(resetRequest),true);
assert.deepEqual(await changePlan(resetRequest,hash),resetPlan);
await assert.rejects(()=>changePlan({...resetRequest,plan_sha256:sha},hash));
const resetHead={revision:3,semantic:40,heuristic:60,action:"reset",created_at:23,evidence_sha256:emptyHash};
assert.deepEqual((await verifyChange({...resetRaw,selection:resetRequest,observed_at:23,head:resetHead,read_only:false,revision_written:true},resetRequest,hash)).head,resetHead);
await assert.rejects(()=>verifyChange({...resetRaw,head:{...second,created_at:12}},resetPreparation,hash));
console.log("Confirmed synthetic learning apply/reset plan reconstruction, baseline and receipt verification assertions passed");

const {beginLearningWrite:beginWrite,settleLearningWrite:settleWrite,dismissLearningWrite:dismissWrite}=await loadContract(new URL("../src/learningInventoryContract.ts",import.meta.url));
const idleWrite={state:"idle"},applyReview={mode:"apply",proposal:verified},resetReview={mode:"reset",prepared:preparedReset};
const pendingWrite=beginWrite(idleWrite,applyRequest,applyReview,parsed);
assert.equal(pendingWrite.state,"pending");
assert.equal(pendingWrite.reference.revision,3);
assert.deepEqual(pendingWrite.reference.previous_head,second);
assert.equal(beginWrite(pendingWrite,applyRequest,applyReview,parsed),null);
assert.equal(beginWrite(idleWrite,applyRequest,resetReview,parsed),null);
assert.equal(beginWrite(idleWrite,applyRequest,applyReview,{...parsed,selection:page1}),null);
assert.equal(beginWrite(idleWrite,applyRequest,applyReview,{...parsed,items:[]}),null);
assert.equal(beginWrite(idleWrite,{...applyRequest,confirmed:false},applyReview,parsed),null);
const verifiedWrite=settleWrite(pendingWrite,pendingWrite,applied,applyRequest,parsed);
assert.equal(verifiedWrite.state,"verified");
assert.equal(dismissWrite(verifiedWrite,false),verifiedWrite);
assert.deepEqual(dismissWrite(verifiedWrite,true),idleWrite);
const uncertainWrite=settleWrite(pendingWrite,pendingWrite,null,applyRequest,parsed);
assert.equal(uncertainWrite.state,"uncertain");
assert.equal(dismissWrite(uncertainWrite,true),uncertainWrite);
assert.equal(beginWrite(uncertainWrite,resetRequest,resetReview,parsed),null);
assert.equal(settleWrite(idleWrite,pendingWrite,applied,applyRequest,parsed),idleWrite);
for(const bad of [{observed_at:20},{previous_head:{...second,created_at:12}},{head:{...appliedHead,evidence_sha256:sha}},{plan:{...applyPlan,proposal_sha256:sha}},{revision_written:false}])assert.equal(settleWrite(pendingWrite,pendingWrite,{...applied,...bad},applyRequest,parsed).state,"uncertain");
const pendingReset=beginWrite(idleWrite,resetRequest,resetReview,parsed);
assert.equal(pendingReset.state,"pending");
assert.equal(pendingReset.reference.semantic,40);
const resetReceipt=await verifyChange({...resetRaw,selection:resetRequest,observed_at:23,head:resetHead,read_only:false,revision_written:true},resetRequest,hash);
assert.equal(settleWrite(pendingReset,pendingReset,resetReceipt,resetRequest,parsed).state,"verified");
console.log("App-owned synthetic preference write guard, exact baseline and receipt acknowledgement assertions passed");

const {validLearningRecoveryReference:validRecovery,parseLearningRecovery:parseRecovery,beginLearningRecovery:beginRecovery,settleLearningRecovery:settleRecovery,acknowledgeLearningRecovery:ackRecovery}=await loadContract(new URL("../src/learningInventoryContract.ts",import.meta.url));
const recoveryRef=uncertainWrite.reference;
assert.equal(validRecovery(recoveryRef),true);
assert.equal(validRecovery(pendingReset.reference),true);
for(const bad of [{revision:0},{revision:1001},{semantic:50},{reviewed_at:9},{previous_head:null},{extra:true},{review_sha256:"bad"}])assert.equal(validRecovery({...recoveryRef,...bad}),false);
const recoveryRaw={schema_version:1,reference:recoveryRef,observed_at:30,target:appliedHead,previous:second,head:appliedHead,previous_matches:true,status:"matching",simulated:true,read_only:true,recorded_history_checked:true,evidence_payloads_disclosed:false,review_digest_persisted:false,write_attempt_verified:false,absence_proves_failure:false,revision_written:false,automatic_apply:false,production_enabled:false,model_training_performed:false,live_metrics_used:false,platform_contacted:false,publishing_enabled:false};
const recoveryObservation=parseRecovery(recoveryRaw,recoveryRef);
assert.equal(recoveryObservation.status,"matching");
assert.equal(parseRecovery({...recoveryRaw,head:{...resetHead,revision:4}},recoveryRef).status,"matching");
assert.equal(parseRecovery({...recoveryRaw,target:null,head:second,status:"absent"},recoveryRef).status,"absent");
assert.equal(parseRecovery({...recoveryRaw,target:resetHead,head:resetHead,status:"conflicting"},recoveryRef).status,"conflicting");
for(const bad of [{status:"absent"},{target:null},{previous:null},{previous_matches:false},{head:second},{observed_at:20},{head:{...appliedHead,created_at:23}},{write_attempt_verified:true},{review_digest_persisted:true},{absence_proves_failure:true},{revision_written:true},{reference:{...recoveryRef,review_sha256:sha}},{extra:1}])assert.throws(()=>parseRecovery({...recoveryRaw,...bad},recoveryRef));
const checkingRecovery=beginRecovery(uncertainWrite,{state:"idle"});
assert.equal(checkingRecovery.state,"checking");
assert.equal(beginRecovery(uncertainWrite,checkingRecovery),null);
assert.equal(beginRecovery(verifiedWrite,{state:"idle"}),null);
const observedRecovery=settleRecovery(uncertainWrite,checkingRecovery,checkingRecovery,recoveryObservation);
assert.equal(observedRecovery.state,"observed");
assert.equal(uncertainWrite.state,"uncertain");
assert.equal(ackRecovery(uncertainWrite,observedRecovery,false),uncertainWrite);
assert.deepEqual(ackRecovery(uncertainWrite,observedRecovery,true),idleWrite);
assert.equal(ackRecovery(uncertainWrite,checkingRecovery,true),uncertainWrite);
const unavailableRecovery=settleRecovery(uncertainWrite,checkingRecovery,checkingRecovery,null);
assert.equal(unavailableRecovery.state,"unavailable");
assert.equal(ackRecovery(uncertainWrite,unavailableRecovery,true),uncertainWrite);
assert.equal(settleRecovery(idleWrite,checkingRecovery,checkingRecovery,recoveryObservation),checkingRecovery);
assert.equal(ackRecovery({...uncertainWrite},observedRecovery,true).state,"uncertain");
console.log("Historical synthetic learning recovery classification, stale owner and acknowledgement assertions passed");

const golden=JSON.parse(readFileSync(new URL("../../../tests/fixtures/learning_parity_v1.json",import.meta.url),"utf8"));
assert.equal(golden.schema_version,1);
assert.deepEqual(golden.baselines,Array.from({length:21},(_,i)=>i*5));
assert.deepEqual(golden.proposal_revisions,[999,1000]);
assert.equal(golden.reset_revision,999);
assert.deepEqual(Object.keys(golden.scenario_sha256).sort(),[...fixtures].sort());
for(const fixture_id of fixtures){
  const records=[];
  for(const baseline of golden.baselines)for(const revision of golden.proposal_revisions){
    const r={campaign_id:golden.campaign_id,expected_revision:revision,expected_semantic:baseline,fixture_id};
    const p=await verifyProposal(await observation(r),r,hash);
    records.push({baseline,revision,evidence:p.evidence,evidence_sha256:p.evidence_sha256,
      proposal_sha256:p.proposal_sha256,can_review_apply:p.can_review_apply});
  }
  assert.equal(records.length,42);
  assert.equal(hash(canonical(records)),golden.scenario_sha256[fixture_id],fixture_id+" cross-language golden fingerprint");
}
const goldenResetPlans=[];
for(const base of golden.baselines){
  const r={mode:"prepare_reset",campaign_id:golden.campaign_id,expected_revision:golden.reset_revision,expected_semantic:base};
  goldenResetPlans.push(await changePlan(r,hash));
  await assert.rejects(()=>changePlan({...r,expected_revision:1000},hash));
}
assert.equal(hash(canonical(goldenResetPlans)),golden.reset_sha256,"cross-language reset golden fingerprint");
console.log("Shared Python-generated golden fingerprints: 210 proposal records, 21 reset plans");

assert.equal(ackRecovery(uncertainWrite,{...observedRecovery,observation:{...observedRecovery.observation,reference:{...observedRecovery.observation.reference,revision:0}}},true),uncertainWrite);
assert.equal(ackRecovery(uncertainWrite,{...observedRecovery,observation:{...observedRecovery.observation,reference:null}},true),uncertainWrite);

assert.equal(ackRecovery(uncertainWrite,{...observedRecovery,observation:{...recoveryObservation,observed_at:0}},true),uncertainWrite);
