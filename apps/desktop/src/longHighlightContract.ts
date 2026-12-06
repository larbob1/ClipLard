// Initial desktop review deliberately uses the offline heuristic without custom keywords.
// The CLI retains its existing keyword support. These checks do not recompute hashes.
export interface LongHighlightSettings {min_ms:number;target_ms:number;max_ms:number;limit:number}
export interface LongHighlightProposal {
  start_ms:number;end_ms:number;score:number;speech_coverage:number;keyword_matches:0;
  sentence_ending:boolean;proposal_sha256:string;
}
export interface LongHighlightReview {
  schema_version:1;run_id:string;campaign_id:string;journal_sha256:string;review_sha256:string;
  attempt_evidence_sha256:string;all_completed_windows_have_evidence:boolean;expected_review_matched:boolean;
  audio_ms:number;simulated:boolean;method:"heuristic-v1";context_segments_discarded:number;
  overlapping_segments_discarded:number;candidates:LongHighlightProposal[];
  proposal_ids_are_advisory:true;candidate_creation_authorized:false;runtime_verified:false;publishing_enabled:false;
}
const object=(v:unknown):v is Record<string,unknown>=>typeof v==="object"&&v!==null&&!Array.isArray(v);
const integer=(v:unknown,min:number,max:number):v is number=>typeof v==="number"&&Number.isSafeInteger(v)&&v>=min&&v<=max;
const hex=(v:unknown,n:number):v is string=>typeof v==="string"&&v.length===n&&!/[^0-9a-f]/.test(v);
const exact=(v:Record<string,unknown>,keys:readonly string[])=>Object.keys(v).length===keys.length&&keys.every(k=>Object.hasOwn(v,k));
export function validateLongHighlightSelection(campaignId:string,runId:string,settings:LongHighlightSettings,expected:string|null):void{
  if(!hex(campaignId,32)||!hex(runId,32)||(expected!==null&&!hex(expected,64))||
    !object(settings)||!exact(settings,["min_ms","target_ms","max_ms","limit"])||
    !integer(settings.min_ms,1000,120000)||!integer(settings.target_ms,settings.min_ms,120000)||
    !integer(settings.max_ms,settings.target_ms,120000)||!integer(settings.limit,1,50))
    throw Error("Invalid long highlight selection");
}
export function parseLongHighlightReview(v:unknown,campaignId:string,runId:string,settings:LongHighlightSettings,expected:string|null):LongHighlightReview{
  validateLongHighlightSelection(campaignId,runId,settings,expected);
  if(!object(v)||!exact(v,["schema_version","run_id","campaign_id","journal_sha256","review_sha256",
    "attempt_evidence_sha256","all_completed_windows_have_evidence","expected_review_matched","audio_ms",
    "simulated","method","context_segments_discarded","overlapping_segments_discarded","candidates",
    "proposal_ids_are_advisory","candidate_creation_authorized","runtime_verified","publishing_enabled"])||
    v.schema_version!==1||v.campaign_id!==campaignId||v.run_id!==runId||
    !hex(v.journal_sha256,64)||!hex(v.review_sha256,64)||!hex(v.attempt_evidence_sha256,64)||
    v.expected_review_matched!==(expected!==null)||(expected!==null&&v.review_sha256!==expected)||
    typeof v.simulated!=="boolean"||typeof v.all_completed_windows_have_evidence!=="boolean"||
    (v.simulated&&v.all_completed_windows_have_evidence)||v.method!=="heuristic-v1"||
    !integer(v.audio_ms,1,7200000)||!integer(v.context_segments_discarded,0,100000)||
    !integer(v.overlapping_segments_discarded,0,100000)||v.context_segments_discarded+v.overlapping_segments_discarded>100000||
    !Array.isArray(v.candidates)||v.candidates.length>settings.limit||
    v.proposal_ids_are_advisory!==true||v.candidate_creation_authorized!==false||v.runtime_verified!==false||v.publishing_enabled!==false)
    throw Error("Invalid long highlight response");
  const accepted:LongHighlightProposal[]=[];
  const ids=new Set<string>();
  for(const item of v.candidates){
    if(!object(item)||!exact(item,["start_ms","end_ms","score","speech_coverage","keyword_matches","sentence_ending","proposal_sha256"])||
      !integer(item.start_ms,0,v.audio_ms-1)||!integer(item.end_ms,item.start_ms+settings.min_ms,v.audio_ms)||
      item.end_ms-item.start_ms>settings.max_ms||!integer(item.score,0,100)||
      typeof item.speech_coverage!=="number"||!Number.isFinite(item.speech_coverage)||item.speech_coverage<0||item.speech_coverage>1||
      item.keyword_matches!==0||typeof item.sentence_ending!=="boolean"||!hex(item.proposal_sha256,64)||ids.has(item.proposal_sha256))
      throw Error("Invalid long highlight proposal");
    // Coverage is rounded to four decimals before transmission, while the
    // scorer uses unrounded coverage and Python's rounding. Allow that error.
    const fit=Math.max(0,1-Math.abs(item.end_ms-item.start_ms-settings.target_ms)/settings.target_ms);
    const score=60*item.speech_coverage+30*fit+(item.sentence_ending?10:0);
    if(Math.abs(item.score-score)>0.504)throw Error("Invalid long highlight score");
    const candidate=item as unknown as LongHighlightProposal;
    const previous=accepted.at(-1);
    if((previous&&(candidate.score>previous.score||(candidate.score===previous.score&&candidate.start_ms<previous.start_ms)))||
      accepted.some(p=>candidate.start_ms<p.end_ms&&candidate.end_ms>p.start_ms))
      throw Error("Invalid long highlight ordering or overlap");
    accepted.push(candidate);ids.add(candidate.proposal_sha256);
  }
  return v as unknown as LongHighlightReview;
}

