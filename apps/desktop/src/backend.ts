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
