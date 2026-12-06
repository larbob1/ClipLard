import {parseJournalInventory,parseJournalReview,parseJournalReceipt,validJournalKind,validJournalAcknowledgement,type JournalKind,type JournalInventory,type JournalReview,type JournalAcknowledgement,type JournalReceipt} from "./journalRecoveryContract";
import {parseExpandedPairReview} from "./expandedJournalContract";
import {parseAuthoringJournalReview} from "./sixKindJournalContract";
import {matchesClampedPage,densePageRows} from "./legacyPageContract";
import {validLearningInventoryRequest,parseLearningInventory,validLearningProposalRequest,verifyLearningProposal,expectedLearningChangePlan,verifyLearningChange,validLearningRecoveryReference,parseLearningRecovery,type LearningWriteReference,type LearningRecoveryObservation,type LearningChangeRequest,type LearningChangeResult,type LearningInventoryRequest,type LearningInventory,type LearningProposalRequest,type LearningProposal} from "./learningInventoryContract";
import {validBrandingInventoryRequest,parseBrandingInventory,validBrandingEditorRequest,verifyBrandingEditor,validBrandingRecoveryReference,parseBrandingRecovery,type BrandingInventoryRequest,type BrandingInventory,type BrandingEditorRequest,type BrandingEditorResult,type BrandingWriteReference,type BrandingRecoveryResult} from "./brandingInventoryContract";
import {validCaptionRequest,verifyCaptionResult,validCaptionRecoveryReference,parseCaptionRecovery,type CaptionRequest,type CaptionResult,type CaptionWriteReference,type CaptionRecoveryResult} from "./captionEditorContract";
import {validTimelineRequest,parseTimelineResult,canonicalTimelineRevision,canonicalTimelinePlan,validTimelineRecoveryReference,parseTimelineRecovery,type TimelineRequest,type TimelineResult,type TimelineWriteReference,type TimelineRecoveryResult} from "./timelineEditorContract";
import {validMetadataLibraryRequest,parseMetadataLibrary,type MetadataLibraryRequest,type MetadataLibraryResult} from "./metadataLibraryContract";
import {validImportRequest,parseImportResult,canonicalImportPlan,validImportRecoveryRequest,parseImportRecovery,type ImportRequest,type ImportResult,type ImportRecoveryRequest,type ImportRecoveryResult} from "./metadataImportContract";
import {validTranscriptQualitySelection,parseTranscriptQuality,validTranscriptInventoryRequest,parseTranscriptInventory,type TranscriptQualitySelection,type TranscriptQualityResult,type TranscriptInventoryRequest,type TranscriptInventory} from "./transcriptQualityContract";
import {validSubtitleRequest,parseSubtitleResult,canonicalSubtitleRevision,canonicalSubtitlePlan,canonicalSubtitleSrt,validSubtitleSidecarRequest,verifySubtitleSidecar,verifySubtitleExportPreparation,parseSubtitleExportReceipt,validSubtitleExportRecoveryReference,parseSubtitleExportObservation,type SubtitleExportRecoveryReference,type SubtitleExportObservation,type SubtitleExportRequest,type SubtitleExportReceipt,type SubtitleSidecarRequest,type SubtitleSidecarResult,type SubtitleRequest,type SubtitleResult,validTranslationRecoveryReference,parseTranslationRecovery,type SubtitleWriteReference,type TranslationRecoveryResult} from "./subtitleAuthoringContract";
import {validMetadataRequest,parseMetadataEditorResult,canonicalRevisionPayload,canonicalMetadataPlan,validMetadataBrowseRequest,parseMetadataBrowseResult,type MetadataBrowseRequest,type MetadataBrowseResult,type MetadataRequest,type MetadataEditorResult,validMetadataRecoveryReference,parseMetadataRecovery,type MetadataWriteReference,type MetadataRecoveryResult} from "./metadataAuthoringContract";
import {validReservationSelection,parseReservationPlan,matchesReservationPlan,canonicalReservationPlan,parseReservationReceipt,validSlotRecoveryReference,parseSlotRecovery,parseRecordedAttemptDetail,calendarAttemptReference,type RecordedAttemptDetail,type SlotRecoveryReference,type SlotRecoveryResult,type ReservationSelection,type ReservationPlan,type ReservationReceipt} from "./reservationContract";
import {validExportInventorySelection,parseExportInventory,validDraftSelection,canonicalMetadata,parseDraftPlan,matchesDraftPlan,parseCreatedDraft,validDraftRecoveryReference,parseDraftRecovery,type DraftRecoveryReference,type DraftRecoveryResult,type ExportInventory,type DraftSelection,type DraftPlan,type DraftCreated} from "./draftCreateContract";
import {parseExportCompatibility,validExportPreset,type ExportPreset,type ExportCompatibility} from "./exportCompatibilityContract";
import {platforms as accountPlatforms,parseAccountSnapshot,parseAccountChange,validAccountChange,type Account,type AccountChange,type AccountSnapshot} from "./mockAccountContract";
import {parseSetupDiagnostics,type SetupDiagnostics} from "./setupContract";
import {parseClipReferences,type ClipReferences} from "./clipReferenceContract";
import {parseDraftInventory,validDraftInventorySelection,type DraftInventory} from "./draftInventoryContract";
import {parseDraftReferences,parseDraftCompatibility,parseMockDraftPreview,validDraftReviewIdentity,validDraftReviewOptions,type DraftReviewIdentity,type DraftReferences,type DraftReviewOptions,type DraftCompatibility,type MockDraftPreview as MockDraftPreviewContract} from "./draftReviewContract";
export type MockDraftPreview=MockDraftPreviewContract;
import {parseLongHighlightReview,parseLongProposalPreflight,parseLongClipLineage,parseAdvisoryLineageHistory,parseAdvisoryLineageSave,parseAdvisoryLineageLookup,validateAdvisoryLookupSelection,matchAdvisoryLineageItem,validateAdvisoryHistorySelection,validateLongHighlightSelection,type LongHighlightSettings,type LongHighlightReview,type LongProposalPreflight,type LongClipLineage,type AdvisoryLineageHistory,type AdvisoryLineageSave,type AdvisoryLineageItem,parseAdvisoryCaptionCompatibility,validateAdvisoryCaptionSelection,type AdvisoryCaptionSettings,type AdvisoryCaptionCompatibility,parseAdvisoryDraftPrepared,parseAdvisoryDraftSave,parseAdvisoryDraftHistory,parseAdvisoryDraftLookup,parseAdvisoryDraftReplay,canonicalAdvisoryEditRecipe,matchAdvisoryEditRecipe,parseAdvisoryEditRecipe,type AdvisoryDraftPrepared,type AdvisoryDraftSave,type AdvisoryDraftHistory,type AdvisoryDraftLookup,type AdvisoryDraftReplay,type AdvisoryDraftItem} from "./longHighlightContract";
import {validateAdvisoryCaptionPageSelection,serializeAdvisoryCaptionCorrections,verifyAdvisoryCaptionTextPage,
  type AdvisoryCaptionReplacement,type AdvisoryCaptionTextPage} from "./longHighlightContract";
import {verifyAdvisoryCaptionRevisionPrepared,parseAdvisoryCaptionRevisionSave,parseAdvisoryCaptionRevisionHistory,
  parseAdvisoryCaptionRevisionLookup,verifyAdvisoryCaptionRevisionRecovery,
  type AdvisoryCaptionRevisionPrepared,type AdvisoryCaptionRevisionSave,type AdvisoryCaptionRevisionHistory,
  type AdvisoryCaptionRevisionLookup,type AdvisoryCaptionRevisionItem,type AdvisoryCaptionRevisionRecovery} from "./longHighlightContract";
import {verifyAdvisoryCaptionRemovalPreview,parseAdvisoryCaptionRemovalResult,parseAdvisoryCaptionRemovalReceipt,
  validateAdvisoryCaptionRemovalIdentity,type AdvisoryCaptionRemovalPreview,type AdvisoryCaptionRemovalSelected,
  type AdvisoryCaptionRemovalResult,type AdvisoryCaptionRemovalReceipt} from "./longHighlightContract";
import {advisoryConversionSelectionMetadata,verifyAdvisoryConversionReview,
  type AdvisoryConversionSelection,type AdvisoryConversionReview} from "./longHighlightContract";
import {parseAttemptEvidence,validateAttemptSelection,type AttemptEvidencePage} from "./attemptEvidenceContract";
import {parseExecutionObservationInventory,validateObservationSelection,type ExecutionObservationInventory} from "./executionObservationContract";
import {parseLongRunHistory,type LongRunHistory} from "./longRunContract";
import {parseQueueInspection,type QueueKind,type QueueDevice,type QueueInspectionPage} from "./queueContract";
import { invoke } from "@tauri-apps/api/core";
import {validInspectionCoverage,costEstimateMatches} from "./costContract";
import {validPermissionRecord,validDiagnosticState,strictEnum} from "./reviewContract";
import {validSchedulerConsistency,validCalendarConsistency} from "./scheduleConsistency";
import {fixedClipProfiles,validClipConsistency,validClipReviewProfile} from "./clipConsistency";

export const jobStates = ["queued", "running", "completed", "failed", "cancelled"] as const;
export const taskStates = ["queued", "running", "completed", "failed", "review_required", "cancelled"] as const;
const candidateStates = ["pending", "approved", "rejected"] as const;
const clipStates = ["prepared", "exported", "failed"] as const;
const stages = ["transcription", "highlights", "render"] as const;
type Counts<K extends string> = Record<K, number>;
export type TaskCounts = Counts<typeof taskStates[number]>;
type MediaTasks = { transcribe: TaskCounts; render: TaskCounts };
type CandidateCounts = Counts<typeof candidateStates[number]>;

export interface CampaignStatus {
  id: string;
  name: string;
  automation_mode: "manual" | "semi_automatic" | "autonomous";
  paused: boolean;
  stage_enabled: Record<typeof stages[number], boolean>;
  discovered_local: number;
  production_transcripts: number;
  candidates: CandidateCounts;
  media_tasks: MediaTasks;
  exported_clips: number;
}

export interface BackendStatus {
  schema_version: 2;
  page: number;
  page_size: 25;
  version: string;
  source_videos: number;
  permission_records: number;
  production_transcripts: number;
  discovery_jobs: Counts<typeof jobStates[number]>;
  candidates: CandidateCounts;
  media_tasks: MediaTasks;
  clips: Counts<typeof clipStates[number]>;
  campaign_count: number;
  campaigns: CampaignStatus[];
  publishing_enabled: false;
}

const object = (value: unknown): value is Record<string, unknown> =>
  typeof value === "object" && value !== null && !Array.isArray(value);
const count = (value: unknown): value is number =>
  typeof value === "number" && Number.isSafeInteger(value) && value >= 0;
const counts = (value: unknown, keys: readonly string[]) =>
  object(value) && keys.every(key => count(value[key]));
const media = (value: unknown) =>
  object(value) && counts(value.transcribe, taskStates) && counts(value.render, taskStates);
function campaign(value: unknown): boolean {
  if (!object(value)) return false;
  const enabled = value.stage_enabled;
  return typeof value.id === "string" && /^[0-9a-f]{32}$/.test(value.id) &&
    typeof value.name === "string" && value.name.length <= 200 &&
    typeof value.automation_mode === "string" &&
    ["manual", "semi_automatic", "autonomous"].includes(value.automation_mode) &&
    typeof value.paused === "boolean" && object(enabled) &&
    stages.every(stage => typeof enabled[stage] === "boolean") &&
    count(value.discovered_local) && count(value.production_transcripts) && count(value.exported_clips) &&
    counts(value.candidates, candidateStates) && media(value.media_tasks);
}

export function parseBackendStatus(value: unknown): BackendStatus {
  if (!object(value) || value.schema_version !== 2 || !count(value.page) || value.page > 40000 || value.page_size !== 25 || typeof value.version !== "string" ||
      !count(value.source_videos) || !count(value.permission_records) || !count(value.production_transcripts) ||
      !count(value.campaign_count) || !counts(value.discovery_jobs, jobStates) ||
      !counts(value.candidates, candidateStates) || !media(value.media_tasks) || !counts(value.clips, clipStates) ||
      !Array.isArray(value.campaigns) || !densePageRows(value.campaigns) || value.campaigns.length > 25 ||
      value.page > Math.max(0, Math.floor((value.campaign_count - 1) / 25)) ||
      value.campaigns.length !== Math.max(0, Math.min(value.campaign_count - value.page * 25, 25)) || !value.campaigns.every(campaign) ||
      new Set(value.campaigns.map(c => c.id)).size !== value.campaigns.length ||
      value.publishing_enabled !== false) {
    throw new Error("Incompatible desktop status");
  }
  return value as unknown as BackendStatus;
}

export async function readBackendStatus(page = 0): Promise<BackendStatus> {
  const result=parseBackendStatus(await invoke<unknown>("backend_status", {page}));
  if(!matchesClampedPage(page,result.page,result.campaign_count,result.page_size))throw Error("Unexpected campaign page");
  return result;
}

export async function changeCampaignState(c: CampaignStatus, paused: boolean): Promise<void> {
  const result = await invoke<unknown>("backend_campaign_state", {
    campaignId: c.id, paused, expectedMode: c.automation_mode,
  });
  if (!object(result) || result.id !== c.id || result.paused !== paused || result.publishing_enabled !== false) {
    throw new Error("Campaign state response could not be verified");
  }
}

export interface CampaignDetail {
  id: string;
  name: string;
  topic: string;
  automation_mode: CampaignStatus["automation_mode"];
  paused: boolean;
  daily_post_limit: number;
  discovery_interval_minutes: number;
  revision: string;
  publishing_enabled: false;
}

export type CampaignSave =
  | {action: "create"; name: string; topic: string}
  | {action: "duplicate"; id: string; revision: string; name: string}
  | {action: "edit"; id: string; revision: string; name: string; topic: string;
      automation_mode: CampaignDetail["automation_mode"]; daily_post_limit: number; discovery_interval_minutes: number};

function parseCampaignDetail(value: unknown): CampaignDetail {
  if (!object(value) || typeof value.id !== "string" || !/^[0-9a-f]{32}$/.test(value.id) ||
      typeof value.name !== "string" || value.name.length > 200 ||
      typeof value.topic !== "string" || value.topic.length > 1000 ||
      typeof value.automation_mode !== "string" || !["manual","semi_automatic","autonomous"].includes(value.automation_mode) ||
      typeof value.paused !== "boolean" ||
      !count(value.daily_post_limit) || value.daily_post_limit < 1 || value.daily_post_limit > 20 ||
      !count(value.discovery_interval_minutes) || value.discovery_interval_minutes < 5 || value.discovery_interval_minutes > 1440 ||
      typeof value.revision !== "string" || !/^[0-9a-f]{64}$/.test(value.revision) || value.publishing_enabled !== false) {
    throw new Error("Invalid campaign response");
  }
  return value as unknown as CampaignDetail;
}

export async function readCampaignDetail(id: string): Promise<CampaignDetail> {
  const result = parseCampaignDetail(await invoke<unknown>("backend_campaign_detail",{campaignId:id}));
  if (result.id !== id) throw new Error("Unexpected campaign");
  return result;
}

export async function saveCampaign(payload: CampaignSave): Promise<CampaignDetail> {
  const result = parseCampaignDetail(await invoke<unknown>("backend_campaign_save",{payload}));
  if (result.name !== payload.name.trim() ||
      (payload.action === "edit" && result.id !== payload.id) ||
      (payload.action !== "edit" && (!result.paused || result.automation_mode !== "manual")) ||
      (payload.action === "duplicate" && result.id === payload.id)) {
    throw new Error("Campaign save could not be confirmed");
  }
  return result;
}

export type TaskState = typeof taskStates[number];
export type TaskKind = "transcribe"|"render";
export type TaskFilters = {kind:TaskKind|"all";state:TaskState|"all";search:string};
export interface TaskRecord {
  id:string; campaign_id:string; campaign_name:string; kind:TaskKind; state:TaskState;
  priority:number; attempts:number; created_at:number; has_result:boolean;
}
export interface TaskPage {
  schema_version:1; page:number; page_size:25; total:number; tasks:TaskRecord[]; publishing_enabled:false;
}
function taskRecord(v:unknown):boolean {
  return object(v) && typeof v.id==="string" && /^[0-9a-f]{32}$/.test(v.id) &&
    typeof v.campaign_id==="string" && /^[0-9a-f]{32}$/.test(v.campaign_id) &&
    typeof v.campaign_name==="string" && v.campaign_name.length<=200 &&
    (v.kind==="transcribe" || v.kind==="render") && typeof v.state==="string" &&
    (taskStates as readonly string[]).includes(v.state) && count(v.priority) && v.priority<=100 &&
    count(v.attempts) && v.attempts<=3 && count(v.created_at) && typeof v.has_result==="boolean";
}
export async function readTasks(page:number,filters:TaskFilters):Promise<TaskPage> {
  const v=await invoke<unknown>("backend_tasks",{page,...filters});
  if (!object(v) || v.schema_version!==1 || !count(v.page) || v.page>40000 || v.page_size!==25 ||
      !count(v.total) || v.page>Math.max(0,Math.floor((v.total-1)/25)) || !Array.isArray(v.tasks)||!densePageRows(v.tasks)||!matchesClampedPage(page,v.page,v.total,v.page_size) ||
      v.tasks.length!==Math.max(0,Math.min(25,v.total-v.page*25)) || !v.tasks.every(t=>taskRecord(t)&&(filters.kind==="all"||t.kind===filters.kind)&&(filters.state==="all"||t.state===filters.state)) ||
      new Set(v.tasks.map(t=>t.id)).size!==v.tasks.length || v.publishing_enabled!==false) {
    throw new Error("Invalid task page");
  }
  return v as unknown as TaskPage;
}
export async function controlTask(task:TaskRecord,action:"cancel"|"retry"):Promise<void> {
  const v=await invoke<unknown>("backend_task_control",{taskId:task.id,action,attempts:task.attempts});
  if (!object(v) || v.id!==task.id || v.state!==(action==="cancel"?"cancelled":"queued") ||
      v.attempts!==task.attempts || v.publishing_enabled!==false) throw new Error("Unconfirmed task change");
}

