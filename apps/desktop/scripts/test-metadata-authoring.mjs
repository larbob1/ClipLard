import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {loadContract} from "./contract-loader.mjs";
const {validMetadataRequest:V,parseMetadataEditorResult:P,canonicalRevisionPayload:C,canonicalMetadataPlan:D,canonicalMetadataValue:J,metadataPreparation:MP,metadataSaveRequest:MS,metadataApprovalRequest:MA,beginMetadataWrite:BW,settleMetadataWrite:SW,beginMetadataRecovery:BR,settleMetadataRecovery:SR,resetMetadataWrite:RW,validMetadataBrowseRequest:VB,metadataBrowseRequest:MB,parseMetadataBrowseResult:PB,matchesMetadataBrowse:MM}=await loadContract(new URL("../src/metadataAuthoringContract.ts",import.meta.url));
const hash=v=>createHash("sha256").update(v).digest("hex");
const scope={campaign_id:"a".repeat(32),candidate_id:"b".repeat(32),platform:"youtube"},base="c".repeat(64),metadata={title:"Café 😀",description:"Line\nnext",hashtags:["#Example"]};
const open={...scope,mode:"open"};
const prepare={...scope,mode:"prepare",expected_revision:0,expected_base_sha256:base,expected_head_sha256:null,metadata};
const raw={schema_version:1,...scope,mode:"open",observed_at:20,base_sha256:base,current:null,plan:null,read_only:true,local_candidate_checked:true,revision_written:false,approval_written:false,draft_written:false,semantic_accuracy_verified:false,platform_contacted:false,publication_permission_verified:false,published:false,publishing_enabled:false};
assert.equal(P(raw,open).current,null);
assert.equal(J({z:"😀",a:"é"}),'{"a":"\\u00e9","z":"\\ud83d\\ude00"}');
const payload_sha256=hash(C({base_sha256:base,origin:"manual",metadata}));
const plan={...scope,base_sha256:base,expected_revision:0,expected_head_sha256:null,expected_head_approved_at:null,next_revision:1,payload_sha256,metadata,origin:"manual",extractive_match:false};
plan.plan_sha256=hash(D(plan));
const pr={...raw,mode:"prepare",plan};
assert.deepEqual(P(pr,prepare).plan,plan);
const save={...prepare,mode:"save",confirmed:true,plan_sha256:plan.plan_sha256};
const current={revision:1,sha256:payload_sha256,base_sha256:base,origin:"manual",metadata,stale:false,extractive_match:false,approved:false,publishing_enabled:false,created_at:21,approved_at:null};
const sr={...pr,mode:"save",observed_at:21,current,read_only:false,revision_written:true};
assert.equal(P(sr,save).current.approved,false);
const approve={...scope,mode:"approve",expected_revision:1,expected_base_sha256:base,expected_head_sha256:payload_sha256,confirmed:true};
const ar={...raw,mode:"approve",observed_at:22,current:{...current,approved:true,approved_at:22},read_only:false,approval_written:true};
assert.equal(P(ar,approve).current.approved,true);
for(const bad of [{...save,confirmed:false},{...prepare,expected_head_sha256:base},{...prepare,metadata:{...metadata,hashtags:["#a","#A"]}},{...prepare,metadata:{...metadata,title:"x\n"}},{...open,extra:true},{...approve,expected_revision:0},{...prepare,metadata:{...metadata,description:"😀".repeat(5000)}}])assert.equal(V(bad),false);
for(const bad of [{...pr,published:true},{...pr,plan:{...plan,expected_head_approved_at:1}},{...pr,plan:{...plan,metadata:{...metadata,title:"Other"}}},{...pr,plan:{...plan,extra:true}},{...pr,base_sha256:"d".repeat(64)}])assert.throws(()=>P(bad,prepare));
for(const bad of [{...sr,current:{...current,approved:true,approved_at:21}},{...sr,current:{...current,sha256:base}},{...sr,current:{...current,created_at:20}},{...sr,approval_written:true},{...sr,plan:{...plan,plan_sha256:base}}])assert.throws(()=>P(bad,save));
for(const bad of [{...ar,current:{...ar.current,approved_at:21}},{...ar,current:{...ar.current,stale:true}},{...ar,revision_written:true},{...ar,draft_written:true}])assert.throws(()=>P(bad,approve));
console.log("Metadata authoring scope, confirmation, canonical serialization and receipt assertions passed");

