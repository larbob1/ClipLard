import assert from "node:assert/strict";
import {loadContract} from "./contract-loader.mjs";
const {parseDraftReferences:P,selectDraftReview:S,parseDraftCompatibility:C,validDraftReviewOptions:V,selectedCompatibilityOptions:U,parseMockDraftPreview:M}=await loadContract(new URL("../src/draftReviewContract.ts",import.meta.url));
const a="a".repeat(32),b="b".repeat(32),c="c".repeat(32),h="a".repeat(64),h2="b".repeat(64);
const d={id:a,campaign_id:b,clip_id:c,account_id:a,platform:"youtube",payload_sha256:h,created_at:10,metadata:{title:"Old",description:"Original"}};
const head={revision:1,sha256:h2,created_at:10,approved_at:12};
const tr={target_language:"es",...head};
const raw={schema_version:1,campaign_id:b,draft_id:a,clip_id:c,account_id:a,candidate_id:c,platform:"youtube",draft_sha256:h,draft_created_at:10,observed_at:20,metadata:head,translations:[tr],translations_truncated:false,read_only:true,simulated:true,payload_integrity_checked:false,local_eligibility_checked:false,account_readiness_checked:false,publication_permission_verified:false,publishing_enabled:false};
const refs=P(raw,d),o=S(d,refs,null),ot=S(d,refs,"es");
assert.equal(V(d,o),true);assert.equal(V(d,ot),true);
assert.equal(S(d,refs,"fr"),null);assert.equal(S(d,null,null),null);
assert.equal(S({...d,payload_sha256:h2},refs,null),null);
assert.equal(S(d,P({...raw,metadata:{...head,approved_at:null}},d),null),null);
assert.equal(S(d,P({...raw,translations:[{...tr,approved_at:null}]},d),"es"),null);
for(const bad of [{...raw,campaign_id:a},{...raw,draft_id:b},{...raw,clip_id:a},{...raw,account_id:b},{...raw,platform:"tiktok"},{...raw,draft_sha256:h2},{...raw,observed_at:9},{...raw,extra:"private"},{...raw,metadata:{...head,revision:1001}},{...raw,metadata:{...head,approved_at:9}},{...raw,translations:[tr,tr]},{...raw,translations:[{...tr,target_language:"und"}]},{...raw,translations_truncated:true},{...raw,publishing_enabled:true},{...raw,payload_integrity_checked:true}])assert.throws(()=>P(bad,d));
for(const bad of [{...o,metadata_revision:0},{...o,draft_sha256:h2},{...o,translation_revision:1},{...ot,target_language:"EN"},{...ot,translation_sha256:null},{...o,extra:true}])assert.equal(V(d,bad),false);
const result={schema_version:1,campaign_id:b,draft_id:a,draft_sha256:h,export_provenance_sha256:h2,account_revision:2,platform:"youtube",metadata_revision:1,metadata_sha256:h2,translation:null,review_sha256:h,status:"review_only",title_matches:true,description_matches:false,draft_metadata_matches:false,proposed_metadata:{title:"Old",description:"New"},reviewed_hashtags:["#Example"],hashtags_applied:false,metadata_origin:"manual",extractive_match:false,semantic_accuracy_verified:false,translated_metadata_supported:false,translation_is_subtitles_only:true,local_source_and_export_checked:true,read_only:true,draft_written:false,platform_contacted:false,simulated:true,publication_permission_verified:false,published:false,publishing_enabled:false};
assert.equal(C(result,d,o).description_matches,false);
const translated={target_language:"es",revision:1,sha256:h2,source_sha256:h,subtitle_payload_sha256:h,cue_count:1,duration_ms:4000};
assert.deepEqual(C({...result,translation:translated},d,ot).translation,translated);
for(const bad of [{...result,title_matches:false},{...result,draft_metadata_matches:true},{...result,metadata_sha256:h},{...result,platform:"tiktok"},{...result,draft_written:true},{...result,published:true},{...result,reviewed_hashtags:["#Example","#example"]},{...result,metadata_origin:"extractive_fixture_v1"},{...result,proposed_metadata:{title:"Old",description:"New",private:"x"}},{...result,proposed_metadata:{title:"Old",description:"\u0000"}},{...result,translation:translated},{...result,semantic_accuracy_verified:true}])assert.throws(()=>C(bad,d,o));
for(const t of [{...translated,target_language:"fr"},{...translated,revision:2},{...translated,cue_count:2001},{...translated,subtitle_payload_sha256:"bad"}])assert.throws(()=>C({...result,translation:t},d,ot));
console.log("Draft review contract assertions passed");

