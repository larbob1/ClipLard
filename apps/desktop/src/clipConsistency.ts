const layouts:Record<string,string|null>={
  source:null,'vertical-subject':null,'vertical-subject-outline':'outline','vertical-subject-box':'box',
  'vertical-crop':null,'vertical-pad':null,'vertical-crop-loudnorm':null,'vertical-split':null,'vertical-blur':null,
  'vertical-crop-outline':'outline','vertical-pad-box':'box','vertical-crop-word-highlight':'word-highlight','vertical-crop-word-pop':'word-pop'
};
export const fixedClipProfiles=Object.keys(layouts).flatMap(p=>[p+'-h264-aac-v1',p+'-nvenc-aac-v1']);
export function describeClipProfile(value:unknown){
  if(typeof value!=='string'||!fixedClipProfiles.includes(value))return null;
  const stem=value.replace(/-(?:h264|nvenc)-aac-v1$/,'');
  return {style:layouts[stem],vertical:stem!=='source',dynamic:stem==='vertical-subject'||stem.startsWith('vertical-subject-'),encoder:value.endsWith('-nvenc-aac-v1')?'h264_nvenc':'libx264'};
}
export function validClipReviewProfile(mode:string,value:unknown):boolean{
  const p=describeClipProfile(value);
  return p!==null&&(mode==="timeline"||mode==="composition"&&p.style!==null);
}
export function profilesForClipReview(mode:string):string[]{
  return fixedClipProfiles.filter(value=>validClipReviewProfile(mode,value));
}
export function retainClipReviewProfile(mode:string,value:string):string{
  return validClipReviewProfile(mode,value)?value:"";
}
const vertical=(v:unknown)=>Array.isArray(v)&&v.length===2&&v[0]===1080&&v[1]===1920;
const integer=(v:unknown):v is number=>typeof v==='number'&&Number.isSafeInteger(v)&&v>=0;

// Additional consistency checks after structural validation. Never grants authorization.
export function validClipConsistency(mode:string,options:Record<string,unknown>,s:Record<string,unknown>,notes:string[]):boolean{
  const has=(code:string)=>notes.includes(code);
  const exactNotes=(expected:string[])=>notes.length===expected.length&&expected.every(has);
  if(mode==='timeline'||mode==='composition'){
    const p=describeClipProfile(options.profile);
    if(!p||!integer(s.duration_ms)||s.duration_ms<1000||s.duration_ms>120000||s.caption_style!==p.style)return false;
    const expected=['timeline_revision_render_integration_pending','native_media_geometry_and_encoder_unverified'];
    if(p.dynamic)expected.push('manual_keyframe_render_semantics_unverified');
    if(mode==='timeline'){
      if(p.style!==null)expected.push('trim_relative_caption_compatibility_unverified');
      return s.encoder===p.encoder&&(p.vertical?vertical(s.output_dimensions):s.output_dimensions===null)&&integer(s.crop_keyframe_count)&&s.crop_keyframe_count<=120&&(s.crop_keyframe_count>0)===p.dynamic&&integer(s.original_start_ms)&&integer(s.original_end_ms)&&s.original_end_ms-s.original_start_ms<=120000&&exactNotes(expected);
    }
    expected.push('native_caption_layout_and_fonts_unverified');
    if(options.template_id!==null)expected.push('branding_render_integration_pending');
    return p.style!==null&&integer(s.trim_offset_ms)&&s.trim_offset_ms+s.duration_ms<=120000&&s.branding_checked===(options.template_id!==null)&&exactNotes(expected);
  }
  if(mode!=='export')return false;
  const p=describeClipProfile(s.recorded_profile),duration=s.recorded_duration_seconds,target=s.expected_candidate_duration_seconds;
  const invalidDuration=typeof duration!=='number'||duration<=0||duration>120.25||typeof target!=='number'||Math.abs(duration-target)>0.25;
  if(has('export_not_finalized')!==(s.state!=='exported')||has('campaign_paused')!==s.campaign_paused||has('candidate_review_changed')!==(s.candidate_review_matches===false)||has('recorded_source_digest_mismatch')!==(s.source_record_digest_matches===false))return false;
  for(const state of ['revoked','unverified','expired'])if(has('permission_'+state)!==(s.permission_record_status===state))return false;
  if(has('unknown_recorded_profile')!==(p===null)||has('recorded_size_outside_limit')!==(s.recorded_size_bytes===null)||has('recorded_duration_mismatch')!==invalidDuration||has('recorded_geometry_mismatch')!==(s.recorded_dimensions===null||!!p?.vertical&&!vertical(s.recorded_dimensions)))return false;
  if(has('crop_payload_missing_or_changed')!==(s.crop_record_status==='missing_or_changed')||has('caption_revision_missing_or_changed')!==(s.caption_record_status==='missing_or_changed')||has('recorded_duplicate')!==(typeof s.duplicate_records_at_least==='number'&&s.duplicate_records_at_least>0))return false;
  if(p&&p.dynamic!==(s.crop_record_status!=='not_linked')&&!has('recorded_crop_reference_invalid'))return false;
  if(p&&s.caption_record_status!=='missing_or_changed'&&(p.style!==null)!==(s.caption_record_status!=='not_linked')&&!has('recorded_caption_reference_invalid'))return false;
  const requested=options.verify_bytes===true&&s.state==='exported',unavailable=s.recorded_size_bytes===null||has('invalid_recorded_output_digest');
  if(has('output_verification_not_attempted')!==(requested&&unavailable)||(s.integrity==='not_checked')!==(!requested||unavailable))return false;
  for(const state of ['changed','missing','unavailable'])if(has('output_'+state)!==(s.integrity===state))return false;
  return true;
}