const prepared=P(pr,prepare),saved=P(sr,save),approved=P(ar,approve);
assert.deepEqual(MP(P(raw,open),metadata),prepare);
assert.equal(MS(prepared,metadata,false),null);
assert.equal(MS(prepared,{...metadata,title:"Changed"},true),null);
assert.deepEqual(MS(prepared,metadata,true),save);
assert.equal(MA(saved,false),null);
assert.deepEqual(MA(saved,true),approve);
assert.equal(MA(approved,true),null);
const idle={state:"idle"},idleCheck={state:"idle"};
const pending=BW(idle,save,prepared);
assert.equal(pending.state,"pending");
assert.equal(Object.hasOwn(pending.reference,"metadata"),false);
assert.equal(BW(pending,save,prepared),null);
assert.equal(BW(idle,{...save,plan_sha256:base},prepared),null);
assert.equal(SW(pending,{...pending},saved),pending);
assert.equal(RW(pending,idleCheck,true),pending);
assert.equal(SW(pending,pending,saved).state,"verified");
const uncertain=SW(pending,pending,null);
assert.equal(uncertain.state,"uncertain");
assert.equal(RW(uncertain,idleCheck,true),uncertain);
const checking=BR(uncertain,idleCheck);
assert.equal(BR(uncertain,checking),null);
assert.equal(RW(uncertain,checking,true),uncertain);
assert.equal(SR(idle,checking,checking,null),checking);
const recorded={revision:uncertain.reference.revision,sha256:uncertain.reference.sha256,base_sha256:uncertain.reference.base_sha256,created_at:20,approved_at:null};
const observation={reference:uncertain.reference,observed_at:23,candidate_state:"approved",target:recorded,head:recorded,status:"matching",approval_status:"recorded_unapproved"};
const observed=SR(uncertain,checking,checking,observation);
assert.equal(observed.state,"observed");
assert.equal(observed.result.status,"matching");
assert.equal(RW(uncertain,observed,false),uncertain);
assert.deepEqual(RW(uncertain,observed,true),idle);
const unavailable=SR(uncertain,checking,checking,null);
assert.equal(unavailable.state,"unavailable");
assert.equal(RW(uncertain,unavailable,true),uncertain);
assert.equal(SR(uncertain,checking,checking,{...observation,reference:{...observation.reference,revision:2}}).state,"unavailable");
const approvalPending=BW(idle,approve,saved);
assert.equal(SW(approvalPending,approvalPending,approved).state,"verified");
console.log("Metadata authoring write-session and uncertain recovery assertions passed");

const historyRequest=MB(saved,"history",199);
assert.equal(VB(historyRequest),true);
const browseRaw={schema_version:1,...scope,mode:"history",observed_at:23,base_sha256:base,head_revision:1,head_sha256:payload_sha256,
  history:{page:0,page_size:5,total:1,items:[current]},suggestion:null,read_only:true,local_candidate_checked:true,revision_written:false,approval_written:false,
  draft_written:false,semantic_accuracy_verified:false,platform_contacted:false,publication_permission_verified:false,published:false,publishing_enabled:false};
const history=PB(browseRaw,historyRequest);
assert.equal(history.history.items.length,1);
assert.equal(MM(saved,history),true);
assert.equal(MM(P(raw,open),history),false);
assert.equal(MM({...saved,observed_at:24},history),false);
assert.equal(MB(saved,"history",200),null);
assert.equal(VB({...historyRequest,confirmed:true}),false);
for(const bad of [{...browseRaw,head_sha256:base},{...browseRaw,history:{...browseRaw.history,page:1}},
  {...browseRaw,history:{...browseRaw.history,items:[{...current,revision:2}]}},{...browseRaw,history:{...browseRaw.history,items:[{...current,sha256:base}]}},
  {...browseRaw,history:{...browseRaw.history,total:2}},{...browseRaw,revision_written:true},{...browseRaw,published:true}])assert.throws(()=>PB(bad,historyRequest));
const suggestRequest=MB(saved,"suggest");
const exactCue={title:"Example.",description:"Example.",hashtags:[]};
const suggestionRaw={...browseRaw,mode:"suggest",history:null,suggestion:{base_sha256:base,method:"extractive_fixture_v1",requires_review:true,publishing_enabled:false,metadata:exactCue,reason:null}};
assert.deepEqual(PB(suggestionRaw,suggestRequest).suggestion.metadata,exactCue);
assert.equal(PB({...suggestionRaw,suggestion:{...suggestionRaw.suggestion,metadata:null,reason:"no_supported_cue"}},suggestRequest).suggestion.metadata,null);
for(const bad of [{...suggestionRaw,suggestion:{...suggestionRaw.suggestion,requires_review:false}},
  {...suggestionRaw,suggestion:{...suggestionRaw.suggestion,metadata:{...exactCue,description:"Invented"}}},
  {...suggestionRaw,suggestion:{...suggestionRaw.suggestion,metadata:{...exactCue,hashtags:["#Example"]}}},
  {...suggestionRaw,suggestion:{...suggestionRaw.suggestion,metadata:null}},{...suggestionRaw,approval_written:true}])assert.throws(()=>PB(bad,suggestRequest));
console.log("Metadata history and exact cue browse assertions passed");

const {validManualMetadata:validDenseMetadata}=await loadContract(new URL("../src/metadataAuthoringContract.ts",import.meta.url));
for(const hashtags of [new Array(1),[,"#fixture"],["#fixture",,]])assert.equal(validDenseMetadata({title:"Fixture",description:"",hashtags},"youtube"),false);
assert.equal(validDenseMetadata({title:"Fixture",description:"",hashtags:["#fixture"]},"youtube"),true);
