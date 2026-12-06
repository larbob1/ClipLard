// Recorded references and advisory compatibility results, never publication authority.
type Platform="youtube"|"instagram"|"facebook"|"tiktok"|"snapchat";
export type DraftReviewIdentity={id:string;campaign_id:string;clip_id:string;account_id:string;platform:Platform;payload_sha256:string;created_at:number;metadata:{title:string;description:string}};
type Revision={revision:number;sha256:string;created_at:number;approved_at:number|null};
type TranslationReference=Revision&{target_language:string};
export type DraftReferences={campaign_id:string;draft_id:string;clip_id:string;account_id:string;candidate_id:string;platform:Platform;draft_sha256:string;draft_created_at:number;observed_at:number;metadata:Revision|null;translations:TranslationReference[];translations_truncated:boolean};
export type DraftReviewOptions={draft_sha256:string;metadata_revision:number;metadata_sha256:string;target_language:string|null;translation_revision:number|null;translation_sha256:string|null};
type TranslationReview={target_language:string;revision:number;sha256:string;source_sha256:string;subtitle_payload_sha256:string;cue_count:number;duration_ms:number};
export type DraftCompatibility={review_sha256:string;account_revision:number;export_provenance_sha256:string;title_matches:boolean;description_matches:boolean;draft_metadata_matches:boolean;proposed_metadata:{title:string;description:string};reviewed_hashtags:string[];metadata_origin:"manual"|"extractive_fixture_v1";extractive_match:boolean;translation:TranslationReview|null};
const object=(v:unknown):v is Record<string,unknown>=>typeof v==="object"&&v!==null&&!Array.isArray(v);
const exact=(v:Record<string,unknown>,keys:string[])=>Object.keys(v).length===keys.length&&keys.every(k=>Object.prototype.hasOwnProperty.call(v,k));
const hex=(v:unknown,n:number):v is string=>typeof v==="string"&&v.length===n&&/^[0-9a-f]+$/.test(v);
const integer=(v:unknown,min:number,max:number):v is number=>typeof v==="number"&&Number.isSafeInteger(v)&&v>=min&&v<=max;
const lang=(v:unknown):v is string=>typeof v==="string"&&/^[a-z]{2,3}(?:-[A-Z]{2})?$/.test(v)&&v!=="und"&&v!=="zxx";
const limits:Record<Platform,[number,number]>={youtube:[100,5000],instagram:[100,2200],facebook:[100,2200],tiktok:[100,2200],snapchat:[80,250]};
const isPlatform=(v:unknown):v is Platform=>typeof v==="string"&&Object.prototype.hasOwnProperty.call(limits,v);
function validText(v:unknown,max:number,description:boolean):v is string{
  return typeof v==="string"&&Array.from(v).length<=max&&(description||v.trim().length>0)&&
    !/[\p{Cc}\p{Cf}\p{Cs}]/u.test(description?v.replaceAll("\n",""):v);
}
function validMetadata(v:unknown,p:Platform):v is {title:string;description:string}{
  return object(v)&&exact(v,["title","description"])&&validText(v.title,limits[p][0],false)&&validText(v.description,limits[p][1],true);
}
export function validDraftReviewIdentity(d:DraftReviewIdentity):boolean{
  return hex(d.id,32)&&hex(d.campaign_id,32)&&hex(d.clip_id,32)&&hex(d.account_id,32)&&hex(d.payload_sha256,64)&&integer(d.created_at,0,4102444800)&&isPlatform(d.platform)&&validMetadata(d.metadata,d.platform);
}
const refKeys=["revision","sha256","created_at","approved_at"];
function revision(v:unknown,now:number):Revision{
  if(!object(v)||!exact(v,refKeys)||!integer(v.revision,1,1000)||!hex(v.sha256,64)||!integer(v.created_at,0,now)||
    !(v.approved_at===null||integer(v.approved_at,v.created_at,now)))throw Error("Invalid recorded revision");
  return {revision:v.revision,sha256:v.sha256,created_at:v.created_at,approved_at:v.approved_at};
}
export function parseDraftReferences(v:unknown,d:DraftReviewIdentity):DraftReferences{
  const flags=["payload_integrity_checked","local_eligibility_checked","account_readiness_checked","publication_permission_verified","publishing_enabled"];
  if(!validDraftReviewIdentity(d)||!object(v)||!exact(v,["schema_version","campaign_id","draft_id","clip_id","account_id","candidate_id","platform","draft_sha256","draft_created_at","observed_at","metadata","translations","translations_truncated","read_only","simulated",...flags])||
    v.schema_version!==1||v.campaign_id!==d.campaign_id||v.draft_id!==d.id||v.clip_id!==d.clip_id||v.account_id!==d.account_id||v.platform!==d.platform||v.draft_sha256!==d.payload_sha256||
    v.draft_created_at!==d.created_at||!hex(v.candidate_id,32)||!integer(v.observed_at,d.created_at,4102444800)||v.read_only!==true||v.simulated!==true||!flags.every(k=>v[k]===false)||
    !Array.isArray(v.translations)||v.translations.length>25||typeof v.translations_truncated!=="boolean"||(v.translations_truncated&&v.translations.length!==25))throw Error("Invalid draft reference response");
  const translations:TranslationReference[]=[];
  let prior="";
  for(const item of v.translations){
    if(!object(item)||!exact(item,["target_language",...refKeys])||!lang(item.target_language)||item.target_language<=prior)throw Error("Invalid translation language");
    const {target_language,...head}=item;
    translations.push({target_language,...revision(head,v.observed_at)});
    prior=target_language;
  }
  return {campaign_id:d.campaign_id,draft_id:d.id,clip_id:d.clip_id,account_id:d.account_id,candidate_id:v.candidate_id,platform:d.platform,
    draft_sha256:d.payload_sha256,draft_created_at:d.created_at,observed_at:v.observed_at,
    metadata:v.metadata===null?null:revision(v.metadata,v.observed_at),translations,translations_truncated:v.translations_truncated};
}
export function selectDraftReview(d:DraftReviewIdentity,r:DraftReferences|null,target:string|null):DraftReviewOptions|null{
  if(!r||!validDraftReviewIdentity(d)||r.campaign_id!==d.campaign_id||r.draft_id!==d.id||r.clip_id!==d.clip_id||r.account_id!==d.account_id||r.platform!==d.platform||r.draft_sha256!==d.payload_sha256||r.draft_created_at!==d.created_at||!r.metadata||r.metadata.approved_at===null)return null;
  const t=target===null?null:r.translations.find(item=>item.target_language===target&&item.approved_at!==null);
  if(target!==null&&!t)return null;
  return {draft_sha256:r.draft_sha256,metadata_revision:r.metadata.revision,metadata_sha256:r.metadata.sha256,target_language:target,
    translation_revision:t?.revision??null,translation_sha256:t?.sha256??null};
}
export function validDraftReviewOptions(d:DraftReviewIdentity,o:DraftReviewOptions):boolean{
  return validDraftReviewIdentity(d)&&object(o)&&exact(o,["draft_sha256","metadata_revision","metadata_sha256","target_language","translation_revision","translation_sha256"])&&
    o.draft_sha256===d.payload_sha256&&integer(o.metadata_revision,1,1000)&&hex(o.metadata_sha256,64)&&
    (o.target_language===null?o.translation_revision===null&&o.translation_sha256===null:lang(o.target_language)&&integer(o.translation_revision,1,1000)&&hex(o.translation_sha256,64));
}
export function parseDraftCompatibility(v:unknown,d:DraftReviewIdentity,o:DraftReviewOptions):DraftCompatibility{
  const negative=["hashtags_applied","semantic_accuracy_verified","translated_metadata_supported","draft_written","platform_contacted","publication_permission_verified","published","publishing_enabled"];
  const positive=["translation_is_subtitles_only","local_source_and_export_checked","read_only","simulated"];
  if(!validDraftReviewOptions(d,o)||!object(v)||!exact(v,["schema_version","campaign_id","draft_id","draft_sha256","export_provenance_sha256","account_revision","platform","metadata_revision","metadata_sha256","translation","review_sha256","status","title_matches","description_matches","draft_metadata_matches","proposed_metadata","reviewed_hashtags","metadata_origin","extractive_match",...negative,...positive])||
    v.schema_version!==1||v.campaign_id!==d.campaign_id||v.draft_id!==d.id||v.draft_sha256!==o.draft_sha256||v.platform!==d.platform||v.metadata_revision!==o.metadata_revision||v.metadata_sha256!==o.metadata_sha256||
    !hex(v.review_sha256,64)||!hex(v.export_provenance_sha256,64)||!integer(v.account_revision,1,1000000)||v.status!=="review_only"||
    !negative.every(k=>v[k]===false)||!positive.every(k=>v[k]===true)||!validMetadata(v.proposed_metadata,d.platform)||
    typeof v.extractive_match!=="boolean"||(v.metadata_origin!=="manual"&&v.metadata_origin!=="extractive_fixture_v1")||(v.metadata_origin==="extractive_fixture_v1"&&!v.extractive_match)||
    !Array.isArray(v.reviewed_hashtags)||v.reviewed_hashtags.length>10||!v.reviewed_hashtags.every(t=>typeof t==="string"&&/^#[A-Za-z0-9_]{1,40}$/.test(t))||
    new Set(v.reviewed_hashtags.map(t=>t.toLowerCase())).size!==v.reviewed_hashtags.length)throw Error("Invalid draft compatibility response");
  const title=v.proposed_metadata.title===d.metadata.title,description=v.proposed_metadata.description===d.metadata.description;
  if(v.title_matches!==title||v.description_matches!==description||v.draft_metadata_matches!==(title&&description))throw Error("Inconsistent draft comparison");
  let translation:TranslationReview|null=null;
  if(o.target_language===null){if(v.translation!==null)throw Error("Unexpected translation review");}
  else{
    const t=v.translation;
    if(!object(t)||!exact(t,["target_language","revision","sha256","source_sha256","subtitle_payload_sha256","cue_count","duration_ms"])||
      t.target_language!==o.target_language||t.revision!==o.translation_revision||t.sha256!==o.translation_sha256||
      !hex(t.source_sha256,64)||!hex(t.subtitle_payload_sha256,64)||!integer(t.cue_count,1,2000)||!integer(t.duration_ms,1,120000))throw Error("Invalid translation review");
    translation={target_language:o.target_language,revision:t.revision as number,sha256:t.sha256 as string,source_sha256:t.source_sha256,subtitle_payload_sha256:t.subtitle_payload_sha256,cue_count:t.cue_count,duration_ms:t.duration_ms};
  }
  return {review_sha256:v.review_sha256,account_revision:v.account_revision,export_provenance_sha256:v.export_provenance_sha256,title_matches:title,description_matches:description,draft_metadata_matches:title&&description,
    proposed_metadata:{title:v.proposed_metadata.title,description:v.proposed_metadata.description},reviewed_hashtags:[...v.reviewed_hashtags],metadata_origin:v.metadata_origin,extractive_match:v.extractive_match,translation};
}

export type DraftReviewChoice="none"|"metadata"|"subtitles";
// UI requires a positive choice; merely loading references is not submission.
export function selectedCompatibilityOptions(d:DraftReviewIdentity,r:DraftReferences|null,choice:DraftReviewChoice,target:string):DraftReviewOptions|null{
  if(choice==="metadata"&&target==="")return selectDraftReview(d,r,null);
  if(choice==="subtitles"&&lang(target))return selectDraftReview(d,r,target);
  return null;
}

export type MockDraftPreview={draft:DraftReviewIdentity&{simulated:true;publishing_enabled:false};mock_ready:boolean;reasons:string[];local_check_only:true;publication_permission_verified:false;published:false;publishing_enabled:false};
export function parseMockDraftPreview(v:unknown,campaign:string,draft:string):MockDraftPreview{
  const reasons=["mock_account_not_ready","provenance_changed","local_eligibility_or_integrity_failed"];
  if(!hex(campaign,32)||!hex(draft,32)||!object(v)||!exact(v,["draft","mock_ready","reasons","local_check_only","publication_permission_verified","published","publishing_enabled"])||
    !object(v.draft)||!exact(v.draft,["id","campaign_id","clip_id","account_id","platform","metadata","payload_sha256","created_at","simulated","publishing_enabled"])||
    v.draft.id!==draft||v.draft.campaign_id!==campaign||!hex(v.draft.clip_id,32)||!hex(v.draft.account_id,32)||!isPlatform(v.draft.platform)||
    !validMetadata(v.draft.metadata,v.draft.platform)||!hex(v.draft.payload_sha256,64)||!integer(v.draft.created_at,0,4102444800)||
    v.draft.simulated!==true||v.draft.publishing_enabled!==false||v.local_check_only!==true||v.publication_permission_verified!==false||
    v.published!==false||v.publishing_enabled!==false||!Array.isArray(v.reasons)||v.reasons.length>2||
    !v.reasons.every(r=>typeof r==="string"&&reasons.includes(r))||new Set(v.reasons).size!==v.reasons.length||
    (v.reasons.includes(reasons[1])&&v.reasons.includes(reasons[2]))||
    (v.reasons.length===2&&v.reasons[0]!==reasons[0])||v.mock_ready!==(v.reasons.length===0))throw Error("Invalid mock draft preview");
  const d=v.draft;
  return {draft:{id:draft,campaign_id:campaign,clip_id:d.clip_id as string,account_id:d.account_id as string,
    platform:d.platform as Platform,metadata:{title:(d.metadata as DraftReviewIdentity["metadata"]).title,description:(d.metadata as DraftReviewIdentity["metadata"]).description},
    payload_sha256:d.payload_sha256 as string,created_at:d.created_at as number,simulated:true,publishing_enabled:false},
    mock_ready:v.mock_ready as boolean,reasons:[...v.reasons],local_check_only:true,publication_permission_verified:false,published:false,publishing_enabled:false};
}