export type LibraryView="sources"|"candidates"|"exports";
export const libraryStates={
  sources:["all","unverified","recorded","expired","revoked"],
  candidates:["all","pending","approved","rejected"],
  exports:["all","prepared","exported","failed"],
} as const;
interface LibraryBase {id:string;campaign_id:string;campaign_name:string;filename:string;state:string}
export interface LibrarySource extends LibraryBase {size_bytes:number}
export interface LibraryCandidate extends LibraryBase {start_ms:number;end_ms:number;score:number;revision:string;created_at:number;reviewed_at:number|null}
export interface LibraryExport extends LibraryBase {size_bytes:number;duration_seconds:number;width:number;height:number;profile:string;created_at:number}
export type LibraryItem=LibrarySource|LibraryCandidate|LibraryExport;
export interface LibraryPage {schema_version:1;view:LibraryView;page:number;page_size:25;total:number;items:LibraryItem[];publishing_enabled:false}
function libraryItem(v:unknown,view:LibraryView):boolean {
  if (!object(v)||typeof v.id!=="string"||!(view==="sources"?/^[0-9a-f]{64}$/:/^[0-9a-f]{32}$/).test(v.id)||
      typeof v.campaign_id!=="string"||!/^[0-9a-f]{32}$/.test(v.campaign_id)||
      typeof v.campaign_name!=="string"||v.campaign_name.length>200||typeof v.filename!=="string"||v.filename.length>510||
      typeof v.state!=="string"||v.state==="all"||!(libraryStates[view] as readonly string[]).includes(v.state)) return false;
  if(view==="sources")return count(v.size_bytes);
  if(view==="candidates")return count(v.start_ms)&&count(v.end_ms)&&v.end_ms>v.start_ms&&count(v.score)&&v.score<=100&&
    typeof v.revision==="string"&&/^[0-9a-f]{64}$/.test(v.revision)&&count(v.created_at)&&(v.reviewed_at===null||count(v.reviewed_at));
  return count(v.size_bytes)&&typeof v.duration_seconds==="number"&&Number.isFinite(v.duration_seconds)&&v.duration_seconds>0&&
    count(v.width)&&v.width>0&&count(v.height)&&v.height>0&&typeof v.profile==="string"&&v.profile.length<=100&&count(v.created_at);
}
export async function readLibrary(view:LibraryView,page:number,state:string,search:string):Promise<LibraryPage>{
  const v=await invoke<unknown>("backend_library",{view,page,state,search});
  if(!object(v)||v.schema_version!==1||v.view!==view||!count(v.page)||v.page>40000||v.page_size!==25||
      !count(v.total)||v.page>Math.max(0,Math.floor((v.total-1)/25))||!Array.isArray(v.items)||!densePageRows(v.items)||!matchesClampedPage(page,v.page,v.total,v.page_size)||
      v.items.length!==Math.max(0,Math.min(25,v.total-v.page*25))||!v.items.every(i=>libraryItem(i,view)&&(state==="all"||i.state===state))||
      new Set(v.items.map(i=>i.id)).size!==v.items.length||v.publishing_enabled!==false) throw new Error("Invalid library page");
  return v as unknown as LibraryPage;
}
export async function previewCandidate(item:LibraryCandidate):Promise<{excerpt:string;truncated:boolean}>{
  const v=await invoke<unknown>("backend_library_preview",{campaignId:item.campaign_id,candidateId:item.id});
  if(!object(v)||v.id!==item.id||v.revision!==item.revision||typeof v.excerpt!=="string"||v.excerpt.length>8000||
      typeof v.truncated!=="boolean"||v.publishing_enabled!==false)throw new Error("Candidate changed");
  return {excerpt:v.excerpt,truncated:v.truncated};
}
export async function reviewLibraryCandidate(item:LibraryCandidate,decision:"approved"|"rejected"):Promise<void>{
  const v=await invoke<unknown>("backend_library_review",{campaignId:item.campaign_id,candidateId:item.id,decision,revision:item.revision,confirmed:true});
  if(!object(v)||v.id!==item.id||v.state!==decision||v.publishing_enabled!==false)throw new Error("Review unconfirmed");
}
export async function verifyLibraryExport(item:LibraryExport):Promise<{integrity:string;local_processing_eligible:boolean}>{
  const v=await invoke<unknown>("backend_library_verify",{campaignId:item.campaign_id,clipId:item.id});
  if(!object(v)||v.id!==item.id||v.state!==item.state||typeof v.integrity!=="string"||
    !["verified","changed","missing","unavailable","not_checked"].includes(v.integrity)||
    typeof v.local_processing_eligible!=="boolean"||v.publishing_enabled!==false)throw new Error("Verification unconfirmed");
  return {integrity:v.integrity,local_processing_eligible:v.local_processing_eligible};
}

export interface PermissionReviewSummary {
  observed_at:number;warning_days:30;campaign_counts:Record<"revoked"|"unverified"|"expired"|"expiring"|"recorded",number>;
  campaign_total:number;transcripts:number;candidates:number;exports:number;media_tasks:number;
  queued_tasks:number;running_tasks:number;unclassified_malformed_tasks:number;
  file_integrity_checked:false;changed_records:0;publishing_enabled:false;
}
function validPermissionReview(v:unknown):boolean {
  if(!object(v)||!count(v.observed_at)||v.observed_at>4102444800||v.warning_days!==30||
     !object(v.campaign_counts)||!count(v.campaign_total)||v.file_integrity_checked!==false||
     v.changed_records!==0||v.publishing_enabled!==false)return false;
  const counts=v.campaign_counts;
  const keys=["revoked","unverified","expired","expiring","recorded"];
  if(Object.keys(counts).length!==keys.length||!keys.every(k=>count(counts[k])))return false;
  const sum=keys.reduce((n,k)=>n+Number(counts[k]),0);
  if(!Number.isSafeInteger(sum)||sum!==v.campaign_total)return false;
  return count(v.transcripts)&&count(v.candidates)&&count(v.exports)&&count(v.media_tasks)&&
    count(v.queued_tasks)&&count(v.running_tasks)&&v.queued_tasks+v.running_tasks<=v.media_tasks&&
    count(v.unclassified_malformed_tasks);
}
export interface PermissionDetail {
  id:string;campaign_id:string;path:string;size_bytes:number;globally_revoked:boolean;
  permission_exists:boolean;recorded_at:number|null;expires_at:number|null;revoked:boolean;revision:string;
  review_summary:PermissionReviewSummary;
  publishing_enabled:false;
}
export async function readPermission(item:LibrarySource):Promise<PermissionDetail>{
  const v=await invoke<unknown>("backend_permission_detail",{campaignId:item.campaign_id,sourceId:item.id});
  if(!object(v)||v.id!==item.id||v.campaign_id!==item.campaign_id||typeof v.path!=="string"||v.path.length>8192||
    !count(v.size_bytes)||typeof v.globally_revoked!=="boolean"||typeof v.permission_exists!=="boolean"||
    typeof v.revoked!=="boolean"||!(v.recorded_at===null||count(v.recorded_at))||!(v.expires_at===null||count(v.expires_at))||
    typeof v.revision!=="string"||!/^[0-9a-f]{64}$/.test(v.revision)||v.publishing_enabled!==false||!validPermissionReview(v.review_summary)||!validPermissionRecord(v))throw new Error("Invalid permission detail");
  return v as unknown as PermissionDetail;
}
export async function changePermission(detail:PermissionDetail,action:"record"|"revoke",evidence:string,expiresAt:number|null):Promise<void>{
  const common={action,campaign_id:detail.campaign_id,source_id:detail.id,revision:detail.revision,confirmed:true};
  const payload=action==="record"?{...common,evidence,expires_at:expiresAt}:common;
  const v=await invoke<unknown>("backend_permission_change",{payload});
  if(!object(v)||v.id!==detail.id||v.action!==action||v.publishing_enabled!==false)throw new Error("Permission change unconfirmed");
}
export async function checkPermission(item:LibrarySource):Promise<string>{
  const v=await invoke<unknown>("backend_permission_check",{campaignId:item.campaign_id,sourceId:item.id});
  if(!object(v)||v.id!==item.id||typeof v.eligibility!=="string"||
    !["unknown_candidate","revoked","unverified","expired","unavailable","changed","eligible"].includes(v.eligibility)||
    v.publishing_enabled!==false)throw new Error("Permission check unconfirmed");
  return v.eligibility;
}

export interface DiscoveryFolderSummary {id:string;name:string;enabled:boolean}
export interface DiscoveryFolderPage {schema_version:1;campaign_id:string;campaign_paused:boolean;page:number;page_size:25;total:number;items:DiscoveryFolderSummary[];publishing_enabled:false}
export interface DiscoveryFolder {id:string;campaign_id:string;folder:string;include:string[];exclude:string[];enabled:boolean;revision:string;publishing_enabled:false}
export type DiscoveryFolderSave =
  | {action:"add";campaign_id:string;folder:string;include:string[];exclude:string[];confirmed:true}
  | {action:"edit";campaign_id:string;id:string;revision:string;include:string[];exclude:string[];confirmed:true}
  | {action:"state";campaign_id:string;id:string;revision:string;enabled:boolean;confirmed:true};
const validId=(v:unknown):v is string=>typeof v==="string"&&/^[0-9a-f]{32}$/.test(v);
const terms=(v:unknown)=>Array.isArray(v)&&v.length<=50&&v.every(x=>typeof x==="string"&&x.length<=200);
function parseFolder(v:unknown,campaignId:string):DiscoveryFolder{
  if(!object(v)||!validId(v.id)||v.campaign_id!==campaignId||typeof v.folder!=="string"||v.folder.length>8192||
     !terms(v.include)||!terms(v.exclude)||typeof v.enabled!=="boolean"||typeof v.revision!=="string"||
     !/^[0-9a-f]{64}$/.test(v.revision)||v.publishing_enabled!==false)throw new Error("Invalid folder detail");
  return v as unknown as DiscoveryFolder;
}
export async function readDiscoveryFolders(campaignId:string,page:number):Promise<DiscoveryFolderPage>{
  const v=await invoke<unknown>("backend_discovery_folders",{campaignId,page});
  if(!object(v)||v.schema_version!==1||v.campaign_id!==campaignId||typeof v.campaign_paused!=="boolean"||
    !count(v.page)||v.page>40000||v.page_size!==25||!count(v.total)||v.page>Math.max(0,Math.floor((v.total-1)/25))||
    !Array.isArray(v.items)||!densePageRows(v.items)||!matchesClampedPage(page,v.page,v.total,v.page_size)||v.items.length!==Math.max(0,Math.min(25,v.total-v.page*25))||
    !v.items.every(i=>object(i)&&validId(i.id)&&typeof i.name==="string"&&i.name.length<=510&&typeof i.enabled==="boolean")||
    new Set(v.items.map(i=>i.id)).size!==v.items.length||v.publishing_enabled!==false)throw new Error("Invalid folder page");
  return v as unknown as DiscoveryFolderPage;
}
export async function readDiscoveryFolder(campaignId:string,sourceId:string):Promise<DiscoveryFolder>{
  const v=parseFolder(await invoke<unknown>("backend_discovery_detail",{campaignId,sourceId}),campaignId);
  if(v.id!==sourceId)throw new Error("Unexpected folder");
  return v;
}
export async function saveDiscoveryFolder(payload:DiscoveryFolderSave):Promise<DiscoveryFolder>{
  const v=parseFolder(await invoke<unknown>("backend_discovery_save",{payload}),payload.campaign_id);
  if(payload.action==="add"?v.enabled:v.id!==payload.id||(payload.action==="state"&&v.enabled!==payload.enabled))
    throw new Error("Folder change not confirmed");
  return v;
}

export interface DiscoveryRun {id:string;started_at:number;outcome:"completed"|"failed";matched:number}
function validRun(v:unknown):v is DiscoveryRun{
  return object(v)&&validId(v.id)&&count(v.started_at)&&(v.outcome==="completed"||v.outcome==="failed")&&count(v.matched);
}
export async function readDiscoveryHistory(folder:DiscoveryFolder):Promise<DiscoveryRun[]>{
  const v=await invoke<unknown>("backend_discovery_history",{campaignId:folder.campaign_id,sourceId:folder.id});
  if(!object(v)||v.source_id!==folder.id||v.publishing_enabled!==false||!Array.isArray(v.runs)||v.runs.length>100||!v.runs.every(validRun))
    throw new Error("Invalid scan history");
  return v.runs;
}
export async function scanDiscoveryFolder(folder:DiscoveryFolder):Promise<{run:DiscoveryRun|null;deferred:boolean;reasons:string[]}>{
  const v=await invoke<unknown>("backend_discovery_scan",{campaignId:folder.campaign_id,sourceId:folder.id,revision:folder.revision,confirmed:true});
  if(!object(v)||v.source_id!==folder.id||v.publishing_enabled!==false||typeof v.deferred!=="boolean"||
    (v.deferred?v.run!==null:!validRun(v.run))||!Array.isArray(v.reasons)||v.reasons.length>20||
    !v.reasons.every(r=>typeof r==="string"&&/^[a-z_]{1,64}$/.test(r)))throw new Error("Scan result unconfirmed");
  return {run:v.run as DiscoveryRun|null,deferred:v.deferred,reasons:v.reasons};
}

export type DiscoveryJobState=typeof jobStates[number];
export type DiscoveryReadiness="lease_expired"|"lease_active"|"policy_blocked"|"attempt_limit"|"waiting"|"eligible_to_claim"|"terminal";
export interface DiscoveryJob {
  id:string;source_id:string;campaign_id:string;campaign_name:string;folder_name:string;
  state:DiscoveryJobState;priority:number;created_at:number;available_at:number;
  attempts:number;max_attempts:number;lease_until:number|null;revision:string;
  source_enabled:boolean;campaign_paused:boolean;automation_mode:CampaignStatus["automation_mode"];readiness:DiscoveryReadiness;
}
export interface DiscoveryJobPage {schema_version:1;page:number;page_size:25;total:number;observed_at:number;items:DiscoveryJob[];publishing_enabled:false}
function validDiscoveryJob(v:unknown):boolean{
  if(!object(v)||!validId(v.id)||!validId(v.source_id)||!validId(v.campaign_id)||
    typeof v.campaign_name!=="string"||v.campaign_name.length>200||
    typeof v.folder_name!=="string"||v.folder_name.length>510||
    typeof v.state!=="string"||!(jobStates as readonly string[]).includes(v.state)||
    !count(v.priority)||v.priority>100||!count(v.created_at)||!count(v.available_at)||
    !count(v.attempts)||!count(v.max_attempts)||v.max_attempts<1||v.max_attempts>10||v.attempts>v.max_attempts||
    (v.state==="running"?!count(v.lease_until):v.lease_until!==null)||
    typeof v.source_enabled!=="boolean"||typeof v.campaign_paused!=="boolean"||
    typeof v.automation_mode!=="string"||!["manual","semi_automatic","autonomous"].includes(v.automation_mode)||
    typeof v.revision!=="string"||!/^[0-9a-f]{64}$/.test(v.revision))return false;
  return v.state==="running"?strictEnum(v.readiness,["lease_active","lease_expired"]):
    v.state==="queued"?strictEnum(v.readiness,["policy_blocked","attempt_limit","waiting","eligible_to_claim"]):
    v.readiness==="terminal";
}
export async function readDiscoveryJobs(page:number,state:DiscoveryJobState|"all",search:string):Promise<DiscoveryJobPage>{
  const v=await invoke<unknown>("backend_discovery_jobs",{page,state,search});
  if(!object(v)||v.schema_version!==1||!count(v.page)||v.page>40000||v.page_size!==25||
    !count(v.total)||!count(v.observed_at)||v.page>Math.max(0,Math.floor((v.total-1)/25))||
    !Array.isArray(v.items)||!densePageRows(v.items)||!matchesClampedPage(page,v.page,v.total,v.page_size)||v.items.length!==Math.max(0,Math.min(25,v.total-v.page*25))||
    !v.items.every(i=>validDiscoveryJob(i)&&(state==="all"||i.state===state))||new Set(v.items.map(i=>i.id)).size!==v.items.length||v.publishing_enabled!==false)
    throw new Error("Invalid discovery job page");
  return v as unknown as DiscoveryJobPage;
}
export async function cancelDiscoveryJob(job:DiscoveryJob):Promise<void>{
  const v=await invoke<unknown>("backend_discovery_cancel",{campaignId:job.campaign_id,jobId:job.id,revision:job.revision,confirmed:true});
  if(!object(v)||v.id!==job.id||v.state!=="cancelled"||v.publishing_enabled!==false)throw new Error("Cancellation unconfirmed");
}