export type ProposalBlocker="simulated_run"|"attempt_evidence_incomplete"|"legacy_transcript_duration_exceeded"|
  "runtime_not_verified"|"media_duration_not_verified"|"production_lineage_adapter_missing";
export interface LongProposalPreflight {
  schema_version:1;campaign_id:string;run_id:string;journal_sha256:string;review_sha256:string;attempt_evidence_sha256:string;
  proposal:LongHighlightProposal;audio_ms:number;simulated:boolean;all_completed_windows_have_evidence:boolean;
  exact_review_matched:true;local_source_eligibility_checked:true;journal_payload_checks_passed:true;proposal_range_compatible:true;
  runtime_verified:false;media_duration_verified:false;production_lineage_verified:false;read_only:true;
  candidate_creation_authorized:false;publishing_enabled:false;blockers:ProposalBlocker[];
}
/** Compare against the exact previously validated review and selected proposal. */
export function parseLongProposalPreflight(v:unknown,review:LongHighlightReview,proposalSha256:string):LongProposalPreflight{
  const selected=review.candidates.find(p=>p.proposal_sha256===proposalSha256);
  if(!selected||!hex(proposalSha256,64))throw Error("Invalid long proposal selection");
  const blockers:ProposalBlocker[]=[];
  if(review.simulated)blockers.push("simulated_run");
  if(!review.all_completed_windows_have_evidence)blockers.push("attempt_evidence_incomplete");
  if(review.audio_ms>600000)blockers.push("legacy_transcript_duration_exceeded");
  blockers.push("runtime_not_verified","media_duration_not_verified","production_lineage_adapter_missing");
  if(!object(v)||!exact(v,["schema_version","campaign_id","run_id","journal_sha256","review_sha256","attempt_evidence_sha256",
    "proposal","audio_ms","simulated","all_completed_windows_have_evidence","exact_review_matched","local_source_eligibility_checked",
    "journal_payload_checks_passed","proposal_range_compatible","runtime_verified","media_duration_verified","production_lineage_verified",
    "read_only","candidate_creation_authorized","publishing_enabled","blockers"])||
    v.schema_version!==1||v.campaign_id!==review.campaign_id||v.run_id!==review.run_id||
    v.journal_sha256!==review.journal_sha256||v.review_sha256!==review.review_sha256||v.attempt_evidence_sha256!==review.attempt_evidence_sha256||
    v.audio_ms!==review.audio_ms||v.simulated!==review.simulated||v.all_completed_windows_have_evidence!==review.all_completed_windows_have_evidence||
    v.exact_review_matched!==true||v.local_source_eligibility_checked!==true||v.journal_payload_checks_passed!==true||
    v.proposal_range_compatible!==true||v.runtime_verified!==false||v.media_duration_verified!==false||v.production_lineage_verified!==false||
    v.read_only!==true||v.candidate_creation_authorized!==false||v.publishing_enabled!==false||
    !Array.isArray(v.blockers)||v.blockers.length!==blockers.length||!blockers.every((b,i)=>v.blockers instanceof Array&&v.blockers[i]===b))
    throw Error("Invalid long proposal preflight");
  const keys=["start_ms","end_ms","score","speech_coverage","keyword_matches","sentence_ending","proposal_sha256"] as const;
  const proposal=v.proposal;
  if(!object(proposal)||!exact(proposal,keys)||!keys.every(k=>proposal[k]===selected[k]))
    throw Error("Invalid long proposal evidence");
  return v as unknown as LongProposalPreflight;
}

