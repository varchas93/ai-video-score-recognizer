"use client";

import { useCallback, useEffect, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  Crop,
  Database,
  Download,
  Eye,
  FileVideo,
  Play,
  Search,
  SlidersHorizontal,
  Upload,
  X,
} from "lucide-react";
import { API_BASE, api } from "@/lib/api";
import type {
  JobPerformanceSummary,
  ScoreObservation,
  SupabaseStatus,
  VideoJob,
} from "@/lib/types";

function formatVideoTimestamp(sec: number): string {
  const totalMs = Math.max(0, Math.round(sec * 1000));
  const mins = Math.floor(totalMs / 60000);
  const remSec = Math.floor((totalMs % 60000) / 1000);
  const tenths = Math.floor((totalMs % 1000) / 100);
  return `${String(mins).padStart(2, "0")}:${String(remSec).padStart(2, "0")}.${tenths}`;
}

export function EliminationPanelTab() {
  const [supaStatus, setSupaStatus] = useState<SupabaseStatus | null>(null);
  const [jobs, setJobs] = useState<VideoJob[]>([]);
  const [selectedJobId, setSelectedJobId] = useState<string>("");
  const [performance, setPerformance] = useState<JobPerformanceSummary | null>(null);
  const [observations, setObservations] = useState<ScoreObservation[]>([]);
  const [playerSearch, setPlayerSearch] = useState("");

  // Upload & ROI state
  const [file, setFile] = useState<File | null>(null);
  const [intervalSec, setIntervalSec] = useState("1.5");
  const [showRoiSettings, setShowRoiSettings] = useState(false);
  const [roiX, setRoiX] = useState("0.012");
  const [roiY, setRoiY] = useState("0.040");
  const [roiW, setRoiW] = useState("0.165");
  const [roiH, setRoiH] = useState("0.220");
  const [submitting, setSubmitting] = useState(false);
  const [demoLoading, setDemoLoading] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  // Cropped screenshot preview modal
  const [previewObs, setPreviewObs] = useState<ScoreObservation | null>(null);

  const loadJobsAndStatus = useCallback(async () => {
    try {
      const [status, jobList] = await Promise.all([
        api.getSupabaseStatus(),
        api.listElimJobs(),
      ]);
      setSupaStatus(status);
      setJobs(jobList);
      if (jobList.length > 0 && !selectedJobId) {
        setSelectedJobId(jobList[0].id);
      }
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to reach backend API");
    }
  }, [selectedJobId]);

  const loadObservationsAndPerf = useCallback(async () => {
    try {
      const obs = await api.listElimObservations({
        video_job_id: selectedJobId || undefined,
        player_search: playerSearch.trim() || undefined,
      });
      setObservations(obs);

      if (selectedJobId) {
        const perf = await api.getElimJobPerformance(selectedJobId);
        setPerformance(perf);
      } else {
        setPerformance(null);
      }
    } catch {
      // ignore transient errors during polling
    }
  }, [selectedJobId, playerSearch]);

  useEffect(() => {
    loadJobsAndStatus();
    const t = setInterval(loadJobsAndStatus, 3000);
    return () => clearInterval(t);
  }, [loadJobsAndStatus]);

  useEffect(() => {
    loadObservationsAndPerf();
    const t = setInterval(loadObservationsAndPerf, 3000);
    return () => clearInterval(t);
  }, [loadObservationsAndPerf]);

  async function handleUpload(e: React.FormEvent) {
    e.preventDefault();
    if (!file) {
      setErrorMsg("Please select an MP4 clip first.");
      return;
    }
    setErrorMsg(null);
    setSubmitting(true);
    try {
      const fd = new FormData();
      fd.append("file", file);
      fd.append("frame_interval_sec", intervalSec || "1.5");
      fd.append("roi_x", roiX);
      fd.append("roi_y", roiY);
      fd.append("roi_w", roiW);
      fd.append("roi_h", roiH);
      const created = await api.uploadElimClip(fd);
      setSelectedJobId(created.id);
      setFile(null);
      await loadJobsAndStatus();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Upload failed");
    } finally {
      setSubmitting(false);
    }
  }

  async function handleRunSample() {
    setErrorMsg(null);
    setDemoLoading(true);
    try {
      const created = await api.runElimDemoSample(0.5);
      setSelectedJobId(created.id);
      await loadJobsAndStatus();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to start sample clip");
    } finally {
      setDemoLoading(false);
    }
  }

  const activeJob = jobs.find((j) => j.id === selectedJobId) || null;
  const flattenedRows = observations.flatMap((obs) =>
    obs.players.map((p) => ({ obs, player: p }))
  );

  return (
    <div className="space-y-6">
      {/* Supabase Connectivity Banner */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-800 bg-slate-900/70 px-5 py-3.5">
        <div className="flex items-center gap-3">
          <Database className="h-4 w-4 text-amber-400" />
          <div className="text-xs">
            <span className="font-semibold text-white">Persistence Backend: </span>
            {supaStatus ? (
              <span className={supaStatus.database_connected ? "text-emerald-300" : "text-rose-400"}>
                {supaStatus.database_backend === "supabase_postgresql"
                  ? "Supabase PostgreSQL"
                  : "Local SQLite Fallback"}{" "}
                ({supaStatus.database_connected ? "Connected" : `Error: ${supaStatus.database_error}`})
              </span>
            ) : (
              <span className="text-slate-400">Checking...</span>
            )}
            {supaStatus && (
              <span className="ml-4 text-slate-400">
                Storage:{" "}
                <span className={supaStatus.storage_connected ? "text-emerald-300" : "text-amber-300"}>
                  {supaStatus.storage_connected
                    ? `Supabase Bucket '${supaStatus.storage_bucket}'`
                    : supaStatus.storage_configured
                      ? `Error (${supaStatus.storage_error})`
                      : "Local Fallback (configure SUPABASE_URL & key)"}
                </span>
              </span>
            )}
          </div>
        </div>
        <button
          onClick={handleRunSample}
          disabled={demoLoading}
          className="inline-flex items-center gap-1.5 rounded-lg bg-amber-500 px-3.5 py-1.5 text-xs font-semibold text-slate-950 hover:bg-amber-400 disabled:opacity-50"
        >
          <Play className="h-3.5 w-3.5" />
          {demoLoading ? "Running Sample..." : "Run Sample BGMI Elim Clip"}
        </button>
      </div>

      {/* Upload & ROI Configuration Form */}
      <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-lg font-semibold text-white">
              PUBG Mobile / BGMI Upper-Left Elimination Panel Extractor
            </h2>
            <p className="mt-0.5 text-xs text-slate-400">
              Crops and analyses only the upper-left squad elimination panel ROI, ignoring gameplay &amp; right-side overlays.
            </p>
          </div>
          <button
            type="button"
            onClick={() => setShowRoiSettings(!showRoiSettings)}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-800 px-3 py-1.5 text-xs text-slate-200 hover:bg-slate-700"
          >
            <SlidersHorizontal className="h-3.5 w-3.5" />
            {showRoiSettings ? "Hide ROI Crop Config" : "Configure ROI Crop"}
          </button>
        </div>

        <form onSubmit={handleUpload} className="mt-5 grid grid-cols-1 gap-4 md:grid-cols-12">
          <div className="md:col-span-6">
            <label className="block text-xs font-medium text-slate-400">
              Upload Short MP4 Clip
            </label>
            <div className="mt-1.5 flex items-center gap-3">
              <input
                type="file"
                accept="video/mp4,video/*"
                onChange={(e) => setFile(e.target.files?.[0] ?? null)}
                className="block w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-300 file:mr-3 file:rounded-md file:border-0 file:bg-slate-800 file:px-3 file:py-1 file:text-xs file:font-semibold file:text-white"
              />
            </div>
            {file && (
              <p className="mt-1.5 inline-flex items-center gap-1.5 text-xs text-amber-300">
                <FileVideo className="h-3.5 w-3.5" />
                Selected: {file.name} ({(file.size / (1024 * 1024)).toFixed(2)} MB)
              </p>
            )}
          </div>

          <div className="md:col-span-3">
            <label className="block text-xs font-medium text-slate-400">
              Frame Interval (seconds)
            </label>
            <input
              type="number"
              step="0.25"
              min="0.25"
              max="15"
              value={intervalSec}
              onChange={(e) => setIntervalSec(e.target.value)}
              className="mt-1.5 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white focus:border-amber-500 focus:outline-none"
            />
          </div>

          <div className="flex items-end md:col-span-3">
            <button
              type="submit"
              disabled={submitting || !file}
              className="inline-flex w-full items-center justify-center gap-2 rounded-lg bg-emerald-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-emerald-500 disabled:opacity-50"
            >
              <Upload className="h-4 w-4" />
              {submitting ? "Uploading..." : "Start Recognition"}
            </button>
          </div>

          {showRoiSettings && (
            <div className="grid grid-cols-2 gap-3 rounded-lg border border-slate-800 bg-slate-950/70 p-4 md:col-span-12 md:grid-cols-4">
              <div className="col-span-2 flex items-center gap-2 text-xs text-slate-300 md:col-span-4">
                <Crop className="h-3.5 w-3.5 text-amber-400" />
                Normalized Upper-Left ROI Coordinates (0.0 – 1.0 relative to video dimensions)
              </div>
              <div>
                <label className="block text-[11px] text-slate-400">X Start</label>
                <input
                  type="number"
                  step="0.01"
                  value={roiX}
                  onChange={(e) => setRoiX(e.target.value)}
                  className="mt-1 w-full rounded border border-slate-700 bg-slate-900 px-2.5 py-1 text-xs text-white"
                />
              </div>
              <div>
                <label className="block text-[11px] text-slate-400">Y Start</label>
                <input
                  type="number"
                  step="0.01"
                  value={roiY}
                  onChange={(e) => setRoiY(e.target.value)}
                  className="mt-1 w-full rounded border border-slate-700 bg-slate-900 px-2.5 py-1 text-xs text-white"
                />
              </div>
              <div>
                <label className="block text-[11px] text-slate-400">Width</label>
                <input
                  type="number"
                  step="0.01"
                  value={roiW}
                  onChange={(e) => setRoiW(e.target.value)}
                  className="mt-1 w-full rounded border border-slate-700 bg-slate-900 px-2.5 py-1 text-xs text-white"
                />
              </div>
              <div>
                <label className="block text-[11px] text-slate-400">Height</label>
                <input
                  type="number"
                  step="0.01"
                  value={roiH}
                  onChange={(e) => setRoiH(e.target.value)}
                  className="mt-1 w-full rounded border border-slate-700 bg-slate-900 px-2.5 py-1 text-xs text-white"
                />
              </div>
            </div>
          )}
        </form>

        {errorMsg && (
          <div className="mt-4 flex items-center gap-2 rounded-lg border border-rose-500/30 bg-rose-500/10 px-3.5 py-2.5 text-xs text-rose-300">
            <AlertTriangle className="h-4 w-4 shrink-0" />
            <span>{errorMsg}</span>
          </div>
        )}
      </div>

      {/* Jobs Progress & Performance Summary */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4 lg:col-span-5">
          <h3 className="text-sm font-semibold text-white">
            Video Recognition Jobs ({jobs.length})
          </h3>
          <div className="mt-3 max-h-80 space-y-2.5 overflow-y-auto pr-1">
            {jobs.length === 0 ? (
              <p className="py-6 text-center text-xs text-slate-500">
                No elimination panel clips processed yet. Upload an MP4 or click Run Sample.
              </p>
            ) : (
              jobs.map((job) => (
                <button
                  key={job.id}
                  onClick={() => setSelectedJobId(job.id)}
                  className={`w-full rounded-lg border p-3 text-left transition ${
                    selectedJobId === job.id
                      ? "border-amber-500 bg-slate-950"
                      : "border-slate-800 bg-slate-950/50 hover:border-slate-700"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="truncate text-sm font-medium text-white">
                      {job.video_filename}
                    </span>
                    <span
                      className={`rounded px-2 py-0.5 text-[11px] font-medium ${
                        job.processing_status === "Completed"
                          ? "bg-emerald-500/20 text-emerald-300"
                          : job.processing_status === "Failed"
                            ? "bg-rose-500/20 text-rose-300"
                            : "bg-amber-500/20 text-amber-300"
                      }`}
                    >
                      {job.processing_status}
                    </span>
                  </div>
                  <div className="mt-2 flex flex-wrap gap-3 text-[11px] text-slate-400">
                    <span>Frames: {job.total_frames_processed}</span>
                    <span>Panels: {job.total_panels_detected}</span>
                    <span>Records: {job.total_player_records}</span>
                    <span>{job.progress_pct}%</span>
                  </div>
                  <div className="mt-2 h-1.5 w-full overflow-hidden rounded-full bg-slate-800">
                    <div
                      className="h-full rounded-full bg-amber-500 transition-all"
                      style={{ width: `${Math.min(100, job.progress_pct)}%` }}
                    />
                  </div>
                  {job.error_message && (
                    <p className="mt-1.5 text-[11px] text-rose-400">{job.error_message}</p>
                  )}
                </button>
              ))
            )}
          </div>
        </div>

        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5 lg:col-span-7">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-semibold text-white">
              Recognition Performance Summary
            </h3>
            {activeJob && (
              <span className="inline-flex items-center gap-1 text-xs text-slate-400">
                <CheckCircle2 className="h-3.5 w-3.5 text-emerald-400" />
                {activeJob.video_resolution || "—"} • Interval {activeJob.frame_interval_sec}s
              </span>
            )}
          </div>

          {performance ? (
            <div className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-3">
              <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-3">
                <div className="text-[11px] text-slate-400">Frames Processed</div>
                <div className="mt-1 text-2xl font-bold text-white">
                  {performance.total_frames_processed}
                </div>
              </div>
              <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-3">
                <div className="text-[11px] text-slate-400">Panels Detected</div>
                <div className="mt-1 text-2xl font-bold text-amber-400">
                  {performance.total_panels_detected}
                </div>
              </div>
              <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-3">
                <div className="text-[11px] text-slate-400">Player Records</div>
                <div className="mt-1 text-2xl font-bold text-emerald-400">
                  {performance.total_player_records_extracted}
                </div>
              </div>
              <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-3">
                <div className="text-[11px] text-slate-400">Duplicates Prevented</div>
                <div className="mt-1 text-2xl font-bold text-sky-400">
                  {performance.duplicate_observations_prevented}
                </div>
              </div>
              <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-3">
                <div className="text-[11px] text-slate-400">Flagged / Unclear Names</div>
                <div className="mt-1 text-2xl font-bold text-orange-400">
                  {performance.unreadable_player_names}
                </div>
              </div>
              <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-3">
                <div className="text-[11px] text-slate-400">Processing Duration</div>
                <div className="mt-1 text-2xl font-bold text-white">
                  {performance.processing_duration_sec !== null
                    ? `${performance.processing_duration_sec.toFixed(1)}s`
                    : "—"}
                </div>
              </div>
            </div>
          ) : (
            <p className="py-12 text-center text-xs text-slate-500">
              Select a video job on the left to inspect its recognition performance summary.
            </p>
          )}
        </div>
      </div>

      {/* Recognition Results Table + Filters + Export */}
      <div className="space-y-4">
        <div className="flex flex-col gap-3 rounded-xl border border-slate-800 bg-slate-900/70 p-4 md:flex-row md:items-center md:justify-between">
          <div className="flex flex-wrap items-center gap-3">
            <select
              value={selectedJobId}
              onChange={(e) => setSelectedJobId(e.target.value)}
              className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-sm text-white"
            >
              <option value="">All Uploaded Clips</option>
              {jobs.map((j) => (
                <option key={j.id} value={j.id}>
                  {j.video_filename} ({j.processing_status})
                </option>
              ))}
            </select>

            <div className="relative">
              <Search className="absolute left-2.5 top-2.5 h-3.5 w-3.5 text-slate-500" />
              <input
                type="text"
                value={playerSearch}
                onChange={(e) => setPlayerSearch(e.target.value)}
                placeholder="Filter by player or team..."
                className="rounded-lg border border-slate-700 bg-slate-950 pl-8 pr-3 py-1.5 text-sm text-white placeholder-slate-500 focus:border-amber-500 focus:outline-none"
              />
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <a
              href={api.elimExportUrl("csv", {
                video_job_id: selectedJobId || undefined,
                player_search: playerSearch.trim() || undefined,
              })}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-800 px-3 py-2 text-xs font-medium text-slate-200 hover:bg-slate-700"
            >
              <Download className="h-3.5 w-3.5" />
              Export CSV
            </a>
            <a
              href={api.elimExportUrl("xlsx", {
                video_job_id: selectedJobId || undefined,
                player_search: playerSearch.trim() || undefined,
              })}
              className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-600 px-3 py-2 text-xs font-semibold text-white hover:bg-emerald-500"
            >
              <Download className="h-3.5 w-3.5" />
              Export Excel (.xlsx)
            </a>
          </div>
        </div>

        <div className="overflow-x-auto rounded-xl border border-slate-800 bg-slate-900/60">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-slate-800 bg-slate-950/70 text-xs uppercase text-slate-400">
              <tr>
                <th className="px-4 py-3">Timestamp</th>
                <th className="px-4 py-3">Team</th>
                <th className="px-4 py-3">Player</th>
                <th className="px-4 py-3 text-right">Eliminations</th>
                <th className="px-4 py-3">Confidence</th>
                <th className="px-4 py-3 text-right">Cropped Panel</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/80">
              {flattenedRows.length === 0 ? (
                <tr>
                  <td colSpan={6} className="px-4 py-10 text-center text-slate-500">
                    No elimination panel observations extracted yet.
                  </td>
                </tr>
              ) : (
                flattenedRows.map(({ obs, player }) => (
                  <tr key={player.id} className="hover:bg-slate-800/40">
                    <td className="px-4 py-3 font-mono text-xs text-amber-300">
                      {formatVideoTimestamp(obs.video_timestamp)}
                      <span className="block text-[10px] text-slate-500">
                        frame #{obs.frame_number}
                      </span>
                    </td>
                    <td className="px-4 py-3 text-slate-200">
                      <span className="font-semibold">{obs.team_name || "—"}</span>
                      {obs.team_eliminations !== null && (
                        <span className="ml-2 rounded bg-slate-800 px-1.5 py-0.5 text-[11px] text-amber-300">
                          Team: {obs.team_eliminations}
                        </span>
                      )}
                    </td>
                    <td className="px-4 py-3">
                      <div className="flex items-center gap-2">
                        <span className="font-semibold text-white">{player.player_name}</span>
                        {player.needs_review && (
                          <span className="rounded bg-orange-500/20 px-1.5 py-0.5 text-[10px] text-orange-300">
                            Needs Review
                          </span>
                        )}
                      </div>
                      {player.raw_player_text !== player.player_name && (
                        <span className="block text-[11px] text-slate-500">
                          Raw: {player.raw_player_text}
                        </span>
                      )}
                    </td>
                    <td className="px-4 py-3 text-right font-bold text-white">
                      {player.individual_eliminations !== null ? player.individual_eliminations : "—"}
                    </td>
                    <td className="px-4 py-3 text-xs">
                      <span
                        className={`inline-block rounded px-2 py-0.5 font-medium ${
                          player.player_name_confidence >= 0.85
                            ? "bg-emerald-500/20 text-emerald-300"
                            : player.player_name_confidence >= 0.65
                              ? "bg-amber-500/20 text-amber-300"
                              : "bg-rose-500/20 text-rose-300"
                        }`}
                      >
                        Name {Math.round(player.player_name_confidence * 100)}%
                      </span>
                      {player.elimination_confidence !== null && (
                        <span className="ml-1.5 text-slate-400">
                          Elim {Math.round(player.elimination_confidence * 100)}%
                        </span>
                      )}
                    </td>
                    <td className="px-4 py-3 text-right">
                      {obs.cropped_image_url ? (
                        <button
                          onClick={() => setPreviewObs(obs)}
                          className="inline-flex items-center gap-1 rounded-md border border-slate-700 bg-slate-800 px-2.5 py-1 text-xs text-sky-300 hover:bg-slate-700"
                        >
                          <Eye className="h-3.5 w-3.5" />
                          View Crop
                        </button>
                      ) : (
                        <span className="text-xs text-slate-500">—</span>
                      )}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Cropped Screenshot & Raw OCR Modal */}
      {previewObs && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4">
          <div className="w-full max-w-xl rounded-xl border border-slate-700 bg-slate-900 p-6 shadow-2xl">
            <div className="flex items-center justify-between">
              <h3 className="text-base font-semibold text-white">
                Cropped Upper-Left Panel • {formatVideoTimestamp(previewObs.video_timestamp)} (Frame #{previewObs.frame_number})
              </h3>
              <button
                onClick={() => setPreviewObs(null)}
                className="text-slate-400 hover:text-white"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            {previewObs.cropped_image_url && (
              <img
                src={`${API_BASE}${previewObs.cropped_image_url}`}
                alt="Cropped elimination panel"
                className="mt-4 w-full rounded-lg border border-slate-800 bg-slate-950 object-contain"
              />
            )}
            <div className="mt-4">
              <div className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                Raw OCR Lines ({previewObs.raw_ocr_output.engine || "ocr"})
              </div>
              <pre className="mt-2 max-h-40 overflow-y-auto rounded-lg border border-slate-800 bg-slate-950 p-3 font-mono text-xs text-slate-300">
                {(previewObs.raw_ocr_output.raw_lines || []).join("\n") || "No raw lines"}
              </pre>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
