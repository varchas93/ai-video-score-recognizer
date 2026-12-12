"use client";

import { Activity, AlertTriangle, CheckCircle2, Film, Play, ShieldAlert, Users, BarChart3 } from "lucide-react";
import type { DashboardSummary, VideoSource } from "@/lib/types";

interface Props {
  summary: DashboardSummary | null;
  videos: VideoSource[];
  onRunDemo: () => Promise<void>;
  onGoToVideos: () => void;
  onInspectVideo: (videoId: number) => void;
  demoLoading: boolean;
}

export function OverviewTab({
  summary,
  videos,
  onRunDemo,
  onGoToVideos,
  onInspectVideo,
  demoLoading,
}: Props) {
  const cards = [
    {
      label: "Total Videos Submitted",
      value: summary?.total_videos ?? 0,
      icon: Film,
      accent: "text-sky-400 bg-sky-500/10 border-sky-500/20",
    },
    {
      label: "Currently Processing",
      value: summary?.processing_videos ?? 0,
      icon: Activity,
      accent: "text-amber-400 bg-amber-500/10 border-amber-500/20",
    },
    {
      label: "Completed Videos",
      value: summary?.completed_videos ?? 0,
      icon: CheckCircle2,
      accent: "text-emerald-400 bg-emerald-500/10 border-emerald-500/20",
    },
    {
      label: "Failed Jobs",
      value: summary?.failed_videos ?? 0,
      icon: AlertTriangle,
      accent: "text-rose-400 bg-rose-500/10 border-rose-500/20",
    },
    {
      label: "Players Recognised",
      value: summary?.total_players_recognised ?? 0,
      icon: Users,
      accent: "text-violet-400 bg-violet-500/10 border-violet-500/20",
    },
    {
      label: "Statistics Extracted",
      value: summary?.total_statistics_extracted ?? 0,
      icon: BarChart3,
      accent: "text-cyan-400 bg-cyan-500/10 border-cyan-500/20",
    },
  ];

  const breakdown = summary?.confidence_breakdown ?? {
    high: 0,
    medium: 0,
    low: 0,
    unreadable: 0,
  };
  const totalObs = Math.max(
    1,
    Object.values(breakdown).reduce((acc, n) => acc + n, 0)
  );

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-4 rounded-xl border border-slate-800 bg-slate-900/70 p-6 md:flex-row md:items-center md:justify-between">
        <div>
          <h2 className="text-xl font-semibold text-white">
            BGMI / PUBG Broadcast Recognition Engine
          </h2>
          <p className="mt-1 text-sm text-slate-400">
            Automated frame extraction, scoreboard detection, OCR statistics parsing, and audit-safe manual correction.
          </p>
        </div>
        <div className="flex flex-wrap gap-3">
          <button
            onClick={onRunDemo}
            disabled={demoLoading}
            className="inline-flex items-center gap-2 rounded-lg bg-amber-500 px-4 py-2.5 text-sm font-semibold text-slate-950 transition hover:bg-amber-400 disabled:opacity-50"
          >
            <Play className="h-4 w-4" />
            {demoLoading ? "Generating Sample..." : "Run Sample BGMI Match"}
          </button>
          <button
            onClick={onGoToVideos}
            className="inline-flex items-center gap-2 rounded-lg border border-slate-700 bg-slate-800 px-4 py-2.5 text-sm font-medium text-slate-200 transition hover:bg-slate-700"
          >
            Add Video / Stream URL
          </button>
        </div>
      </div>

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {cards.map((c) => {
          const Icon = c.icon;
          return (
            <div
              key={c.label}
              className="rounded-xl border border-slate-800 bg-slate-900/60 p-5"
            >
              <div className="flex items-center justify-between">
                <span className="text-sm text-slate-400">{c.label}</span>
                <span className={`rounded-lg border p-2 ${c.accent}`}>
                  <Icon className="h-4 w-4" />
                </span>
              </div>
              <div className="mt-3 text-3xl font-bold text-white">{c.value}</div>
            </div>
          );
        })}
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-6">
          <div className="flex items-center justify-between">
            <h3 className="text-base font-semibold text-white">
              OCR Recognition Confidence Breakdown
            </h3>
            <span className="inline-flex items-center gap-1.5 text-xs text-slate-400">
              <ShieldAlert className="h-3.5 w-3.5 text-amber-400" />
              Recognition certainty ≠ official validation
            </span>
          </div>
          <div className="mt-5 space-y-3">
            {[
              { key: "high", label: "High Confidence (≥ 90%)", bar: "bg-emerald-500" },
              { key: "medium", label: "Medium Confidence (70% – 89%)", bar: "bg-amber-500" },
              { key: "low", label: "Low Confidence (40% – 69%)", bar: "bg-orange-500" },
              { key: "unreadable", label: "Unreadable (< 40%)", bar: "bg-rose-500" },
            ].map((item) => {
              const count = breakdown[item.key] ?? 0;
              const pct = Math.round((count / totalObs) * 100);
              return (
                <div key={item.key}>
                  <div className="flex justify-between text-xs text-slate-300">
                    <span>{item.label}</span>
                    <span>
                      {count} ({pct}%)
                    </span>
                  </div>
                  <div className="mt-1.5 h-2 w-full overflow-hidden rounded-full bg-slate-800">
                    <div
                      className={`h-full rounded-full ${item.bar}`}
                      style={{ width: `${pct}%` }}
                    />
                  </div>
                </div>
              );
            })}
          </div>
        </div>

        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-6">
          <h3 className="text-base font-semibold text-white">Recent Processing Jobs</h3>
          <div className="mt-4 space-y-3">
            {videos.length === 0 ? (
              <p className="text-sm text-slate-500">
                No videos submitted yet. Click &ldquo;Run Sample BGMI Match&rdquo; or add a YouTube/local video.
              </p>
            ) : (
              videos.slice(0, 5).map((v) => (
                <div
                  key={v.id}
                  onClick={() => onInspectVideo(v.id)}
                  className="flex cursor-pointer items-center justify-between rounded-lg border border-slate-800 bg-slate-950/60 p-3 transition hover:border-slate-700"
                >
                  <div className="min-w-0 pr-4">
                    <p className="truncate text-sm font-medium text-white">{v.title}</p>
                    <p className="text-xs text-slate-400">
                      {v.scoreboard_frames_count} scoreboards • {v.frames_extracted_count} frames saved
                    </p>
                  </div>
                  <div className="flex items-center gap-3">
                    <span className="text-xs text-slate-400">{v.progress_pct}%</span>
                    <span className="rounded-md bg-slate-800 px-2.5 py-1 text-xs font-medium text-slate-200">
                      {v.status}
                    </span>
                  </div>
                </div>
              ))
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
