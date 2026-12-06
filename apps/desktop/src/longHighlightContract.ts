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
