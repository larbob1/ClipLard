import assert from "node:assert/strict";
import {createHash,webcrypto} from "node:crypto";
import {loadContract} from "./contract-loader.mjs";
const {parseLongHighlightReview:P,parseLongProposalPreflight:Q,parseLongClipLineage:L,parseAdvisoryLineageSave:S,parseAdvisoryLineageHistory:H,parseAdvisoryLineageLookup:K,matchAdvisoryLineageItem:M,parseAdvisoryCaptionCompatibility:C,parseAdvisoryDraftPrepared:DP,parseAdvisoryDraftSave:DS,parseAdvisoryDraftHistory:DH,parseAdvisoryDraftLookup:DL,parseAdvisoryDraftReplay:DR,canonicalAdvisoryEditRecipe:CE,parseAdvisoryCaptionTextPage:TP,verifyAdvisoryCaptionTextPage:TV,serializeAdvisoryCaptionCorrections:TC,validAdvisoryCaptionReplacementText:TT,updateAdvisoryCaptionPatch:UP,verifyAdvisoryCaptionRevisionPrepared:RP,parseAdvisoryCaptionRevisionSave:RS,parseAdvisoryCaptionRevisionHistory:RH,parseAdvisoryCaptionRevisionLookup:RL,verifyAdvisoryCaptionRevisionRecovery:RR,verifyAdvisoryCaptionRemovalPreview:MP,parseAdvisoryCaptionRemovalResult:MR,parseAdvisoryCaptionRemovalReceipt:ML,verifyAdvisoryConversionReview:CV}=await loadContract(new URL("../src/longHighlightContract.ts",import.meta.url));
const campaign="a".repeat(32),run="b".repeat(32),digest="c".repeat(64);
const settings={min_ms:1000,target_ms:1000,max_ms:2000,limit:5};
const first={start_ms:600000,end_ms:601000,score:100,speech_coverage:1,keyword_matches:0,sentence_ending:true,proposal_sha256:"d".repeat(64)};
const second={...first,start_ms:601000,end_ms:602000,score:90,sentence_ending:false,proposal_sha256:"e".repeat(64)};
const base={schema_version:1,run_id:run,campaign_id:campaign,journal_sha256:"f".repeat(64),review_sha256:digest,attempt_evidence_sha256:"1".repeat(64),all_completed_windows_have_evidence:false,expected_review_matched:false,audio_ms:602000,simulated:true,method:"heuristic-v1",context_segments_discarded:0,overlapping_segments_discarded:0,candidates:[first,second],proposal_ids_are_advisory:true,candidate_creation_authorized:false,runtime_verified:false,publishing_enabled:false};
let assertions=0;
const ok=(v,s=settings,d=null)=>{assert.deepEqual(P(v,campaign,run,s,d),v);assertions++;};
const bad=(v,s=settings,d=null)=>{assert.throws(()=>P(v,campaign,run,s,d),/Invalid/);assertions++;};
ok(base);ok({...base,candidates:[]});ok({...base,simulated:false,all_completed_windows_have_evidence:true});
ok({...base,expected_review_matched:true},settings,digest);
ok({...base,candidates:[{...first,score:70,speech_coverage:0.5}]});
ok({...base,candidates:[{...first,score:70,speech_coverage:0.5083,sentence_ending:true}]});
for(const patch of [{schema_version:2},{run_id:campaign},{campaign_id:run},{journal_sha256:"bad"},{review_sha256:"bad"},{attempt_evidence_sha256:"bad"},{simulated:1},{all_completed_windows_have_evidence:true},{expected_review_matched:true},{audio_ms:600000},{audio_ms:7200001},{method:"semantic"},{context_segments_discarded:-1},{context_segments_discarded:60000,overlapping_segments_discarded:50000},{candidates:null},{proposal_ids_are_advisory:false},{candidate_creation_authorized:true},{runtime_verified:true},{publishing_enabled:true},{transcript:"private"}])bad({...base,...patch});
for(const patch of [{start_ms:-1},{end_ms:600999},{end_ms:602001},{score:101},{score:99},{speech_coverage:NaN},{speech_coverage:1.1},{keyword_matches:1},{sentence_ending:1},{proposal_sha256:"d".repeat(63)+"\n"},{text:"private"}])bad({...base,candidates:[{...first,...patch}]});
bad({...base,candidates:[second,first]});bad({...base,candidates:[first,{...second,proposal_sha256:first.proposal_sha256}]});
bad({...base,candidates:[first,{...second,start_ms:600500,end_ms:601500}]});
bad(base,{...settings,limit:1});bad(base,{...settings,keywords:["private"]});bad(base,{...settings,target_ms:999});bad(base,settings,digest);bad({...base,expected_review_matched:true},settings,"9".repeat(64));
console.log(assertions+" long highlight contract assertions passed");

const review=P(base,campaign,run,settings,null);
const preflight={schema_version:1,campaign_id:campaign,run_id:run,journal_sha256:base.journal_sha256,review_sha256:digest,
  attempt_evidence_sha256:base.attempt_evidence_sha256,proposal:first,audio_ms:base.audio_ms,simulated:true,all_completed_windows_have_evidence:false,
  exact_review_matched:true,local_source_eligibility_checked:true,journal_payload_checks_passed:true,proposal_range_compatible:true,
  runtime_verified:false,media_duration_verified:false,production_lineage_verified:false,read_only:true,candidate_creation_authorized:false,publishing_enabled:false,
  blockers:["simulated_run","attempt_evidence_incomplete","legacy_transcript_duration_exceeded","runtime_not_verified","media_duration_not_verified","production_lineage_adapter_missing"]};
