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
export function matchAdvisoryLineageItem(item:AdvisoryLineageItem,lineage:LongClipLineage|AdvisoryLineageItem):boolean{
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


// Draft contracts are metadata-only. The backend reconstructs and hashes the
// evidence; these synchronous checks bind every field to the selected parent.
export interface AdvisoryEditRecipe extends LongHighlightSettings,AdvisoryCaptionSettings {
  schema_version:1;kind:"advisory-edit-recipe-v1";campaign_id:string;run_id:string;
  review_sha256:string;proposal_sha256:string;lineage_sha256:string;compatibility_sha256:string;
  source_audio_ms:number;proposal_source_start_ms:number;proposal_source_end_ms:number;
}
type DraftDisabled={runtime_verified:false;media_duration_verified:false;editing_authorized:false;
  caption_export_authorized:false;candidate_creation_authorized:false;rendering_enabled:false;publishing_enabled:false};
const draftDisabled=["runtime_verified","media_duration_verified","editing_authorized","caption_export_authorized",
  "candidate_creation_authorized","rendering_enabled","publishing_enabled"] as const;
const recipeKeys=["schema_version","kind","campaign_id","run_id","review_sha256","proposal_sha256",
  "lineage_sha256","compatibility_sha256","min_ms","target_ms","max_ms","limit","source_audio_ms",
  "proposal_source_start_ms","proposal_source_end_ms","trim_start_ms","trim_end_ms","mode"] as const;
type RecipeParent=Pick<LongClipLineage,"campaign_id"|"run_id"|"review_sha256"|"proposal_sha256"|"lineage_sha256"|
  "source_audio_ms"|"source_start_ms"|"source_end_ms"|"clip_audio_ms">;
export function parseAdvisoryEditRecipe(v:unknown,parent:RecipeParent):AdvisoryEditRecipe{
  if(!object(v)||!exact(v,recipeKeys)||v.schema_version!==1||v.kind!=="advisory-edit-recipe-v1"||
    !hex(v.campaign_id,32)||!hex(v.run_id,32)||!hex(v.review_sha256,64)||!hex(v.proposal_sha256,64)||
    !hex(v.lineage_sha256,64)||!hex(v.compatibility_sha256,64)||
    v.campaign_id!==parent.campaign_id||v.run_id!==parent.run_id||v.review_sha256!==parent.review_sha256||
    v.proposal_sha256!==parent.proposal_sha256||v.lineage_sha256!==parent.lineage_sha256||
    !integer(v.source_audio_ms,1,7200000)||!integer(v.proposal_source_start_ms,0,v.source_audio_ms-1)||
    !integer(v.proposal_source_end_ms,v.proposal_source_start_ms+1,v.source_audio_ms)||
    v.source_audio_ms!==parent.source_audio_ms||v.proposal_source_start_ms!==parent.source_start_ms||
    v.proposal_source_end_ms!==parent.source_end_ms||
    !integer(parent.clip_audio_ms,1000,120000)||parent.clip_audio_ms!==v.proposal_source_end_ms-v.proposal_source_start_ms||
    !integer(v.min_ms,1000,parent.clip_audio_ms)||!integer(v.target_ms,v.min_ms,120000)||
    !integer(v.max_ms,Math.max(v.target_ms,parent.clip_audio_ms),120000)||!integer(v.limit,1,50)||
    !integer(v.trim_start_ms,0,parent.clip_audio_ms-1000)||
    !integer(v.trim_end_ms,v.trim_start_ms+1000,parent.clip_audio_ms)||
    !["segments","words","emphasis"].includes(String(v.mode))||typeof v.mode!=="string")
    throw Error("Invalid advisory edit recipe");
  return v as unknown as AdvisoryEditRecipe;
}
/** Recipe fields are ASCII strings or integers, so sorted compact JSON agrees
 * with the backend canonical encoder. Never serialize unknown fields. */
export function canonicalAdvisoryEditRecipe(recipe:AdvisoryEditRecipe):string{
  const checked=parseAdvisoryEditRecipe(recipe,{...recipe,source_start_ms:recipe.proposal_source_start_ms,
    source_end_ms:recipe.proposal_source_end_ms,clip_audio_ms:recipe.proposal_source_end_ms-recipe.proposal_source_start_ms});
  const raw=JSON.stringify(checked,[...recipeKeys].sort());
  if(raw.length>4096)throw Error("Invalid advisory recipe size");
  return raw;
}
export function matchAdvisoryEditRecipe(a:AdvisoryEditRecipe,b:AdvisoryEditRecipe):boolean{
  return recipeKeys.every(k=>a[k]===b[k]);
}
export interface AdvisoryDraftPrepared extends DraftDisabled{
  schema_version:1;campaign_id:string;run_id:string;lineage_sha256:string;draft_sha256:string;recipe:AdvisoryEditRecipe;
  read_only:true;advisory_only:true;parent_manifest_checked:true;exact_compatibility_matched:true;
  journal_revalidated:true;local_source_eligibility_checked:true;
}
export function parseAdvisoryDraftPrepared(v:unknown,lineage:LongClipLineage,settings:LongHighlightSettings,
  compatibility:AdvisoryCaptionCompatibility):AdvisoryDraftPrepared{
  const trim={trim_start_ms:compatibility.trim_start_ms,trim_end_ms:compatibility.trim_end_ms,mode:compatibility.mode};
  validateLongHighlightSelection(lineage.campaign_id,lineage.run_id,settings,lineage.review_sha256);
  parseAdvisoryCaptionCompatibility(compatibility,lineage,trim,
    compatibility.expected_compatibility_matched?compatibility.compatibility_sha256:null);
  if(!object(v)||!exact(v,["schema_version","campaign_id","run_id","lineage_sha256","draft_sha256","recipe",
    "read_only","advisory_only","parent_manifest_checked","exact_compatibility_matched","journal_revalidated",
    "local_source_eligibility_checked",...draftDisabled])||v.schema_version!==1||v.campaign_id!==lineage.campaign_id||
    v.run_id!==lineage.run_id||v.lineage_sha256!==lineage.lineage_sha256||!hex(v.draft_sha256,64)||
    v.read_only!==true||v.advisory_only!==true||v.parent_manifest_checked!==true||
    v.exact_compatibility_matched!==true||v.journal_revalidated!==true||v.local_source_eligibility_checked!==true||
    !draftDisabled.every(k=>v[k]===false))throw Error("Invalid advisory draft preparation");
  const recipe=parseAdvisoryEditRecipe(v.recipe,lineage);
  if(recipe.compatibility_sha256!==compatibility.compatibility_sha256||
    !(["min_ms","target_ms","max_ms","limit"] as const).every(k=>recipe[k]===settings[k])||
    recipe.trim_start_ms!==trim.trim_start_ms||recipe.trim_end_ms!==trim.trim_end_ms||recipe.mode!==trim.mode)
    throw Error("Invalid advisory draft preparation settings");
  return v as unknown as AdvisoryDraftPrepared;
}
export interface AdvisoryDraftSave extends DraftDisabled{
  schema_version:1;campaign_id:string;run_id:string;lineage_sha256:string;compatibility_sha256:string;
  draft_sha256:string;recorded_at:number;created:boolean;advisory_only:true;
}
export function parseAdvisoryDraftSave(v:unknown,prepared:AdvisoryDraftPrepared):AdvisoryDraftSave{
  if(!object(v)||!exact(v,["schema_version","campaign_id","run_id","lineage_sha256","compatibility_sha256",
    "draft_sha256","recorded_at","created","advisory_only",...draftDisabled])||v.schema_version!==1||
    v.campaign_id!==prepared.campaign_id||v.run_id!==prepared.run_id||v.lineage_sha256!==prepared.lineage_sha256||
    v.compatibility_sha256!==prepared.recipe.compatibility_sha256||v.draft_sha256!==prepared.draft_sha256||
    !integer(v.recorded_at,0,4102444800)||typeof v.created!=="boolean"||v.advisory_only!==true||
    !draftDisabled.every(k=>v[k]===false))throw Error("Invalid advisory draft save response");
  return v as unknown as AdvisoryDraftSave;
}
export interface AdvisoryDraftItem {draft_sha256:string;recorded_at:number;recipe:AdvisoryEditRecipe}
type DraftHistorical=DraftDisabled&{schema_version:1;campaign_id:string;lineage_sha256:string;
  parent:AdvisoryLineageItem;parent_manifest_checked:true;read_only:true;historical_only:true;
  current_permission_verified:false;journal_revalidated:false};
export interface AdvisoryDraftHistory extends DraftHistorical{
  campaign_paused:boolean;page:number;page_size:25;total:number;items:AdvisoryDraftItem[];recipe_digests_checked:true;
}
export interface AdvisoryDraftLookup extends DraftHistorical{
  draft_sha256:string;found:boolean;item:AdvisoryDraftItem|null;recipe_digest_checked:boolean;
}
const historicalDraftKeys=["schema_version","campaign_id","lineage_sha256","parent","parent_manifest_checked",
  "read_only","historical_only","current_permission_verified","journal_revalidated",...draftDisabled] as const;
function draftParent(v:unknown,campaignId:string,lineageSha256:string):AdvisoryLineageItem{
  const result=parseAdvisoryLineageLookup({schema_version:1,campaign_id:campaignId,lineage_sha256:lineageSha256,
    found:true,item:v,read_only:true,historical_only:true,manifest_digest_checked:true,current_permission_verified:false,
    journal_revalidated:false,runtime_verified:false,media_duration_verified:false,production_lineage_verified:false,
    candidate_creation_authorized:false,publishing_enabled:false},campaignId,lineageSha256);
  if(result.item===null)throw Error("Invalid advisory draft parent");
  return result.item;
}
function draftItem(v:unknown,parent:AdvisoryLineageItem):AdvisoryDraftItem{
  if(!object(v)||!exact(v,["draft_sha256","recorded_at","recipe"])||!hex(v.draft_sha256,64)||
    !integer(v.recorded_at,parent.recorded_at,4102444800))throw Error("Invalid advisory draft item");
  parseAdvisoryEditRecipe(v.recipe,parent);
  return v as unknown as AdvisoryDraftItem;
}
function historicalDraft(v:Record<string,unknown>,campaignId:string,lineageSha256:string):AdvisoryLineageItem{
  if(v.schema_version!==1||v.campaign_id!==campaignId||v.lineage_sha256!==lineageSha256||
    v.parent_manifest_checked!==true||v.read_only!==true||v.historical_only!==true||
    v.current_permission_verified!==false||v.journal_revalidated!==false||!draftDisabled.every(k=>v[k]===false))
    throw Error("Invalid advisory draft history flags");
  return draftParent(v.parent,campaignId,lineageSha256);
}
export function parseAdvisoryDraftHistory(v:unknown,campaignId:string,lineageSha256:string,page:number):AdvisoryDraftHistory{
  validateAdvisoryLookupSelection(campaignId,lineageSha256);
  if(!integer(page,0,3)||!object(v)||!exact(v,[...historicalDraftKeys,"campaign_paused","page","page_size","total","items",
    "recipe_digests_checked"])||typeof v.campaign_paused!=="boolean"||v.page_size!==25||
    !integer(v.total,0,100)||!integer(v.page,0,3)||v.page!==Math.min(page,Math.max(0,Math.ceil(v.total/25)-1))||
    !Array.isArray(v.items)||v.items.length!==Math.min(25,v.total-v.page*25)||v.recipe_digests_checked!==true)
    throw Error("Invalid advisory draft history response");
  const parent=historicalDraft(v,campaignId,lineageSha256),ids=new Set<string>();
  let previous:AdvisoryDraftItem|undefined;
  for(const value of v.items){
    const item=draftItem(value,parent);
    if(ids.has(item.draft_sha256)||(previous&&(item.recorded_at>previous.recorded_at||
      (item.recorded_at===previous.recorded_at&&item.draft_sha256>=previous.draft_sha256))))
      throw Error("Invalid advisory draft ordering");
    ids.add(item.draft_sha256);previous=item;
  }
  return v as unknown as AdvisoryDraftHistory;
}
export function parseAdvisoryDraftLookup(v:unknown,campaignId:string,lineageSha256:string,draftSha256:string):AdvisoryDraftLookup{
  validateAdvisoryLookupSelection(campaignId,lineageSha256);
  if(!hex(draftSha256,64)||!object(v)||!exact(v,[...historicalDraftKeys,"draft_sha256","found","item","recipe_digest_checked"])||
    v.draft_sha256!==draftSha256||typeof v.found!=="boolean"||v.recipe_digest_checked!==v.found||
    (!v.found&&v.item!==null))throw Error("Invalid advisory draft lookup");
  const parent=historicalDraft(v,campaignId,lineageSha256);
  if(v.found&&draftItem(v.item,parent).draft_sha256!==draftSha256)throw Error("Invalid advisory draft lookup identity");
  return v as unknown as AdvisoryDraftLookup;
}
export interface AdvisoryDraftReplay extends DraftDisabled{
  schema_version:1;campaign_id:string;lineage_sha256:string;draft_sha256:string;item:AdvisoryDraftItem;
  parent:AdvisoryLineageItem;compatibility:AdvisoryCaptionCompatibility;read_only:true;advisory_only:true;
  parent_manifest_checked:true;recipe_digest_checked:true;exact_replay_matched:true;journal_revalidated:true;
  local_source_eligibility_checked:true;
}
export function parseAdvisoryDraftReplay(v:unknown,campaignId:string,lineageSha256:string,
  selected:AdvisoryDraftItem):AdvisoryDraftReplay{
  validateAdvisoryLookupSelection(campaignId,lineageSha256);
  if(!hex(selected.draft_sha256,64)||!object(v)||!exact(v,["schema_version","campaign_id","lineage_sha256","draft_sha256",
    "item","parent","compatibility","read_only","advisory_only","parent_manifest_checked","recipe_digest_checked",
    "exact_replay_matched","journal_revalidated","local_source_eligibility_checked",...draftDisabled])||
    v.schema_version!==1||v.campaign_id!==campaignId||v.lineage_sha256!==lineageSha256||v.draft_sha256!==selected.draft_sha256||
    v.read_only!==true||v.advisory_only!==true||v.parent_manifest_checked!==true||v.recipe_digest_checked!==true||
    v.exact_replay_matched!==true||v.journal_revalidated!==true||v.local_source_eligibility_checked!==true||
    !draftDisabled.every(k=>v[k]===false))throw Error("Invalid advisory draft replay");
  const parent=draftParent(v.parent,campaignId,lineageSha256),item=draftItem(v.item,parent);
  if(item.draft_sha256!==selected.draft_sha256||item.recorded_at!==selected.recorded_at||
    !matchAdvisoryEditRecipe(item.recipe,selected.recipe))throw Error("Invalid advisory draft replay identity");
  const {recorded_at:_,...manifest}=parent;
  const projection:LongClipLineage={...manifest,expected_lineage_matched:true,read_only:true,runtime_verified:false,
    media_duration_verified:false,production_lineage_verified:false,legacy_insert_authorized:false,
    candidate_creation_authorized:false,publishing_enabled:false};
  const recipe=item.recipe;
  parseAdvisoryCaptionCompatibility(v.compatibility,projection,
    {trim_start_ms:recipe.trim_start_ms,trim_end_ms:recipe.trim_end_ms,mode:recipe.mode},recipe.compatibility_sha256);
  return v as unknown as AdvisoryDraftReplay;
}


export interface AdvisoryCaptionReplacement {index:number;expected_cue_sha256:string;text:string}
export interface AdvisoryCaptionCue {index:number;start_ms:number;end_ms:number;source_start_ms:number;source_end_ms:number;
  text:string;original_cue_sha256:string;manually_changed:boolean}
export interface AdvisoryCaptionTextPage extends DraftDisabled {
  schema_version:1;campaign_id:string;lineage_sha256:string;draft_sha256:string;compatibility_sha256:string;
  base_sha256:string;revision_sha256:string;changed_count:number;duration_ms:number;page:number;page_size:8;total:number;
  cues:AdvisoryCaptionCue[];srt_sha256:string|null;srt_bytes:number;advisory_only:true;read_only:true;timing_unchanged:true;
  current_eligibility_checked:true;persisted:false;transcript_modified:false;
}
export const advisoryCaptionInputLimit=16384;
export const advisoryCaptionPageSize=8;
const captionPageKeys=["schema_version","campaign_id","lineage_sha256","draft_sha256","compatibility_sha256",
  "base_sha256","revision_sha256","changed_count","duration_ms","page","page_size","total","cues","srt_sha256","srt_bytes",
  "advisory_only","read_only","timing_unchanged","current_eligibility_checked","persisted","transcript_modified",...draftDisabled] as const;
const cueKeys=["index","start_ms","end_ms","source_start_ms","source_end_ms","text"] as const;
function captionText(v:unknown):v is string{
  return typeof v==="string"&&v.length<=1000&&Array.from(v).length>=1&&Array.from(v).length<=500&&
    !/[\p{Cc}\p{Cs}]/u.test(v)&&!/^[\p{White_Space}]*$/u.test(v);
}
export function validAdvisoryCaptionReplacementText(v:unknown):v is string{
  return captionText(v)&&!/[\u061c\u200e\u200f\u202a-\u202e\u2066-\u2069<>{}]/u.test(v)&&
    !v.includes("-->")&&!/^ | $|  /.test(v)&&!Array.from(v).some(c=>c!==" "&&/\p{White_Space}/u.test(c));
}
function checkCaptionReplacements(replacements:unknown,total:number):AdvisoryCaptionReplacement[]{
  if(!Array.isArray(replacements)||replacements.length>total)throw Error("Invalid caption replacements");
  let previous=-1;
  for(const item of replacements){
    if(!object(item)||!exact(item,["index","expected_cue_sha256","text"])||
      !integer(item.index,previous+1,total-1)||!hex(item.expected_cue_sha256,64)||
      !validAdvisoryCaptionReplacementText(item.text))throw Error("Invalid caption replacement");
    previous=item.index;
  }
  return replacements as AdvisoryCaptionReplacement[];
}
export function serializeAdvisoryCaptionCorrections(page:number,baseSha256:string,replacements:AdvisoryCaptionReplacement[],total:number):string{
  if(!integer(page,0,249)||!hex(baseSha256,64)||!integer(total,0,2000))throw Error("Invalid caption correction selection");
  const checked=checkCaptionReplacements(replacements,total);
  const raw=JSON.stringify({page,expected_base_sha256:baseSha256,replacements:checked});
  if(new TextEncoder().encode(raw).length>advisoryCaptionInputLimit)throw Error("Invalid caption correction input size");
  return raw;
}
export function validateAdvisoryCaptionPageSelection(page:number,baseSha256:string|null):void{
  if(!integer(page,0,249)||(baseSha256!==null&&!hex(baseSha256,64))||(page!==0&&baseSha256===null))
    throw Error("Invalid caption page selection");
}
/** The selected replay is metadata only. Its exact compatibility identity,
 * cue count and source origin constrain all returned text pages. */
export function parseAdvisoryCaptionTextPage(v:unknown,replay:AdvisoryDraftReplay,page:number,expectedBase:string|null,
  replacements:AdvisoryCaptionReplacement[]=[],expectedRevision:string|null=null):AdvisoryCaptionTextPage{
  return parseCaptionPage(v,replay,page,expectedBase,replacements,expectedRevision,null);
}
function parseCaptionPage(v:unknown,replay:AdvisoryDraftReplay,page:number,expectedBase:string|null,
  replacements:AdvisoryCaptionReplacement[],expectedRevision:string|null,stored:AdvisoryCaptionRevisionItem|null):AdvisoryCaptionTextPage{
  validateAdvisoryCaptionPageSelection(page,expectedBase);
  const checked=parseAdvisoryDraftReplay(replay,replay.campaign_id,replay.lineage_sha256,replay.item);
  const c=checked.compatibility,total=c.cue_count;
  if(!integer(total,0,2000)||(expectedRevision!==null&&!hex(expectedRevision,64))||
    (replacements.length>0&&expectedBase===null))throw Error("Invalid caption editor selection");
  const patches=checkCaptionReplacements(replacements,total);
  if(expectedBase!==null)serializeAdvisoryCaptionCorrections(page,expectedBase,patches,total);
  if(!object(v)||!exact(v,captionPageKeys)||v.schema_version!==1||v.campaign_id!==checked.campaign_id||
    v.lineage_sha256!==checked.lineage_sha256||v.draft_sha256!==checked.draft_sha256||
    v.compatibility_sha256!==c.compatibility_sha256||!hex(v.base_sha256,64)||!hex(v.revision_sha256,64)||
    (expectedBase!==null&&v.base_sha256!==expectedBase)||(expectedRevision!==null&&v.revision_sha256!==expectedRevision)||
    v.changed_count!==(stored===null?patches.length:stored.changed_count)||v.duration_ms!==c.duration_ms||v.total!==total||v.page_size!==8||
    v.page!==Math.min(page,Math.max(0,Math.ceil(total/8)-1))||!integer(v.page,0,249)||
    !Array.isArray(v.cues)||v.cues.length!==Math.min(8,total-v.page*8)||
    !integer(v.srt_bytes,0,1048576)||(total===0?(v.srt_sha256!==null||v.srt_bytes!==0):
    (!hex(v.srt_sha256,64)||v.srt_bytes===0))||
    (stored===null&&patches.length===0&&(v.srt_sha256!==c.srt_sha256||v.srt_bytes!==c.srt_bytes))||
    (stored!==null&&(v.srt_sha256!==stored.srt_sha256||v.srt_bytes!==stored.srt_bytes))||
    v.advisory_only!==true||v.read_only!==true||v.timing_unchanged!==true||v.current_eligibility_checked!==true||
    v.persisted!==false||v.transcript_modified!==false||!draftDisabled.every(k=>v[k]===false))
    throw Error("Invalid caption text page response");
  const byIndex=new Map(patches.map(p=>[p.index,p]));
  let previous=0,coverage=0,visibleChanges=0;
  for(const [offset,cue] of v.cues.entries()){
    if(!object(cue)||!exact(cue,[...cueKeys,"original_cue_sha256","manually_changed"])||
      cue.index!==v.page*8+offset||!integer(cue.start_ms,previous,c.duration_ms-1)||
      !integer(cue.end_ms,cue.start_ms+1,c.duration_ms)||cue.source_start_ms!==c.source_start_ms+cue.start_ms||
      cue.source_end_ms!==c.source_start_ms+cue.end_ms||!captionText(cue.text)||!hex(cue.original_cue_sha256,64))
      throw Error("Invalid caption cue");
    const patch=byIndex.get(cue.index as number);
    if(stored===null?(cue.manually_changed!==Boolean(patch)||(patch&&(cue.text!==patch.text||cue.original_cue_sha256!==patch.expected_cue_sha256))):
      (typeof cue.manually_changed!=="boolean"||(cue.manually_changed&&!validAdvisoryCaptionReplacementText(cue.text))))
      throw Error("Invalid caption correction result");
    if(cue.manually_changed)visibleChanges++;
    coverage+=cue.end_ms-cue.start_ms;previous=cue.end_ms;
  }
  if(stored!==null&&(visibleChanges>stored.changed_count||stored.changed_count-visibleChanges>total-v.cues.length))
    throw Error("Invalid stored caption correction count");
  if(coverage>c.cue_coverage_ms||(total<=8&&coverage!==c.cue_coverage_ms))throw Error("Invalid caption page coverage");
  return v as unknown as AdvisoryCaptionTextPage;
}
// Canonical objects have only ASCII keys, integers and well-formed Unicode text.
// Sort keys recursively, not via a JSON.stringify global property whitelist.
function canonicalCaptionValue(v:unknown):string{
  if(Array.isArray(v))return "["+v.map(canonicalCaptionValue).join(",")+"]";
  if(object(v))return "{"+Object.keys(v).sort().map(k=>JSON.stringify(k)+":"+canonicalCaptionValue(v[k])).join(",")+"}";
  const raw=JSON.stringify(v);
  if(typeof raw!=="string")throw Error("Invalid caption canonical value");
  return raw;
}
async function captionHash(v:unknown):Promise<string>{
  const bytes=new TextEncoder().encode(canonicalCaptionValue(v));
  const digest=await globalThis.crypto.subtle.digest("SHA-256",bytes);
  return Array.from(new Uint8Array(digest),b=>b.toString(16).padStart(2,"0")).join("");
}
/** Verify the revision hash and every unchanged cue hash independently.
 * For changed cues, compare against the original hash supplied in the patch.
 * The backend validates all original cues and the full base each request;
 * one page alone cannot independently prove the full base or SRT bytes. */
export async function verifyAdvisoryCaptionTextPage(v:unknown,replay:AdvisoryDraftReplay,page:number,expectedBase:string|null,
  replacements:AdvisoryCaptionReplacement[]=[],expectedRevision:string|null=null):Promise<AdvisoryCaptionTextPage>{
  const patches=structuredClone(replacements);
  const checked=parseAdvisoryCaptionTextPage(structuredClone(v),structuredClone(replay),page,expectedBase,patches,expectedRevision);
  const revision={schema_version:1,kind:"advisory-caption-text-revision-v1",base_sha256:checked.base_sha256,replacements:patches};
  if(await captionHash(revision)!==checked.revision_sha256)throw Error("Invalid caption revision fingerprint");
  for(const cue of checked.cues){
    if(cue.manually_changed)continue;
    const original={index:cue.index,start_ms:cue.start_ms,end_ms:cue.end_ms,
      source_start_ms:cue.source_start_ms,source_end_ms:cue.source_end_ms,text:cue.text};
    if(await captionHash(original)!==cue.original_cue_sha256)throw Error("Invalid original caption fingerprint");
  }
  return checked;
}

/** Build a fresh, sorted, bounded patch list from one verified visible cue.
 * null removes an existing correction; no original text cache is needed.
 * The backend remains authoritative for detecting a replacement equal to the original. */
export function updateAdvisoryCaptionPatch(page:AdvisoryCaptionTextPage,
  replacements:AdvisoryCaptionReplacement[],index:number,text:string|null):AdvisoryCaptionReplacement[]{
  const checked=checkCaptionReplacements(replacements,page.total);
  if(checked.length!==page.changed_count)throw Error("Invalid caption patch state");
  const cue=page.cues.find(c=>c.index===index);
  if(!cue)throw Error("Invalid caption cue selection");
  const old=checked.find(p=>p.index===index);
  if(Boolean(old)!==cue.manually_changed||(old&&(old.text!==cue.text||old.expected_cue_sha256!==cue.original_cue_sha256)))
    throw Error("Invalid caption patch identity");
  if(text===null&&!old)throw Error("Invalid caption reset");
  if(text!==null&&(!validAdvisoryCaptionReplacementText(text)||text===cue.text))
    throw Error("Invalid caption replacement");
  const next=checked.filter(p=>p.index!==index).map(p=>({...p}));
  if(text!==null)next.push({index,expected_cue_sha256:cue.original_cue_sha256,text});
  next.sort((a,b)=>a.index-b.index);
  serializeAdvisoryCaptionCorrections(page.page,page.base_sha256,next,page.total);
  return next;
}


// Persistent revision receipts never carry private correction text.
export interface AdvisoryCaptionRevisionMetadata extends DraftDisabled{
  schema_version:1;record_sha256:string;campaign_id:string;lineage_sha256:string;draft_sha256:string;
  compatibility_sha256:string;base_sha256:string;revision_sha256:string;cue_count:number;duration_ms:number;
  srt_sha256:string;srt_bytes:number;changed_count:number;advisory_only:true;timing_unchanged:true;transcript_modified:false;
}
export interface AdvisoryCaptionRevisionPrepared extends AdvisoryCaptionRevisionMetadata{
  generation:string;read_only:true;persisted:false;current_eligibility_checked:true;
}
export interface AdvisoryCaptionRevisionItem extends AdvisoryCaptionRevisionMetadata{
  recorded_at:number;persisted:true;
}
export interface AdvisoryCaptionRevisionSave extends AdvisoryCaptionRevisionItem{
  generation:string;created:boolean;current_eligibility_checked:true;
}
const revisionMetadataKeys=["schema_version","record_sha256","campaign_id","lineage_sha256","draft_sha256",
  "compatibility_sha256","base_sha256","revision_sha256","cue_count","duration_ms","srt_sha256","srt_bytes",
  "changed_count","advisory_only","timing_unchanged","transcript_modified",...draftDisabled] as const;
function revisionMetadata(v:unknown,draft:AdvisoryDraftItem,extra:readonly string[]):AdvisoryCaptionRevisionMetadata{
  const r=draft.recipe;
  if(!object(v)||!exact(v,[...revisionMetadataKeys,...extra])||v.schema_version!==1||
    v.campaign_id!==r.campaign_id||v.lineage_sha256!==r.lineage_sha256||v.draft_sha256!==draft.draft_sha256||
    v.compatibility_sha256!==r.compatibility_sha256||!hex(v.record_sha256,64)||!hex(v.base_sha256,64)||
    !hex(v.revision_sha256,64)||!hex(v.srt_sha256,64)||!integer(v.srt_bytes,1,1048576)||
    !integer(v.cue_count,1,Math.min(2000,r.trim_end_ms-r.trim_start_ms))||
    !integer(v.changed_count,1,v.cue_count)||v.duration_ms!==r.trim_end_ms-r.trim_start_ms||
    v.advisory_only!==true||v.timing_unchanged!==true||v.transcript_modified!==false||
    !draftDisabled.every(k=>v[k]===false))throw Error("Invalid caption revision metadata");
  return v as unknown as AdvisoryCaptionRevisionMetadata;
}
function revisionItem(v:unknown,draft:AdvisoryDraftItem):AdvisoryCaptionRevisionItem{
  revisionMetadata(v,draft,["recorded_at","persisted"]);
  if(!object(v)||v.persisted!==true||!integer(v.recorded_at,draft.recorded_at,4102444800))
    throw Error("Invalid caption revision item");
  return v as unknown as AdvisoryCaptionRevisionItem;
}
function sameRevision(a:AdvisoryCaptionRevisionMetadata,b:AdvisoryCaptionRevisionMetadata):boolean{
  return revisionMetadataKeys.every(k=>a[k]===b[k]);
}
/** Recompute the private record digest from a verified transient preview and
 * the entire reviewed patch list. Do not trust a metadata receipt alone. */
export async function verifyAdvisoryCaptionRevisionPrepared(v:unknown,replay:AdvisoryDraftReplay,
  preview:AdvisoryCaptionTextPage,replacements:AdvisoryCaptionReplacement[]):Promise<AdvisoryCaptionRevisionPrepared>{
  const selected=structuredClone(replay),patches=structuredClone(replacements),response=structuredClone(v);
  const page=await verifyAdvisoryCaptionTextPage(preview,selected,preview.page,preview.base_sha256,patches,preview.revision_sha256);
  serializeAdvisoryCaptionCorrections(249,page.base_sha256,patches,page.total);
  const meta=revisionMetadata(response,selected.item,["generation","read_only","persisted","current_eligibility_checked"]);
  if(!object(response)||!hex(response.generation,64)||response.read_only!==true||response.persisted!==false||response.current_eligibility_checked!==true||
    meta.base_sha256!==page.base_sha256||meta.revision_sha256!==page.revision_sha256||meta.cue_count!==page.total||
    meta.changed_count!==page.changed_count||meta.srt_sha256!==page.srt_sha256||meta.srt_bytes!==page.srt_bytes)
    throw Error("Invalid caption revision preparation");
  const record={schema_version:1,kind:"advisory-caption-revision-record-v1",campaign_id:meta.campaign_id,
    lineage_sha256:meta.lineage_sha256,draft_sha256:meta.draft_sha256,compatibility_sha256:meta.compatibility_sha256,
    base_sha256:meta.base_sha256,revision_sha256:meta.revision_sha256,replacements:patches,cue_count:meta.cue_count,
    duration_ms:meta.duration_ms,srt_sha256:meta.srt_sha256,srt_bytes:meta.srt_bytes};
  if(new TextEncoder().encode(canonicalCaptionValue(record)).length>18432||await captionHash(record)!==meta.record_sha256)
    throw Error("Invalid caption revision record fingerprint");
  return response as unknown as AdvisoryCaptionRevisionPrepared;
}
export function parseAdvisoryCaptionRevisionSave(v:unknown,draft:AdvisoryDraftItem,
  prepared:AdvisoryCaptionRevisionPrepared):AdvisoryCaptionRevisionSave{
  const meta=revisionMetadata(v,draft,["generation","recorded_at","persisted","created","current_eligibility_checked"]);
  if(!object(v)||!hex(v.generation,64)||v.generation!==prepared.generation||!sameRevision(meta,prepared)||v.persisted!==true||v.current_eligibility_checked!==true||
    typeof v.created!=="boolean"||!integer(v.recorded_at,draft.recorded_at,4102444800))
    throw Error("Invalid caption revision save receipt");
  return v as unknown as AdvisoryCaptionRevisionSave;
}
type CaptionRevisionHistorical=DraftDisabled&{schema_version:1;campaign_id:string;lineage_sha256:string;draft_sha256:string;
  campaign_paused:boolean;parent:AdvisoryLineageItem;draft:AdvisoryDraftItem;read_only:true;historical_only:true;
  current_permission_verified:false;current_eligibility_checked:false;journal_revalidated:false;exact_replay_matched:false;
  parent_manifest_checked:true;draft_recipe_checked:true};
export interface AdvisoryCaptionRevisionHistory extends CaptionRevisionHistorical{
  page:number;page_size:10;total:number;items:AdvisoryCaptionRevisionItem[];record_digests_checked:true;
}
export interface AdvisoryCaptionRevisionLookup extends CaptionRevisionHistorical{
  record_sha256:string;found:boolean;item:AdvisoryCaptionRevisionItem|null;record_digest_checked:boolean;
}
const revisionHistoryKeys=["schema_version","campaign_id","lineage_sha256","draft_sha256","campaign_paused","parent","draft",
  "read_only","historical_only","current_permission_verified","current_eligibility_checked","journal_revalidated","exact_replay_matched",
  "parent_manifest_checked","draft_recipe_checked",...draftDisabled] as const;
function revisionHistoryScope(v:Record<string,unknown>,parent:AdvisoryLineageItem,draft:AdvisoryDraftItem):void{
  const actual=draftParent(v.parent,parent.campaign_id,parent.lineage_sha256),item=draftItem(v.draft,actual);
  if(!matchAdvisoryLineageItem(actual,parent)||actual.recorded_at!==parent.recorded_at||
    item.draft_sha256!==draft.draft_sha256||item.recorded_at!==draft.recorded_at||!matchAdvisoryEditRecipe(item.recipe,draft.recipe)||
    v.schema_version!==1||v.campaign_id!==parent.campaign_id||v.lineage_sha256!==parent.lineage_sha256||
    v.draft_sha256!==draft.draft_sha256||typeof v.campaign_paused!=="boolean"||v.read_only!==true||v.historical_only!==true||
    v.current_permission_verified!==false||v.current_eligibility_checked!==false||v.journal_revalidated!==false||
    v.exact_replay_matched!==false||v.parent_manifest_checked!==true||v.draft_recipe_checked!==true||
    !draftDisabled.every(k=>v[k]===false))throw Error("Invalid caption revision history scope");
}
export function parseAdvisoryCaptionRevisionHistory(v:unknown,parent:AdvisoryLineageItem,draft:AdvisoryDraftItem,
  page:number):AdvisoryCaptionRevisionHistory{
  if(!integer(page,0,2)||!object(v)||!exact(v,[...revisionHistoryKeys,"page","page_size","total","items","record_digests_checked"])||
    !integer(v.total,0,25)||v.page_size!==10||!integer(v.page,0,2)||v.page!==Math.min(page,Math.max(0,Math.ceil(v.total/10)-1))||
    !Array.isArray(v.items)||v.items.length!==Math.min(10,v.total-v.page*10)||v.record_digests_checked!==true)
    throw Error("Invalid caption revision history");
  revisionHistoryScope(v,parent,draft);
  const ids=new Set<string>(),revisions=new Set<string>();
  let previous:AdvisoryCaptionRevisionItem|undefined;
  for(const value of v.items){
    const item=revisionItem(value,draft);
    if(ids.has(item.record_sha256)||revisions.has(item.revision_sha256)||(previous&&(item.recorded_at>previous.recorded_at||
      (item.recorded_at===previous.recorded_at&&item.record_sha256>=previous.record_sha256))))
      throw Error("Invalid caption revision history ordering");
    ids.add(item.record_sha256);revisions.add(item.revision_sha256);previous=item;
  }
  return v as unknown as AdvisoryCaptionRevisionHistory;
}
export function parseAdvisoryCaptionRevisionLookup(v:unknown,parent:AdvisoryLineageItem,draft:AdvisoryDraftItem,
  digest:string):AdvisoryCaptionRevisionLookup{
  if(!hex(digest,64)||!object(v)||!exact(v,[...revisionHistoryKeys,"record_sha256","found","item","record_digest_checked"])||
    v.record_sha256!==digest||typeof v.found!=="boolean"||v.record_digest_checked!==v.found||
    (!v.found&&v.item!==null))throw Error("Invalid caption revision lookup");
  revisionHistoryScope(v,parent,draft);
  if(v.found&&revisionItem(v.item,draft).record_sha256!==digest)throw Error("Invalid caption revision lookup identity");
  return v as unknown as AdvisoryCaptionRevisionLookup;
}
export interface AdvisoryCaptionRevisionRecovery extends DraftDisabled{
  schema_version:1;campaign_id:string;lineage_sha256:string;draft_sha256:string;record_sha256:string;
  record:AdvisoryCaptionRevisionItem;caption_page:AdvisoryCaptionTextPage;read_only:true;historical_only:false;
  exact_replay_matched:true;record_digest_checked:true;journal_revalidated:true;current_eligibility_checked:true;
}
/** Stored recovery has no full patch list. Check the exact selected receipt,
 * visible bounds and unchanged cue hashes, not an independently rebuilt record. */
export async function verifyAdvisoryCaptionRevisionRecovery(v:unknown,replay:AdvisoryDraftReplay,
  selected:AdvisoryCaptionRevisionItem,page:number):Promise<AdvisoryCaptionRevisionRecovery>{
  const response=structuredClone(v),draft=structuredClone(replay),item=revisionItem(structuredClone(selected),draft.item);
  if(!object(response)||!exact(response,["schema_version","campaign_id","lineage_sha256","draft_sha256","record_sha256",
    "record","caption_page","read_only","historical_only","exact_replay_matched","record_digest_checked","journal_revalidated",
    "current_eligibility_checked",...draftDisabled])||response.schema_version!==1||
    response.campaign_id!==draft.campaign_id||response.lineage_sha256!==draft.lineage_sha256||response.draft_sha256!==draft.draft_sha256||
    response.record_sha256!==item.record_sha256||response.read_only!==true||response.historical_only!==false||
    response.exact_replay_matched!==true||response.record_digest_checked!==true||response.journal_revalidated!==true||
    response.current_eligibility_checked!==true||!draftDisabled.every(k=>response[k]===false)||
    item.cue_count!==draft.compatibility.cue_count)throw Error("Invalid caption revision recovery");
  const actual=revisionItem(response.record,draft.item);
  if(!sameRevision(actual,item)||actual.recorded_at!==item.recorded_at)throw Error("Invalid recovered record");
  const checked=parseCaptionPage(response.caption_page,draft,page,item.base_sha256,[],item.revision_sha256,item);
  for(const cue of checked.cues){
    if(cue.manually_changed)continue;
    const original={index:cue.index,start_ms:cue.start_ms,end_ms:cue.end_ms,source_start_ms:cue.source_start_ms,
      source_end_ms:cue.source_end_ms,text:cue.text};
    if(await captionHash(original)!==cue.original_cue_sha256)throw Error("Invalid recovered original caption fingerprint");
  }
  return response as unknown as AdvisoryCaptionRevisionRecovery;
}


// Removal reports contain only metadata. A reviewed fingerprint is not authorization.
const removalPreviewLimits=["preview_does_not_perform_removal","generation_is_not_authorization",
  "manual_database_copies_outside_generation_guarantee","local_plaintext_may_remain_in_backups_wal_snapshots_or_freed_pages",
  "no_media_or_parent_removal","no_reclaimable_bytes_estimate","missing_row_does_not_prove_erasure",
  "pending_saves_may_change_storage"] as const;
const removalReceiptLimits=["latest_marker_only","marker_is_not_current_absence_or_erasure",
  "missing_match_does_not_prove_failure","restores_clear_marker","manual_database_copies_outside_generation_guarantee"] as const;
const removalSelectionKeys=["schema_version","kind","database_schema","generation","campaign_id","lineage_sha256",
  "draft_sha256","record_sha256","parent_recorded_at","draft_recorded_at","item"] as const;
const removalScopeKeys=["campaign_id","lineage_sha256","draft_sha256","record_sha256"] as const;
const removalPreviewFalse=["current_permission_verified","journal_revalidated","deletion_performed","deletion_authorized",
  "secure_erasure_verified","backup_contents_checked","automatic_eviction_enabled","publishing_enabled"] as const;
type RemovalScope={campaign_id:string;lineage_sha256:string;draft_sha256:string;record_sha256:string};
type RemovalPreviewBase=RemovalScope&Record<typeof removalPreviewFalse[number],false>&{
  schema_version:1;kind:"advisory-caption-removal-selection-v2";database_schema:45;generation:string;
  parent_recorded_at:number;draft_recorded_at:number;read_only:true;historical_only:true;
  limitations:typeof removalPreviewLimits;
};
export type AdvisoryCaptionRemovalSelected=RemovalPreviewBase&{
  found:true;selected_row_count:1;record_digest_checked:true;item:AdvisoryCaptionRevisionItem;selection_sha256:string;
};
export type AdvisoryCaptionRemovalPreview=AdvisoryCaptionRemovalSelected|(RemovalPreviewBase&{
  found:false;selected_row_count:0;record_digest_checked:false;item:null;selection_sha256:null;
});
function exactStrings(v:unknown,expected:readonly string[]):boolean{
  return Array.isArray(v)&&v.length===expected.length&&expected.every((s,i)=>v[i]===s);
}
function removalScopeMatches(v:Record<string,unknown>,expected:RemovalScope):boolean{
  return removalScopeKeys.every(k=>v[k]===expected[k]);
}
export function validateAdvisoryCaptionRemovalIdentity(generation:string,digest:string):void{
  if(!hex(generation,64)||!hex(digest,64))throw Error("Invalid caption removal identity");
}
/** Snapshot input before the asynchronous digest check. Missing records never
 * produce a usable selection digest; changed metadata must be reviewed anew. */
export async function verifyAdvisoryCaptionRemovalPreview(v:unknown,parent:AdvisoryLineageItem,
  draft:AdvisoryDraftItem,selected:AdvisoryCaptionRevisionItem):Promise<AdvisoryCaptionRemovalPreview>{
  const response=structuredClone(v),p=structuredClone(parent),d=structuredClone(draft);
  draftParent(p,p.campaign_id,p.lineage_sha256);
  draftItem(d,p);
  const item=revisionItem(structuredClone(selected),d);
  if(!object(response)||!exact(response,[...removalSelectionKeys,"selection_sha256","found","selected_row_count",
    "read_only","historical_only","record_digest_checked",...removalPreviewFalse,"limitations"])||
    response.schema_version!==1||response.kind!=="advisory-caption-removal-selection-v2"||
    response.database_schema!==45||!hex(response.generation,64)||
    !removalScopeMatches(response,item)||response.parent_recorded_at!==p.recorded_at||
    response.draft_recorded_at!==d.recorded_at||response.read_only!==true||response.historical_only!==true||
    typeof response.found!=="boolean"||response.record_digest_checked!==response.found||
    response.selected_row_count!==(response.found?1:0)||!removalPreviewFalse.every(k=>response[k]===false)||
    !exactStrings(response.limitations,removalPreviewLimits))throw Error("Invalid caption removal preview");
  if(!response.found){
    if(response.item!==null||response.selection_sha256!==null)throw Error("Invalid missing caption removal selection");
  }else{
    const actual=revisionItem(response.item,d);
    if(!sameRevision(actual,item)||actual.recorded_at!==item.recorded_at||!hex(response.selection_sha256,64))
      throw Error("Invalid caption removal selection metadata");
    const selection=Object.fromEntries(removalSelectionKeys.map(k=>[k,response[k]]));
    if(await captionHash(selection)!==response.selection_sha256)throw Error("Invalid caption removal selection fingerprint");
  }
  return response as unknown as AdvisoryCaptionRemovalPreview;
}
export interface AdvisoryCaptionRemovalResult extends RemovalScope{
  schema_version:1;kind:"advisory-caption-removal-receipt-v1";expected_generation:string;selection_sha256:string;
  removed_row_count:1;deletion_performed:true;generation_rotated:true;parent_preserved:true;logical_removal_only:true;
  secure_erasure_verified:false;backup_contents_checked:false;publishing_enabled:false;
}
/** Caller must reverify the reviewed selection before invoking the confirmed
 * operation. This parser binds the returned commit receipt to that selection. */
export function parseAdvisoryCaptionRemovalResult(v:unknown,selected:AdvisoryCaptionRemovalSelected):AdvisoryCaptionRemovalResult{
  validateAdvisoryCaptionRemovalIdentity(selected.generation,selected.selection_sha256);
  if(selected.found!==true||!object(v)||!exact(v,["schema_version","kind",...removalScopeKeys,
    "expected_generation","selection_sha256","removed_row_count","deletion_performed","generation_rotated",
    "parent_preserved","logical_removal_only","secure_erasure_verified","backup_contents_checked","publishing_enabled"])||
    v.schema_version!==1||v.kind!=="advisory-caption-removal-receipt-v1"||!removalScopeMatches(v,selected)||
    v.expected_generation!==selected.generation||v.selection_sha256!==selected.selection_sha256||
    v.removed_row_count!==1||v.deletion_performed!==true||v.generation_rotated!==true||v.parent_preserved!==true||
    v.logical_removal_only!==true||v.secure_erasure_verified!==false||v.backup_contents_checked!==false||
    v.publishing_enabled!==false)throw Error("Invalid caption removal result");
  return v as unknown as AdvisoryCaptionRemovalResult;
}
export interface AdvisoryCaptionRemovalReceipt{
  schema_version:1;kind:"advisory-caption-removal-receipt-lookup-v1";database_schema:45;expected_generation:string;
  selection_sha256:string;latest_marker_matches:boolean;status:"latest_marker_matched"|"unknown";
  generation_changed:boolean;read_only:true;historical_only:true;deletion_performed:false;
  current_absence_verified:false;secure_erasure_verified:false;backup_contents_checked:false;publishing_enabled:false;
  limitations:typeof removalReceiptLimits;
}
export function parseAdvisoryCaptionRemovalReceipt(v:unknown,generation:string,digest:string):AdvisoryCaptionRemovalReceipt{
  validateAdvisoryCaptionRemovalIdentity(generation,digest);
  if(!object(v)||!exact(v,["schema_version","kind","database_schema","expected_generation","selection_sha256",
    "latest_marker_matches","status","generation_changed","read_only","historical_only","deletion_performed",
    "current_absence_verified","secure_erasure_verified","backup_contents_checked","publishing_enabled","limitations"])||
    v.schema_version!==1||v.kind!=="advisory-caption-removal-receipt-lookup-v1"||v.database_schema!==45||
    v.expected_generation!==generation||v.selection_sha256!==digest||typeof v.latest_marker_matches!=="boolean"||
    v.status!==(v.latest_marker_matches?"latest_marker_matched":"unknown")||typeof v.generation_changed!=="boolean"||
    (v.latest_marker_matches&&v.generation_changed!==true)||v.read_only!==true||v.historical_only!==true||
    v.deletion_performed!==false||v.current_absence_verified!==false||v.secure_erasure_verified!==false||
    v.backup_contents_checked!==false||v.publishing_enabled!==false||!exactStrings(v.limitations,removalReceiptLimits))
    throw Error("Invalid caption removal receipt lookup");
  return v as unknown as AdvisoryCaptionRemovalReceipt;
}


// A conversion review is advisory evidence only, never a launch token.
export type AdvisoryConversionSelection=
  {kind:"original";page:AdvisoryCaptionTextPage}|
  {kind:"saved_revision";item:AdvisoryCaptionRevisionItem};
const conversionIdentityKeys=["schema_version","kind","campaign_id","lineage_sha256","draft_sha256",
  "generation","run_id","journal_sha256","attempt_evidence_sha256","compatibility_sha256",
  "parent_recorded_at","draft_recorded_at","record_sha256","recorded_at","caption_selection",
  "source_audio_ms","source_start_ms","source_end_ms","duration_ms","base_sha256","revision_sha256",
  "cue_count","changed_count","srt_sha256","srt_bytes","simulated","all_completed_windows_have_evidence",
  "coordinate_manifest_sha256","caption_time_basis","coordinate_arithmetic_checked"] as const;
const conversionFalse=["runtime_verified","media_duration_verified","production_lineage_verified",
  "legacy_insert_authorized","candidate_creation_authorized","caption_export_authorized",
  "rendering_enabled","publishing_enabled","conversion_ready"] as const;
const conversionTrue=["read_only","advisory_only","exact_replay_matched","current_eligibility_checked"] as const;
const conversionBlockers=["native_runtime_provenance_unverified","native_media_duration_and_seek_unverified",
  "production_coordinate_adapter_not_implemented","production_authorization_not_implemented"] as const;
export interface AdvisoryConversionReview extends Record<typeof conversionFalse[number],false>,
  Record<typeof conversionTrue[number],true>{
  schema_version:2;kind:"advisory-conversion-review-v2";campaign_id:string;lineage_sha256:string;draft_sha256:string;
  generation:string;run_id:string;journal_sha256:string;attempt_evidence_sha256:string;compatibility_sha256:string;
  parent_recorded_at:number;draft_recorded_at:number;record_sha256:string|null;recorded_at:number|null;
  caption_selection:"original"|"saved_revision";source_audio_ms:number;source_start_ms:number;source_end_ms:number;
  duration_ms:number;base_sha256:string;revision_sha256:string;cue_count:number;changed_count:number;
  srt_sha256:string|null;srt_bytes:number;simulated:boolean;all_completed_windows_have_evidence:boolean;
  coordinate_manifest_sha256:string;caption_time_basis:"trim_relative_ms";coordinate_arithmetic_checked:true;
  review_sha256:string;expected_review_matched:boolean;blockers:string[];
}
/** Validate the exact explicit caption selection before invoking any bridge. */
export async function advisoryConversionSelectionMetadata(replay:AdvisoryDraftReplay,selection:AdvisoryConversionSelection){
  const snapshot=structuredClone(replay),selected=structuredClone(selection);
  const checked=parseAdvisoryDraftReplay(snapshot,snapshot.campaign_id,snapshot.lineage_sha256,snapshot.item);
  const d=checked.item,c=checked.compatibility;
  let record_sha256:string|null=null,recorded_at:number|null=null;
  let base_sha256:string,revision_sha256:string,cue_count:number,changed_count:number,srt_sha256:string|null,srt_bytes:number;
  if(selected.kind==="original"){
    const original=await verifyAdvisoryCaptionTextPage(selected.page,checked,selected.page.page,null,[],null);
    base_sha256=original.base_sha256;revision_sha256=original.revision_sha256;cue_count=original.total;
    changed_count=0;srt_sha256=original.srt_sha256;srt_bytes=original.srt_bytes;
  }else if(selected.kind==="saved_revision"){
    const item=revisionItem(selected.item,d);
    if(item.cue_count!==c.cue_count)throw Error("Invalid advisory conversion cue count");
    record_sha256=item.record_sha256;recorded_at=item.recorded_at;base_sha256=item.base_sha256;
    revision_sha256=item.revision_sha256;cue_count=item.cue_count;changed_count=item.changed_count;
    srt_sha256=item.srt_sha256;srt_bytes=item.srt_bytes;
  }else throw Error("Invalid advisory conversion selection");
  return {record_sha256,recorded_at,base_sha256,revision_sha256,cue_count,changed_count,srt_sha256,srt_bytes};
}

/** Bind the result to freshly verified draft replay and one explicit caption
 * selection. The generation is supplied by the backend; a prior digest is
 * required to detect drift across reviews. No inference or permission attestation. */
export async function verifyAdvisoryConversionReview(v:unknown,replay:AdvisoryDraftReplay,
  selection:AdvisoryConversionSelection,expectedReview:string|null=null):Promise<AdvisoryConversionReview>{
  const response=structuredClone(v),snapshot=structuredClone(replay),selected=structuredClone(selection);
  const checked=parseAdvisoryDraftReplay(snapshot,snapshot.campaign_id,snapshot.lineage_sha256,snapshot.item);
  const p=checked.parent,d=checked.item,c=checked.compatibility;
  if(!object(response)||!exact(response,[...conversionIdentityKeys,"review_sha256","expected_review_matched",
    "blockers",...conversionTrue,...conversionFalse])||!hex(response.generation,64)||!hex(response.review_sha256,64)||
    (expectedReview!==null&&!hex(expectedReview,64))||response.expected_review_matched!==(expectedReview!==null)||
    (expectedReview!==null&&response.review_sha256!==expectedReview)||
    !conversionTrue.every(k=>response[k]===true)||!conversionFalse.every(k=>response[k]===false))
    throw Error("Invalid advisory conversion review");
  const {record_sha256,recorded_at,base_sha256,revision_sha256,cue_count,changed_count,srt_sha256,srt_bytes}=
    await advisoryConversionSelectionMetadata(checked,selected);
  const coordinate={schema_version:1,kind:"advisory-coordinate-projection-v1",
    campaign_id:checked.campaign_id,run_id:p.run_id,lineage_sha256:checked.lineage_sha256,draft_sha256:checked.draft_sha256,
    compatibility_sha256:c.compatibility_sha256,caption_selection:selected.kind,record_sha256,base_sha256,revision_sha256,
    recorded_source_coverage_ms:c.source_audio_ms,source_seek_ms:c.source_start_ms,source_end_ms:c.source_end_ms,
    output_duration_ms:c.duration_ms,caption_time_basis:"trim_relative_ms",cue_count,changed_count,
    source_intervals_sha256:c.cue_intervals_sha256,srt_sha256,srt_bytes,
    simulated:p.simulated,all_completed_windows_have_evidence:p.all_completed_windows_have_evidence,
    advisory_only:true,coordinate_arithmetic_checked:true,current_eligibility_checked:false,
    runtime_verified:false,media_duration_verified:false,production_lineage_verified:false,legacy_insert_authorized:false,
    candidate_creation_authorized:false,caption_export_authorized:false,rendering_enabled:false,publishing_enabled:false};
  const coordinate_manifest_sha256=await captionHash(coordinate);
  const identity={schema_version:2,kind:"advisory-conversion-review-v2",
    campaign_id:checked.campaign_id,lineage_sha256:checked.lineage_sha256,draft_sha256:checked.draft_sha256,
    generation:response.generation,run_id:p.run_id,journal_sha256:p.journal_sha256,
    attempt_evidence_sha256:p.attempt_evidence_sha256,compatibility_sha256:c.compatibility_sha256,
    parent_recorded_at:p.recorded_at,draft_recorded_at:d.recorded_at,record_sha256,recorded_at,
    caption_selection:selected.kind,source_audio_ms:c.source_audio_ms,source_start_ms:c.source_start_ms,
    source_end_ms:c.source_end_ms,duration_ms:c.duration_ms,base_sha256,revision_sha256,
    cue_count,changed_count,srt_sha256,srt_bytes,simulated:p.simulated,
    all_completed_windows_have_evidence:p.all_completed_windows_have_evidence,
    coordinate_manifest_sha256,caption_time_basis:"trim_relative_ms",coordinate_arithmetic_checked:true};
  const blockers:string[]=[...conversionBlockers];
  if(p.simulated)blockers.push("simulated_run");
  if(!p.all_completed_windows_have_evidence)blockers.push("incomplete_recorded_attempt_evidence");
  if(!cue_count)blockers.push("no_complete_caption_cues");
  if(!conversionIdentityKeys.every(k=>response[k]===identity[k])||!exactStrings(response.blockers,blockers)||
    await captionHash(identity)!==response.review_sha256)throw Error("Invalid advisory conversion review identity");
  return response as unknown as AdvisoryConversionReview;
}