export const sourceFileStates=["unchanged_metadata","changed_metadata","missing","unavailable","not_checked"] as const;
export type SourceFileState=typeof sourceFileStates[number];
export type SourceAuditSort="path"|"size"|"modified";
export interface SourceAuditItem {id:string;filename:string;size_bytes:number;file_state:SourceFileState;recorded_duplicate_group:string|null;recorded_group_count:number}
export interface SourceAuditPage {schema_version:1;campaign_id:string;campaign_name:string;page:number;page_size:25;total:number;items:SourceAuditItem[];counts:Record<SourceFileState,number>;changed_records:0;deleted:0;publishing_enabled:false}
function validAuditItem(v:unknown):boolean{
  return object(v)&&typeof v.id==="string"&&/^[0-9a-f]{64}$/.test(v.id)&&typeof v.filename==="string"&&v.filename.length<=510&&count(v.size_bytes)&&
    typeof v.file_state==="string"&&(sourceFileStates as readonly string[]).includes(v.file_state)&&count(v.recorded_group_count)&&
    (v.recorded_duplicate_group===null?v.recorded_group_count===0:typeof v.recorded_duplicate_group==="string"&&/^[0-9a-f]{64}$/.test(v.recorded_duplicate_group)&&v.recorded_group_count>=2);
}
export async function readSourceAudit(campaignId:string,page:number,sort:SourceAuditSort,search:string):Promise<SourceAuditPage>{
  const v=await invoke<unknown>("backend_source_audit",{campaignId,page,sort,search});
  if(!object(v)||v.schema_version!==1||v.campaign_id!==campaignId||typeof v.campaign_name!=="string"||v.campaign_name.length>200||
    !count(v.page)||v.page>40000||v.page_size!==25||!count(v.total)||v.page>Math.max(0,Math.floor((v.total-1)/25))||
    !Array.isArray(v.items)||!densePageRows(v.items)||!matchesClampedPage(page,v.page,v.total,v.page_size)||v.items.length!==Math.max(0,Math.min(25,v.total-v.page*25))||
    !v.items.every(validAuditItem)||new Set(v.items.map(i=>i.id)).size!==v.items.length||
    !object(v.counts)||v.changed_records!==0||v.deleted!==0||v.publishing_enabled!==false)throw new Error("Invalid source audit");
  const counts=v.counts;
  const items=v.items;
  if(!sourceFileStates.every(s=>count(counts[s])&&counts[s]===items.filter(i=>i.file_state===s).length))throw new Error("Invalid audit counts");
  return v as unknown as SourceAuditPage;
}

export type InspectionState="running"|"completed"|"failed";
export type InspectionError="inspection_failed"|"source_changed"|"invalid_result";
export interface InspectionRun {
  id:string;started_at:number;finished_at:number|null;state:InspectionState;error_code:InspectionError|null;
  duration_seconds:number|null;width:number|null;height:number|null;frame_rate:number|null;has_audio:boolean|null;
}
export interface InspectionPage {
  source_id:string;page:number;page_size:25;total:number;items:InspectionRun[];state_counts:Record<InspectionState,number>;historical_only:true;publishing_enabled:false;
}
function positiveFinite(v:unknown):v is number{return typeof v==="number"&&Number.isFinite(v)&&v>0;}
function validInspection(v:unknown):boolean{
  if(!object(v)||!validId(v.id)||!count(v.started_at)||
    !strictEnum(v.state,["running","completed","failed"]))return false;
  if(v.state==="running" ? v.finished_at!==null : !count(v.finished_at)||v.finished_at<v.started_at)return false;
  if(v.state==="failed" ? !strictEnum(v.error_code,["inspection_failed","source_changed","invalid_result"]) : v.error_code!==null)return false;
  if(v.state!=="completed")return v.duration_seconds===null&&v.width===null&&v.height===null&&v.frame_rate===null&&v.has_audio===null;
  return positiveFinite(v.duration_seconds)&&count(v.width)&&v.width>=1&&v.width<=16384&&
    count(v.height)&&v.height>=1&&v.height<=16384&&
    (v.frame_rate===null||positiveFinite(v.frame_rate)&&v.frame_rate<=1000)&&typeof v.has_audio==="boolean";
}
export async function readInspectionHistory(source:LibrarySource,page:number):Promise<InspectionPage>{
  const v=await invoke<unknown>("backend_inspection_history",{campaignId:source.campaign_id,sourceId:source.id,page});
  if(!object(v)||v.source_id!==source.id||!count(v.page)||v.page>40000||v.page_size!==25||
    !count(v.total)||v.page>Math.max(0,Math.floor((v.total-1)/25))||
    !Array.isArray(v.items)||!densePageRows(v.items)||!matchesClampedPage(page,v.page,v.total,v.page_size)||v.items.length!==Math.max(0,Math.min(25,v.total-v.page*25))||
    !v.items.every(validInspection)||new Set(v.items.map(i=>i.id)).size!==v.items.length||
    !object(v.state_counts)||Object.keys(v.state_counts).length!==3||!count(v.state_counts.running)||!count(v.state_counts.completed)||!count(v.state_counts.failed)||
    v.state_counts.running+v.state_counts.completed+v.state_counts.failed!==v.total||
    v.historical_only!==true||v.publishing_enabled!==false)throw new Error("Invalid inspection history");
  return v as unknown as InspectionPage;
}

export interface LocalModelItem {id:string;label:string;assets_sha256:string;file_count:number;size_bytes:number;registered_at:number;asset_status:"not_checked"}
export interface LocalDependency {name:string;installed:boolean;version:string|null}
export interface LocalModelsPage {schema_version:1;page:number;page_size:25;total:number;items:LocalModelItem[];dependencies:LocalDependency[];runtime_verified:false;publishing_enabled:false}
export async function readModels(page:number):Promise<LocalModelsPage>{
  const v=await invoke<unknown>("backend_models_list",{page});
  if(!object(v)||v.schema_version!==1||!count(v.page)||v.page>40000||v.page_size!==25||
    !count(v.total)||v.page>Math.max(0,Math.floor((v.total-1)/25))||!Array.isArray(v.items)||!densePageRows(v.items)||!matchesClampedPage(page,v.page,v.total,v.page_size)||
    v.items.length!==Math.max(0,Math.min(25,v.total-v.page*25))||
    !v.items.every(i=>object(i)&&validId(i.id)&&typeof i.label==="string"&&/^[A-Za-z0-9_.-]{1,100}$/.test(i.label)&&
      typeof i.assets_sha256==="string"&&/^[0-9a-f]{64}$/.test(i.assets_sha256)&&count(i.file_count)&&i.file_count>=4&&i.file_count<=64&&
      count(i.size_bytes)&&i.size_bytes>0&&i.size_bytes<=17179869184&&count(i.registered_at)&&i.asset_status==="not_checked")||
    new Set(v.items.map(i=>i.id)).size!==v.items.length||!Array.isArray(v.dependencies)||v.dependencies.length!==3||
    !v.dependencies.every(d=>object(d)&&typeof d.name==="string"&&["faster-whisper","ctranslate2","av"].includes(d.name)&&
      typeof d.installed==="boolean"&&(d.installed?typeof d.version==="string"&&d.version.length<=100:d.version===null))||
    new Set(v.dependencies.map(d=>d.name)).size!==3||v.runtime_verified!==false||v.publishing_enabled!==false)
      throw new Error("Invalid local model inventory");
  return v as unknown as LocalModelsPage;
}

export const resourceModes=["eco","balanced","performance","idle_only","gaming"] as const;
export type ResourceSettings={
  resource_mode:typeof resourceModes[number];
  max_local_jobs:number;
  min_free_disk_gb:number;
  min_free_ram_gb:number;
  gpu_busy_percent:number;
  min_free_vram_gb:number;
  pause_while_gaming:boolean;
};
export const resourceRanges={
  max_local_jobs:[1,8],min_free_disk_gb:[1,10000],min_free_ram_gb:[1,1024],gpu_busy_percent:[1,100],min_free_vram_gb:[1,128],
} as const;
type NumericResourceKey=keyof typeof resourceRanges;
export function validResourceSettings(value:unknown):value is ResourceSettings{
  if(!object(value)||Object.keys(value).length!==7||typeof value.resource_mode!=="string"||
     !resourceModes.includes(value.resource_mode as ResourceSettings["resource_mode"])||typeof value.pause_while_gaming!=="boolean")return false;
  return (Object.keys(resourceRanges) as NumericResourceKey[]).every(k=>{
    const v=value[k];const [low,high]=resourceRanges[k];return count(v)&&v>=low&&v<=high;
  });
}
type Admission={allowed:boolean;reasons:string[];worker_limit:number};
export type ResourceSnapshot={
  schema_version:1;settings:ResourceSettings;revision:string;running:number;
  measurements:{free_disk_bytes:number|null;free_ram_bytes:number|null;cpu_percent:number|null;
    gpu_percent:number|null;gpu_free_vram_bytes:number|null;gaming:boolean|null;idle:boolean|null;gpu_temperature_c:number|null};
  cpu_admission:Admission;gpu_admission:Admission;publishing_enabled:false;
};
const resourceReasons=["worker_limit","gaming","idle_not_confirmed","disk_unknown","disk_low","ram_unknown","ram_low",
  "cpu_unknown","cpu_busy","gpu_unknown","gpu_busy","vram_unknown","vram_low","temperature_unknown","temperature_high"];
function validAdmission(v:unknown):v is Admission{
  return object(v)&&typeof v.allowed==="boolean"&&Array.isArray(v.reasons)&&v.reasons.length<=resourceReasons.length&&
    v.reasons.every(r=>typeof r==="string"&&resourceReasons.includes(r))&&new Set(v.reasons).size===v.reasons.length&&
    v.allowed===(v.reasons.length===0)&&count(v.worker_limit)&&v.worker_limit>=1&&v.worker_limit<=8;
}
function validResourceRevision(value:unknown):value is Record<string,unknown>&{settings:ResourceSettings;revision:string;publishing_enabled:false}{
  return object(value)&&validResourceSettings(value.settings)&&typeof value.revision==="string"&&
    /^[0-9a-f]{64}$/.test(value.revision)&&value.publishing_enabled===false;
}
export function parseResourceSnapshot(value:unknown):ResourceSnapshot{
  if(!object(value)||!validResourceRevision(value)||value.schema_version!==1||!count(value.running)||
      !validAdmission(value.cpu_admission)||!validAdmission(value.gpu_admission)||!object(value.measurements))
    throw new Error("Invalid resource response");
  const m=value.measurements;
  for(const k of ["free_disk_bytes","free_ram_bytes","gpu_free_vram_bytes"])if(m[k]!==null&&!count(m[k]))throw new Error("Invalid resource bytes");
  for(const k of ["cpu_percent","gpu_percent"]){const v=m[k];if(v!==null&&(typeof v!=="number"||!Number.isFinite(v)||v<0||v>100))throw new Error("Invalid utilization");}
  const temp=m.gpu_temperature_c;if(temp!==null&&(typeof temp!=="number"||!Number.isFinite(temp)||temp<0||temp>150))throw new Error("Invalid temperature");
  for(const k of ["gaming","idle"])if(m[k]!==null&&typeof m[k]!=="boolean")throw new Error("Invalid activity");
  return value as unknown as ResourceSnapshot;
}
export async function readResources(){return parseResourceSnapshot(await invoke<unknown>("backend_resources"));}
export async function saveResources(settings:ResourceSettings,revision:string){
  if(!validResourceSettings(settings)||!/^[0-9a-f]{64}$/.test(revision))throw new Error("Invalid settings");
  const value=await invoke<unknown>("backend_resources_save",{payload:{settings,revision}});
  if(!validResourceRevision(value)||Object.keys(settings).some(k=>settings[k as keyof ResourceSettings]!==value.settings[k as keyof ResourceSettings]))throw new Error("Settings save unverified");
  return value;
}

export const workflowStages=["transcription","highlights","render"] as const;
export type WorkflowStage=typeof workflowStages[number];
type TranscriptionPolicy={enabled:boolean;seconds:number;device:"cpu"|"cuda"};
type HighlightPolicy={enabled:boolean;min_ms:number;target_ms:number;max_ms:number;limit:number};
type RenderPolicy={enabled:boolean;folder:string;profile:string;allow_cpu_fallback:boolean};
export type WorkflowPolicy=TranscriptionPolicy|HighlightPolicy|RenderPolicy;
type ProfileChoice={id:string;dynamic:boolean;gpu:boolean};
type StagePreview="campaign_inactive"|"policy_disabled"|"eligible_to_check";
type WorkflowProgress={paused:boolean;automation_mode:CampaignStatus["automation_mode"];
  production_transcripts:number;highlight_runs:number;candidates:CandidateCounts;clips:Counts<typeof clipStates[number]>;
  media_tasks:MediaTasks;crop_tasks:TaskCounts;stage_enabled:Record<WorkflowStage|"crop",boolean>};
export type WorkflowSnapshot={campaign_id:string;policies:Record<WorkflowStage,{settings:WorkflowPolicy;revision:string}>;
  profiles:ProfileChoice[];preview:Record<WorkflowStage|"crop",StagePreview>;progress:WorkflowProgress;publishing_enabled:false};
const profileId=(v:unknown):v is string=>typeof v==="string"&&/^[a-z0-9-]{1,100}$/.test(v);
const revisionId=(v:unknown):v is string=>typeof v==="string"&&/^[0-9a-f]{64}$/.test(v);
const between=(v:unknown,lo:number,hi:number):v is number=>count(v)&&v>=lo&&v<=hi;
export function validWorkflowPolicy(stage:WorkflowStage,v:unknown):v is WorkflowPolicy{
  if(!object(v)||typeof v.enabled!=="boolean")return false;
  if(stage==="transcription")return Object.keys(v).length===3&&between(v.seconds,1,600)&&strictEnum(v.device,["cpu","cuda"])&&typeof v.device==="string";
  if(stage==="highlights")return Object.keys(v).length===5&&between(v.min_ms,1000,120000)&&between(v.target_ms,v.min_ms,120000)&&between(v.max_ms,v.target_ms,120000)&&between(v.limit,1,50);
  return Object.keys(v).length===4&&typeof v.folder==="string"&&v.folder.length<=2048&&
    !/[\x00-\x1f\x7f]/.test(v.folder)&&(!v.enabled||v.folder.trim().length>0)&&profileId(v.profile)&&typeof v.allow_cpu_fallback==="boolean";
}
export function parseWorkflowSnapshot(value:unknown,campaignId:string):WorkflowSnapshot{
  if(!object(value)||value.schema_version!==1||value.campaign_id!==campaignId||value.publishing_enabled!==false||
      !object(value.policies)||!object(value.preview)||!object(value.progress)||!Array.isArray(value.profiles)||
      value.profiles.length<1||value.profiles.length>64)throw new Error("Invalid workflow response");
  const choices=value.profiles;
  if(!choices.every(p=>object(p)&&profileId(p.id)&&typeof p.dynamic==="boolean"&&typeof p.gpu==="boolean")||
      new Set(choices.map(p=>p.id)).size!==choices.length)throw new Error("Invalid render profiles");
  const policies=value.policies;
  for(const stage of workflowStages){
    const p=policies[stage];
    if(!object(p)||!revisionId(p.revision)||!validWorkflowPolicy(stage,p.settings))throw new Error("Invalid workflow policy");
    if(stage==="render"&&"profile" in p.settings){const profile=p.settings.profile;if(!choices.some(c=>c.id===profile))throw new Error("Unknown render profile");}
  }
  const p=value.progress;
  if(p.campaign_id!==campaignId||p.publishing_enabled!==false||typeof p.paused!=="boolean"||
      typeof p.automation_mode!=="string"||!["manual","semi_automatic","autonomous"].includes(p.automation_mode)||
      !count(p.production_transcripts)||!count(p.highlight_runs)||!counts(p.candidates,candidateStates)||
      !counts(p.clips,clipStates)||!media(p.media_tasks)||!counts(p.crop_tasks,taskStates)||!object(p.stage_enabled))
    throw new Error("Invalid workflow progress");
  const enabled=p.stage_enabled,preview=value.preview;
  for(const stage of [...workflowStages,"crop"]){
    if(typeof enabled[stage]!=="boolean"||typeof preview[stage]!=="string"||!["campaign_inactive","policy_disabled","eligible_to_check"].includes(preview[stage] as string))
      throw new Error("Invalid workflow preview");
  }
  return value as unknown as WorkflowSnapshot;
}
export async function readWorkflows(campaignId:string){
  return parseWorkflowSnapshot(await invoke<unknown>("backend_workflows",{campaignId}),campaignId);
}
export async function saveWorkflow(campaignId:string,stage:WorkflowStage,revision:string,settings:WorkflowPolicy,confirmed:boolean){
  if(!validId(campaignId)||!revisionId(revision)||!validWorkflowPolicy(stage,settings)||confirmed!==true)throw new Error("Invalid workflow request");
  const v=await invoke<unknown>("backend_workflow_save",{payload:{campaign_id:campaignId,stage,revision,settings,confirmed}});
  if(!object(v)||v.campaign_id!==campaignId||v.stage!==stage||v.publishing_enabled!==false||
    !revisionId(v.revision)||!validWorkflowPolicy(stage,v.settings))throw new Error("Workflow save unverified");
  return v;
}