let preflightAssertions=0;
const good=(v,r=review,id=first.proposal_sha256)=>{assert.deepEqual(Q(v,r,id),v);preflightAssertions++;};
const reject=(v,r=review,id=first.proposal_sha256)=>{assert.throws(()=>Q(v,r,id),/Invalid/);preflightAssertions++;};
good(preflight);
const nonSim=P({...base,simulated:false,all_completed_windows_have_evidence:true},campaign,run,settings,null);
good({...preflight,simulated:false,all_completed_windows_have_evidence:true,blockers:preflight.blockers.slice(2)},nonSim);
for(const change of [{schema_version:2},{campaign_id:run},{run_id:campaign},{journal_sha256:digest},{review_sha256:"9".repeat(64)},
 {attempt_evidence_sha256:digest},{proposal:second},{proposal:{...first,score:99}},{proposal:{...first,text:"private"}},{audio_ms:600000},
 {simulated:false},{all_completed_windows_have_evidence:true},{exact_review_matched:false},{local_source_eligibility_checked:false},
 {journal_payload_checks_passed:false},{proposal_range_compatible:false},{runtime_verified:true},{media_duration_verified:true},
 {production_lineage_verified:true},{read_only:false},{candidate_creation_authorized:true},{publishing_enabled:true},
 {blockers:[]},{blockers:preflight.blockers.slice(1)},{blockers:[...preflight.blockers].reverse()},{private_path:"private"}])reject({...preflight,...change});
reject(preflight,review,"0".repeat(64));reject(preflight,review,second.proposal_sha256);
console.log(preflightAssertions+" long proposal preflight contract assertions passed");

const configuration="2".repeat(64),lineageDigest="3".repeat(64);
const lineage={schema_version:1,kind:"advisory-clip-projection-v1",campaign_id:campaign,run_id:run,
  journal_sha256:base.journal_sha256,review_sha256:digest,proposal_sha256:first.proposal_sha256,
  attempt_evidence_sha256:base.attempt_evidence_sha256,config_sha256:configuration,permission_sha256:"4".repeat(64),
  simulated:true,all_completed_windows_have_evidence:false,source_audio_ms:602000,source_start_ms:600000,source_end_ms:601000,
  clip_audio_ms:1000,clip_transcript_sha256:"5".repeat(64),segment_count:1,word_count:0,lineage_sha256:lineageDigest,
  expected_lineage_matched:false,read_only:true,runtime_verified:false,media_duration_verified:false,production_lineage_verified:false,
  legacy_insert_authorized:false,candidate_creation_authorized:false,publishing_enabled:false};
let lineageAssertions=0;
const acceptLineage=(v,r=review,id=first.proposal_sha256,c=configuration,d=null)=>{assert.deepEqual(L(v,r,id,c,d),v);lineageAssertions++;};
const rejectLineage=(v,r=review,id=first.proposal_sha256,c=configuration,d=null)=>{assert.throws(()=>L(v,r,id,c,d),/Invalid/);lineageAssertions++;};
acceptLineage(lineage);
acceptLineage({...lineage,expected_lineage_matched:true},review,first.proposal_sha256,configuration,lineageDigest);
acceptLineage({...lineage,simulated:false,all_completed_windows_have_evidence:true},nonSim);
acceptLineage({...lineage,segment_count:64,word_count:128000});
for(const change of [
  {schema_version:2},{kind:"production"},{campaign_id:run},{run_id:campaign},{journal_sha256:digest},{review_sha256:configuration},
  {proposal_sha256:second.proposal_sha256},{attempt_evidence_sha256:digest},{config_sha256:digest},{permission_sha256:"bad"},
  {permission_sha256:"4".repeat(63)+"\n"},{simulated:false},{all_completed_windows_have_evidence:true},{source_audio_ms:600000},
  {source_start_ms:0},{source_end_ms:1000},{clip_audio_ms:999},{clip_audio_ms:1001},{clip_transcript_sha256:"bad"},
  {segment_count:0},{segment_count:65},{segment_count:1.5},{word_count:-1},{word_count:2001},{word_count:Infinity},
  {lineage_sha256:"bad"},{expected_lineage_matched:true},{read_only:false},{runtime_verified:true},{media_duration_verified:true},
  {production_lineage_verified:true},{legacy_insert_authorized:true},{candidate_creation_authorized:true},{publishing_enabled:true},
  {payload_json:"private"},{source_path:"private"}
])rejectLineage({...lineage,...change});
rejectLineage(lineage,review,"0".repeat(64));
rejectLineage(lineage,review,second.proposal_sha256);
rejectLineage(lineage,review,first.proposal_sha256,"bad");
rejectLineage(lineage,review,first.proposal_sha256,digest);
rejectLineage(lineage,review,first.proposal_sha256,configuration,lineageDigest);
rejectLineage({...lineage,expected_lineage_matched:true},review,first.proposal_sha256,configuration,"9".repeat(64));
rejectLineage(lineage,review,first.proposal_sha256,configuration,"bad");
console.log(lineageAssertions+" clip lineage contract assertions passed");

const lineageReceipt={schema_version:1,campaign_id:campaign,run_id:run,proposal_sha256:first.proposal_sha256,lineage_sha256:lineageDigest,
  recorded_at:12,created:true,advisory_only:true,runtime_verified:false,media_duration_verified:false,production_lineage_verified:false,
  legacy_insert_authorized:false,candidate_creation_authorized:false,publishing_enabled:false};
const checkedLineage=L(lineage,review,first.proposal_sha256,configuration,null);
assert.deepEqual(S(lineageReceipt,checkedLineage),lineageReceipt);
assert.deepEqual(S({...lineageReceipt,created:false},checkedLineage),{...lineageReceipt,created:false});
for(const change of [{schema_version:2},{campaign_id:run},{run_id:campaign},{proposal_sha256:second.proposal_sha256},
  {lineage_sha256:digest},{recorded_at:-1},{recorded_at:4102444801},{recorded_at:0.5},{created:1},{advisory_only:false},
  {runtime_verified:true},{media_duration_verified:true},{production_lineage_verified:true},{legacy_insert_authorized:true},
  {candidate_creation_authorized:true},{publishing_enabled:true},{source_path:"private"}])
  assert.throws(()=>S({...lineageReceipt,...change},checkedLineage),/Invalid/);
const {expected_lineage_matched,read_only,runtime_verified,media_duration_verified,production_lineage_verified,
  legacy_insert_authorized,candidate_creation_authorized,publishing_enabled,...manifest}=lineage;
const saved={...manifest,recorded_at:12};
const history={schema_version:1,campaign_id:campaign,campaign_paused:false,page:0,page_size:25,total:1,items:[saved],
  read_only:true,historical_only:true,manifest_digests_checked:true,current_permission_verified:false,journal_revalidated:false,
  runtime_verified:false,media_duration_verified:false,production_lineage_verified:false,candidate_creation_authorized:false,publishing_enabled:false};
