"use client";

import { useState } from "react";
import { Play, Pause, Square, Trash2, Upload, Youtube, Radio, Eye } from "lucide-react";
import { api } from "@/lib/api";
import type { VideoSource } from "@/lib/types";

interface Props {
  videos: VideoSource[];
  onRefresh: () => Promise<void>;
  onInspectVideo: (videoId: number) => void;
}

const STATUS_BADGE: Record<string, string> = {
  Pending: "bg-slate-700/60 text-slate-200",
  Processing: "bg-amber-500/20 text-amber-300 border border-amber-500/30",
  Completed: "bg-emerald-500/20 text-emerald-300 border border-emerald-500/30",
  Failed: "bg-rose-500/20 text-rose-300 border border-rose-500/30",
  Paused: "bg-sky-500/20 text-sky-300 border border-sky-500/30",
};

export function VideoManagerTab({ videos, onRefresh, onInspectVideo }: Props) {
  const [mode, setMode] = useState<"url" | "upload">("url");
  const [title, setTitle] = useState("");
  const [sourceUrl, setSourceUrl] = useState("");
  const [sourceType, setSourceType] = useState<"recorded" | "live">("recorded");
  const [tournamentName, setTournamentName] = useState("");
  const [matchNumber, setMatchNumber] = useState("");
  const [intervalSec, setIntervalSec] = useState("1.0");
  const [file, setFile] = useState<File | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      if (mode === "url") {
        if (!sourceUrl.trim()) {
          throw new Error("Please enter a YouTube video or live-stream URL.");
        }
        await api.createVideo({
          title: title.trim() || undefined,
          source_url: sourceUrl.trim(),
          source_type: sourceType,
          tournament_name: tournamentName.trim() || undefined,
          match_number: matchNumber ? Number(matchNumber) : undefined,
          frame_interval_sec: Number(intervalSec) || 1.0,
        });
        setSourceUrl("");
      } else {
        if (!file) {
          throw new Error("Please select an MP4/MKV/MOV video file to upload.");
        }
        const fd = new FormData();
        fd.append("file", file);
        if (title.trim()) fd.append("title", title.trim());
        if (tournamentName.trim()) fd.append("tournament_name", tournamentName.trim());
        if (matchNumber) fd.append("match_number", matchNumber);
        fd.append("frame_interval_sec", intervalSec || "1.0");
        await api.uploadVideo(fd);
        setFile(null);
      }
      setTitle("");
      await onRefresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to submit video");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="space-y-6">
      <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-6">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <h2 className="text-lg font-semibold text-white">Submit Video or Stream Source</h2>
          <div className="inline-flex rounded-lg border border-slate-800 bg-slate-950 p-1">
            <button
              type="button"
              onClick={() => setMode("url")}
              className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-medium ${
                mode === "url" ? "bg-slate-800 text-white" : "text-slate-400"
              }`}
            >
              <Youtube className="h-3.5 w-3.5" />
              YouTube URL / Live
            </button>
            <button
              type="button"
              onClick={() => setMode("upload")}
              className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-medium ${
                mode === "upload" ? "bg-slate-800 text-white" : "text-slate-400"
              }`}
            >
              <Upload className="h-3.5 w-3.5" />
              Upload Video File
            </button>
          </div>
        </div>

        <form onSubmit={handleSubmit} className="mt-5 grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3">
          {mode === "url" ? (
            <>
              <div className="lg:col-span-2">
                <label className="block text-xs font-medium text-slate-400">
                  YouTube Video or Live-Stream URL
                </label>
                <input
                  type="url"
                  value={sourceUrl}
                  onChange={(e) => setSourceUrl(e.target.value)}
                  placeholder="https://www.youtube.com/watch?v=..."
                  className="mt-1.5 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white placeholder-slate-500 focus:border-amber-500 focus:outline-none"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-400">Source Type</label>
                <select
                  value={sourceType}
                  onChange={(e) => setSourceType(e.target.value as "recorded" | "live")}
                  className="mt-1.5 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white focus:border-amber-500 focus:outline-none"
                >
                  <option value="recorded">Recorded Video</option>
                  <option value="live">Live Stream</option>
                </select>
              </div>
            </>
          ) : (
            <div className="lg:col-span-3">
              <label className="block text-xs font-medium text-slate-400">
                Select Recorded Match Video (.mp4, .mkv, .mov)
              </label>
              <input
                type="file"
                accept="video/*"
                onChange={(e) => setFile(e.target.files?.[0] ?? null)}
                className="mt-1.5 block w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-300 file:mr-4 file:rounded-md file:border-0 file:bg-slate-800 file:px-3 file:py-1 file:text-xs file:font-semibold file:text-white"
              />
            </div>
          )}

          <div>
            <label className="block text-xs font-medium text-slate-400">Video Title (optional)</label>
            <input
              type="text"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="BGIS Finals Day 1"
              className="mt-1.5 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white placeholder-slate-500 focus:border-amber-500 focus:outline-none"
            />
          </div>

          <div>
            <label className="block text-xs font-medium text-slate-400">Tournament Name</label>
            <input
              type="text"
              value={tournamentName}
              onChange={(e) => setTournamentName(e.target.value)}
              placeholder="BGIS 2026"
              className="mt-1.5 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white placeholder-slate-500 focus:border-amber-500 focus:outline-none"
            />
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-medium text-slate-400">Match #</label>
              <input
                type="number"
                min={1}
                value={matchNumber}
                onChange={(e) => setMatchNumber(e.target.value)}
                placeholder="1"
                className="mt-1.5 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white placeholder-slate-500 focus:border-amber-500 focus:outline-none"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-400">Sample Interval (s)</label>
              <input
                type="number"
                step="0.25"
                min="0.25"
                max="30"
                value={intervalSec}
                onChange={(e) => setIntervalSec(e.target.value)}
                className="mt-1.5 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white focus:border-amber-500 focus:outline-none"
              />
            </div>
          </div>

          <div className="flex items-end lg:col-span-3">
            <button
              type="submit"
              disabled={submitting}
              className="rounded-lg bg-amber-500 px-5 py-2.5 text-sm font-semibold text-slate-950 transition hover:bg-amber-400 disabled:opacity-50"
            >
              {submitting ? "Submitting..." : "Add & Start Recognition"}
            </button>
          </div>
        </form>

        {error && (
          <p className="mt-3 rounded-lg border border-rose-500/30 bg-rose-500/10 px-3 py-2 text-xs text-rose-300">
            {error}
          </p>
        )}
      </div>

      <div className="rounded-xl border border-slate-800 bg-slate-900/60 overflow-hidden">
        <div className="border-b border-slate-800 px-6 py-4">
          <h3 className="text-base font-semibold text-white">Submitted Video Queue ({videos.length})</h3>
        </div>
        <div className="divide-y divide-slate-800">
          {videos.length === 0 ? (
            <div className="p-8 text-center text-sm text-slate-500">
              No video sources added yet.
            </div>
          ) : (
            videos.map((v) => (
              <div key={v.id} className="flex flex-col gap-4 p-5 lg:flex-row lg:items-center lg:justify-between">
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-2.5">
                    <span className="font-semibold text-white">{v.title}</span>
                    <span className={`rounded-md px-2 py-0.5 text-xs font-medium ${STATUS_BADGE[v.status] || "bg-slate-800 text-slate-300"}`}>
                      {v.status}
                    </span>
                    <span className="inline-flex items-center gap-1 rounded-md bg-slate-800 px-2 py-0.5 text-xs text-slate-300">
                      {v.source_type === "live" && <Radio className="h-3 w-3 text-rose-400" />}
                      {v.source_type}
                    </span>
                    {v.tournament_name && (
                      <span className="text-xs text-slate-400">
                        {v.tournament_name} {v.match_number ? `• Match ${v.match_number}` : ""}
                      </span>
                    )}
                  </div>
                  <div className="mt-2 flex flex-wrap gap-4 text-xs text-slate-400">
                    <span>Resolution: {v.resolution || "—"}</span>
                    <span>Frames Saved: {v.frames_extracted_count}</span>
                    <span>Scoreboards Found: {v.scoreboard_frames_count}</span>
                    <span>Last Position: {v.last_processed_sec.toFixed(1)}s</span>
                  </div>
                  {v.error_message && (
                    <p className="mt-1.5 text-xs text-rose-400">{v.error_message}</p>
                  )}
                  <div className="mt-2.5 h-1.5 w-full max-w-md overflow-hidden rounded-full bg-slate-800">
                    <div
                      className="h-full rounded-full bg-amber-500 transition-all"
                      style={{ width: `${Math.min(100, v.progress_pct)}%` }}
                    />
                  </div>
                </div>

                <div className="flex flex-wrap items-center gap-2">
                  {(v.status === "Pending" || v.status === "Paused" || v.status === "Failed" || v.status === "Completed") && (
                    <button
                      onClick={() => api.startVideo(v.id).then(onRefresh)}
                      className="inline-flex items-center gap-1 rounded-lg border border-slate-700 bg-slate-800 px-3 py-1.5 text-xs font-medium text-emerald-300 hover:bg-slate-700"
                    >
                      <Play className="h-3.5 w-3.5" />
                      {v.status === "Paused" ? "Resume" : v.status === "Completed" ? "Re-run" : "Start"}
                    </button>
                  )}
                  {v.status === "Processing" && (
                    <>
                      <button
                        onClick={() => api.pauseVideo(v.id).then(onRefresh)}
                        className="inline-flex items-center gap-1 rounded-lg border border-slate-700 bg-slate-800 px-3 py-1.5 text-xs font-medium text-amber-300 hover:bg-slate-700"
                      >
                        <Pause className="h-3.5 w-3.5" />
                        Pause
                      </button>
                      <button
                        onClick={() => api.stopVideo(v.id).then(onRefresh)}
                        className="inline-flex items-center gap-1 rounded-lg border border-slate-700 bg-slate-800 px-3 py-1.5 text-xs font-medium text-rose-300 hover:bg-slate-700"
                      >
                        <Square className="h-3.5 w-3.5" />
                        Stop
                      </button>
                    </>
                  )}
                  <button
                    onClick={() => onInspectVideo(v.id)}
                    className="inline-flex items-center gap-1 rounded-lg border border-slate-700 bg-slate-800 px-3 py-1.5 text-xs font-medium text-sky-300 hover:bg-slate-700"
                  >
                    <Eye className="h-3.5 w-3.5" />
                    Monitor
                  </button>
                  <button
                    onClick={() => api.deleteVideo(v.id).then(onRefresh)}
                    className="inline-flex items-center gap-1 rounded-lg border border-slate-800 bg-slate-950 px-2.5 py-1.5 text-xs text-slate-400 hover:text-rose-400"
                    title="Delete video"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              </div>
            ))
          )}
        </div>
      </div>
    </div>
  );
}