export const activitySeverities=["all","info","warning","error"] as const;
export type ActivitySeverity=typeof activitySeverities[number];
const activityCodes=["discovery.completed","status.completed","command.failed","settings.completed","backup.completed","restore.completed","campaign.completed","source.completed","jobs.completed","metadata.completed","permission.completed","media.completed","crop.completed","transcription.completed","highlights.completed","candidates.completed","render.completed","hardware.completed","resources.completed","media_tasks.completed","workflow.completed","resources.deferred","library.completed","captions.completed","scheduler.completed","quality.completed","workflow_policy.saved"];
export type ActivityEvent={sequence:number;timestamp:number;event:string;severity:"info"|"warning"|"error";category:string};
export type ActivityPage={items:ActivityEvent[];next_before:number|null;categories:string[];capacity:1000;publishing_enabled:false};
export async function readActivity(severity:ActivitySeverity,category:string,before:number|null):Promise<ActivityPage>{
  const v=await invoke<unknown>("backend_activity",{severity,category,before});
  if(!object(v)||v.schema_version!==1||v.capacity!==1000||v.publishing_enabled!==false||
     !Array.isArray(v.categories)||v.categories.length>32||!v.categories.every(c=>typeof c==="string"&&activityCodes.some(e=>e.split(".")[0]===c))||
     !Array.isArray(v.items)||v.items.length>50||
     !v.items.every(e=>object(e)&&count(e.sequence)&&e.sequence>0&&count(e.timestamp)&&e.timestamp<=4102444800&&
       typeof e.event==="string"&&activityCodes.includes(e.event)&&e.category===e.event.split(".")[0]&&
       e.severity===(e.event.endsWith(".failed")?"error":e.event.endsWith(".deferred")?"warning":"info")&&
       (severity==="all"||e.severity===severity)&&(category==="all"||e.category===category)&&
       (before===null||e.sequence<before))||
     !((v.items as ActivityEvent[]).every((e,i,a)=>i===0||e.sequence<a[i-1].sequence))||
     (v.next_before!==null&&(!count(v.next_before)||v.items.length!==50||v.next_before!==v.items[49].sequence)))
       throw new Error("Invalid activity response");
  return v as unknown as ActivityPage;
}

export const mockPlatforms=accountPlatforms;
export type MockPlatform=typeof mockPlatforms[number];
export type MockAccount=Account;
export type MockAccountChange=AccountChange;
export async function readMockAccounts():Promise<AccountSnapshot>{
  return parseAccountSnapshot(await invoke<unknown>("backend_mock_accounts"));
}
export async function changeMockAccount(payload:MockAccountChange){
  if(!validAccountChange(payload))throw Error("Invalid fixture selection");
  const request=structuredClone(payload);
  return parseAccountChange(await invoke<unknown>("backend_mock_account_change",{payload:request}),request);
}

export async function readExportInventory(campaign:string,page:number):Promise<ExportInventory>{
  if(!validExportInventorySelection(campaign,page))throw Error("Invalid export inventory selection");
  return parseExportInventory(await invoke<unknown>("backend_export_inventory",{payload:{campaign_id:campaign,page}}),campaign,page);
}
async function draftMetadataDigest(s:DraftSelection):Promise<string>{
  const bytes=new TextEncoder().encode(canonicalMetadata(s.metadata));
  const digest=await crypto.subtle.digest("SHA-256",bytes);
  return Array.from(new Uint8Array(digest),b=>b.toString(16).padStart(2,"0")).join("");
}
function invokeDraftCreation(payload:DraftSelection&({mode:"prepare"}|{mode:"create";confirmed:true;plan_sha256:string})){
  if(new TextEncoder().encode(JSON.stringify(payload)).length>16384)throw Error("Oversized draft request");
  return invoke<unknown>("backend_draft_create",{payload});
}
export async function prepareMockDraft(selection:DraftSelection):Promise<DraftPlan>{
  const s=structuredClone(selection);
  if(!validDraftSelection(s))throw Error("Invalid draft selection");
  const digest=await draftMetadataDigest(s);
  return parseDraftPlan(await invokeDraftCreation({...s,mode:"prepare"}),s,digest);
}
export async function createMockDraft(selection:DraftSelection,plan:DraftPlan,confirmed:boolean):Promise<DraftCreated>{
  const s=structuredClone(selection),p=structuredClone(plan);
  if(confirmed!==true||!validDraftSelection(s))throw Error("Explicit confirmation required");
  const digest=await draftMetadataDigest(s);
  if(!matchesDraftPlan(s,p,digest))throw Error("Draft selection changed");
  return parseCreatedDraft(await invokeDraftCreation({...s,mode:"create",confirmed:true,plan_sha256:p.plan_sha256}),s,p,digest);
}

function invokeReservation(payload:ReservationSelection&({mode:"prepare"}|{mode:"reserve";confirmed:true;plan_sha256:string})){
  return invoke<unknown>("backend_slot_reservation",{payload});
}
async function verifyReservationDigest(plan:ReservationPlan){
  const bytes=new TextEncoder().encode(canonicalReservationPlan(plan));
  const digest=await crypto.subtle.digest("SHA-256",bytes);
  if(Array.from(new Uint8Array(digest),b=>b.toString(16).padStart(2,"0")).join("")!==plan.plan_sha256)throw Error("Reservation plan digest mismatch");
}
export async function prepareReservation(draft:DraftReviewIdentity,selection:ReservationSelection):Promise<ReservationPlan>{
  const d=structuredClone(draft),s=structuredClone(selection);
  if(!validDraftReviewIdentity(d)||!validReservationSelection(s,d))throw Error("Invalid reservation selection");
  const plan=parseReservationPlan(await invokeReservation({...s,mode:"prepare"}),s,d);
  await verifyReservationDigest(plan);
  return plan;
}
export async function confirmReservation(draft:DraftReviewIdentity,selection:ReservationSelection,plan:ReservationPlan,confirmed:boolean):Promise<ReservationReceipt>{
  const d=structuredClone(draft),s=structuredClone(selection),p=structuredClone(plan);
  if(confirmed!==true||!validDraftReviewIdentity(d)||!matchesReservationPlan(s,d,p))throw Error("Explicit exact reservation confirmation required");
  await verifyReservationDigest(p);
  return parseReservationReceipt(await invokeReservation({...s,mode:"reserve",confirmed:true,plan_sha256:p.plan_sha256}),s,d,p);
}

export async function readSlotRecovery(reference:SlotRecoveryReference):Promise<SlotRecoveryResult>{
  const r=structuredClone(reference);
  if(!validSlotRecoveryReference(r))throw Error("Invalid reservation recovery reference");
  return parseSlotRecovery(await invoke<unknown>("backend_slot_recovery",{payload:r}),r);
}
export async function readRecordedAttemptDetail(reference:SlotRecoveryReference):Promise<RecordedAttemptDetail>{
  const r=structuredClone(reference);
  if(!validSlotRecoveryReference(r))throw Error("Invalid attempt detail reference");
  return parseRecordedAttemptDetail(await invoke<unknown>("backend_attempt_detail",{payload:r}),r);
}
async function metadataHash(value:string):Promise<string>{
  const digest=await crypto.subtle.digest("SHA-256",new TextEncoder().encode(value));
  return Array.from(new Uint8Array(digest),b=>b.toString(16).padStart(2,"0")).join("");
}
function invokeMetadataEditor(payload:MetadataRequest|MetadataBrowseRequest){
  return invoke<unknown>("backend_metadata_editor",{payload});
}
export async function reviewMetadataEditor(request:MetadataRequest):Promise<MetadataEditorResult>{
  const r=structuredClone(request);
  if(!validMetadataRequest(r))throw Error("Invalid metadata request");
  const result=parseMetadataEditorResult(await invokeMetadataEditor(r),r);
  if(result.current&&await metadataHash(canonicalRevisionPayload(result.current))!==result.current.sha256)throw Error("Metadata revision digest mismatch");
  if(result.plan&&(await metadataHash(canonicalRevisionPayload(result.plan))!==result.plan.payload_sha256||
      await metadataHash(canonicalMetadataPlan(result.plan))!==result.plan.plan_sha256))throw Error("Metadata preparation digest mismatch");
  return result;
}
export async function browseMetadataEditor(request:MetadataBrowseRequest):Promise<MetadataBrowseResult>{
  const r=structuredClone(request);
  if(!validMetadataBrowseRequest(r))throw Error("Invalid metadata browse request");
  const result=parseMetadataBrowseResult(await invokeMetadataEditor(r),r);
  if(result.mode==="history"){
    for(const item of result.history.items){
      if(await metadataHash(canonicalRevisionPayload(item))!==item.sha256)throw Error("Metadata history digest mismatch");
    }
  }
  return result;
}
export async function observeSubtitleExport(reference:SubtitleExportRecoveryReference):Promise<SubtitleExportObservation>{
  const r=structuredClone(reference);
  if(!validSubtitleExportRecoveryReference(r))throw Error("Invalid managed subtitle recovery reference");
  return parseSubtitleExportObservation(await invoke<unknown>("backend_subtitle_recovery",{payload:r}),r);
}
export async function exportSubtitleSidecar(request:SubtitleExportRequest,prepared:SubtitleSidecarResult):Promise<SubtitleExportReceipt>{
  const r=structuredClone(request),p=structuredClone(prepared);
  await verifySubtitleExportPreparation(r,p,metadataHash);
  return parseSubtitleExportReceipt(await invoke<unknown>("backend_subtitle_export",{payload:r}),r,p);
}
export async function prepareSubtitleSidecar(request:SubtitleSidecarRequest):Promise<SubtitleSidecarResult>{
  const r=structuredClone(request);
  if(!validSubtitleSidecarRequest(r))throw Error("Invalid subtitle sidecar selection");
  return verifySubtitleSidecar(await invoke<unknown>("backend_subtitle_sidecar",{payload:r}),r,metadataHash);
}
export async function reviewSubtitleEditor(request:SubtitleRequest):Promise<SubtitleResult>{
  const r=structuredClone(request);
  if(!validSubtitleRequest(r))throw Error("Invalid subtitle request");
  const result=parseSubtitleResult(await invoke<unknown>("backend_subtitle_editor",{payload:r}),r);
  if(result.current&&await metadataHash(canonicalSubtitleRevision(result.current))!==result.current.sha256)throw Error("Subtitle revision digest mismatch");
  if(result.plan&&(await metadataHash(canonicalSubtitleRevision(result.plan))!==result.plan.payload_sha256||
      await metadataHash(canonicalSubtitlePlan(result.plan))!==result.plan.plan_sha256||
      await metadataHash(canonicalSubtitleSrt(result.source_cues,result.plan.texts,result.duration_ms))!==result.plan.subtitle_payload_sha256))throw Error("Subtitle preparation digest mismatch");
  return result;
}
export async function readTranscriptQuality(request:TranscriptQualitySelection):Promise<TranscriptQualityResult>{
  const r=structuredClone(request);
  if(!validTranscriptQualitySelection(r))throw Error("Invalid transcript quality selection");
  return parseTranscriptQuality(await invoke<unknown>("backend_transcript_quality",{payload:r}),r);
}
export async function readTranscriptInventory(request:TranscriptInventoryRequest):Promise<TranscriptInventory>{
  const r=structuredClone(request);
  if(!validTranscriptInventoryRequest(r))throw Error("Invalid transcript inventory selection");
  return parseTranscriptInventory(await invoke<unknown>("backend_transcript_inventory",{payload:r}),r);
}
export async function reviewMetadataImport(request:ImportRequest):Promise<ImportResult>{
  const r=structuredClone(request);
  if(!validImportRequest(r))throw Error("Invalid metadata import selection");
  const result=parseImportResult(await invoke<unknown>("backend_metadata_import",{payload:r}),r);
  if(await metadataHash(r.path)!==result.plan.path_sha256||
     await metadataHash(canonicalImportPlan(result.plan))!==result.plan.plan_sha256)throw Error("Import plan digest mismatch");
  return result;
}
export async function readMetadataImportRecovery(reference:ImportRecoveryRequest):Promise<ImportRecoveryResult>{
  const r=structuredClone(reference);
  if(!validImportRecoveryRequest(r))throw Error("Invalid metadata recovery reference");
  return parseImportRecovery(await invoke<unknown>("backend_metadata_import_recovery",{payload:r}),r);
}
export async function readBrandingRecovery(reference:BrandingWriteReference):Promise<BrandingRecoveryResult>{
  const r=structuredClone(reference);
  if(!validBrandingRecoveryReference(r))throw Error("Invalid branding recovery reference");
  return parseBrandingRecovery(await invoke<unknown>("backend_branding_recovery",{payload:r}),r);
}
export async function reviewBrandingEdit(request:BrandingEditorRequest):Promise<BrandingEditorResult>{
  const r=structuredClone(request);
  if(!validBrandingEditorRequest(r))throw Error("Invalid branding editor request");
  return verifyBrandingEditor(await invoke<unknown>("backend_branding_editor",{payload:r}),r,metadataHash);
}
export async function readLearningRecovery(reference:LearningWriteReference):Promise<LearningRecoveryObservation>{
  const r=structuredClone(reference);
  if(!validLearningRecoveryReference(r))throw Error("Invalid learning recovery reference");
  return parseLearningRecovery(await invoke<unknown>("backend_learning_recovery",{payload:r}),r);
}
export async function reviewLearningChange(request:LearningChangeRequest):Promise<LearningChangeResult>{
  const r=structuredClone(request);
  await expectedLearningChangePlan(r,metadataHash);
  return verifyLearningChange(await invoke<unknown>("backend_learning_change",{payload:r}),r,metadataHash);
}
export async function prepareLearningProposal(request:LearningProposalRequest):Promise<LearningProposal>{
  const r=structuredClone(request);
  if(!validLearningProposalRequest(r))throw Error("Invalid synthetic learning proposal request");
  return verifyLearningProposal(await invoke<unknown>("backend_learning_proposal",{payload:r}),r,metadataHash);
}
export async function readLearningInventory(request:LearningInventoryRequest):Promise<LearningInventory>{
  const r=structuredClone(request);
  if(!validLearningInventoryRequest(r))throw Error("Invalid synthetic learning inventory selection");
  return parseLearningInventory(await invoke<unknown>("backend_learning_inventory",{payload:r}),r);
}
export async function readBrandingInventory(request:BrandingInventoryRequest):Promise<BrandingInventory>{
  const r=structuredClone(request);
  if(!validBrandingInventoryRequest(r))throw Error("Invalid branding inventory request");
  return parseBrandingInventory(await invoke<unknown>("backend_branding_inventory",{payload:r}),r);
}
export async function readMetadataLibrary(request:MetadataLibraryRequest):Promise<MetadataLibraryResult>{
  const r=structuredClone(request);
  if(!validMetadataLibraryRequest(r))throw Error("Invalid metadata library selection");
  return parseMetadataLibrary(await invoke<unknown>("backend_metadata_library",{payload:r}),r);
}
export async function readTranslationRecovery(reference:SubtitleWriteReference):Promise<TranslationRecoveryResult>{
  const r=structuredClone(reference);
  if(!validTranslationRecoveryReference(r))throw Error("Invalid translation recovery reference");
  return parseTranslationRecovery(await invoke<unknown>("backend_translation_recovery",{payload:r}),r);
}
type JournalRecoveryRequest={mode:"inventory"}|{mode:"review";kind:JournalKind}|JournalAcknowledgement;
function invokeJournalRecovery(payload:JournalRecoveryRequest){
  return invoke<unknown>("backend_journal_recovery",{payload});
}
export async function readJournalInventory():Promise<JournalInventory>{
  return parseJournalInventory(await invokeJournalRecovery({mode:"inventory"}));
}
export async function readJournalReview(kind:JournalKind):Promise<JournalReview>{
  if(!validJournalKind(kind))throw Error("Invalid journal kind");
  if(kind==="timeline"||kind==="caption")return parseAuthoringJournalReview(await invokeJournalRecovery({mode:"review",kind}),kind,{
    timeline:v=>{if(!object(v)||!validTimelineRecoveryReference(v.reference))throw Error("Invalid timeline journal reference");return parseTimelineRecovery(v,v.reference);},
    caption:v=>{if(!object(v)||!validCaptionRecoveryReference(v.reference))throw Error("Invalid caption journal reference");return parseCaptionRecovery(v,v.reference);}
  },metadataHash);
  if(kind==="draft"||kind==="reservation")return parseExpandedPairReview(await invokeJournalRecovery({mode:"review",kind}),kind,{
    draft:v=>{if(!object(v)||!validDraftRecoveryReference(v.reference))throw Error("Invalid draft journal reference");return parseDraftRecovery(v,v.reference);},
    reservation:v=>{if(!object(v)||!validSlotRecoveryReference(v.reference))throw Error("Invalid reservation journal reference");return parseSlotRecovery(v,v.reference);}
  },metadataHash);
  return parseJournalReview(await invokeJournalRecovery({mode:"review",kind}),kind,
    (v)=>{
      if(!object(v))throw Error("Invalid historical observation");
      if(kind==="metadata"&&validMetadataRecoveryReference(v.reference))return parseMetadataRecovery(v,v.reference);
      if(kind==="subtitle"&&validTranslationRecoveryReference(v.reference))return parseTranslationRecovery(v,v.reference);
      throw Error("Invalid historical reference");
    },metadataHash);
}
export async function acknowledgeJournal(request:JournalAcknowledgement):Promise<JournalReceipt>{
  const r=structuredClone(request);
  if(!validJournalAcknowledgement(r))throw Error("Invalid journal acknowledgement");
  return parseJournalReceipt(await invokeJournalRecovery(r),r);
}
export async function readMetadataRecovery(reference:MetadataWriteReference):Promise<MetadataRecoveryResult>{
  const r=structuredClone(reference);
  if(!validMetadataRecoveryReference(r))throw Error("Invalid metadata recovery reference");
  return parseMetadataRecovery(await invoke<unknown>("backend_metadata_recovery",{payload:r}),r);
}
export async function readCaptionRecovery(reference:CaptionWriteReference):Promise<CaptionRecoveryResult>{
  const r=structuredClone(reference);
  if(!validCaptionRecoveryReference(r))throw Error("Invalid caption recovery reference");
  return parseCaptionRecovery(await invoke<unknown>("backend_caption_recovery",{payload:r}),r);
}
export async function reviewCaptionEdit(request:CaptionRequest):Promise<CaptionResult>{
  const r=structuredClone(request);
  if(!validCaptionRequest(r))throw Error("Invalid caption request");
  return verifyCaptionResult(await invoke<unknown>("backend_caption_editor",{payload:r}),r,metadataHash);
}
export async function reviewTimelineEdit(request:TimelineRequest):Promise<TimelineResult>{
  const r=structuredClone(request);
  if(!validTimelineRequest(r))throw Error("Invalid timeline request");
  const result=parseTimelineResult(await invoke<unknown>("backend_timeline_editor",{payload:r}),r);
  if(result.status==="current"&&result.head&&await metadataHash(canonicalTimelineRevision(result.base_sha256,result.decision))!==result.head.sha256)
    throw Error("Timeline head digest mismatch");
  if(result.plan&&(await metadataHash(canonicalTimelineRevision(result.plan.base_sha256,result.plan.decision))!==result.plan.payload_sha256||
    await metadataHash(canonicalTimelinePlan(result.plan))!==result.plan.plan_sha256))throw Error("Timeline preparation digest mismatch");
  return result;
}
export async function readTimelineRecovery(reference:TimelineWriteReference):Promise<TimelineRecoveryResult>{
  const r=structuredClone(reference);
  if(!validTimelineRecoveryReference(r))throw Error("Invalid timeline recovery reference");
  return parseTimelineRecovery(await invoke<unknown>("backend_timeline_recovery",{payload:r}),r);
}
export async function readDraftRecovery(reference:DraftRecoveryReference):Promise<DraftRecoveryResult>{
  const r=structuredClone(reference);
  if(!validDraftRecoveryReference(r))throw Error("Invalid recovery reference");
  return parseDraftRecovery(await invoke<unknown>("backend_draft_recovery",{payload:r}),r);
}