assert.deepEqual(H(history,campaign,0),history);
assert.deepEqual(H(history,campaign,40000),history);
assert.deepEqual(H({...history,total:0,items:[]},campaign,3),{...history,total:0,items:[]});
for(const change of [{campaign_id:run},{schema_version:2},{campaign_paused:0},{page:1},{page_size:26},{total:2},{total:1000001},
  {items:[]},{read_only:false},{historical_only:false},{manifest_digests_checked:false},{current_permission_verified:true},
  {journal_revalidated:true},{runtime_verified:true},{media_duration_verified:true},{production_lineage_verified:true},
  {candidate_creation_authorized:true},{publishing_enabled:true}])
  assert.throws(()=>H({...history,...change},campaign,0),/Invalid/);
for(const change of [{run_id:"bad"},{campaign_id:run},{kind:"production"},{permission_sha256:"bad"},{simulated:1},
  {all_completed_windows_have_evidence:true},{source_start_ms:0},{source_end_ms:602000},{clip_audio_ms:1},
  {segment_count:65},{word_count:2001},{recorded_at:-1},{payload_json:"private"},{lineage_sha256:"bad"}])
  assert.throws(()=>H({...history,items:[{...saved,...change}]},campaign,0),/Invalid/);
const pageItems=Array.from({length:26},(_,i)=>({...saved,recorded_at:12,lineage_sha256:(100-i).toString(16).padStart(64,"0"),
  proposal_sha256:(200+i).toString(16).padStart(64,"0")}));
const page0={...history,total:26,items:pageItems.slice(0,25)},page1={...history,total:26,page:1,items:pageItems.slice(25)};
assert.deepEqual(H(page0,campaign,0),page0);
assert.deepEqual(H(page1,campaign,1),page1);
assert.throws(()=>H({...page0,items:[...page0.items].reverse()},campaign,0),/Invalid/);
assert.throws(()=>H({...page0,items:[page0.items[0],...page0.items.slice(0,24)]},campaign,0),/Invalid/);
assert.throws(()=>H({...page0,items:[page0.items[0],{...page0.items[1],proposal_sha256:page0.items[0].proposal_sha256},...page0.items.slice(2)]},campaign,0),/Invalid/);
assert.throws(()=>H(history,campaign,40001),/Invalid/);
console.log("Advisory save and historical lineage contract assertions passed");

const foundLookup={schema_version:1,campaign_id:campaign,lineage_sha256:lineageDigest,found:true,item:saved,
  read_only:true,historical_only:true,manifest_digest_checked:true,current_permission_verified:false,journal_revalidated:false,
  runtime_verified:false,media_duration_verified:false,production_lineage_verified:false,candidate_creation_authorized:false,publishing_enabled:false};
const missingLookup={...foundLookup,found:false,item:null,manifest_digest_checked:false};
assert.deepEqual(K(foundLookup,campaign,lineageDigest),foundLookup);
assert.deepEqual(K(missingLookup,campaign,lineageDigest),missingLookup);
for(const change of [{campaign_id:run},{lineage_sha256:digest},{found:1},{found:false},{item:null},
  {manifest_digest_checked:false},{historical_only:false},{read_only:false},{current_permission_verified:true},
  {journal_revalidated:true},{runtime_verified:true},{media_duration_verified:true},{production_lineage_verified:true},
  {candidate_creation_authorized:true},{publishing_enabled:true},{source_path:"private"},
  {item:{...saved,lineage_sha256:digest}},{item:{...saved,campaign_id:run}},{item:{...saved,clip_audio_ms:1}}])
  assert.throws(()=>K({...foundLookup,...change},campaign,lineageDigest),/Invalid/);
assert.throws(()=>K({...missingLookup,item:saved},campaign,lineageDigest),/Invalid/);
assert.throws(()=>K(foundLookup,campaign,"bad"),/Invalid/);
console.log("Exact advisory lineage lookup contract assertions passed");

assert.equal(M(saved,lineage),true);
assert.equal(M({...saved,recorded_at:99},lineage),true);
for(const change of [{schema_version:2},{kind:"other"},{campaign_id:run},{run_id:campaign},
  {journal_sha256:"0".repeat(64)},{review_sha256:"0".repeat(64)},{proposal_sha256:"0".repeat(64)},
  {attempt_evidence_sha256:"0".repeat(64)},{config_sha256:"0".repeat(64)},{permission_sha256:"0".repeat(64)},
  {clip_transcript_sha256:"0".repeat(64)},{lineage_sha256:"0".repeat(64)},{simulated:false},
  {all_completed_windows_have_evidence:true},{source_audio_ms:602001},{source_start_ms:600001},
  {source_end_ms:601001},{clip_audio_ms:1001},{segment_count:2},{word_count:1}])
  assert.equal(M({...saved,...change},lineage),false);
console.log("Advisory save reconciliation manifest comparison assertions passed");

const trimSettings={trim_start_ms:0,trim_end_ms:1000,mode:"segments"};
const compatibility={schema_version:1,kind:"advisory-caption-trim-v1",campaign_id:campaign,run_id:run,
  review_sha256:lineage.review_sha256,proposal_sha256:lineage.proposal_sha256,lineage_sha256:lineage.lineage_sha256,
  clip_transcript_sha256:lineage.clip_transcript_sha256,simulated:lineage.simulated,
  all_completed_windows_have_evidence:lineage.all_completed_windows_have_evidence,source_audio_ms:lineage.source_audio_ms,
  proposal_source_start_ms:600000,proposal_source_end_ms:601000,...trimSettings,source_start_ms:600000,source_end_ms:601000,
  duration_ms:1000,cue_count:1,cue_coverage_ms:900,cue_intervals_sha256:"6".repeat(64),srt_sha256:"7".repeat(64),
  srt_bytes:45,compatibility_sha256:"8".repeat(64),expected_compatibility_matched:false,
  read_only:true,advisory_only:true,caption_timing_checked:true,srt_compatible:true,runtime_verified:false,
  media_duration_verified:false,editing_authorized:false,caption_export_authorized:false,
  candidate_creation_authorized:false,rendering_enabled:false,publishing_enabled:false};
