import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import ts from "./typescript-loader.mjs";
const source=readFileSync(new URL('../src/clipConsistency.ts',import.meta.url),'utf8');
const compiled=ts.transpileModule(source,{compilerOptions:{target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.ES2022},reportDiagnostics:true});
assert.deepEqual(compiled.diagnostics,[]);
const {validClipConsistency:V,fixedClipProfiles}=await import('data:text/javascript;base64,'+Buffer.from(compiled.outputText).toString('base64'));
let cases=0;const check=(actual,expected)=>{assert.equal(actual,expected);cases++;};
const base=['timeline_revision_render_integration_pending','native_media_geometry_and_encoder_unverified'];
for(const profile of fixedClipProfiles){
  const dynamic=profile.startsWith('vertical-subject'),style=profile.includes('-outline-')?'outline':profile.includes('-box-')?'box':profile.includes('-word-highlight-')?'word-highlight':profile.includes('-word-pop-')?'word-pop':null;
  const summary={duration_ms:4000,original_start_ms:1000,original_end_ms:5000,encoder:profile.includes('-nvenc-')?'h264_nvenc':'libx264',caption_style:style,output_dimensions:profile.startsWith('source-')?null:[1080,1920],crop_keyframe_count:dynamic?1:0};
  const notes=[...base,...(dynamic?['manual_keyframe_render_semantics_unverified']:[]),...(style?['trim_relative_caption_compatibility_unverified']:[])];
  check(V('timeline',{profile},summary,notes),true);
  check(V('timeline',{profile},{...summary,encoder:summary.encoder==='libx264'?'h264_nvenc':'libx264'},notes),false);
  check(V('timeline',{profile},{...summary,crop_keyframe_count:dynamic?0:1},notes),false);
  check(V('timeline',{profile},{...summary,output_dimensions:profile.startsWith('source-')?[1080,1920]:null},notes),false);
}
const options={profile:'vertical-crop-outline-h264-aac-v1',template_id:null},composition={duration_ms:2000,trim_offset_ms:1000,caption_style:'outline',branding_checked:false},cn=[...base,'native_caption_layout_and_fonts_unverified'];
check(V('composition',options,composition,cn),true);check(V('composition',options,{...composition,caption_style:'box'},cn),false);check(V('composition',options,{...composition,trim_offset_ms:119000},cn),false);check(V('composition',options,composition,base),false);
const e={state:'exported',campaign_paused:false,candidate_review_matches:true,source_record_digest_matches:true,permission_record_status:'recorded',recorded_profile:'source-h264-aac-v1',recorded_duration_seconds:4,expected_candidate_duration_seconds:4,recorded_dimensions:[320,180],recorded_size_bytes:100,crop_record_status:'not_linked',caption_record_status:'not_linked',duplicate_records_at_least:0,integrity:'verified'};
const ev=(patch,notes,verify=true)=>V('export',{verify_bytes:verify},{...e,...patch},notes);
check(ev({},[]),true);check(ev({permission_record_status:'revoked'},['permission_revoked']),true);check(ev({permission_record_status:'revoked'},[]),false);check(ev({integrity:'changed'},['output_changed']),true);check(ev({integrity:'changed'},[]),false);check(ev({integrity:'verified'},[],false),false);check(ev({integrity:'not_checked'},[],false),true);check(ev({integrity:'not_checked'},[]),false);check(ev({integrity:'not_checked',recorded_size_bytes:null},['recorded_size_outside_limit','output_verification_not_attempted']),true);check(ev({recorded_duration_seconds:4.5},[]),false);check(ev({recorded_duration_seconds:4.5},['recorded_duration_mismatch']),true);check(ev({recorded_profile:'vertical-crop-h264-aac-v1'},['recorded_geometry_mismatch']),true);check(ev({recorded_profile:'vertical-crop-h264-aac-v1'},[]),false);check(ev({duplicate_records_at_least:1},[]),false);check(ev({duplicate_records_at_least:1},['recorded_duplicate']),true);
console.log(`${cases} clip consistency behavior assertions passed`);