export async function readDraftInventory(campaign:string,page:number):Promise<DraftInventory>{
  if(!validDraftInventorySelection(campaign,page))throw Error("Invalid draft inventory selection");
  return parseDraftInventory(await invoke<unknown>("backend_draft_inventory",{payload:{campaign_id:campaign,page}}),campaign,page);
}

function invokeDraftReview(payload:{mode:"references"|"review";campaign_id:string;draft_id:string;options:DraftReviewOptions|Record<string,never>}){
  return invoke<unknown>("backend_draft_review",{payload});
}
export async function readDraftReferences(draft:DraftReviewIdentity):Promise<DraftReferences>{
  const d=structuredClone(draft);
  if(!validDraftReviewIdentity(d))throw Error("Invalid draft identity");
  return parseDraftReferences(await invokeDraftReview({mode:"references",campaign_id:d.campaign_id,draft_id:d.id,options:{}}),d);
}
export async function readDraftCompatibility(draft:DraftReviewIdentity,options:DraftReviewOptions):Promise<DraftCompatibility>{
  const d=structuredClone(draft),o=structuredClone(options);
  if(!validDraftReviewOptions(d,o))throw Error("Invalid draft compatibility selection");
  return parseDraftCompatibility(await invokeDraftReview({mode:"review",campaign_id:d.campaign_id,draft_id:d.id,options:o}),d,o);
}

export async function readExportCompatibility(draft:DraftReviewIdentity,preset:ExportPreset):Promise<ExportCompatibility>{
  const d=structuredClone(draft),p=structuredClone(preset);
  if(!validDraftReviewIdentity(d)||!validExportPreset(p,d.platform))throw Error("Invalid export compatibility selection");
  const v=await invoke<unknown>("backend_export_compatibility",{payload:{campaign_id:d.campaign_id,draft_id:d.id,draft_sha256:d.payload_sha256,preset:p}});
  return parseExportCompatibility(v,d,p);
}

export async function readMockDraftPreview(campaignId:string,draftId:string):Promise<MockDraftPreview>{
  if(!validId(campaignId)||!validId(draftId))throw new Error("Invalid draft ID");
  return parseMockDraftPreview(await invoke<unknown>("backend_mock_draft_preview",{campaignId,draftId}),campaignId,draftId);
}

const analyticsKeys=["views","likes","comments","shares","watch_ms","completed_views"] as const;
type Metric={sum:number|null;known_rows:number;missing_rows:number};
type Ratio={value:number|null;paired_rows:number;denominator_views:number};
type AnalyticsDay={day_utc:number;row_count:number;views:number|null;views_known_rows:number;watch_ms:number|null;watch_known_rows:number;completed_views:number|null;completion_known_rows:number};
type AnalyticsCampaign={campaign_id:string;summary:{row_count:number;clip_count:number;draft_count:number;metrics:Record<typeof analyticsKeys[number],Metric>};average_watch_ms:Ratio;completion_fraction:Ratio;days:AnalyticsDay[]};
export type AnalyticsDashboard={start_day:number;end_day:number;campaigns:AnalyticsCampaign[];simulated:true;publishing_enabled:false};
function ratio(v:unknown,n:number,max:number):boolean{
  return object(v)&&count(v.paired_rows)&&v.paired_rows<=n&&count(v.denominator_views)&&
    (v.denominator_views===0?v.value===null:typeof v.value==="number"&&Number.isFinite(v.value)&&v.value>=0&&v.value<=max);
}
function analyticsCampaign(v:unknown,id:string,start:number,end:number):boolean{
  if(!object(v)||v.campaign_id!==id||!object(v.summary)||!Array.isArray(v.days)||v.days.length!==(end-start)/86400)return false;
  const s=v.summary;if(!count(s.row_count)||s.row_count>10000||!count(s.clip_count)||!count(s.draft_count)||s.clip_count>s.draft_count||s.draft_count>s.row_count||!object(s.metrics))return false;
  const n=s.row_count,m=s.metrics;
  if(!analyticsKeys.every(k=>{const x=m[k];return object(x)&&count(x.known_rows)&&count(x.missing_rows)&&x.known_rows+x.missing_rows===n&&
      (x.known_rows===0?x.sum===null:count(x.sum));})||
      !ratio(v.average_watch_ms,n,1e15)||!ratio(v.completion_fraction,n,1))return false;
  if(!v.days.every((d,i)=>{
    if(!object(d)||d.day_utc!==start+i*86400||!count(d.row_count)||d.row_count>n)return false;
    const rows=d.row_count;
    return [["views","views_known_rows"],["watch_ms","watch_known_rows"],["completed_views","completion_known_rows"]].every(([k,c])=>{const known=d[c];return count(known)&&known<=rows&&(known===0?d[k]===null:count(d[k]));});
  }))return false;
  return (v.days as AnalyticsDay[]).reduce((total,d)=>total+d.row_count,0)===n;
}
export async function readAnalytics(campaignId:string,compare:string|null,startDay:number,endDay:number):Promise<AnalyticsDashboard>{
  if(!validId(campaignId)||(compare!==null&&(!validId(compare)||compare===campaignId))||
      !count(startDay)||!count(endDay)||startDay%86400!==0||endDay%86400!==0||endDay<=startDay||endDay-startDay>31*86400||endDay>4102358400)throw new Error("Invalid analytics selection");
  const v=await invoke<unknown>("backend_analytics",{campaignId,compare,startDay,endDay});
  const ids=compare===null?[campaignId]:[campaignId,compare];
  if(!object(v)||v.schema_version!==1||v.start_day!==startDay||v.end_day!==endDay||v.simulated!==true||
      v.metric_kind!=="daily_increment"||v.publishing_enabled!==false||!Array.isArray(v.campaigns)||
      v.campaigns.length!==ids.length||!v.campaigns.every((c,i)=>analyticsCampaign(c,ids[i],startDay,endDay)))throw new Error("Invalid analytics response");
  return v as unknown as AnalyticsDashboard;
}

type ObservationAudit={status:"complete"|"budget_exceeded";checked_runs:number;checked_observations:number;
  current_eligibility_checked:false;runtime_verified:false};
function validObservationAudit(v:unknown):v is ObservationAudit{
  return object(v)&&strictEnum(v.status,["complete","budget_exceeded"])&&count(v.checked_runs)&&
    v.checked_runs<=128&&count(v.checked_observations)&&v.checked_observations<=4096&&
    v.checked_observations>=v.checked_runs&&v.current_eligibility_checked===false&&v.runtime_verified===false;
}
const backupRecordKeys=["campaigns","source_records","transcript_records","clip_records","model_records","permission_records"] as const;
const backupActiveKeys=["media_slots","running_jobs","running_tasks"] as const;
export type BackupPreviewRequest={mode:"backup"|"restore";destination:string;source:string|null;trusted_source:boolean};
export type BackupPreview={mode:"backup"|"restore";execution_eligible:boolean;available_bytes:number;
  estimated_minimum_bytes:number;space_check_passed:boolean;requires_stopped_worker_review:boolean;
  requires_paused_campaign_snapshot:boolean;manifest:{database_schema:number;logical_database_bytes:number;
  record_counts:Record<typeof backupRecordKeys[number],number>;active_records:Record<typeof backupActiveKeys[number],number>;
  scheduler_state:string;unpaused_campaigns:number;observation_audit:ObservationAudit}};
export function parseBackupPreview(v:unknown,mode:BackupPreviewRequest["mode"]):BackupPreview{
  if(!object(v)||v.schema_version!==1||v.mode!==mode||v.preview_only!==true||v.destination_exists!==false||
    v.destination_parent_exists!==true||v.destination_reserved!==false||v.source_trust_verified!==false||
    v.binding_is_not_content_authentication!==true||v.execution_requires_recheck!==true||v.publishing_enabled!==false||
    "preview_sha256" in v||!count(v.available_bytes)||!count(v.estimated_minimum_bytes)||v.estimated_minimum_bytes===0||
    v.space_check_passed!==(v.available_bytes>=v.estimated_minimum_bytes)||!object(v.manifest))throw new Error("Invalid backup preview");
  const m=v.manifest;
  if(!count(m.database_schema)||m.database_schema===0||m.logical_database_bytes!==v.estimated_minimum_bytes||
    !object(m.record_counts)||!object(m.active_records)||!count(m.unpaused_campaigns)||!validObservationAudit(m.observation_audit)||
    !strictEnum(m.scheduler_state,["stopped","ready","running","stopping","interrupted"])||
    m.database_only!==true||m.media_files_included!==false||m.model_files_included!==false||
    m.credentials_included!==false||m.external_file_integrity_checked!==false)throw new Error("Invalid backup manifest");
  const records=m.record_counts,active=m.active_records;
  if(!backupRecordKeys.every(k=>count(records[k]))||!backupActiveKeys.every(k=>count(active[k]))||
    Object.keys(records).length!==backupRecordKeys.length||Object.keys(active).length!==backupActiveKeys.length||
    m.unpaused_campaigns>Number(records.campaigns))throw new Error("Invalid backup counts");
  const stopped=m.scheduler_state==="stopped"&&backupActiveKeys.every(k=>active[k]===0);
  const paused=mode==="restore"&&m.unpaused_campaigns>0;
  if(v.requires_stopped_worker_review!==!stopped||v.requires_paused_campaign_snapshot!==paused||
    v.execution_eligible!==(stopped&&!paused&&v.space_check_passed))throw new Error("Inconsistent backup preview");
  return v as unknown as BackupPreview;
}
export async function readBackupPreview(payload:BackupPreviewRequest):Promise<BackupPreview>{
  const valid=(p:unknown)=>typeof p==="string"&&p.length>0&&p.length<=4096&&!/[\u0000-\u001f\u007f]/.test(p);
  if(!valid(payload.destination)||!(payload.mode==="backup"&&payload.source===null&&payload.trusted_source===false||
    payload.mode==="restore"&&valid(payload.source)&&payload.trusted_source===true))throw new Error("Invalid backup selection");
  return parseBackupPreview(await invoke<unknown>("backend_backup_preview",{payload}),payload.mode);
}


export type CostAssumptions={low_watts:number;high_watts:number;rate_microunits_per_kwh:number;currency:string};
export type CostMode="none"|"saved"|"inline";
type CostEstimate=CostAssumptions&{energy_mwh_low:number;energy_mwh_high:number;cost_microunits_low:number;cost_microunits_high:number};
type RuntimeCount={attempt_count:number;known_count:number;unknown_count:number;summed_task_ms:number|null};
export type CampaignCostReport={campaign_id:string;start_utc:number;end_utc:number;assumptions:CostAssumptions|null;
  assumptions_source:"not_configured"|"inline"|"saved_device_preference";assumptions_revision:number|null;
  inspection:{run_counts:Record<"completed"|"failed"|"running",number>;zero_resolution_runs:number;known_interval_count:number;covered_wall_seconds:number;summed_wall_seconds:number;estimate:CostEstimate|null};
  queued_workers:{by_kind:Record<"transcribe"|"render",RuntimeCount>};read_only:true;preferences_changed:false;complete_cost:false;measured_energy:false;publishing_enabled:false};
export function validCostAssumptions(v:unknown):v is CostAssumptions{
  return object(v)&&count(v.low_watts)&&count(v.high_watts)&&v.low_watts<=v.high_watts&&v.high_watts<=5000&&
    count(v.rate_microunits_per_kwh)&&v.rate_microunits_per_kwh<=100000000&&typeof v.currency==="string"&&/^[A-Z]{3}$/.test(v.currency);
}
function validCostEstimate(v:unknown):v is CostEstimate{
  if(!object(v))return false;
  const low=v.energy_mwh_low,high=v.energy_mwh_high,costLow=v.cost_microunits_low,costHigh=v.cost_microunits_high;
  return count(low)&&count(high)&&low<=high&&count(costLow)&&count(costHigh)&&costLow<=costHigh&&validCostAssumptions(v);
}
function validRuntime(v:unknown):boolean{
  return object(v)&&count(v.attempt_count)&&v.attempt_count<=10000&&count(v.known_count)&&count(v.unknown_count)&&
    v.known_count+v.unknown_count===v.attempt_count&&(v.known_count===0?v.summed_task_ms===null:count(v.summed_task_ms)&&v.summed_task_ms<=604800000*v.known_count);
}
export async function readCampaignCost(campaignId:string,startUtc:number,endUtc:number,mode:CostMode,assumptions:CostAssumptions|null):Promise<CampaignCostReport>{
  if(!/^[0-9a-f]{32}$/.test(campaignId)||!count(startUtc)||!count(endUtc)||endUtc>4102444800||
    endUtc<=startUtc||endUtc-startUtc>31*86400||!["none","saved","inline"].includes(mode)||
    (mode==="inline"?!validCostAssumptions(assumptions):assumptions!==null))throw new Error("Invalid report selection");
  const v=await invoke<unknown>("backend_cost_report",{payload:{campaign_id:campaignId,start_utc:startUtc,end_utc:endUtc,mode,assumptions}});
  if(!object(v)||v.schema_version!==1||v.campaign_id!==campaignId||v.start_utc!==startUtc||v.end_utc!==endUtc||
    v.read_only!==true||v.preferences_changed!==false||v.consistent_database_snapshot!==true||v.complete_cost!==false||
    v.measured_energy!==false||v.publishing_enabled!==false||v.cross_campaign_additive!==false||v.guaranteed_revenue!==false||
    v.estimated_total_device_energy_mwh!==null||v.estimated_total_device_cost_microunits!==null||
    v.assumptions_source!==({none:"not_configured",inline:"inline",saved:"saved_device_preference"}[mode])||
    (mode==="none"?v.assumptions!==null:!validCostAssumptions(v.assumptions))||
    (mode==="saved"?(!count(v.assumptions_revision)||v.assumptions_revision<1):v.assumptions_revision!==null)||
    !object(v.inspection)||!object(v.queued_workers))throw new Error("Invalid cost report");
  if(mode==="inline"&&assumptions&&validCostAssumptions(v.assumptions)&&
    (v.assumptions.low_watts!==assumptions.low_watts||v.assumptions.high_watts!==assumptions.high_watts||
     v.assumptions.rate_microunits_per_kwh!==assumptions.rate_microunits_per_kwh||v.assumptions.currency!==assumptions.currency))throw new Error("Scenario changed");
  const i=v.inspection,w=v.queued_workers,e=i.estimate;
  if(i.coverage!=="inspection_runs_only"||i.measured_energy!==false||i.complete_cost!==false||i.publishing_enabled!==false||
     !validInspectionCoverage(i,endUtc-startUtc)||!count(i.known_interval_count)||
     !count(i.covered_wall_seconds)||i.covered_wall_seconds>endUtc-startUtc||!count(i.summed_wall_seconds)||i.summed_wall_seconds<i.covered_wall_seconds||
     w.coverage!=="journaled_queued_media_attempts_only"||w.selection!=="admission_time"||w.overlap_deduplicated!==false||
     w.measured_energy!==false||w.complete_cost!==false||w.publishing_enabled!==false||!object(w.by_kind)||
     !validRuntime(w.by_kind.transcribe)||!validRuntime(w.by_kind.render))throw new Error("Invalid report coverage");
  if(v.assumptions===null||i.known_interval_count===0){
    if(e!==null)throw new Error("Unexpected cost estimate");
  }else{
    if(!validCostAssumptions(v.assumptions)||!validCostEstimate(e)||
      e.low_watts!==v.assumptions.low_watts||e.high_watts!==v.assumptions.high_watts||
      e.currency!==v.assumptions.currency||e.rate_microunits_per_kwh!==v.assumptions.rate_microunits_per_kwh||
      !costEstimateMatches(i.covered_wall_seconds,e.low_watts,e.high_watts,e.rate_microunits_per_kwh,e))throw new Error("Invalid cost estimate");
  }
  return v as unknown as CampaignCostReport;
}