export interface LongClipLineage {
  schema_version:1;kind:"advisory-clip-projection-v1";campaign_id:string;run_id:string;
  journal_sha256:string;review_sha256:string;proposal_sha256:string;attempt_evidence_sha256:string;
  config_sha256:string;permission_sha256:string;simulated:boolean;all_completed_windows_have_evidence:boolean;
  source_audio_ms:number;source_start_ms:number;source_end_ms:number;clip_audio_ms:number;
  clip_transcript_sha256:string;segment_count:number;word_count:number;lineage_sha256:string;
  expected_lineage_matched:boolean;read_only:true;runtime_verified:false;media_duration_verified:false;
  production_lineage_verified:false;legacy_insert_authorized:false;candidate_creation_authorized:false;publishing_enabled:false;
}
/** Exact comparison to validated history configuration and advisory review.
 * Digest syntax and comparison do not independently attest to payload bytes.
 */
export function parseLongClipLineage(v:unknown,review:LongHighlightReview,proposalSha256:string,configSha256:string,expected:string|null):LongClipLineage{
  const selected=review.candidates.find(p=>p.proposal_sha256===proposalSha256);
  if(!selected||!hex(proposalSha256,64)||!hex(configSha256,64)||(expected!==null&&!hex(expected,64)))
    throw Error("Invalid clip lineage selection");
  if(!object(v)||!exact(v,["schema_version","kind","campaign_id","run_id","journal_sha256","review_sha256","proposal_sha256",
    "attempt_evidence_sha256","config_sha256","permission_sha256","simulated","all_completed_windows_have_evidence",
    "source_audio_ms","source_start_ms","source_end_ms","clip_audio_ms","clip_transcript_sha256","segment_count","word_count",
    "lineage_sha256","expected_lineage_matched","read_only","runtime_verified","media_duration_verified","production_lineage_verified",
    "legacy_insert_authorized","candidate_creation_authorized","publishing_enabled"])||
    v.schema_version!==1||v.kind!=="advisory-clip-projection-v1"||v.campaign_id!==review.campaign_id||v.run_id!==review.run_id||
    v.journal_sha256!==review.journal_sha256||v.review_sha256!==review.review_sha256||v.proposal_sha256!==proposalSha256||
    v.attempt_evidence_sha256!==review.attempt_evidence_sha256||v.config_sha256!==configSha256||
    !hex(v.permission_sha256,64)||!hex(v.clip_transcript_sha256,64)||!hex(v.lineage_sha256,64)||
    v.expected_lineage_matched!==(expected!==null)||(expected!==null&&v.lineage_sha256!==expected)||
    v.simulated!==review.simulated||v.all_completed_windows_have_evidence!==review.all_completed_windows_have_evidence||
    v.source_audio_ms!==review.audio_ms||v.source_start_ms!==selected.start_ms||v.source_end_ms!==selected.end_ms||
    !integer(v.clip_audio_ms,1000,120000)||v.clip_audio_ms!==selected.end_ms-selected.start_ms||
    !integer(v.segment_count,1,64)||!integer(v.word_count,0,v.segment_count*2000)||
    v.read_only!==true||v.runtime_verified!==false||v.media_duration_verified!==false||v.production_lineage_verified!==false||
    v.legacy_insert_authorized!==false||v.candidate_creation_authorized!==false||v.publishing_enabled!==false)
    throw Error("Invalid clip lineage response");
  return v as unknown as LongClipLineage;
}