const emptyCaption={...compatibility,cue_count:0,cue_coverage_ms:0,srt_sha256:null,srt_bytes:0,srt_compatible:false};
assert.deepEqual(C(compatibility,lineage,trimSettings,null),compatibility);
assert.deepEqual(C(emptyCaption,lineage,trimSettings,null),emptyCaption);
assert.deepEqual(C({...compatibility,expected_compatibility_matched:true},lineage,trimSettings,compatibility.compatibility_sha256),
  {...compatibility,expected_compatibility_matched:true});
for(const mode of ["words","emphasis"])assert.deepEqual(C({...compatibility,mode},lineage,{...trimSettings,mode},null),{...compatibility,mode});
for(const change of [{schema_version:2},{kind:"production"},{campaign_id:run},{run_id:campaign},{review_sha256:"0".repeat(64)},
  {proposal_sha256:"0".repeat(64)},{lineage_sha256:"0".repeat(64)},{clip_transcript_sha256:"0".repeat(64)},
  {simulated:false},{all_completed_windows_have_evidence:true},{source_audio_ms:600999},{proposal_source_start_ms:0},
  {proposal_source_end_ms:1000},{trim_start_ms:1},{trim_end_ms:999},{source_start_ms:0},{source_end_ms:1000},
  {duration_ms:999},{mode:"words"},{cue_count:2},{cue_count:-1},{cue_count:0},{cue_coverage_ms:0},{cue_coverage_ms:1001},
  {cue_intervals_sha256:"bad"},{srt_sha256:null},{srt_bytes:0},{srt_bytes:1048577},{srt_compatible:false},
  {compatibility_sha256:"bad"},{expected_compatibility_matched:true},{read_only:false},{advisory_only:false},
  {caption_timing_checked:false},{runtime_verified:true},{media_duration_verified:true},{editing_authorized:true},
  {caption_export_authorized:true},{candidate_creation_authorized:true},{rendering_enabled:true},{publishing_enabled:true},
  {text:"private"},{srt:"private"}])
  assert.throws(()=>C({...compatibility,...change},lineage,trimSettings,null),/Invalid/);
for(const change of [{cue_coverage_ms:1},{srt_bytes:1},{srt_sha256:"7".repeat(64)},{srt_compatible:true}])
  assert.throws(()=>C({...emptyCaption,...change},lineage,trimSettings,null),/Invalid/);
for(const change of [{trim_start_ms:-1},{trim_start_ms:true},{trim_end_ms:999},{trim_end_ms:1001},{mode:"unknown"},{extra:true}])
  assert.throws(()=>C(compatibility,lineage,{...trimSettings,...change},null),/Invalid/);
assert.throws(()=>C(compatibility,lineage,trimSettings,compatibility.compatibility_sha256),/Invalid/);
assert.throws(()=>C({...compatibility,expected_compatibility_matched:true},lineage,trimSettings,"0".repeat(64)),/Invalid/);
console.log("Advisory caption compatibility contract assertions passed");


const draftDigest="9".repeat(64);
const recipe={schema_version:1,kind:"advisory-edit-recipe-v1",campaign_id:campaign,run_id:run,
  review_sha256:lineage.review_sha256,proposal_sha256:lineage.proposal_sha256,lineage_sha256:lineageDigest,
  compatibility_sha256:compatibility.compatibility_sha256,...settings,source_audio_ms:lineage.source_audio_ms,
  proposal_source_start_ms:lineage.source_start_ms,proposal_source_end_ms:lineage.source_end_ms,...trimSettings};
const disabled={runtime_verified:false,media_duration_verified:false,editing_authorized:false,caption_export_authorized:false,
  candidate_creation_authorized:false,rendering_enabled:false,publishing_enabled:false};
const prepared={schema_version:1,campaign_id:campaign,run_id:run,lineage_sha256:lineageDigest,draft_sha256:draftDigest,
  recipe,read_only:true,advisory_only:true,parent_manifest_checked:true,exact_compatibility_matched:true,
  journal_revalidated:true,local_source_eligibility_checked:true,...disabled};
assert.deepEqual(DP(prepared,lineage,settings,compatibility),prepared);
assert.equal(CE(recipe),JSON.stringify(recipe,Object.keys(recipe).sort()));
const draftReceipt={schema_version:1,campaign_id:campaign,run_id:run,lineage_sha256:lineageDigest,
  compatibility_sha256:recipe.compatibility_sha256,draft_sha256:draftDigest,recorded_at:20,created:true,advisory_only:true,...disabled};
assert.deepEqual(DS(draftReceipt,prepared),draftReceipt);
const draftItem={draft_sha256:draftDigest,recorded_at:20,recipe};
const historical={schema_version:1,campaign_id:campaign,lineage_sha256:lineageDigest,parent:saved,
  parent_manifest_checked:true,read_only:true,historical_only:true,current_permission_verified:false,journal_revalidated:false,...disabled};
const draftHistory={...historical,campaign_paused:false,page:0,page_size:25,total:1,items:[draftItem],recipe_digests_checked:true};
assert.deepEqual(DH(draftHistory,campaign,lineageDigest,3),draftHistory);
const draftLookup={...historical,draft_sha256:draftDigest,found:true,item:draftItem,recipe_digest_checked:true};
assert.deepEqual(DL(draftLookup,campaign,lineageDigest,draftDigest),draftLookup);
assert.deepEqual(DL({...draftLookup,found:false,item:null,recipe_digest_checked:false},campaign,lineageDigest,draftDigest),
  {...draftLookup,found:false,item:null,recipe_digest_checked:false});
const draftReplay={schema_version:1,campaign_id:campaign,lineage_sha256:lineageDigest,draft_sha256:draftDigest,
  item:draftItem,parent:saved,compatibility:{...compatibility,expected_compatibility_matched:true},
  read_only:true,advisory_only:true,parent_manifest_checked:true,recipe_digest_checked:true,exact_replay_matched:true,
  journal_revalidated:true,local_source_eligibility_checked:true,...disabled};
