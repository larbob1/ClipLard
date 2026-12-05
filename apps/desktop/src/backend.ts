import { invoke } from "@tauri-apps/api/core";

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
      !Array.isArray(value.campaigns) || value.campaigns.length > 25 ||
      value.page > Math.max(0, Math.floor((value.campaign_count - 1) / 25)) ||
      value.campaigns.length !== Math.max(0, Math.min(value.campaign_count - value.page * 25, 25)) || !value.campaigns.every(campaign) ||
      new Set(value.campaigns.map(c => c.id)).size !== value.campaigns.length ||
      value.publishing_enabled !== false) {
    throw new Error("Incompatible desktop status");
  }
  return value as unknown as BackendStatus;
}

export async function readBackendStatus(page = 0): Promise<BackendStatus> {
  return parseBackendStatus(await invoke<unknown>("backend_status", {page}));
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
      !count(v.total) || v.page>Math.max(0,Math.floor((v.total-1)/25)) || !Array.isArray(v.tasks) ||
      v.tasks.length!==Math.max(0,Math.min(25,v.total-v.page*25)) || !v.tasks.every(taskRecord) ||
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