export interface AdvisoryLineageSave {
  schema_version:1;campaign_id:string;run_id:string;proposal_sha256:string;lineage_sha256:string;
  recorded_at:number;created:boolean;advisory_only:true;runtime_verified:false;media_duration_verified:false;
  production_lineage_verified:false;legacy_insert_authorized:false;candidate_creation_authorized:false;publishing_enabled:false;
}
/** Compare the response with the exact, previously validated advisory projection. */
export function parseAdvisoryLineageSave(v:unknown,lineage:LongClipLineage):AdvisoryLineageSave{
  if(!object(v)||!exact(v,["schema_version","campaign_id","run_id","proposal_sha256","lineage_sha256",
    "recorded_at","created","advisory_only","runtime_verified","media_duration_verified","production_lineage_verified",
    "legacy_insert_authorized","candidate_creation_authorized","publishing_enabled"])||
    v.schema_version!==1||v.campaign_id!==lineage.campaign_id||v.run_id!==lineage.run_id||
    v.proposal_sha256!==lineage.proposal_sha256||v.lineage_sha256!==lineage.lineage_sha256||
    !integer(v.recorded_at,0,4102444800)||typeof v.created!=="boolean"||v.advisory_only!==true||
    v.runtime_verified!==false||v.media_duration_verified!==false||v.production_lineage_verified!==false||
    v.legacy_insert_authorized!==false||v.candidate_creation_authorized!==false||v.publishing_enabled!==false)
    throw Error("Invalid advisory lineage save response");
  return v as unknown as AdvisoryLineageSave;
}

export type AdvisoryLineageItem=Omit<LongClipLineage,"expected_lineage_matched"|"read_only"|"runtime_verified"|
  "media_duration_verified"|"production_lineage_verified"|"legacy_insert_authorized"|"candidate_creation_authorized"|
  "publishing_enabled">&{recorded_at:number};
export interface AdvisoryLineageHistory {
  schema_version:1;campaign_id:string;campaign_paused:boolean;page:number;page_size:25;total:number;
  items:AdvisoryLineageItem[];read_only:true;historical_only:true;manifest_digests_checked:true;
  current_permission_verified:false;journal_revalidated:false;runtime_verified:false;media_duration_verified:false;
  production_lineage_verified:false;candidate_creation_authorized:false;publishing_enabled:false;
}
const historicalDigests=["journal_sha256","review_sha256","proposal_sha256","attempt_evidence_sha256",
  "config_sha256","permission_sha256","clip_transcript_sha256","lineage_sha256"] as const;
export function validateAdvisoryHistorySelection(campaignId:string,page:number):void{
  if(!hex(campaignId,32)||!integer(page,0,40000))throw Error("Invalid advisory history selection");
}
/** The backend checks the canonical manifest hashes; the desktop checks shape,
 * scope, ordering and bounds. Neither check grants current permission.
 */