assert.deepEqual(DR(draftReplay,campaign,lineageDigest,draftItem),draftReplay);
for(const change of [{campaign_id:run},{source_audio_ms:1},{trim_end_ms:999},{min_ms:1001},{limit:6},
  {mode:"words"},{compatibility_sha256:"0".repeat(64)},{keywords:[]},{text:"private"}])
  assert.throws(()=>DP({...prepared,recipe:{...recipe,...change}},lineage,settings,compatibility),/Invalid/);
for(const change of [{draft_sha256:"0".repeat(64)},{created:1},{recorded_at:-1},{rendering_enabled:true}])
  assert.throws(()=>DS({...draftReceipt,...change},prepared),/Invalid/);
for(const change of [{total:101},{page:1},{items:[]},{current_permission_verified:true},
  {parent:{...saved,source_audio_ms:1}},{items:[{...draftItem,recorded_at:-1}]},{total:2,items:[draftItem,draftItem]}])
  assert.throws(()=>DH({...draftHistory,...change},campaign,lineageDigest,0),/Invalid/);
assert.throws(()=>DL({...draftLookup,found:false},campaign,lineageDigest,draftDigest),/Invalid/);
assert.throws(()=>DR({...draftReplay,compatibility:{...compatibility,expected_compatibility_matched:false}},campaign,lineageDigest,draftItem),/Invalid/);
assert.throws(()=>DR({...draftReplay,item:{...draftItem,recipe:{...recipe,limit:6}}},campaign,lineageDigest,draftItem),/Invalid/);
console.log("Advisory edit draft contract assertions passed");


if(!globalThis.crypto)Object.defineProperty(globalThis,"crypto",{value:webcrypto});
const canonical=v=>Array.isArray(v)?"["+v.map(canonical).join(",")+"]":
  v&&typeof v==="object"?"{"+Object.keys(v).sort().map(k=>JSON.stringify(k)+":"+canonical(v[k])).join(",")+"}":JSON.stringify(v);
const hash=v=>createHash("sha256").update(canonical(v),"utf8").digest("hex");
const textBase="a".repeat(64);
const originalCue={index:0,start_ms:0,end_ms:900,source_start_ms:600000,source_end_ms:600900,text:"Original café."};
const originalCueHash=hash(originalCue);
const revisionFor=replacements=>hash({schema_version:1,kind:"advisory-caption-text-revision-v1",base_sha256:textBase,replacements});
const textPage={schema_version:1,campaign_id:campaign,lineage_sha256:lineageDigest,draft_sha256:draftDigest,
  compatibility_sha256:compatibility.compatibility_sha256,base_sha256:textBase,revision_sha256:revisionFor([]),
  changed_count:0,duration_ms:1000,page:0,page_size:8,total:1,cues:[{...originalCue,original_cue_sha256:originalCueHash,manually_changed:false}],
  srt_sha256:compatibility.srt_sha256,srt_bytes:compatibility.srt_bytes,advisory_only:true,read_only:true,timing_unchanged:true,
  current_eligibility_checked:true,persisted:false,transcript_modified:false,...disabled};
assert.deepEqual(TP(textPage,draftReplay,0,null),textPage);
assert.deepEqual(await TV(textPage,draftReplay,0,null),textPage);
assert.deepEqual(await TV(textPage,draftReplay,249,textBase,[],textPage.revision_sha256),textPage);
const corrections=[{index:0,expected_cue_sha256:originalCueHash,text:"Corrected 😀 café."}];
assert.deepEqual(JSON.parse(TC(0,textBase,corrections,1)),{page:0,expected_base_sha256:textBase,replacements:corrections});
const editedPage={...textPage,revision_sha256:revisionFor(corrections),changed_count:1,srt_sha256:"0".repeat(64),srt_bytes:55,
  cues:[{...textPage.cues[0],text:corrections[0].text,manually_changed:true}]};
assert.deepEqual(await TV(editedPage,draftReplay,0,textBase,corrections),editedPage);
for(const change of [{total:2},{page:1},{page_size:25},{cues:[]},{current_eligibility_checked:false},
  {persisted:true},{transcript_modified:true},{editing_authorized:true},{srt_sha256:null},{srt_bytes:0},{extra:true},
  {cues:[{...textPage.cues[0],source_end_ms:600901}]},{cues:[{...textPage.cues[0],index:1}]},
  {cues:[{...textPage.cues[0],start_ms:1}]},{cues:[{...textPage.cues[0],manually_changed:true}]}])
  assert.throws(()=>TP({...textPage,...change},draftReplay,0,null),/Invalid/);
await assert.rejects(()=>TV({...textPage,revision_sha256:"0".repeat(64)},draftReplay,0,null),/Invalid/);
await assert.rejects(()=>TV({...textPage,cues:[{...textPage.cues[0],text:"Altered."}]},draftReplay,0,null),/Invalid/);
await assert.rejects(()=>TV({...editedPage,cues:[{...editedPage.cues[0],text:"Other."}]},draftReplay,0,textBase,corrections),/Invalid/);
assert.throws(()=>TP(textPage,draftReplay,1,null),/Invalid/);
assert.throws(()=>TP(textPage,draftReplay,0,"0".repeat(64)),/Invalid/);
assert.throws(()=>TP(textPage,draftReplay,0,textBase,[],"0".repeat(64)),/Invalid/);
for(const text of [""," "," leading","trailing ","a  b","a\u00a0b","a\nb","<tag>","{tag}","-->","a\u202eb","\ud800","x".repeat(501)])
  assert.equal(TT(text),false);
assert.equal(TT("😀".repeat(500)),true);
assert.equal(TT("a\uFEFFb"),true);
assert.throws(()=>TC(0,textBase,[...corrections,...corrections],1),/Invalid/);
assert.throws(()=>TC(0,textBase,Array.from({length:10},(_,index)=>({index,expected_cue_sha256:originalCueHash,text:"😀".repeat(500)})),10),/Invalid/);
console.log("Advisory caption text contracts and digest assertions passed");

