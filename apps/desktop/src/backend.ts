import { invoke } from "@tauri-apps/api/core";

export interface BackendStatus {
  schema_version: 1;
  version: string;
  source_videos: number;
  unverified_sources: number;
  approved_sources: number;
  revoked_sources: number;
  generated_clips: null;
  queued_jobs: null;
  published_posts: null;
  publishing_enabled: false;
}

export async function readBackendStatus(): Promise<BackendStatus> {
  const value = await invoke<unknown>("backend_status");
  if (typeof value !== "object" || value === null) throw new Error("Invalid backend status");
  const data = value as Record<string, unknown>;
  const counts = ["source_videos", "unverified_sources", "approved_sources", "revoked_sources"];
  if (data.schema_version !== 1 || typeof data.version !== "string" ||
      counts.some(k => typeof data[k] !== "number" || !Number.isSafeInteger(data[k]) || (data[k] as number) < 0) ||
      data.generated_clips !== null || data.queued_jobs !== null || data.published_posts !== null ||
      data.publishing_enabled !== false) {
    throw new Error("Incompatible backend status");
  }
  return data as unknown as BackendStatus;
}
