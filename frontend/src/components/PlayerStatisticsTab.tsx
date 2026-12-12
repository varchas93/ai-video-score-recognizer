"use client";

import { useEffect, useState } from "react";
import { Download, Edit3, Search, AlertCircle, X } from "lucide-react";
import { api } from "@/lib/api";
import type { PlayerStatistic, VideoSource } from "@/lib/types";

interface Props {
  videos: VideoSource[];
  onDataChanged: () => Promise<void>;
}

const TIER_BADGE: Record<string, string> = {
  high: "bg-emerald-500/20 text-emerald-300 border border-emerald-500/30",
  medium: "bg-amber-500/20 text-amber-300 border border-amber-500/30",
  low: "bg-orange-500/20 text-orange-300 border border-orange-500/30",
  unreadable: "bg-rose-500/20 text-rose-300 border border-rose-500/30",
};

export function PlayerStatisticsTab({ videos, onDataChanged }: Props) {
  const [viewMode, setViewMode] = useState<"consolidated" | "observations">("consolidated");
  const [videoFilter, setVideoFilter] = useState<string>("");
  const [search, setSearch] = useState("");
  const [tierFilter, setTierFilter] = useState("");
  const [excludeDuplicates, setExcludeDuplicates] = useState(true);
  const [rows, setRows] = useState<PlayerStatistic[]>([]);
  const [editing, setEditing] = useState<PlayerStatistic | null>(null);
  const [formState, setFormState] = useState({
    player_name: "",
    team_name: "",
    kills: "",
    damage: "",
    assists: "",
    placement: "",
    survival_time: "",
    note: "",
  });

  async function loadStats() {
    const params = {
      video_source_id: videoFilter ? Number(videoFilter) : undefined,
      player_search: search || undefined,
      confidence_tier: tierFilter || undefined,
      exclude_duplicates: excludeDuplicates,
    };
    const data =
      viewMode === "consolidated"
        ? await api.consolidatedStatistics({
            video_source_id: videoFilter ? Number(videoFilter) : undefined,
          })
        : await api.listStatistics(params);

    const filtered =
      viewMode === "consolidated" && search
        ? data.filter(
            (r) =>
              r.player_name.toLowerCase().includes(search.toLowerCase()) ||
              (r.team_name || "").toLowerCase().includes(search.toLowerCase())
          )
        : data;
    setRows(filtered);
  }

  useEffect(() => {
    loadStats();
  }, [viewMode, videoFilter, search, tierFilter, excludeDuplicates]);

  function openEdit(stat: PlayerStatistic) {
    setEditing(stat);
    setFormState({
      player_name: stat.player_name,
      team_name: stat.team_name || "",
      kills: stat.kills !== null ? String(stat.kills) : "",
      damage: stat.damage !== null ? String(stat.damage) : "",
      assists: stat.assists !== null ? String(stat.assists) : "",
      placement: stat.placement !== null ? String(stat.placement) : "",
      survival_time: stat.survival_time || "",
      note: "",
    });
  }

  async function saveCorrection(e: React.FormEvent) {
    e.preventDefault();
    if (!editing) return;
    await api.correctStatistic(editing.id, {
      player_name: formState.player_name.trim(),
      team_name: formState.team_name.trim() || undefined,
      kills: formState.kills === "" ? null : Number(formState.kills),
      damage: formState.damage === "" ? null : Number(formState.damage),
      assists: formState.assists === "" ? null : Number(formState.assists),
      placement: formState.placement === "" ? null : Number(formState.placement),
      survival_time: formState.survival_time.trim() || null,
      note: formState.note.trim() || undefined,
    });
    setEditing(null);
    await loadStats();
    await onDataChanged();
  }

  const exportParams = {
    video_source_id: videoFilter ? Number(videoFilter) : undefined,
    player_search: search || undefined,
    confidence_tier: tierFilter || undefined,
    exclude_duplicates: excludeDuplicates,
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-col gap-4 rounded-xl border border-slate-800 bg-slate-900/70 p-4 lg:flex-row lg:items-center lg:justify-between">
        <div className="flex flex-wrap items-center gap-3">
          <div className="inline-flex rounded-lg border border-slate-800 bg-slate-950 p-1">
            <button
              onClick={() => setViewMode("consolidated")}
              className={`rounded-md px-3 py-1.5 text-xs font-medium ${
                viewMode === "consolidated" ? "bg-slate-800 text-white" : "text-slate-400"
              }`}
            >
              Consolidated Standings
            </button>
            <button
              onClick={() => setViewMode("observations")}
              className={`rounded-md px-3 py-1.5 text-xs font-medium ${
                viewMode === "observations" ? "bg-slate-800 text-white" : "text-slate-400"
              }`}
            >
              All Timestamped Observations
            </button>
          </div>

          <div className="relative">
            <Search className="absolute left-2.5 top-2.5 h-3.5 w-3.5 text-slate-500" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search player or team..."
              className="rounded-lg border border-slate-700 bg-slate-950 pl-8 pr-3 py-1.5 text-sm text-white placeholder-slate-500 focus:border-amber-500 focus:outline-none"
            />
          </div>

          <select
            value={videoFilter}
            onChange={(e) => setVideoFilter(e.target.value)}
            className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-sm text-white"
          >
            <option value="">All Videos</option>
            {videos.map((v) => (
              <option key={v.id} value={v.id}>
                #{v.id} — {v.title}
              </option>
            ))}
          </select>

          {viewMode === "observations" && (
            <select
              value={tierFilter}
              onChange={(e) => setTierFilter(e.target.value)}
              className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-sm text-white"
            >
              <option value="">All Confidence Tiers</option>
              <option value="high">High (≥90%)</option>
              <option value="medium">Medium (70–89%)</option>
              <option value="low">Low (40–69%)</option>
              <option value="unreadable">Unreadable (&lt;40%)</option>
            </select>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <a
            href={api.exportUrl("csv", exportParams)}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-800 px-3 py-2 text-xs font-medium text-slate-200 hover:bg-slate-700"
          >
            <Download className="h-3.5 w-3.5" />
            Export CSV
          </a>
          <a
            href={api.exportUrl("xlsx", exportParams)}
            className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-600 px-3 py-2 text-xs font-semibold text-white hover:bg-emerald-500"
          >
            <Download className="h-3.5 w-3.5" />
            Export Excel (.xlsx)
          </a>
        </div>
      </div>

      {viewMode === "observations" && (
        <label className="inline-flex cursor-pointer items-center gap-2 text-xs text-slate-400">
          <input
            type="checkbox"
            checked={excludeDuplicates}
            onChange={(e) => setExcludeDuplicates(e.target.checked)}
            className="accent-amber-500"
          />
          Hide duplicate consecutive frame observations
        </label>
      )}

      <div className="overflow-x-auto rounded-xl border border-slate-800 bg-slate-900/60">
        <table className="w-full text-left text-sm">
          <thead className="border-b border-slate-800 bg-slate-950/70 text-xs uppercase text-slate-400">
            <tr>
              <th className="px-4 py-3">Rank</th>
              <th className="px-4 py-3">Team</th>
              <th className="px-4 py-3">Player</th>
              <th className="px-4 py-3 text-right">Kills</th>
              <th className="px-4 py-3 text-right">Damage</th>
              <th className="px-4 py-3 text-right">Assists</th>
              <th className="px-4 py-3">Survival</th>
              <th className="px-4 py-3">Timestamp</th>
              <th className="px-4 py-3">Confidence</th>
              <th className="px-4 py-3 text-right">Action</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-800/80">
            {rows.length === 0 ? (
              <tr>
                <td colSpan={10} className="px-4 py-10 text-center text-slate-500">
                  No player statistics extracted yet.
                </td>
              </tr>
            ) : (
              rows.map((r) => (
                <tr key={r.id} className="hover:bg-slate-800/40">
                  <td className="px-4 py-3 font-mono text-amber-300">
                    {r.placement ? `#${r.placement}` : "—"}
                  </td>
                  <td className="px-4 py-3 font-medium text-slate-200">
                    {r.team_name || "—"}
                    {r.is_corrected && r.raw_team_name && r.raw_team_name !== r.team_name && (
                      <span className="block text-[11px] text-slate-500">
                        OCR: {r.raw_team_name}
                      </span>
                    )}
                  </td>
                  <td className="px-4 py-3">
                    <div className="flex items-center gap-2">
                      <span className="font-semibold text-white">{r.player_name}</span>
                      {r.is_corrected && (
                        <span className="rounded bg-sky-500/20 px-1.5 py-0.5 text-[10px] text-sky-300">
                          Corrected
                        </span>
                      )}
                      {r.possible_spelling_variant_of && (
                        <span
                          title={`Possible spelling variant of ${r.possible_spelling_variant_of}`}
                          className="inline-flex items-center gap-1 rounded bg-amber-500/20 px-1.5 py-0.5 text-[10px] text-amber-300"
                        >
                          <AlertCircle className="h-3 w-3" />
                          Similar: {r.possible_spelling_variant_of}
                        </span>
                      )}
                    </div>
                    {r.is_corrected && r.raw_player_name !== r.player_name && (
                      <span className="block text-[11px] text-slate-500">
                        Raw OCR: {r.raw_player_name}
                      </span>
                    )}
                  </td>
                  <td className="px-4 py-3 text-right font-semibold text-white">
                    {r.kills ?? "—"}
                  </td>
                  <td className="px-4 py-3 text-right text-slate-200">
                    {r.damage !== null ? r.damage.toLocaleString() : "—"}
                  </td>
                  <td className="px-4 py-3 text-right text-slate-300">
                    {r.assists ?? "—"}
                  </td>
                  <td className="px-4 py-3 font-mono text-xs text-slate-300">
                    {r.survival_time || "—"}
                  </td>
                  <td className="px-4 py-3 font-mono text-xs text-slate-400">
                    {r.timestamp_sec.toFixed(1)}s
                  </td>
                  <td className="px-4 py-3">
                    <span
                      className={`inline-block rounded-md px-2 py-0.5 text-xs font-medium ${
                        TIER_BADGE[r.confidence_tier] || "bg-slate-800 text-slate-300"
                      }`}
                    >
                      {Math.round(r.confidence_score * 100)}% {r.confidence_tier}
                    </span>
                  </td>
                  <td className="px-4 py-3 text-right">
                    <button
                      onClick={() => openEdit(r)}
                      className="inline-flex items-center gap-1 rounded-md border border-slate-700 bg-slate-800 px-2.5 py-1 text-xs text-slate-200 hover:bg-slate-700"
                    >
                      <Edit3 className="h-3 w-3" />
                      Edit
                    </button>
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>

      {editing && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4">
          <form
            onSubmit={saveCorrection}
            className="w-full max-w-lg rounded-xl border border-slate-700 bg-slate-900 p-6 shadow-2xl"
          >
            <div className="flex items-center justify-between">
              <h3 className="text-base font-semibold text-white">
                Manual Correction (Raw OCR Preserved)
              </h3>
              <button
                type="button"
                onClick={() => setEditing(null)}
                className="text-slate-400 hover:text-white"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            <p className="mt-1 text-xs text-slate-400">
              Original OCR: <span className="font-mono text-amber-300">{editing.raw_team_name || "—"} / {editing.raw_player_name}</span> at {editing.timestamp_sec.toFixed(1)}s
            </p>

            <div className="mt-4 grid grid-cols-2 gap-3">
              <div>
                <label className="block text-xs text-slate-400">Player Name</label>
                <input
                  value={formState.player_name}
                  onChange={(e) => setFormState({ ...formState, player_name: e.target.value })}
                  className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-sm text-white"
                />
              </div>
              <div>
                <label className="block text-xs text-slate-400">Team Name</label>
                <input
                  value={formState.team_name}
                  onChange={(e) => setFormState({ ...formState, team_name: e.target.value })}
                  className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-sm text-white"
                />
              </div>
              <div>
                <label className="block text-xs text-slate-400">Kills</label>
                <input
                  type="number"
                  value={formState.kills}
                  onChange={(e) => setFormState({ ...formState, kills: e.target.value })}
                  className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-sm text-white"
                />
              </div>
              <div>
                <label className="block text-xs text-slate-400">Damage</label>
                <input
                  type="number"
                  value={formState.damage}
                  onChange={(e) => setFormState({ ...formState, damage: e.target.value })}
                  className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-sm text-white"
                />
              </div>
              <div>
                <label className="block text-xs text-slate-400">Assists</label>
                <input
                  type="number"
                  value={formState.assists}
                  onChange={(e) => setFormState({ ...formState, assists: e.target.value })}
                  className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-sm text-white"
                />
              </div>
              <div>
                <label className="block text-xs text-slate-400">Placement</label>
                <input
                  type="number"
                  value={formState.placement}
                  onChange={(e) => setFormState({ ...formState, placement: e.target.value })}
                  className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-sm text-white"
                />
              </div>
              <div className="col-span-2">
                <label className="block text-xs text-slate-400">Survival Time</label>
                <input
                  value={formState.survival_time}
                  onChange={(e) => setFormState({ ...formState, survival_time: e.target.value })}
                  placeholder="26:15"
                  className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-sm text-white"
                />
              </div>
              <div className="col-span-2">
                <label className="block text-xs text-slate-400">Correction Note</label>
                <input
                  value={formState.note}
                  onChange={(e) => setFormState({ ...formState, note: e.target.value })}
                  placeholder="Fixed OCR digit misread"
                  className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-sm text-white"
                />
              </div>
            </div>

            <div className="mt-5 flex justify-end gap-3">
              <button
                type="button"
                onClick={() => setEditing(null)}
                className="rounded-lg border border-slate-700 px-4 py-2 text-xs text-slate-300"
              >
                Cancel
              </button>
              <button
                type="submit"
                className="rounded-lg bg-amber-500 px-4 py-2 text-xs font-semibold text-slate-950 hover:bg-amber-400"
              >
                Save Correction
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
}