assert.deepEqual(UP(textPage,[],0,corrections[0].text),corrections);
assert.deepEqual(UP(editedPage,corrections,0,null),[]);
assert.deepEqual(UP(editedPage,corrections,0,"New correction"),[{...corrections[0],text:"New correction"}]);
assert.equal(corrections[0].text,"Corrected 😀 café.");
for(const [p,patches,index,value] of [[textPage,[],0,null],[textPage,[],0,originalCue.text],
  [textPage,[],1,"Other"],[editedPage,[],0,"Other"],[editedPage,[{...corrections[0],text:"Wrong"}],0,null],
  [textPage,[],0,"<tag>"]])assert.throws(()=>UP(p,patches,index,value),/Invalid/);
const multi={...textPage,total:10,changed_count:1};
const offPage=[{index:9,expected_cue_sha256:"b".repeat(64),text:"Off page"}];
assert.deepEqual(UP(multi,offPage,0,corrections[0].text),[...corrections,...offPage]);
assert.deepEqual(UP({...editedPage,total:10,changed_count:2},[...corrections,...offPage],0,null),offPage);
console.log("Advisory caption patch editing assertions passed");


const recordBody={schema_version:1,kind:"advisory-caption-revision-record-v1",campaign_id:campaign,
  lineage_sha256:lineageDigest,draft_sha256:draftDigest,compatibility_sha256:compatibility.compatibility_sha256,
  base_sha256:textBase,revision_sha256:editedPage.revision_sha256,replacements:corrections,
  cue_count:1,duration_ms:1000,srt_sha256:editedPage.srt_sha256,srt_bytes:editedPage.srt_bytes};
const {kind:_recordKind,replacements:_recordPatches,...recordFields}=recordBody;
const revMeta={...recordFields,record_sha256:hash(recordBody),changed_count:1,
  advisory_only:true,timing_unchanged:true,transcript_modified:false,...disabled};
const generation="a".repeat(64);
const revPrepared={...revMeta,generation,read_only:true,persisted:false,current_eligibility_checked:true};
assert.deepEqual(await RP(revPrepared,draftReplay,editedPage,corrections),revPrepared);
for(const change of [{generation:null},{generation:"bad"},{record_sha256:"0".repeat(64)},{changed_count:0},{persisted:true},{replacements:corrections},
  {srt_bytes:56},{current_eligibility_checked:false},{publishing_enabled:true}])
  await assert.rejects(()=>RP({...revPrepared,...change},draftReplay,editedPage,corrections),/Invalid/);
const revItem={...revMeta,recorded_at:21,persisted:true};
const revSave={...revItem,generation,created:true,current_eligibility_checked:true};
assert.deepEqual(RS(revSave,draftItem,revPrepared),revSave);
for(const change of [{generation:"b".repeat(64)},{generation:null},{recorded_at:19},{created:1},{base_sha256:"0".repeat(64)},{record_json:"private"},{persisted:false}])
  assert.throws(()=>RS({...revSave,...change},draftItem,revPrepared),/Invalid/);
const revScope={schema_version:1,campaign_id:campaign,lineage_sha256:lineageDigest,draft_sha256:draftDigest,
  campaign_paused:false,parent:saved,draft:draftItem,read_only:true,historical_only:true,
  current_permission_verified:false,current_eligibility_checked:false,journal_revalidated:false,exact_replay_matched:false,
  parent_manifest_checked:true,draft_recipe_checked:true,...disabled};
const revHistory={...revScope,page:0,page_size:10,total:1,items:[revItem],record_digests_checked:true};
assert.deepEqual(RH(revHistory,saved,draftItem,2),revHistory);
for(const change of [{total:26},{page:1},{items:[]},{current_eligibility_checked:true},{draft:{...draftItem,recorded_at:21}},
  {items:[{...revItem,text:"private"}]},{total:2,items:[revItem,revItem]}])
  assert.throws(()=>RH({...revHistory,...change},saved,draftItem,0),/Invalid/);
const revLookup={...revScope,record_sha256:revItem.record_sha256,found:true,item:revItem,record_digest_checked:true};
assert.deepEqual(RL(revLookup,saved,draftItem,revItem.record_sha256),revLookup);
const missingRev={...revLookup,found:false,item:null,record_digest_checked:false};
assert.deepEqual(RL(missingRev,saved,draftItem,revItem.record_sha256),missingRev);
assert.throws(()=>RL({...revLookup,found:false},saved,draftItem,revItem.record_sha256),/Invalid/);
const revRecovery={schema_version:1,campaign_id:campaign,lineage_sha256:lineageDigest,draft_sha256:draftDigest,
  record_sha256:revItem.record_sha256,record:revItem,caption_page:editedPage,read_only:true,historical_only:false,
  exact_replay_matched:true,record_digest_checked:true,journal_revalidated:true,current_eligibility_checked:true,...disabled};
assert.deepEqual(await RR(revRecovery,draftReplay,revItem,249),revRecovery);
for(const change of [{record:{...revItem,recorded_at:22}},{exact_replay_matched:false},{record_json:"private"},
  {caption_page:{...editedPage,changed_count:0}},{caption_page:{...editedPage,srt_bytes:56}},
  {caption_page:{...editedPage,cues:[{...editedPage.cues[0],manually_changed:false}]}},
  {caption_page:{...editedPage,cues:[{...editedPage.cues[0],text:"<tag>"}]}}])
  await assert.rejects(()=>RR({...revRecovery,...change},draftReplay,revItem,0),/Invalid/);
console.log("Persistent advisory caption revision contracts passed");


const removalSelection={schema_version:1,kind:"advisory-caption-removal-selection-v2",database_schema:44,generation,
  campaign_id:campaign,lineage_sha256:lineageDigest,draft_sha256:draftDigest,record_sha256:revItem.record_sha256,
  parent_recorded_at:saved.recorded_at,draft_recorded_at:draftItem.recorded_at,item:revItem};
const removalPreview={...removalSelection,selection_sha256:hash(removalSelection),found:true,selected_row_count:1,
  read_only:true,historical_only:true,record_digest_checked:true,current_permission_verified:false,journal_revalidated:false,
  deletion_performed:false,deletion_authorized:false,secure_erasure_verified:false,backup_contents_checked:false,
  automatic_eviction_enabled:false,publishing_enabled:false,limitations:["preview_does_not_perform_removal",
    "generation_is_not_authorization","manual_database_copies_outside_generation_guarantee",
    "local_plaintext_may_remain_in_backups_wal_snapshots_or_freed_pages","no_media_or_parent_removal",
    "no_reclaimable_bytes_estimate","missing_row_does_not_prove_erasure","pending_saves_may_change_storage"]};
