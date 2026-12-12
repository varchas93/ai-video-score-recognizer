import type {
  DashboardSummary,
  ElimRecognitionLog,
  ExtractedFrame,
  JobPerformanceSummary,
  OCRResult,
  PlayerStatistic,
  ProcessingLogItem,
  RecognitionHistoryItem,
  ScoreObservation,
  SupabaseStatus,
  VideoJob,
  VideoSource,
} from "./types";

export const API_BASE =
  process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
export const WS_BASE =
  process.env.NEXT_PUBLIC_WS_URL || "ws://localhost:8000";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    cache: "no-store",
  });
  if (!res.ok) {
    const text = await res.text();
    throw new Error(text || `HTTP ${res.status}`);
  }
  return res.json() as Promise<T>;
}

export const api = {
  getSummary: () => request<DashboardSummary>("/api/dashboard/summary"),
  listVideos: () => request<VideoSource[]>("/api/videos"),
  createVideo: (payload: {
    title?: string;
    source_url?: string;
    local_path?: string;
    source_type: string;
    tournament_name?: string;
    match_number?: number;
    frame_interval_sec?: number;
  }) =>
    request<VideoSource>("/api/videos", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  uploadVideo: async (formData: FormData): Promise<VideoSource> => {
    const res = await fetch(`${API_BASE}/api/videos/upload`, {
      method: "POST",
      body: formData,
    });
    if (!res.ok) {
      throw new Error(await res.text());
    }
    return res.json() as Promise<VideoSource>;
  },
  runDemoSample: () =>
    request<VideoSource>("/api/videos/demo-sample", { method: "POST" }),
  startVideo: (id: number) =>
    request<VideoSource>(`/api/videos/${id}/start`, { method: "POST" }),
  pauseVideo: (id: number) =>
    request<VideoSource>(`/api/videos/${id}/pause`, { method: "POST" }),
  stopVideo: (id: number) =>
    request<VideoSource>(`/api/videos/${id}/stop`, { method: "POST" }),
  deleteVideo: (id: number) =>
    request<{ status: string }>(`/api/videos/${id}`, { method: "DELETE" }),
  listFrames: (videoId: number, scoreboardOnly = false) =>
    request<ExtractedFrame[]>(
      `/api/videos/${videoId}/frames?scoreboard_only=${scoreboardOnly}`
    ),
  getFrameOCR: (frameId: number) =>
    request<OCRResult[]>(`/api/videos/frames/${frameId}/ocr`),
  getVideoLogs: (videoId: number) =>
    request<ProcessingLogItem[]>(`/api/videos/${videoId}/logs`),
  listStatistics: (params: Record<string, string | number | boolean | undefined>) => {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== "" && v !== null) {
        qs.set(k, String(v));
      }
    });
    return request<PlayerStatistic[]>(`/api/statistics?${qs.toString()}`);
  },
  consolidatedStatistics: (params: Record<string, string | number | undefined>) => {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== "" && v !== null) {
        qs.set(k, String(v));
      }
    });
    return request<PlayerStatistic[]>(`/api/statistics/consolidated?${qs.toString()}`);
  },
  correctStatistic: (
    statId: number,
    payload: {
      player_name?: string;
      team_name?: string;
      kills?: number | null;
      damage?: number | null;
      assists?: number | null;
      placement?: number | null;
      survival_time?: string | null;
      match_number?: number | null;
      note?: string;
    }
  ) =>
    request<PlayerStatistic>(`/api/statistics/${statId}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  listHistory: (action?: string) => {
    const qs = action ? `?action=${encodeURIComponent(action)}` : "";
    return request<RecognitionHistoryItem[]>(`/api/history${qs}`);
  },
  exportUrl: (
    format: "csv" | "xlsx",
    params: Record<string, string | number | boolean | undefined>
  ) => {
    const qs = new URLSearchParams({ format });
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== "" && v !== null) {
        qs.set(k, String(v));
      }
    });
    return `${API_BASE}/api/statistics/export?${qs.toString()}`;
  },
  getSupabaseStatus: () => request<SupabaseStatus>("/api/elim/supabase-status"),
  uploadElimClip: async (formData: FormData): Promise<VideoJob> => {
    const res = await fetch(`${API_BASE}/api/elim/jobs/upload`, {
      method: "POST",
      body: formData,
    });
    if (!res.ok) {
      throw new Error(await res.text());
    }
    return res.json() as Promise<VideoJob>;
  },
  runElimDemoSample: (frameIntervalSec = 0.5) =>
    request<VideoJob>(`/api/elim/jobs/demo-sample?frame_interval_sec=${frameIntervalSec}`, {
      method: "POST",
    }),
  listElimJobs: () => request<VideoJob[]>("/api/elim/jobs"),
  getElimJobPerformance: (jobId: string) =>
    request<JobPerformanceSummary>(`/api/elim/jobs/${jobId}/performance`),
  listElimObservations: (params: { video_job_id?: string; player_search?: string }) => {
    const qs = new URLSearchParams();
    if (params.video_job_id) qs.set("video_job_id", params.video_job_id);
    if (params.player_search) qs.set("player_search", params.player_search);
    return request<ScoreObservation[]>(`/api/elim/observations?${qs.toString()}`);
  },
  getElimJobLogs: (jobId: string) =>
    request<ElimRecognitionLog[]>(`/api/elim/jobs/${jobId}/logs`),
  elimExportUrl: (
    format: "csv" | "xlsx",
    params: { video_job_id?: string; player_search?: string }
  ) => {
    const qs = new URLSearchParams({ format });
    if (params.video_job_id) qs.set("video_job_id", params.video_job_id);
    if (params.player_search) qs.set("player_search", params.player_search);
    return `${API_BASE}/api/elim/export?${qs.toString()}`;
  },
};