export type MaintenanceMode="health"|"plans"|"retention";
type DiagnosticStatus="complete"|"checks_passed"|"issues_detected"|"incomplete"|"missing"|"incompatible";
type DiagnosticBase={status:DiagnosticStatus;database_schema:number|null;reason:string|null};
type HealthDiagnostic=DiagnosticBase&{expected_database_schema:number;checks:Record<"schema_inventory"|"quick_check"|"foreign_keys"|"execution_observations","pass"|"fail"|"not_run">;
  observation_audit:ObservationAudit|null;
  missing_expected_tables:string[];missing_expected_indexes:string[];unexpected_object_count:number|null;foreign_key_issues_at_least:number|null;
  logical_database_bytes:number|null;freelist_bytes:number|null};
type PlanStep={query:string;steps:number;scan_steps:number;search_steps:number;temporary_sort_steps:number;automatic_index_steps:number;unclassified_steps:number;known_indexes:string[]};
type RetentionGroup={group:string;age_field:string|null;matches_at_least:number;count_exact:boolean;review_only:true};
export type MaintenanceReview={mode:"health";report:HealthDiagnostic}|{mode:"plans";report:DiagnosticBase&{plans:PlanStep[]}}|{mode:"retention";report:DiagnosticBase&{before_utc:number;groups:RetentionGroup[]}};
const diagnosticNames=(v:unknown,max:number):v is string[]=>Array.isArray(v)&&v.length<=max&&v.every(x=>typeof x==="string"&&/^[a-z][a-z0-9_]{0,79}$/.test(x))&&new Set(v).size===v.length;
const diagnosticCount=(v:unknown)=>v===null||count(v);
const planKeys=["discovery_claim","discovery_history","campaign_media_tasks","media_next","inspection_history","inspection_cost","worker_runtime","cache_retention","mock_calendar"];
const retentionKeys=["old_external_metadata","old_unlinked_external_metadata","unlinked_source_records","old_cache_entries","old_terminal_discovery_jobs","old_terminal_media_tasks","old_activity_events","old_slots_without_task_links"];
function validPlan(v:unknown,index:number):boolean{
  return object(v)&&v.query===planKeys[index]&&count(v.steps)&&v.steps>0&&v.steps<=128&&
    count(v.scan_steps)&&count(v.search_steps)&&count(v.temporary_sort_steps)&&count(v.unclassified_steps)&&
    v.scan_steps+v.search_steps+v.temporary_sort_steps+v.unclassified_steps===v.steps&&
    count(v.automatic_index_steps)&&v.automatic_index_steps<=v.steps&&diagnosticNames(v.known_indexes,32);
}
function validRetention(v:unknown,index:number):boolean{
  const age=["last_seen","last_seen",null,"last_used","created_at","created_at","timestamp","started_at"];
  return object(v)&&v.group===retentionKeys[index]&&v.age_field===age[index]&&count(v.matches_at_least)&&
    v.matches_at_least<=10000&&typeof v.count_exact==="boolean"&&(v.count_exact||v.matches_at_least===10000)&&v.review_only===true;
}
export async function readMaintenanceReview(mode:MaintenanceMode,beforeUtc:number|null):Promise<MaintenanceReview>{
  if(!["health","plans","retention"].includes(mode)||(mode==="retention"?(!count(beforeUtc)||beforeUtc>4102444800):beforeUtc!==null))throw new Error("Invalid maintenance selection");
  const v=await invoke<unknown>("backend_maintenance_review",{payload:{mode,before_utc:beforeUtc}});
  if(!object(v)||v.schema_version!==1||v.mode!==mode||v.read_only!==true||v.maintenance_performed!==false||v.publishing_enabled!==false||!object(v.report))throw new Error("Invalid maintenance response");
  const r=v.report;
  if(!validDiagnosticState(r,mode))throw new Error("Inconsistent diagnostic result");
  const common=["incomplete","missing","incompatible"];
  const reasons=["database_missing","database_unavailable","unsupported_database_file","schema_version_mismatch","unsupported_database_size","schema_inventory_limit","check_budget_exceeded","database_check_unavailable","query_plan_unavailable","retention_preview_unavailable"];
  if(r.schema_version!==1||r.read_only!==true||r.publishing_enabled!==false||!diagnosticCount(r.database_schema)||
     (r.reason!==null&&(typeof r.reason!=="string"||!reasons.includes(r.reason))))throw new Error("Invalid diagnostic state");
  if(mode==="health"){
    if(!strictEnum(r.status,[...common,"checks_passed","issues_detected"])||r.repair_performed!==false||r.migration_performed!==false||
      r.external_file_integrity_checked!==false||r.expected_database_schema!==49||!object(r.checks)||
      !strictEnum(r.checks.schema_inventory,["pass","fail","not_run"])||
      !strictEnum(r.checks.quick_check,["pass","fail","not_run"])||!strictEnum(r.checks.foreign_keys,["pass","fail","not_run"])||
      !strictEnum(r.checks.execution_observations,["pass","fail","not_run"])||
      (r.observation_audit!==null&&!validObservationAudit(r.observation_audit))||
      (r.checks.execution_observations==="pass"&&(!validObservationAudit(r.observation_audit)||r.observation_audit.status!=="complete"))||
      (validObservationAudit(r.observation_audit)&&r.observation_audit.status==="budget_exceeded"&&
       (r.checks.execution_observations!=="not_run"||r.status!=="incomplete"))||
      !diagnosticNames(r.missing_expected_tables,64)||!diagnosticNames(r.missing_expected_indexes,32)||
      !diagnosticCount(r.unexpected_object_count)||!diagnosticCount(r.foreign_key_issues_at_least)||
      !diagnosticCount(r.logical_database_bytes)||!diagnosticCount(r.freelist_bytes)||
      (r.status==="checks_passed"&&(r.database_schema!==49||Object.values(r.checks).some(x=>x!=="pass"))))throw new Error("Invalid health report");
  }else if(mode==="plans"){
    if(!strictEnum(r.status,[...common,"complete"])||r.queries_executed!==false||r.index_changes!==false||r.benchmark_performed!==false||
      !Array.isArray(r.plans)||r.plans.length>planKeys.length||!r.plans.every(validPlan)||
      (r.status==="complete"&&(r.database_schema!==49||r.plans.length!==planKeys.length)))throw new Error("Invalid plan report");
  }else{
    if(!strictEnum(r.status,[...common,"complete"])||r.before_utc!==beforeUtc||r.scope!=="all_campaigns_and_global_records"||
      r.deletion_performed!==false||r.recovery_performed!==false||r.media_files_checked!==false||r.safe_to_delete_verified!==false||r.counts_additive!==false||
      !Array.isArray(r.groups)||r.groups.length>retentionKeys.length||!r.groups.every(validRetention)||
      (r.status==="complete"&&(r.database_schema!==49||r.groups.length!==retentionKeys.length)))throw new Error("Invalid retention report");
  }
  return v as unknown as MaintenanceReview;
}


export type ScheduleReviewMode="scheduler"|"calendar";
type AdmissionReview={allowed:boolean;reasons:string[];worker_limit:number};
type SchedulerReview={campaign_id:string;at_utc:number;campaign_paused:boolean;automation_mode:string;
  supervisor:{state:string;requires_stopped_confirmation:boolean};next_campaign_id:string|null;
  schedule:{configured:boolean|null;allowed:boolean;reasons:string[];local_time:string|null;active_tasks:number|null;last_dispatch:number|null};
  dispatch_policy_matches:boolean;dispatch_blockers:string[];campaign_queue_records:Record<string,number>;
  global_media_reservations:number;global_unlinked_media_reservations:number;global_admission_running_count:number;
  cpu_admission_advisory:AdmissionReview;gpu_admission_advisory:AdmissionReview};
type CalendarItem={draft_id:null;scheduled_at:null;state:"invalid_record"}|{draft_id:string;scheduled_at:number;local_time:string;timezone:string;platform:string;account_health:string;state:string;attempt_count:number;last_attempt_state:string|null;retry_at:number|null;recorded_blockers:string[];requires_reconciliation:boolean;attempt_reference:SlotRecoveryReference};
type CalendarReview={campaign_id:string;as_of:number;campaign_paused:boolean;daily_post_limit:number;counts:Record<string,number>;
  total:number;page:number;page_size:25;items:CalendarItem[];recorded_days:number;days_exceeding_current_limit:number;
  daily_recorded_counts:{local_date:string;reservations:number;exceeds_current_limit:boolean}[]};
export type ScheduleReview={mode:"scheduler";report:SchedulerReview}|{mode:"calendar";report:CalendarReview};
const scheduleStates=["future","due_unstarted","reconciliation_required","cooldown","retry_window_open","retry_exhausted","accepted_fixture","rejected_fixture","clock_regressed","invalid_record"];
const queueKeys=["media_queued","media_running","media_review_required","crop_queued","crop_running","long_windows_queued","long_windows_running","inspection_running_records","discovery_queued_ready","discovery_queued_delayed","discovery_running_leased","discovery_running_expired"];
const epochValue=(v:unknown):v is number=>count(v)&&v<=4102444800;
const epochOrNull=(v:unknown)=>v===null||epochValue(v);
const safeCodes=(v:unknown,allowed:readonly string[]):v is string[]=>Array.isArray(v)&&v.length<=allowed.length&&v.every(x=>typeof x==="string"&&allowed.includes(x))&&new Set(v).size===v.length;
const scheduleReasons=["campaign_inactive","outside_window","clock_regressed","pacing","campaign_concurrency","schedule_unavailable"];
const shortLocal=(v:unknown):v is string=>typeof v==="string"&&v.length<=40&&/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:[+-]\d{2}:\d{2}(?::\d{2})?)$/.test(v);
function validAdmissionReview(v:unknown):boolean{
  return object(v)&&safeCodes(v.reasons,resourceReasons)&&v.allowed===(v.reasons.length===0)&&count(v.worker_limit)&&v.worker_limit>0;
}
function exactCounts(v:unknown,keys:readonly string[]):v is Record<string,number>{
  return object(v)&&Object.keys(v).length===keys.length&&keys.every(k=>count(v[k]));
}
export async function readScheduleReview(mode:ScheduleReviewMode,campaignId:string,page:number):Promise<ScheduleReview>{
  if(!validId(campaignId)||!count(page)||page>=40||!(mode==="calendar"||mode==="scheduler"&&page===0))throw new Error("Invalid schedule review selection");
  const v=await invoke<unknown>("backend_schedule_review",{payload:{mode,campaign_id:campaignId,page}});
  if(!object(v)||v.schema_version!==1||v.mode!==mode||v.read_only!==true||v.dispatch_performed!==false||v.publishing_enabled!==false||!object(v.report))throw new Error("Invalid review response");
  const r=v.report;
  if(r.schema_version!==1||r.campaign_id!==campaignId||r.read_only!==true||r.dispatch_performed!==false||r.publishing_enabled!==false||typeof r.campaign_paused!=="boolean")throw new Error("Invalid review scope");
  if(mode==="scheduler"){
    const s=r.supervisor,p=r.schedule;
    if(!epochValue(r.at_utc)||!strictEnum(r.automation_mode,["manual","semi_automatic","autonomous"])||
      !object(s)||!strictEnum(s.state,["stopped","ready","running","stopping","interrupted"])||
      s.requires_stopped_confirmation!==strictEnum(s.state,["running","stopping","interrupted"])||
      s.background_service!==false||s.publishing_enabled!==false||!count(s.revision)||
      !(s.cursor===""||validId(s.cursor))||!(s.active_campaign_id===null||validId(s.active_campaign_id))||
      !(r.next_campaign_id===null||validId(r.next_campaign_id))||(s.state!=="ready"&&r.next_campaign_id!==null)||
      !object(p)||!(p.configured===null||typeof p.configured==="boolean")||!safeCodes(p.reasons,scheduleReasons)||
      p.allowed!==(p.reasons.length===0)||!epochOrNull(p.last_dispatch)||!(p.active_tasks===null||count(p.active_tasks))||
      !(p.local_time===null||shortLocal(p.local_time))||!safeCodes(r.dispatch_blockers,["supervisor_not_ready","not_next_campaign",...scheduleReasons])||
      r.dispatch_policy_matches!==(r.dispatch_blockers.length===0)||!exactCounts(r.campaign_queue_records,queueKeys)||
      !count(r.global_media_reservations)||!count(r.global_unlinked_media_reservations)||r.global_unlinked_media_reservations>r.global_media_reservations||
      !count(r.global_admission_running_count)||!validAdmissionReview(r.cpu_admission_advisory)||!validAdmissionReview(r.gpu_admission_advisory)||
      r.queue_counts_additive!==false||r.resource_sample_measured!==false||r.process_liveness_verified!==false||r.recovery_performed!==false||
      r.worker_started!==false||r.launch_authorized!==false)throw new Error("Invalid scheduler report");
    const expected=[...(s.state!=="ready"?["supervisor_not_ready"]:r.next_campaign_id!==campaignId?["not_next_campaign"]:[]),...p.reasons];
    if(!validSchedulerConsistency(r)||expected.join("|")!==r.dispatch_blockers.join("|"))throw new Error("Inconsistent scheduler blockers");
  }else{
    if(!epochValue(r.as_of)||!count(r.daily_post_limit)||r.daily_post_limit<1||r.daily_post_limit>20||
      !count(r.total)||r.total>1000||!count(r.page)||r.page!==Math.min(page,Math.max(0,Math.floor((r.total-1)/25)))||r.page_size!==25||
      !exactCounts(r.counts,scheduleStates)||Object.values(r.counts).reduce((n,x)=>n+x,0)!==r.total||
      !Array.isArray(r.items)||r.items.length!==Math.max(0,Math.min(25,r.total-r.page*25))||
      !count(r.recorded_days)||r.recorded_days>r.total||!count(r.days_exceeding_current_limit)||r.days_exceeding_current_limit>r.recorded_days||
      !Array.isArray(r.daily_recorded_counts)||r.daily_recorded_counts.length>25||r.daily_summary_scope!=="visible_page_dates"||
      r.daily_counts_exclude_invalid_records!==true||r.local_source_and_export_checked!==false||r.retry_authorized!==false||r.live_account_verified!==false||
      r.simulated!==true||r.reconciliation_performed!==false||r.platform_contacted!==false||r.published!==false)throw new Error("Invalid calendar report");
    const ids=new Set<string>(),dates=new Set<string>();
    for(const item of r.items){
      if(!object(item)||typeof item.state!=="string"||!scheduleStates.includes(item.state)||item.published!==false)throw new Error("Invalid calendar row");
      if(item.state==="invalid_record"){
        if(item.draft_id!==null||item.scheduled_at!==null||Object.hasOwn(item,"attempt_reference"))throw new Error("Invalid malformed record");
        continue;
      }
      if(!validId(item.draft_id)||ids.has(item.draft_id)||!epochValue(item.scheduled_at)||!shortLocal(item.local_time)||
        typeof item.timezone!=="string"||item.timezone.length>128||!/^[A-Za-z0-9_+/-]+$/.test(item.timezone)||
        !strictEnum(item.platform,["youtube","instagram","facebook","tiktok","snapchat"])||
        !strictEnum(item.account_health,["mock_ready","expired","disconnected","revoked","clock_regressed"])||
        !count(item.attempt_count)||item.attempt_count>3||
        !(item.last_attempt_state===null||strictEnum(item.last_attempt_state,["pending","ambiguous","accepted","rejected","rate_limited","not_found"]))||
        (item.attempt_count===0)!==(item.last_attempt_state===null)||!epochOrNull(item.retry_at)||
        !safeCodes(item.recorded_blockers,["campaign_paused","mock_account_not_ready"])||
        item.requires_reconciliation!==strictEnum(item.last_attempt_state,["pending","ambiguous"]))throw new Error("Invalid calendar row");
      if(!calendarAttemptReference(campaignId,item))throw Error("Invalid calendar attempt reference");
      ids.add(item.draft_id);dates.add(item.local_time.slice(0,10));
    }
    const seen=new Set<string>();
    for(const d of r.daily_recorded_counts){
      if(!object(d)||typeof d.local_date!=="string"||!dates.has(d.local_date)||seen.has(d.local_date)||
        !count(d.reservations)||d.reservations<1||d.reservations>r.total||d.exceeds_current_limit!==(d.reservations>r.daily_post_limit))throw new Error("Invalid daily summary");
      seen.add(d.local_date);
    }
    if(seen.size!==dates.size||!validCalendarConsistency(r))throw new Error("Inconsistent calendar summary");
  }
  return v as unknown as ScheduleReview;
}


