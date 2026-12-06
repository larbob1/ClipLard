import assert from "node:assert/strict";
import {loadContract} from "./contract-loader.mjs";
const {defaultExportPreset:D,validExportPreset:V,parseExportCompatibility:P,exportPresetForm:F,parseExportPresetForm:G,matchesExportPreset:M}=await loadContract(new URL("../src/exportCompatibilityContract.ts",import.meta.url));
const a="a".repeat(32),b="b".repeat(32),h="a".repeat(64);
const d={id:a,campaign_id:b,clip_id:a,account_id:b,platform:"youtube",payload_sha256:h,created_at:10,metadata:{title:"Example",description:"Offline"}};
const p={...D("youtube"),aspect:"16:9"};
const report={schema_version:1,draft_id:a,preset:p,preset_sha256:h,recorded_video:{width:320,height:180,duration_ms:4000},caption_basis:"proposed_transcript_cues",caption_count:1,max_caption_chars:8,title_chars:7,description_chars:7,cover:null,compatible_with_fixture:true,reasons:[],fixture_limits_only:true,native_media_probe:false,publication_permission_verified:false,publishing_enabled:false};
const v={schema_version:1,campaign_id:b,draft_id:a,draft_sha256:h,report,read_only:true,simulated:true,cover_inspection_performed:false,draft_written:false,platform_contacted:false,publishing_enabled:false};
for(const platform of ["youtube","instagram","facebook","tiktok","snapchat"])assert.equal(V(D(platform),platform),true);
assert.equal(D("snapchat").max_title_chars,80);
assert.equal(D("snapchat").max_description_chars,250);
assert.throws(()=>D("unknown"));
for(const bad of [{...p,extra:true},{...p,schema_version:true},{...p,platform:"tiktok"},{...p,aspect:"3:2"},{...p,min_duration_ms:0},{...p,max_duration_ms:999},{...p,max_title_chars:101},{...p,max_description_chars:5001},{...p,max_caption_chars:501},{...p,cover_required:1}])assert.equal(V(bad,"youtube"),false);
assert.equal(P(v,d,p).compatible_with_fixture,true);
const strict={...p,aspect:"9:16",min_duration_ms:5000,max_title_chars:1,max_description_chars:0,max_caption_chars:1,cover_required:true};
const reasons=["aspect_mismatch","duration_outside_preset","title_too_long","description_too_long","caption_too_long","cover_required"];
assert.deepEqual(P({...v,report:{...report,preset:strict,compatible_with_fixture:false,reasons}},d,strict).reasons,reasons);
for(const bad of [{...v,extra:"path"},{...v,campaign_id:a},{...v,draft_sha256:"b".repeat(64)},{...v,cover_inspection_performed:true},{...v,platform_contacted:true},{...v,draft_written:true}])assert.throws(()=>P(bad,d,p));
for(const bad of [{...report,extra:"path"},{...report,draft_id:b},{...report,preset:D("youtube")},{...report,preset_sha256:"bad"},{...report,recorded_video:{...report.recorded_video,width:0}},{...report,recorded_video:{...report.recorded_video,duration_ms:120251}},{...report,caption_count:10001},{...report,caption_count:0},{...report,title_chars:8},{...report,description_chars:8},{...report,cover:{}},{...report,native_media_probe:true},{...report,publication_permission_verified:true},{...report,compatible_with_fixture:false},{...report,reasons:["cover_required"]}])assert.throws(()=>P({...v,report:bad},d,p));
assert.equal(P({...v,report:{...report,caption_count:0,max_caption_chars:0}},d,p).caption_count,0);
assert.throws(()=>P({...v,report:{...report,caption_basis:"approved_export_revision",caption_count:2001}},d,p));
assert.throws(()=>P({...v,report:{...report,preset:strict,compatible_with_fixture:false,reasons:[...reasons].reverse()}},d,strict));
console.log("Export compatibility contract assertions passed");

const form=F(p);
assert.deepEqual(G("youtube",form),p);
for(const platform of ["youtube","instagram","facebook","tiktok","snapchat"])assert.deepEqual(G(platform,F(D(platform))),D(platform));
for(const value of [""," 1000","1000 ","01000","1e3","0x400","+1000","1000.0","-1","1000000",1000])assert.equal(G("youtube",{...form,min_duration_ms:value}),null);
assert.equal(G("youtube",{...form,max_duration_ms:"999"}),null);
assert.equal(G("youtube",{...form,min_duration_ms:"60001"}),null);
assert.equal(G("youtube",{...form,max_title_chars:"101"}),null);
assert.equal(G("youtube",{...form,max_description_chars:"0"}).max_description_chars,0);
assert.equal(G("snapchat",{...F(D("snapchat")),max_description_chars:"251"}),null);
assert.equal(G("youtube",{...form,cover_required:"true"}),null);
assert.equal(G("youtube",{...form,aspect:"2:3"}),null);
assert.equal(G("youtube",{...form,extra:"x"}),null);
assert.equal(M(p,{...p}),true);
for(const change of [{aspect:"9:16"},{max_caption_chars:85},{cover_required:true},{min_duration_ms:2000},{max_title_chars:99},{max_duration_ms:59000},{max_description_chars:4999}])assert.equal(M(p,{...p,...change}),false);
console.log("33 export preset form and result scope assertions passed");

for(const video of [null,[],{width:"320",height:180,duration_ms:4000},{width:320,height:"180",duration_ms:4000},
  {width:320,height:180,duration_ms:"4000"},{width:320,height:180,duration_ms:4000.5},{width:320,height:180,duration_ms:4000,extra:true}]){
  assert.throws(()=>P({...v,report:{...report,recorded_video:video}},d,p));
}