assert.deepEqual(await MP(removalPreview,saved,draftItem,revItem),removalPreview);
const missingRemoval={...removalPreview,item:null,found:false,selected_row_count:0,record_digest_checked:false,selection_sha256:null};
assert.deepEqual(await MP(missingRemoval,saved,draftItem,revItem),missingRemoval);
const nextRemovalSelection={...removalSelection,generation:"b".repeat(64)};
const nextRemoval={...removalPreview,...nextRemovalSelection,selection_sha256:hash(nextRemovalSelection)};
assert.deepEqual(await MP(nextRemoval,saved,draftItem,revItem),nextRemoval);
assert.notEqual(nextRemoval.selection_sha256,removalPreview.selection_sha256);
for(const change of [{generation:"bad"},{generation:"b".repeat(64)},{database_schema:43},{selected_row_count:2},
  {found:false},{record_digest_checked:false},{parent_recorded_at:saved.recorded_at+1},{draft_recorded_at:draftItem.recorded_at+1},
  {record_sha256:"0".repeat(64)},{item:{...revItem,recorded_at:22}},{item:{...revItem,replacements:corrections}},
  {deletion_authorized:true},{secure_erasure_verified:true},{limitations:[]},{selection_sha256:"0".repeat(64)}])
  await assert.rejects(()=>MP({...removalPreview,...change},saved,draftItem,revItem),/Invalid/);
await assert.rejects(()=>MP({...missingRemoval,selection_sha256:removalPreview.selection_sha256},saved,draftItem,revItem),/Invalid/);
// Even a correctly rehashed response may not silently substitute newer metadata.
const changedSelection={...removalSelection,item:{...revItem,recorded_at:22}};
await assert.rejects(()=>MP({...removalPreview,...changedSelection,selection_sha256:hash(changedSelection)},saved,draftItem,revItem),/Invalid/);
const removalResult={schema_version:1,kind:"advisory-caption-removal-receipt-v1",
  campaign_id:campaign,lineage_sha256:lineageDigest,draft_sha256:draftDigest,record_sha256:revItem.record_sha256,
  expected_generation:generation,selection_sha256:removalPreview.selection_sha256,removed_row_count:1,deletion_performed:true,
  generation_rotated:true,parent_preserved:true,logical_removal_only:true,secure_erasure_verified:false,
  backup_contents_checked:false,publishing_enabled:false};
assert.deepEqual(MR(removalResult,removalPreview),removalResult);
for(const change of [{removed_row_count:0},{removed_row_count:2},{deletion_performed:false},{generation_rotated:false},
  {parent_preserved:false},{logical_removal_only:false},{secure_erasure_verified:true},{backup_contents_checked:true},
  {expected_generation:"b".repeat(64)},{selection_sha256:nextRemoval.selection_sha256},{record_json:"private"}])
  assert.throws(()=>MR({...removalResult,...change},removalPreview),/Invalid/);
assert.throws(()=>MR(removalResult,missingRemoval),/Invalid/);
const removalReceipt={schema_version:1,kind:"advisory-caption-removal-receipt-lookup-v1",database_schema:44,
  expected_generation:generation,selection_sha256:removalPreview.selection_sha256,latest_marker_matches:true,
  status:"latest_marker_matched",generation_changed:true,read_only:true,historical_only:true,deletion_performed:false,
  current_absence_verified:false,secure_erasure_verified:false,backup_contents_checked:false,publishing_enabled:false,
  limitations:["latest_marker_only","marker_is_not_current_absence_or_erasure","missing_match_does_not_prove_failure",
    "restores_clear_marker","manual_database_copies_outside_generation_guarantee"]};
const readReceipt=v=>ML(v,generation,removalPreview.selection_sha256);
assert.deepEqual(readReceipt(removalReceipt),removalReceipt);
for(const changed of [true,false]){
  const unknown={...removalReceipt,latest_marker_matches:false,status:"unknown",generation_changed:changed};
  assert.deepEqual(readReceipt(unknown),unknown);
}
for(const change of [{generation_changed:false},{status:"unknown"},{latest_marker_matches:false},{current_absence_verified:true},
  {deletion_performed:true},{secure_erasure_verified:true},{current_generation:"b".repeat(64)},
  {expected_generation:"b".repeat(64)},{selection_sha256:nextRemoval.selection_sha256},{limitations:[]}])
  assert.throws(()=>readReceipt({...removalReceipt,...change}),/Invalid/);
console.log("Advisory caption removal contracts passed");


const conversionIdentity={schema_version:2,kind:"advisory-conversion-review-v2",
  campaign_id:campaign,lineage_sha256:lineageDigest,draft_sha256:draftDigest,generation,run_id:saved.run_id,
  journal_sha256:saved.journal_sha256,attempt_evidence_sha256:saved.attempt_evidence_sha256,
  compatibility_sha256:compatibility.compatibility_sha256,parent_recorded_at:saved.recorded_at,
  draft_recorded_at:draftItem.recorded_at,record_sha256:revItem.record_sha256,recorded_at:revItem.recorded_at,
  caption_selection:"saved_revision",source_audio_ms:compatibility.source_audio_ms,
  source_start_ms:compatibility.source_start_ms,source_end_ms:compatibility.source_end_ms,
  duration_ms:compatibility.duration_ms,base_sha256:revItem.base_sha256,revision_sha256:revItem.revision_sha256,
  cue_count:revItem.cue_count,changed_count:revItem.changed_count,srt_sha256:revItem.srt_sha256,srt_bytes:revItem.srt_bytes,
  simulated:saved.simulated,all_completed_windows_have_evidence:saved.all_completed_windows_have_evidence};
const conversionFlags={read_only:true,advisory_only:true,exact_replay_matched:true,current_eligibility_checked:true,
  runtime_verified:false,media_duration_verified:false,production_lineage_verified:false,legacy_insert_authorized:false,
  candidate_creation_authorized:false,caption_export_authorized:false,rendering_enabled:false,publishing_enabled:false,
  conversion_ready:false};