export function parseAdvisoryLineageHistory(v:unknown,campaignId:string,requestedPage:number):AdvisoryLineageHistory{
  validateAdvisoryHistorySelection(campaignId,requestedPage);
  if(!object(v)||!exact(v,["schema_version","campaign_id","campaign_paused","page","page_size","total","items",
    "read_only","historical_only","manifest_digests_checked","current_permission_verified","journal_revalidated",
    "runtime_verified","media_duration_verified","production_lineage_verified","candidate_creation_authorized","publishing_enabled"])||
    v.schema_version!==1||v.campaign_id!==campaignId||typeof v.campaign_paused!=="boolean"||
    v.page_size!==25||!integer(v.total,0,1000000)||v.page!==Math.min(requestedPage,Math.max(0,Math.ceil(v.total/25)-1))||
    !integer(v.page,0,40000)||!Array.isArray(v.items)||v.items.length!==Math.min(25,v.total-v.page*25)||
    v.read_only!==true||v.historical_only!==true||v.manifest_digests_checked!==true||
    v.current_permission_verified!==false||v.journal_revalidated!==false||v.runtime_verified!==false||
    v.media_duration_verified!==false||v.production_lineage_verified!==false||
    v.candidate_creation_authorized!==false||v.publishing_enabled!==false)
    throw Error("Invalid advisory lineage history response");
  const ids=new Set<string>(),proposals=new Set<string>();
  let previous:AdvisoryLineageItem|undefined;
  for(const item of v.items){
    if(!object(item)||!exact(item,["schema_version","kind","campaign_id","run_id",...historicalDigests,
      "simulated","all_completed_windows_have_evidence","source_audio_ms","source_start_ms","source_end_ms",
      "clip_audio_ms","segment_count","word_count","recorded_at"])||
      item.schema_version!==1||item.kind!=="advisory-clip-projection-v1"||item.campaign_id!==campaignId||
      !hex(item.run_id,32)||!historicalDigests.every(k=>hex(item[k],64))||
      typeof item.simulated!=="boolean"||typeof item.all_completed_windows_have_evidence!=="boolean"||
      (item.simulated&&item.all_completed_windows_have_evidence)||
      !integer(item.source_audio_ms,1,7200000)||!integer(item.source_start_ms,0,item.source_audio_ms-1)||
      !integer(item.source_end_ms,item.source_start_ms+1,item.source_audio_ms)||
      !integer(item.clip_audio_ms,1000,120000)||item.clip_audio_ms!==item.source_end_ms-item.source_start_ms||
      !integer(item.segment_count,1,64)||!integer(item.word_count,0,item.segment_count*2000)||
      !integer(item.recorded_at,0,4102444800))
      throw Error("Invalid advisory lineage history item");
    const record=item as unknown as AdvisoryLineageItem;
    const proposal=record.run_id+":"+record.proposal_sha256;
    if(ids.has(record.lineage_sha256)||proposals.has(proposal)||
      (previous&&(record.recorded_at>previous.recorded_at||
        (record.recorded_at===previous.recorded_at&&record.lineage_sha256>=previous.lineage_sha256))))
      throw Error("Invalid advisory lineage history ordering or duplicate");
    ids.add(record.lineage_sha256);proposals.add(proposal);previous=record;
  }
  return v as unknown as AdvisoryLineageHistory;
}


