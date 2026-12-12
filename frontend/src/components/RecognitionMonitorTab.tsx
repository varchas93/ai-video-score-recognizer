"use client";

import { useEffect, useState } from "react";
import { API_BASE, api } from "@/lib/api";
import type { ExtractedFrame, OCRResult, ProcessingLogItem, VideoSource } from "@/lib/types";

interface Props {
  videos: VideoSource[];
  selectedVideoId: number | null;
  onSelectVideo: (id: number) => void;
}

export function RecognitionMonitorTab({ videos, selectedVideoId, onSelectVideo }: Props) {
  const [scoreboardOnly, setScoreboardOnly] = useState(true);
  const [frames, setFrames] = useState<ExtractedFrame[]>([]);
  const [selectedFrame, setSelectedFrame] = useState<ExtractedFrame | null>(null);
  const [ocrResults, setOcrResults] = useState<OCRResult[]>([]);
  const [logs, setLogs] = useState<ProcessingLogItem[]>([]);

  const activeId = selectedVideoId ?? videos[0]?.id ?? null;

  useEffect(() => {
    if (!activeId) return;
    let cancelled = false;
    async function load() {
      const [fr, lg] = await Promise.all([
        api.listFrames(activeId!, scoreboardOnly),
        api.getVideoLogs(activeId!),
      ]);
      if (cancelled) return;
      setFrames(fr);
      setLogs(lg);
      if (fr.length > 0 && (!selectedFrame || !fr.some((x) => x.id === selectedFrame.id))) {
        setSelectedFrame(fr[0]);
      } else if (fr.length === 0) {
        setSelectedFrame(null);
        setOcrResults([]);
      }
    }
    load();
    const timer = setInterval(load, 3000);
    return () => {
      cancelled = true;
      clearInterval(timer);
    };
  }, [activeId, scoreboardOnly]);

  useEffect(() => {
    if (!selectedFrame) return;
    api.getFrameOCR(selectedFrame.id).then(setOcrResults).catch(() => setOcrResults([]));
  }, [selectedFrame?.id]);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4 rounded-xl border border-slate-800 bg-slate-900/70 p-4">
        <div className="flex items-center gap-3">
          <label className="text-xs font-medium text-slate-400">Video Source:</label>
          <select
            value={activeId ?? ""}
            onChange={(e) => onSelectVideo(Number(e.target.value))}
            className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-sm text-white focus:border-amber-500 focus:outline-none"
          >
            {videos.map((v) => (
              <option key={v.id} value={v.id}>
                #{v.id} — {v.title} ({v.status})
              </option>
            ))}
          </select>
        </div>
        <label className="inline-flex cursor-pointer items-center gap-2 text-sm text-slate-300">
          <input
            type="checkbox"
            checked={scoreboardOnly}
            onChange={(e) => setScoreboardOnly(e.target.checked)}
            className="h-4 w-4 rounded border-slate-700 bg-slate-950 accent-amber-500"
          />
          Show detected scoreboard frames only
        </label>
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        <div className="lg:col-span-5 rounded-xl border border-slate-800 bg-slate-900/60 p-4">
          <h3 className="text-sm font-semibold text-white">
            Extracted Frames ({frames.length})
          </h3>
          <div className="mt-3 grid max-h-[520px] grid-cols-2 gap-3 overflow-y-auto pr-1">
            {frames.length === 0 ? (
              <p className="col-span-2 py-8 text-center text-xs text-slate-500">
                No frames available for this filter yet.
              </p>
            ) : (
              frames.map((f) => (
                <button
                  key={f.id}
                  onClick={() => setSelectedFrame(f)}
                  className={`group overflow-hidden rounded-lg border text-left transition ${
                    selectedFrame?.id === f.id
                      ? "border-amber-500 ring-1 ring-amber-500/40"
                      : "border-slate-800 hover:border-slate-700"
                  }`}
                >
                  <img
                    src={`${API_BASE}${f.image_url}`}
                    alt={`Frame at ${f.timestamp_sec}s`}
                    className="h-24 w-full object-cover bg-slate-950"
                  />
                  <div className="bg-slate-950 p-2">
                    <div className="flex items-center justify-between text-xs">
                      <span className="font-mono text-amber-300">{f.timestamp_sec.toFixed(1)}s</span>
                      <span className="text-slate-400">score {Math.round(f.detector_score * 100)}%</span>
                    </div>
                    <div className="mt-1 truncate text-[11px] text-slate-400">
                      {f.is_scoreboard ? f.layout_type || "scoreboard" : "non-scoreboard"}
                    </div>
                  </div>
                </button>
              ))
            )}
          </div>
        </div>

        <div className="lg:col-span-7 space-y-6">
          <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
            <h3 className="text-sm font-semibold text-white">Frame & Raw OCR Inspector</h3>
            {selectedFrame ? (
              <div className="mt-3 space-y-4">
                <img
                  src={`${API_BASE}${selectedFrame.image_url}`}
                  alt="Selected frame"
                  className="w-full rounded-lg border border-slate-800 bg-slate-950"
                />
                <div className="flex flex-wrap gap-3 text-xs text-slate-300">
                  <span className="rounded bg-slate-800 px-2 py-1">Timestamp: {selectedFrame.timestamp_sec.toFixed(2)}s</span>
                  <span className="rounded bg-slate-800 px-2 py-1">Layout: {selectedFrame.layout_type || "—"}</span>
                  <span className="rounded bg-slate-800 px-2 py-1">Detector Score: {Math.round(selectedFrame.detector_score * 100)}%</span>
                  <span className="rounded bg-slate-800 px-2 py-1">pHash: {selectedFrame.phash || "—"}</span>
                </div>

                <div>
                  <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                    Raw OCR Output ({ocrResults[0]?.engine_name || "No OCR recorded"})
                  </h4>
                  {ocrResults.length === 0 ? (
                    <p className="mt-2 text-xs text-slate-500">
                      This frame was not sent to OCR (not flagged as a unique scoreboard).
                    </p>
                  ) : (
                    <div className="mt-2 max-h-48 overflow-y-auto rounded-lg border border-slate-800 bg-slate-950 p-3 font-mono text-xs text-slate-300 whitespace-pre-wrap">
                      {ocrResults[0].raw_text}
                    </div>
                  )}
                </div>
              </div>
            ) : (
              <p className="py-12 text-center text-xs text-slate-500">Select a frame on the left to inspect.</p>
            )}
          </div>

          <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
            <h3 className="text-sm font-semibold text-white">Processing Logs</h3>
            <div className="mt-3 max-h-48 space-y-1.5 overflow-y-auto font-mono text-xs">
              {logs.map((l) => (
                <div key={l.id} className="flex gap-2 text-slate-300">
                  <span className="text-slate-500">[{l.stage}]</span>
                  <span className={l.level === "ERROR" ? "text-rose-400" : "text-slate-300"}>
                    {l.message}
                  </span>
                </div>
              ))}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