export type ClipReviewMode="timeline"|"composition"|"export";
type ClipReviewOptions=Record<string,string|number|boolean|null>;
export type ClipReviewRequest={mode:ClipReviewMode;campaign_id:string;target_id:string;options:ClipReviewOptions};
type ReviewValue=string|number|boolean|null|number[];
export type ClipReviewResult={summary:Record<string,ReviewValue>;notes:string[];source_bytes_checked:boolean};
export const clipReviewProfiles=fixedClipProfiles;
const reviewHash=(v:unknown):v is string=>typeof v==="string"&&/^[0-9a-f]{64}$/.test(v);
const reviewRevision=(v:unknown)=>count(v)&&v>=1&&v<=10000;
const exactFields=(v:Record<string,unknown>,keys:string[])=>Object.keys(v).length===keys.length&&keys.every(k=>Object.prototype.hasOwnProperty.call(v,k));
const clipProfile=(v:unknown):v is string=>typeof v==="string"&&clipReviewProfiles.includes(v);
const captionStyle=(v:unknown)=>v===null||typeof v==="string"&&["outline","box","word-highlight","word-pop"].includes(v);
const dimensions=(v:unknown)=>v===null||Array.isArray(v)&&v.length===2&&v.every(n=>count(n)&&n>=1&&n<=16384);
const seconds=(v:unknown)=>typeof v==="number"&&Number.isFinite(v)&&v>0&&v<=121;
const timelineFields=["revision","revision_sha256","profile"];
const compositionFields=[...timelineFields,"caption_revision","caption_sha256","template_id","template_revision","template_sha256"];
const clipBlockers=["timeline_revision_render_integration_pending","native_media_geometry_and_encoder_unverified","trim_relative_caption_compatibility_unverified","manual_keyframe_render_semantics_unverified","native_caption_layout_and_fonts_unverified","branding_render_integration_pending"];
const exportWarnings=["export_not_finalized","campaign_paused","permission_revoked","permission_unverified","permission_expired","candidate_review_changed","recorded_source_digest_mismatch","simulated_transcript","unknown_recorded_profile","recorded_size_outside_limit","recorded_duration_mismatch","recorded_geometry_mismatch","invalid_recorded_output_digest","recorded_crop_reference_invalid","recorded_caption_reference_invalid","crop_payload_missing_or_changed","caption_revision_missing_or_changed","recorded_duplicate","output_changed","output_missing","output_unavailable","output_verification_not_attempted"];
export function validClipReviewRequest(v:ClipReviewRequest):boolean{
  if(!validId(v.campaign_id)||!validId(v.target_id)||!object(v.options))return false;
  const o=v.options;
  if(v.mode==="export")return exactFields(o,["verify_bytes"])&&typeof o.verify_bytes==="boolean";
  if(v.mode!=="timeline"&&v.mode!=="composition")return false;
  if(!exactFields(o,v.mode==="timeline"?timelineFields:compositionFields)||!reviewRevision(o.revision)||!reviewHash(o.revision_sha256)||!validClipReviewProfile(v.mode,o.profile))return false;
  return v.mode==="timeline"||(reviewRevision(o.caption_revision)&&reviewHash(o.caption_sha256)&&
    (o.template_id===null&&o.template_revision===null&&o.template_sha256===null||validId(o.template_id)&&reviewRevision(o.template_revision)&&reviewHash(o.template_sha256)));
}
type ClipReferenceRequest={mode:"references";campaign_id:string;target_id:string;options:Record<string,never>};
function invokeClipReview(payload:ClipReviewRequest|ClipReferenceRequest){
  return invoke<unknown>("backend_clip_review",{payload});
}
export async function readClipReferences(campaign:string,candidate:string):Promise<ClipReferences>{
  if(!validId(campaign)||!validId(candidate))throw Error("Invalid revision reference scope");
  return parseClipReferences(await invokeClipReview({mode:"references",campaign_id:campaign,target_id:candidate,options:{}}),campaign,candidate);
}
export async function readClipReview(request:ClipReviewRequest):Promise<ClipReviewResult>{
  if(!validClipReviewRequest(request))throw new Error("Invalid clip review selection");
  const v=await invokeClipReview(request);
  if(!object(v)||v.schema_version!==1||v.read_only!==true||v.native_render_verified!==false||v.rendering_enabled!==false||v.launch_authorized!==false||v.worker_started!==false||v.publishing_enabled!==false||
    v.source_bytes_checked!==(request.mode!=="export")||!object(v.selection)||!object(v.summary))throw new Error("Invalid clip review");
  const selection=v.selection,o=request.options,s=v.summary;
  if(selection.mode!==request.mode||selection.campaign_id!==request.campaign_id||selection.target_id!==request.target_id||
     !object(selection.options)||!exactFields(selection.options,Object.keys(o)))throw new Error("Review scope changed");
  const echoed=selection.options;
  if(!Object.keys(o).every(k=>echoed[k]===o[k]))throw new Error("Review reference changed");
  if(!safeCodes(v.notes,request.mode==="export"?exportWarnings:clipBlockers))throw new Error("Invalid review notes");
  if(request.mode==="timeline"){
    if(!exactFields(s,["review_sha256","duration_ms","start_ms","end_ms","original_start_ms","original_end_ms","encoder","caption_style","output_dimensions","crop_keyframe_count"])||
      !reviewHash(s.review_sha256)||!count(s.start_ms)||!count(s.end_ms)||!count(s.original_start_ms)||!count(s.original_end_ms)||
      s.start_ms<s.original_start_ms||s.end_ms>s.original_end_ms||s.duration_ms!==s.end_ms-s.start_ms||s.end_ms-s.start_ms<1000||
      !strictEnum(s.encoder,["libx264","h264_nvenc"])||!captionStyle(s.caption_style)||!dimensions(s.output_dimensions)||!count(s.crop_keyframe_count)||s.crop_keyframe_count>120)throw new Error("Invalid timeline summary");
  }else if(request.mode==="composition"){
    if(!exactFields(s,["review_sha256","timeline_review_sha256","caption_payload_sha256","duration_ms","trim_offset_ms","caption_style","included_cue_count","excluded_cue_count","branding_checked"])||
      !reviewHash(s.review_sha256)||!reviewHash(s.timeline_review_sha256)||!reviewHash(s.caption_payload_sha256)||!count(s.duration_ms)||s.duration_ms<1000||
      !count(s.trim_offset_ms)||s.caption_style===null||!captionStyle(s.caption_style)||!count(s.included_cue_count)||s.included_cue_count<1||
      !count(s.excluded_cue_count)||s.included_cue_count+s.excluded_cue_count>2000||s.branding_checked!==(o.template_id!==null))throw new Error("Invalid composition summary");
  }else{
    if(!exactFields(s,["observed_at","state","candidate_id","candidate_review_matches","permission_record_status","source_record_digest_matches","campaign_paused","recorded_profile","recorded_duration_seconds","expected_candidate_duration_seconds","recorded_dimensions","recorded_size_bytes","crop_record_status","caption_record_status","duplicate_records_at_least","duplicate_count_exact","integrity","decoded_qc"])||
      !epochValue(s.observed_at)||!validId(s.candidate_id)||!strictEnum(s.state,["prepared","exported","failed"])||
      !strictEnum(s.permission_record_status,["recorded","revoked","expired","unverified"])||
      typeof s.candidate_review_matches!=="boolean"||typeof s.source_record_digest_matches!=="boolean"||typeof s.campaign_paused!=="boolean"||
      !(s.recorded_profile===null||clipProfile(s.recorded_profile))||!(s.recorded_duration_seconds===null||seconds(s.recorded_duration_seconds))||
      !seconds(s.expected_candidate_duration_seconds)||!dimensions(s.recorded_dimensions)||!(s.recorded_size_bytes===null||count(s.recorded_size_bytes)&&s.recorded_size_bytes>0&&s.recorded_size_bytes<268435456)||
      !strictEnum(s.crop_record_status,["not_linked","recorded_payload_matches","missing_or_changed"])||
      !strictEnum(s.caption_record_status,["not_linked","generated_or_unlinked","recorded_approved_payload_matches","missing_or_changed"])||
      !count(s.duplicate_records_at_least)||s.duplicate_records_at_least>50||typeof s.duplicate_count_exact!=="boolean"||(!s.duplicate_count_exact&&s.duplicate_records_at_least!==50)||
      !strictEnum(s.integrity,["not_checked","verified","changed","missing","unavailable"])||
      ((!o.verify_bytes||s.state!=="exported")&&s.integrity!=="not_checked")||s.decoded_qc!=="not_recorded")throw new Error("Invalid export summary");
  }
  if(!validClipConsistency(request.mode,o,s,v.notes))throw new Error("Inconsistent clip review summary");
  return {summary:s as Record<string,ReviewValue>,notes:v.notes,source_bytes_checked:v.source_bytes_checked as boolean};
}

export async function readQueueInspection(campaignId:string,page:number,kind:QueueKind,device:QueueDevice):Promise<QueueInspectionPage>{
  if(!validId(campaignId)||!count(page)||page>40000||
    !(kind==="all"||kind==="transcribe"||kind==="render")||
    !(device==="all"||device==="cpu"||device==="cuda"))throw new Error("Invalid queue inspection selection");
  return parseQueueInspection(await invoke<unknown>("backend_queue_inspection",{campaignId,page,kind,device}),campaignId,page,kind,device);
}

export async function readLongRunHistory(campaignId:string,page:number):Promise<LongRunHistory>{
  if(!validId(campaignId)||campaignId.length!==32||!count(page)||page>40000)throw new Error("Invalid long transcription history selection");
  return parseLongRunHistory(await invoke<unknown>("backend_long_run_history",{campaignId,page}),campaignId,page);
}

export async function readAttemptEvidence(campaignId:string,runId:string,page:number,expected:string|null=null):Promise<AttemptEvidencePage>{
  validateAttemptSelection(campaignId,runId,page,expected);
  return parseAttemptEvidence(await invoke<unknown>("backend_attempt_evidence",{campaignId,runId,page,expected}),campaignId,runId,page,expected);
}

export async function readExecutionObservations(campaignId:string,runId:string,expected:string|null=null):Promise<ExecutionObservationInventory>{
  validateObservationSelection(campaignId,runId,expected);
  return parseExecutionObservationInventory(await invoke<unknown>("backend_execution_observations",{campaignId,runId,expected}),campaignId,runId,expected);
}

export async function readLongHighlightReview(campaignId:string,runId:string,settings:LongHighlightSettings,expected:string|null=null):Promise<LongHighlightReview>{
  // Snapshot the requested numeric settings before awaiting IPC so callers
  // cannot change the validation context while the request is outstanding.
  validateLongHighlightSelection(campaignId,runId,settings,expected);
  const requested={min_ms:settings.min_ms,target_ms:settings.target_ms,max_ms:settings.max_ms,limit:settings.limit};
  return parseLongHighlightReview(await invoke<unknown>("backend_long_highlight_review",{
    campaignId,runId,minMs:requested.min_ms,targetMs:requested.target_ms,maxMs:requested.max_ms,limit:requested.limit,expected
  }),campaignId,runId,requested,expected);
}

export async function readLongProposalPreflight(review:LongHighlightReview,settings:LongHighlightSettings,proposalSha256:string):Promise<LongProposalPreflight>{
  // Snapshot and validate the exact request before awaiting the native route.
  const requested={min_ms:settings.min_ms,target_ms:settings.target_ms,max_ms:settings.max_ms,limit:settings.limit};
  const snapshot=structuredClone(review);
  const checked=parseLongHighlightReview(snapshot,snapshot.campaign_id,snapshot.run_id,requested,
    snapshot.expected_review_matched?snapshot.review_sha256:null);
  if(!checked.candidates.some(p=>p.proposal_sha256===proposalSha256))throw Error("Invalid long proposal selection");
  return parseLongProposalPreflight(await invoke<unknown>("backend_long_proposal_preflight",{
    campaignId:checked.campaign_id,runId:checked.run_id,minMs:requested.min_ms,targetMs:requested.target_ms,
    maxMs:requested.max_ms,limit:requested.limit,expected:checked.review_sha256,proposalSha256
  }),checked,proposalSha256);
}

export async function readLongClipLineage(review:LongHighlightReview,settings:LongHighlightSettings,proposalSha256:string,configSha256:string,expectedLineage:string|null=null):Promise<LongClipLineage>{
  const requested={min_ms:settings.min_ms,target_ms:settings.target_ms,max_ms:settings.max_ms,limit:settings.limit};
  const snapshot=structuredClone(review);
  const checked=parseLongHighlightReview(snapshot,snapshot.campaign_id,snapshot.run_id,requested,
    snapshot.expected_review_matched?snapshot.review_sha256:null);
  const digest=(v:unknown):v is string=>typeof v==="string"&&v.length===64&&!/[^0-9a-f]/.test(v);
  if(!digest(configSha256)||(expectedLineage!==null&&!digest(expectedLineage))||
    !checked.candidates.some(p=>p.proposal_sha256===proposalSha256))throw Error("Invalid clip lineage selection");
  return parseLongClipLineage(await invoke<unknown>("backend_long_clip_lineage",{
    campaignId:checked.campaign_id,runId:checked.run_id,minMs:requested.min_ms,targetMs:requested.target_ms,
    maxMs:requested.max_ms,limit:requested.limit,expected:checked.review_sha256,proposalSha256,expectedLineage
  }),checked,proposalSha256,configSha256,expectedLineage);
}

export async function readAdvisoryLineageHistory(campaignId:string,page:number):Promise<AdvisoryLineageHistory>{
  validateAdvisoryHistorySelection(campaignId,page);
  return parseAdvisoryLineageHistory(await invoke<unknown>("backend_advisory_lineage_history",{campaignId,page}),campaignId,page);
}

export async function saveAdvisoryLineage(review:LongHighlightReview,settings:LongHighlightSettings,
  proposalSha256:string,configSha256:string,lineage:LongClipLineage,confirmed:boolean):Promise<AdvisoryLineageSave>{
  if(confirmed!==true)throw Error("Explicit advisory save confirmation required");
  const requested={min_ms:settings.min_ms,target_ms:settings.target_ms,max_ms:settings.max_ms,limit:settings.limit};
  const snapshot=structuredClone(review);
  const checked=parseLongHighlightReview(snapshot,snapshot.campaign_id,snapshot.run_id,requested,
    snapshot.expected_review_matched?snapshot.review_sha256:null);
  const projection=structuredClone(lineage);
  const validated=parseLongClipLineage(projection,checked,proposalSha256,configSha256,
    projection.expected_lineage_matched?projection.lineage_sha256:null);
  // The backend reconstructs and compares the exact manifest under its writer lock.
  return parseAdvisoryLineageSave(await invoke<unknown>("backend_advisory_lineage_save",{
    campaignId:checked.campaign_id,runId:checked.run_id,minMs:requested.min_ms,targetMs:requested.target_ms,
    maxMs:requested.max_ms,limit:requested.limit,expected:checked.review_sha256,proposalSha256,
    expectedLineage:validated.lineage_sha256,confirmed:true
  }),validated);
}

/** Check existence without retrying the write. Compare all immutable manifest fields. */
export async function checkAdvisoryLineageSave(lineage:LongClipLineage):Promise<AdvisoryLineageItem|null>{
  const snapshot=structuredClone(lineage);
  const campaignId=snapshot.campaign_id,lineageSha256=snapshot.lineage_sha256;
  validateAdvisoryLookupSelection(campaignId,lineageSha256);
  const result=parseAdvisoryLineageLookup(await invoke<unknown>("backend_advisory_lineage_lookup",{campaignId,lineageSha256}),campaignId,lineageSha256);
  if(result.item!==null&&!matchAdvisoryLineageItem(result.item,snapshot))throw Error("Stored advisory lineage differs from selected projection");
  return result.item;
}

export async function readAdvisoryCaptionCompatibility(review:LongHighlightReview,settings:LongHighlightSettings,
  proposalSha256:string,configSha256:string,lineage:LongClipLineage,trim:AdvisoryCaptionSettings,
  expectedCompatibility:string|null=null):Promise<AdvisoryCaptionCompatibility>{
  const requested={min_ms:settings.min_ms,target_ms:settings.target_ms,max_ms:settings.max_ms,limit:settings.limit};
  const snapshot=structuredClone(review);
  const checked=parseLongHighlightReview(snapshot,snapshot.campaign_id,snapshot.run_id,requested,
    snapshot.expected_review_matched?snapshot.review_sha256:null);
  const projection=structuredClone(lineage);
  const validated=parseLongClipLineage(projection,checked,proposalSha256,configSha256,
    projection.expected_lineage_matched?projection.lineage_sha256:null);
  const trimSnapshot=structuredClone(trim);
  validateAdvisoryCaptionSelection(validated,trimSnapshot,expectedCompatibility);
  return parseAdvisoryCaptionCompatibility(await invoke<unknown>("backend_advisory_caption_compatibility",{
    campaignId:checked.campaign_id,runId:checked.run_id,minMs:requested.min_ms,targetMs:requested.target_ms,
    maxMs:requested.max_ms,limit:requested.limit,expected:checked.review_sha256,proposalSha256,
    expectedLineage:validated.lineage_sha256,trimStartMs:trimSnapshot.trim_start_ms,trimEndMs:trimSnapshot.trim_end_ms,
    mode:trimSnapshot.mode,expectedCompatibility
  }),validated,trimSnapshot,expectedCompatibility);
}