export interface AdvisoryLineageLookup {
  schema_version:1;campaign_id:string;lineage_sha256:string;found:boolean;item:AdvisoryLineageItem|null;
  read_only:true;historical_only:true;manifest_digest_checked:boolean;current_permission_verified:false;
  journal_revalidated:false;runtime_verified:false;media_duration_verified:false;production_lineage_verified:false;
  candidate_creation_authorized:false;publishing_enabled:false;
}
export function validateAdvisoryLookupSelection(campaignId:string,lineageSha256:string):void{
  if(!hex(campaignId,32)||!hex(lineageSha256,64))throw Error("Invalid advisory lookup selection");
}
/** Reuse historical item validation; never interpret absence as a failed write. */
export function parseAdvisoryLineageLookup(v:unknown,campaignId:string,lineageSha256:string):AdvisoryLineageLookup{
  validateAdvisoryLookupSelection(campaignId,lineageSha256);
  if(!object(v)||!exact(v,["schema_version","campaign_id","lineage_sha256","found","item","read_only",
    "historical_only","manifest_digest_checked","current_permission_verified","journal_revalidated",
    "runtime_verified","media_duration_verified","production_lineage_verified","candidate_creation_authorized","publishing_enabled"])||
    v.schema_version!==1||v.campaign_id!==campaignId||v.lineage_sha256!==lineageSha256||
    typeof v.found!=="boolean"||v.manifest_digest_checked!==v.found||
    v.read_only!==true||v.historical_only!==true||v.current_permission_verified!==false||
    v.journal_revalidated!==false||v.runtime_verified!==false||v.media_duration_verified!==false||
    v.production_lineage_verified!==false||v.candidate_creation_authorized!==false||v.publishing_enabled!==false||
    (!v.found&&v.item!==null))
    throw Error("Invalid advisory lineage lookup response");
  if(v.found){
    const checked=parseAdvisoryLineageHistory({schema_version:1,campaign_id:campaignId,campaign_paused:false,
      page:0,page_size:25,total:1,items:[v.item],read_only:true,historical_only:true,manifest_digests_checked:true,
      current_permission_verified:false,journal_revalidated:false,runtime_verified:false,media_duration_verified:false,
      production_lineage_verified:false,candidate_creation_authorized:false,publishing_enabled:false},campaignId,0);
    if(checked.items[0].lineage_sha256!==lineageSha256)throw Error("Invalid advisory lookup item identity");
  }
  return v as unknown as AdvisoryLineageLookup;
}

/** Compare the complete historical manifest with the selected validated projection.
 * recorded_at is deliberately excluded: it is a historical storage timestamp.
 */
export function matchAdvisoryLineageItem(item:AdvisoryLineageItem,lineage:LongClipLineage):boolean{
  return item.schema_version===lineage.schema_version&&item.kind===lineage.kind&&
    item.campaign_id===lineage.campaign_id&&item.run_id===lineage.run_id&&
    historicalDigests.every(key=>item[key]===lineage[key])&&
    item.simulated===lineage.simulated&&
    item.all_completed_windows_have_evidence===lineage.all_completed_windows_have_evidence&&
    item.source_audio_ms===lineage.source_audio_ms&&item.source_start_ms===lineage.source_start_ms&&
    item.source_end_ms===lineage.source_end_ms&&item.clip_audio_ms===lineage.clip_audio_ms&&
    item.segment_count===lineage.segment_count&&item.word_count===lineage.word_count;
}


export type AdvisoryCaptionMode="segments"|"words"|"emphasis";
export interface AdvisoryCaptionSettings {trim_start_ms:number;trim_end_ms:number;mode:AdvisoryCaptionMode}
export interface AdvisoryCaptionCompatibility {
  schema_version:1;kind:"advisory-caption-trim-v1";campaign_id:string;run_id:string;review_sha256:string;
  proposal_sha256:string;lineage_sha256:string;clip_transcript_sha256:string;simulated:boolean;
  all_completed_windows_have_evidence:boolean;source_audio_ms:number;proposal_source_start_ms:number;
  proposal_source_end_ms:number;trim_start_ms:number;trim_end_ms:number;source_start_ms:number;
  source_end_ms:number;duration_ms:number;mode:AdvisoryCaptionMode;cue_count:number;cue_coverage_ms:number;
  cue_intervals_sha256:string;srt_sha256:string|null;srt_bytes:number;compatibility_sha256:string;
  expected_compatibility_matched:boolean;read_only:true;advisory_only:true;caption_timing_checked:true;
  srt_compatible:boolean;runtime_verified:false;media_duration_verified:false;editing_authorized:false;
  caption_export_authorized:false;candidate_creation_authorized:false;rendering_enabled:false;publishing_enabled:false;
}
export function validateAdvisoryCaptionSelection(lineage:LongClipLineage,settings:AdvisoryCaptionSettings,expected:string|null):void{
  if(!hex(lineage.campaign_id,32)||!hex(lineage.run_id,32)||!hex(lineage.lineage_sha256,64)||
    !integer(lineage.clip_audio_ms,1000,120000)||
    !object(settings)||!exact(settings,["trim_start_ms","trim_end_ms","mode"])||
    !integer(settings.trim_start_ms,0,lineage.clip_audio_ms-1000)||
    !integer(settings.trim_end_ms,settings.trim_start_ms+1000,lineage.clip_audio_ms)||
    !["segments","words","emphasis"].includes(settings.mode)||(expected!==null&&!hex(expected,64)))
    throw Error("Invalid advisory caption selection");
}
/** Validate against an already checked projection and the exact requested trim.
 * Hash syntax and equality do not independently verify subtitle payload bytes.
 */