assert.equal(U(d,refs,"none",""),null);
assert.equal(U(d,refs,"none","es"),null);
assert.deepEqual(U(d,refs,"metadata",""),o);
assert.equal(U(d,refs,"metadata","es"),null);
assert.equal(U(d,refs,"subtitles",""),null);
assert.deepEqual(U(d,refs,"subtitles","es"),ot);
assert.equal(U(d,refs,"subtitles","fr"),null);
assert.equal(U(d,null,"metadata",""),null);
assert.equal(U({...d,id:b},refs,"metadata",""),null);
assert.equal(U(d,P({...raw,metadata:{...head,approved_at:null}},d),"metadata",""),null);
assert.equal(U(d,P({...raw,translations:[{...tr,approved_at:null}]},d),"subtitles","es"),null);
assert.equal(U(d,refs,"unexpected","es"),null);
console.log("12 explicit draft compatibility selection assertions passed");

const mock={draft:{...d,simulated:true,publishing_enabled:false},mock_ready:true,reasons:[],local_check_only:true,publication_permission_verified:false,published:false,publishing_enabled:false};
assert.deepEqual(M(mock,b,a),mock);
const reasons=["mock_account_not_ready","provenance_changed","local_eligibility_or_integrity_failed"];
for(const reason of reasons)assert.equal(M({...mock,mock_ready:false,reasons:[reason]},b,a).mock_ready,false);
for(const reason of reasons.slice(1))assert.equal(M({...mock,mock_ready:false,reasons:[reasons[0],reason]},b,a).reasons.length,2);
for(const bad of [{...mock,extra:"private"},{...mock,draft:{...mock.draft,extra:"path"}},
 {...mock,draft:{...mock.draft,metadata:{...d.metadata,extra:"private"}}},
 {...mock,draft:{...mock.draft,metadata:{title:"x".repeat(101),description:""}}},
 {...mock,draft:{...mock.draft,metadata:{title:"Valid",description:"x".repeat(5001)}}},
 {...mock,draft:{...mock.draft,metadata:{title:" ",description:""}}},
 {...mock,draft:{...mock.draft,created_at:4102444801}},
 {...mock,draft:{...mock.draft,platform:"unknown"}},{...mock,draft:{...mock.draft,id:c}},
 {...mock,draft:{...mock.draft,account_id:"bad"}},{...mock,draft:{...mock.draft,payload_sha256:"bad"}},
 {...mock,draft:{...mock.draft,simulated:false}},{...mock,draft:{...mock.draft,publishing_enabled:true}},
 {...mock,publication_permission_verified:true},{...mock,published:true},{...mock,publishing_enabled:true},
 {...mock,mock_ready:false},{...mock,reasons:[reasons[0]]},
 {...mock,mock_ready:false,reasons:[reasons[0],reasons[0]]},
 {...mock,mock_ready:false,reasons:[reasons[1],reasons[2]]},
 {...mock,mock_ready:false,reasons:[reasons[1],reasons[0]]},
 {...mock,mock_ready:false,reasons:["unknown"]}])assert.throws(()=>M(bad,b,a));
assert.throws(()=>M(mock,a,a));
assert.throws(()=>M(mock,b,c));
const projected=M(mock,b,a);
assert.notEqual(projected.draft,mock.draft);
assert.notEqual(projected.draft.metadata,mock.draft.metadata);
assert.notEqual(projected.reasons,mock.reasons);
console.log("33 strict mock preview assertions passed");