export async function prepareAdvisoryDraft(review:LongHighlightReview,settings:LongHighlightSettings,
  proposalSha256:string,configSha256:string,lineage:LongClipLineage,
  compatibility:AdvisoryCaptionCompatibility):Promise<AdvisoryDraftPrepared>{
  const requested={min_ms:settings.min_ms,target_ms:settings.target_ms,max_ms:settings.max_ms,limit:settings.limit};
  const snapshot=structuredClone(review);
  const checked=parseLongHighlightReview(snapshot,snapshot.campaign_id,snapshot.run_id,requested,
    snapshot.expected_review_matched?snapshot.review_sha256:null);
  const projection=structuredClone(lineage);
  const validated=parseLongClipLineage(projection,checked,proposalSha256,configSha256,
    projection.expected_lineage_matched?projection.lineage_sha256:null);
  const report=structuredClone(compatibility);
  const trim={trim_start_ms:report.trim_start_ms,trim_end_ms:report.trim_end_ms,mode:report.mode};
  parseAdvisoryCaptionCompatibility(report,validated,trim,report.expected_compatibility_matched?report.compatibility_sha256:null);
  return parseAdvisoryDraftPrepared(await invoke<unknown>("backend_advisory_draft_prepare",{
    campaignId:checked.campaign_id,runId:checked.run_id,minMs:requested.min_ms,targetMs:requested.target_ms,
    maxMs:requested.max_ms,limit:requested.limit,expected:checked.review_sha256,proposalSha256,
    expectedLineage:validated.lineage_sha256,expectedCompatibility:report.compatibility_sha256,
    trimStartMs:trim.trim_start_ms,trimEndMs:trim.trim_end_ms,mode:trim.mode
  }),validated,requested,report);
}

export async function saveAdvisoryDraft(prepared:AdvisoryDraftPrepared,lineage:LongClipLineage,
  settings:LongHighlightSettings,compatibility:AdvisoryCaptionCompatibility,confirmed:boolean):Promise<AdvisoryDraftSave>{
  if(confirmed!==true)throw Error("Explicit draft save confirmation required");
  const selected=parseAdvisoryDraftPrepared(structuredClone(prepared),structuredClone(lineage),
    structuredClone(settings),structuredClone(compatibility));
  const recipeJson=canonicalAdvisoryEditRecipe(selected.recipe);
  return parseAdvisoryDraftSave(await invoke<unknown>("backend_advisory_draft_save",{
    campaignId:selected.campaign_id,recipeJson,expectedDraft:selected.draft_sha256,confirmed:true
  }),selected);
}

function validateDraftDigest(value:string):void{
  if(typeof value!=="string"||value.length!==64||/[^0-9a-f]/.test(value))throw Error("Invalid advisory draft fingerprint");
}
export async function readAdvisoryDraftHistory(campaignId:string,lineageSha256:string,page:number):Promise<AdvisoryDraftHistory>{
  validateAdvisoryLookupSelection(campaignId,lineageSha256);
  if(!Number.isSafeInteger(page)||page<0||page>3)throw Error("Invalid advisory draft page");
  return parseAdvisoryDraftHistory(await invoke<unknown>("backend_advisory_draft_history",{
    campaignId,lineageSha256,page
  }),campaignId,lineageSha256,page);
}
export async function readAdvisoryDraftLookup(campaignId:string,lineageSha256:string,draftSha256:string):Promise<AdvisoryDraftLookup>{
  validateAdvisoryLookupSelection(campaignId,lineageSha256);
  validateDraftDigest(draftSha256);
  return parseAdvisoryDraftLookup(await invoke<unknown>("backend_advisory_draft_lookup",{
    campaignId,lineageSha256,draftSha256
  }),campaignId,lineageSha256,draftSha256);
}
export async function checkAdvisoryDraftSave(prepared:AdvisoryDraftPrepared,lineage:LongClipLineage,
  settings:LongHighlightSettings,compatibility:AdvisoryCaptionCompatibility):Promise<AdvisoryDraftItem|null>{
  const projection=structuredClone(lineage);
  const selected=parseAdvisoryDraftPrepared(structuredClone(prepared),projection,
    structuredClone(settings),structuredClone(compatibility));
  const result=await readAdvisoryDraftLookup(selected.campaign_id,selected.lineage_sha256,selected.draft_sha256);
  if(!matchAdvisoryLineageItem(result.parent,projection)||
    (result.item!==null&&!matchAdvisoryEditRecipe(result.item.recipe,selected.recipe)))
    throw Error("Saved advisory draft differs from prepared recipe");
  return result.item;
}
export async function replayAdvisoryDraft(parent:AdvisoryLineageItem,item:AdvisoryDraftItem):Promise<AdvisoryDraftReplay>{
  const selectedParent=structuredClone(parent),selected=structuredClone(item);
  validateAdvisoryLookupSelection(selectedParent.campaign_id,selectedParent.lineage_sha256);
  validateDraftDigest(selected.draft_sha256);
  parseAdvisoryEditRecipe(selected.recipe,selectedParent);
  if(!Number.isSafeInteger(selected.recorded_at)||selected.recorded_at<selectedParent.recorded_at||
    selected.recorded_at>4102444800)throw Error("Invalid advisory draft timestamp");
  const result=parseAdvisoryDraftReplay(await invoke<unknown>("backend_advisory_draft_replay",{
    campaignId:selectedParent.campaign_id,lineageSha256:selectedParent.lineage_sha256,draftSha256:selected.draft_sha256
  }),selectedParent.campaign_id,selectedParent.lineage_sha256,selected);
  const {recorded_at,...manifest}=selectedParent;
  const projection:LongClipLineage={...manifest,expected_lineage_matched:true,read_only:true,runtime_verified:false,
    media_duration_verified:false,production_lineage_verified:false,legacy_insert_authorized:false,
    candidate_creation_authorized:false,publishing_enabled:false};
  if(result.parent.recorded_at!==recorded_at||!matchAdvisoryLineageItem(result.parent,projection))
    throw Error("Replayed advisory parent differs");
  return result;
}

function captionReplaySnapshot(replay:AdvisoryDraftReplay):AdvisoryDraftReplay{
  const selected=structuredClone(replay);
  return parseAdvisoryDraftReplay(selected,selected.campaign_id,selected.lineage_sha256,selected.item);
}

/** Read only: the initial page may discover the base; further pages pin it. */
export async function readAdvisoryCaptionPage(replay:AdvisoryDraftReplay,page:number,expectedBase:string|null=null,
  expectedRevision:string|null=null):Promise<AdvisoryCaptionTextPage>{
  const selected=captionReplaySnapshot(replay);
  validateAdvisoryCaptionPageSelection(page,expectedBase);
  if(expectedRevision!==null)validateDraftDigest(expectedRevision);
  const result=await invoke<unknown>("backend_advisory_caption_page",{
    campaignId:selected.campaign_id,lineageSha256:selected.lineage_sha256,draftSha256:selected.draft_sha256,page,expectedBase
  });
  return await verifyAdvisoryCaptionTextPage(result,selected,page,expectedBase,[],expectedRevision);
}

/** Read-only transient corrections; never persist text or authorize export. */
export async function previewAdvisoryCaptionCorrections(replay:AdvisoryDraftReplay,page:number,expectedBase:string,
  replacements:AdvisoryCaptionReplacement[],expectedRevision:string|null=null):Promise<AdvisoryCaptionTextPage>{
  const selected=captionReplaySnapshot(replay),patches=structuredClone(replacements);
  if(expectedRevision!==null)validateDraftDigest(expectedRevision);
  const correctionJson=serializeAdvisoryCaptionCorrections(page,expectedBase,patches,selected.compatibility.cue_count);
  const result=await invoke<unknown>("backend_advisory_caption_correction_preview",{
    campaignId:selected.campaign_id,lineageSha256:selected.lineage_sha256,draftSha256:selected.draft_sha256,correctionJson
  });
  return await verifyAdvisoryCaptionTextPage(result,selected,page,expectedBase,patches,expectedRevision);
}


/** Preparation verifies the complete reviewed correction set before transport. */
export async function prepareAdvisoryCaptionRevision(replay:AdvisoryDraftReplay,preview:AdvisoryCaptionTextPage,
  replacements:AdvisoryCaptionReplacement[]):Promise<AdvisoryCaptionRevisionPrepared>{
  const selected=captionReplaySnapshot(replay),patches=structuredClone(replacements),page=structuredClone(preview);
  if(patches.length===0)throw Error("Invalid empty caption revision");
  await verifyAdvisoryCaptionTextPage(page,selected,page.page,page.base_sha256,patches,page.revision_sha256);
  serializeAdvisoryCaptionCorrections(249,page.base_sha256,patches,selected.compatibility.cue_count);
  const correctionJson=serializeAdvisoryCaptionCorrections(0,page.base_sha256,patches,selected.compatibility.cue_count);
  const result=await invoke<unknown>("backend_advisory_caption_revision_prepare",{
    campaignId:selected.campaign_id,lineageSha256:selected.lineage_sha256,draftSha256:selected.draft_sha256,
    expectedRevision:page.revision_sha256,correctionJson
  });
  return await verifyAdvisoryCaptionRevisionPrepared(result,selected,page,patches);
}

/** Explicit save only; caller must disclose plaintext local storage and backups. */
export async function saveAdvisoryCaptionRevision(replay:AdvisoryDraftReplay,preview:AdvisoryCaptionTextPage,
  replacements:AdvisoryCaptionReplacement[],prepared:AdvisoryCaptionRevisionPrepared,confirmed:boolean):Promise<AdvisoryCaptionRevisionSave>{
  if(confirmed!==true)throw Error("Explicit private caption storage confirmation required");
  const selected=captionReplaySnapshot(replay),patches=structuredClone(replacements),page=structuredClone(preview);
  const checked=await verifyAdvisoryCaptionRevisionPrepared(structuredClone(prepared),selected,page,patches);
  const correctionJson=serializeAdvisoryCaptionCorrections(0,checked.base_sha256,patches,selected.compatibility.cue_count);
  return parseAdvisoryCaptionRevisionSave(await invoke<unknown>("backend_advisory_caption_revision_save",{
    campaignId:selected.campaign_id,lineageSha256:selected.lineage_sha256,draftSha256:selected.draft_sha256,
    expectedRevision:checked.revision_sha256,expectedRecord:checked.record_sha256,expectedGeneration:checked.generation,correctionJson,confirmed
  }),selected.item,checked);
}

function captionHistorySelection(parent:AdvisoryLineageItem,draft:AdvisoryDraftItem){
  const selectedParent=structuredClone(parent),selectedDraft=structuredClone(draft);
  validateAdvisoryLookupSelection(selectedParent.campaign_id,selectedParent.lineage_sha256);
  validateDraftDigest(selectedDraft.draft_sha256);
  parseAdvisoryEditRecipe(selectedDraft.recipe,selectedParent);
  if(!Number.isSafeInteger(selectedDraft.recorded_at)||selectedDraft.recorded_at<selectedParent.recorded_at||
    selectedDraft.recorded_at>4102444800)throw Error("Invalid caption draft timestamp");
  return {parent:selectedParent,draft:selectedDraft,campaignId:selectedParent.campaign_id,
    lineageSha256:selectedParent.lineage_sha256,draftSha256:selectedDraft.draft_sha256};
}
export async function readAdvisoryCaptionRevisionHistory(parent:AdvisoryLineageItem,draft:AdvisoryDraftItem,
  page:number):Promise<AdvisoryCaptionRevisionHistory>{
  const {parent:p,draft:d,...scope}=captionHistorySelection(parent,draft);
  if(!Number.isSafeInteger(page)||page<0||page>2)throw Error("Invalid caption revision history page");
  return parseAdvisoryCaptionRevisionHistory(await invoke<unknown>("backend_advisory_caption_revision_history",{
    ...scope,page
  }),p,d,page);
}
export async function readAdvisoryCaptionRevisionLookup(parent:AdvisoryLineageItem,draft:AdvisoryDraftItem,
  recordSha256:string):Promise<AdvisoryCaptionRevisionLookup>{
  const {parent:p,draft:d,...scope}=captionHistorySelection(parent,draft);
  validateDraftDigest(recordSha256);
  return parseAdvisoryCaptionRevisionLookup(await invoke<unknown>("backend_advisory_caption_revision_lookup",{
    ...scope,recordSha256
  }),p,d,recordSha256);
}
/** Recovery remains read-only; the backend reconstructs all hidden patches. */
export async function recoverAdvisoryCaptionRevision(replay:AdvisoryDraftReplay,record:AdvisoryCaptionRevisionItem,
  page:number):Promise<AdvisoryCaptionRevisionRecovery>{
  const selected=captionReplaySnapshot(replay),item=structuredClone(record);
  validateDraftDigest(item.record_sha256);
  validateDraftDigest(item.base_sha256);
  validateDraftDigest(item.revision_sha256);
  validateAdvisoryCaptionPageSelection(page,item.base_sha256);
  if(item.campaign_id!==selected.campaign_id||item.lineage_sha256!==selected.lineage_sha256||
    item.draft_sha256!==selected.draft_sha256||item.compatibility_sha256!==selected.compatibility.compatibility_sha256)
    throw Error("Invalid caption revision recovery scope");
  const result=await invoke<unknown>("backend_advisory_caption_revision_replay",{
    campaignId:selected.campaign_id,lineageSha256:selected.lineage_sha256,draftSha256:selected.draft_sha256,
    recordSha256:item.record_sha256,expectedBase:item.base_sha256,expectedRevision:item.revision_sha256,page
  });
  return await verifyAdvisoryCaptionRevisionRecovery(result,selected,item,page);
}


/** Metadata-only preview. Neither source access nor a write is requested. */
export async function previewAdvisoryCaptionRemoval(parent:AdvisoryLineageItem,draft:AdvisoryDraftItem,
  selected:AdvisoryCaptionRevisionItem):Promise<AdvisoryCaptionRemovalPreview>{
  const {parent:p,draft:d,...scope}=captionHistorySelection(parent,draft);
  const item=structuredClone(selected);
  validateDraftDigest(item.record_sha256);
  if(item.campaign_id!==scope.campaignId||item.lineage_sha256!==scope.lineageSha256||
    item.draft_sha256!==scope.draftSha256)throw Error("Invalid caption removal scope");
  const result=await invoke<unknown>("backend_advisory_caption_removal_preview",{
    ...scope,recordSha256:item.record_sha256
  });
  return await verifyAdvisoryCaptionRemovalPreview(result,p,d,item);
}

/** Confirm exactly the previously reviewed selection. No refresh or retry. */
export async function confirmAdvisoryCaptionRemoval(parent:AdvisoryLineageItem,draft:AdvisoryDraftItem,
  selected:AdvisoryCaptionRevisionItem,reviewed:AdvisoryCaptionRemovalSelected,confirmed:boolean):Promise<AdvisoryCaptionRemovalResult>{
  if(confirmed!==true)throw Error("Explicit logical caption removal confirmation required");
  const {parent:p,draft:d,...scope}=captionHistorySelection(parent,draft);
  const item=structuredClone(selected),snapshot=structuredClone(reviewed);
  const checked=await verifyAdvisoryCaptionRemovalPreview(snapshot,p,d,item);
  if(!checked.found)throw Error("Invalid missing caption removal selection");
  return parseAdvisoryCaptionRemovalResult(await invoke<unknown>("backend_advisory_caption_removal_confirmed",{
    ...scope,recordSha256:checked.record_sha256,expectedGeneration:checked.generation,
    expectedSelectionSha256:checked.selection_sha256,confirmed
  }),checked);
}

/** Latest historical marker only, never a proof of present absence. */
export async function readAdvisoryCaptionRemovalReceipt(generation:string,selectionSha256:string):Promise<AdvisoryCaptionRemovalReceipt>{
  validateAdvisoryCaptionRemovalIdentity(generation,selectionSha256);
  return parseAdvisoryCaptionRemovalReceipt(await invoke<unknown>("backend_advisory_caption_removal_receipt",{
    expectedGeneration:generation,expectedSelectionSha256:selectionSha256
  }),generation,selectionSha256);
}


/** Exact metadata-only review, never a conversion or render invocation. */
export async function readAdvisoryConversionReview(replay:AdvisoryDraftReplay,selection:AdvisoryConversionSelection,
  expectedReview:string|null=null):Promise<AdvisoryConversionReview>{
  const selected=captionReplaySnapshot(replay),caption=structuredClone(selection);
  if(expectedReview!==null)validateDraftDigest(expectedReview);
  const metadata=await advisoryConversionSelectionMetadata(selected,caption);
  const result=await invoke<unknown>("backend_advisory_conversion_review",{
    campaignId:selected.campaign_id,lineageSha256:selected.lineage_sha256,draftSha256:selected.draft_sha256,
    captionSelection:caption.kind,recordSha256:metadata.record_sha256,expectedBase:metadata.base_sha256,
    expectedRevision:metadata.revision_sha256,expectedReview
  });
  return await verifyAdvisoryConversionReview(result,selected,caption,expectedReview);
}


/** Fixed metadata-only command; no caller-supplied paths or arguments. */
export async function readSetupDiagnostics():Promise<SetupDiagnostics>{
  return parseSetupDiagnostics(await invoke<unknown>("backend_setup_diagnostics"));
}