const conversionBlockers=["native_runtime_provenance_unverified","native_media_duration_and_seek_unverified",
  "production_coordinate_adapter_not_implemented","production_authorization_not_implemented",
  ...(saved.simulated?["simulated_run"]:[]),
  ...(!saved.all_completed_windows_have_evidence?["incomplete_recorded_attempt_evidence"]:[])];
const coordinateDigest=identity=>hash({schema_version:1,kind:"advisory-coordinate-projection-v1",
  campaign_id:identity.campaign_id,run_id:identity.run_id,lineage_sha256:identity.lineage_sha256,
  draft_sha256:identity.draft_sha256,compatibility_sha256:identity.compatibility_sha256,
  caption_selection:identity.caption_selection,record_sha256:identity.record_sha256,
  base_sha256:identity.base_sha256,revision_sha256:identity.revision_sha256,
  recorded_source_coverage_ms:identity.source_audio_ms,source_seek_ms:identity.source_start_ms,
  source_end_ms:identity.source_end_ms,output_duration_ms:identity.duration_ms,caption_time_basis:"trim_relative_ms",
  cue_count:identity.cue_count,changed_count:identity.changed_count,source_intervals_sha256:compatibility.cue_intervals_sha256,
  srt_sha256:identity.srt_sha256,srt_bytes:identity.srt_bytes,simulated:identity.simulated,
  all_completed_windows_have_evidence:identity.all_completed_windows_have_evidence,
  advisory_only:true,coordinate_arithmetic_checked:true,current_eligibility_checked:false,runtime_verified:false,
  media_duration_verified:false,production_lineage_verified:false,legacy_insert_authorized:false,
  candidate_creation_authorized:false,caption_export_authorized:false,rendering_enabled:false,publishing_enabled:false});
const makeConversion=(identity,matched=false)=>{
  const bound={...identity,coordinate_manifest_sha256:coordinateDigest(identity),
    caption_time_basis:"trim_relative_ms",coordinate_arithmetic_checked:true};
  return {...bound,review_sha256:hash(bound),expected_review_matched:matched,blockers:conversionBlockers,...conversionFlags};
};
const savedSelection={kind:"saved_revision",item:revItem};
const originalSelection={kind:"original",page:textPage};
const savedConversion=makeConversion(conversionIdentity);
assert.deepEqual(await CV(savedConversion,draftReplay,savedSelection),savedConversion);
const exactConverted=makeConversion(conversionIdentity,true);
assert.deepEqual(await CV(exactConverted,draftReplay,savedSelection,savedConversion.review_sha256),exactConverted);
const originalConversionIdentity={...conversionIdentity,record_sha256:null,recorded_at:null,caption_selection:"original",
  base_sha256:textPage.base_sha256,revision_sha256:textPage.revision_sha256,cue_count:textPage.total,
  changed_count:0,srt_sha256:textPage.srt_sha256,srt_bytes:textPage.srt_bytes};
const originalConversion=makeConversion(originalConversionIdentity);
assert.deepEqual(await CV(originalConversion,draftReplay,originalSelection),originalConversion);
assert.notEqual(originalConversion.review_sha256,savedConversion.review_sha256);
assert.notEqual(originalConversion.coordinate_manifest_sha256,savedConversion.coordinate_manifest_sha256);
for(const change of [{coordinate_manifest_sha256:"0".repeat(64)},{caption_time_basis:"source_absolute_ms"},
  {coordinate_arithmetic_checked:false},{schema_version:1,kind:"advisory-conversion-review-v1"}]){
  const bound={...conversionIdentity,coordinate_manifest_sha256:coordinateDigest(conversionIdentity),
    caption_time_basis:"trim_relative_ms",coordinate_arithmetic_checked:true,...change};
  await assert.rejects(()=>CV({...savedConversion,...bound,review_sha256:hash(bound)},draftReplay,savedSelection),/Invalid/);
}
for(const change of [{source_start_ms:0},{source_end_ms:1},{duration_ms:1},{source_audio_ms:1},
  {recorded_at:22},{record_sha256:null},{caption_selection:"original"},{base_sha256:"0".repeat(64)},
  {revision_sha256:"0".repeat(64)},{cue_count:2},{changed_count:0},{srt_bytes:1},{srt_sha256:null},
  {journal_sha256:"0".repeat(64)},{attempt_evidence_sha256:"0".repeat(64)},{simulated:!saved.simulated},
  {all_completed_windows_have_evidence:!saved.all_completed_windows_have_evidence},{draft_recorded_at:0},
  {generation:"bad"},{campaign_id:run}]){
  await assert.rejects(()=>CV(makeConversion({...conversionIdentity,...change}),draftReplay,savedSelection),/Invalid/);
}
for(const change of [{review_sha256:"0".repeat(64)},{expected_review_matched:true},{blockers:[]},
  {conversion_ready:true},{production_lineage_verified:true},{rendering_enabled:true},{candidate_creation_authorized:true},
  {runtime_verified:true},{media_duration_verified:true},{publishing_enabled:true},{caption_export_authorized:true},
  {legacy_insert_authorized:true},{current_eligibility_checked:false},{read_only:false},{text:"private"}])
  await assert.rejects(()=>CV({...savedConversion,...change},draftReplay,savedSelection),/Invalid/);
await assert.rejects(()=>CV(savedConversion,draftReplay,originalSelection),/Invalid/);
await assert.rejects(()=>CV(originalConversion,draftReplay,savedSelection),/Invalid/);
await assert.rejects(()=>CV(originalConversion,draftReplay,{kind:"original",page:editedPage}),/Invalid/);
await assert.rejects(()=>CV(savedConversion,draftReplay,{kind:"saved_revision",item:{...revItem,recorded_at:22}}),/Invalid/);
const rotatedConversion=makeConversion({...conversionIdentity,generation:"b".repeat(64)});
assert.deepEqual(await CV(rotatedConversion,draftReplay,savedSelection),rotatedConversion);
assert.equal(rotatedConversion.coordinate_manifest_sha256,savedConversion.coordinate_manifest_sha256);
await assert.rejects(()=>CV({...rotatedConversion,expected_review_matched:true},draftReplay,savedSelection,savedConversion.review_sha256),/Invalid/);
console.log("Advisory conversion review contracts passed");