export function parseAdvisoryCaptionCompatibility(v:unknown,lineage:LongClipLineage,
  settings:AdvisoryCaptionSettings,expected:string|null):AdvisoryCaptionCompatibility{
  validateAdvisoryCaptionSelection(lineage,settings,expected);
  const duration=settings.trim_end_ms-settings.trim_start_ms;
  if(!object(v)||!exact(v,["schema_version","kind","campaign_id","run_id","review_sha256","proposal_sha256",
    "lineage_sha256","clip_transcript_sha256","simulated","all_completed_windows_have_evidence","source_audio_ms",
    "proposal_source_start_ms","proposal_source_end_ms","trim_start_ms","trim_end_ms","source_start_ms","source_end_ms",
    "duration_ms","mode","cue_count","cue_coverage_ms","cue_intervals_sha256","srt_sha256","srt_bytes",
    "compatibility_sha256","expected_compatibility_matched","read_only","advisory_only","caption_timing_checked",
    "srt_compatible","runtime_verified","media_duration_verified","editing_authorized","caption_export_authorized",
    "candidate_creation_authorized","rendering_enabled","publishing_enabled"])||
    v.schema_version!==1||v.kind!=="advisory-caption-trim-v1"||v.campaign_id!==lineage.campaign_id||v.run_id!==lineage.run_id||
    v.review_sha256!==lineage.review_sha256||v.proposal_sha256!==lineage.proposal_sha256||
    v.lineage_sha256!==lineage.lineage_sha256||v.clip_transcript_sha256!==lineage.clip_transcript_sha256||
    v.simulated!==lineage.simulated||v.all_completed_windows_have_evidence!==lineage.all_completed_windows_have_evidence||
    v.source_audio_ms!==lineage.source_audio_ms||v.proposal_source_start_ms!==lineage.source_start_ms||
    v.proposal_source_end_ms!==lineage.source_end_ms||v.trim_start_ms!==settings.trim_start_ms||
    v.trim_end_ms!==settings.trim_end_ms||v.source_start_ms!==lineage.source_start_ms+settings.trim_start_ms||
    v.source_end_ms!==lineage.source_start_ms+settings.trim_end_ms||v.duration_ms!==duration||v.mode!==settings.mode||
    !integer(v.cue_count,0,Math.min(10000,duration,lineage.segment_count+lineage.word_count))||
    !integer(v.cue_coverage_ms,v.cue_count,duration)||!hex(v.cue_intervals_sha256,64)||
    !integer(v.srt_bytes,0,1048576)||v.srt_compatible!==(v.cue_count>0)||
    (v.cue_count===0?(v.cue_coverage_ms!==0||v.srt_bytes!==0||v.srt_sha256!==null):
      (v.srt_bytes===0||!hex(v.srt_sha256,64)))||
    !hex(v.compatibility_sha256,64)||v.expected_compatibility_matched!==(expected!==null)||
    (expected!==null&&v.compatibility_sha256!==expected)||v.read_only!==true||v.advisory_only!==true||
    v.caption_timing_checked!==true||v.runtime_verified!==false||v.media_duration_verified!==false||
    v.editing_authorized!==false||v.caption_export_authorized!==false||v.candidate_creation_authorized!==false||
    v.rendering_enabled!==false||v.publishing_enabled!==false)
    throw Error("Invalid advisory caption compatibility response");
  return v as unknown as AdvisoryCaptionCompatibility;
}
