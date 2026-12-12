"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import type { RecognitionHistoryItem } from "@/lib/types";

export function RecognitionHistoryTab() {
  const [actionFilter, setActionFilter] = useState("");
  const [items, setItems] = useState<RecognitionHistoryItem[]>([]);

  useEffect(() => {
    api.listHistory(actionFilter || undefined).then(setItems).catch(() => setItems([]));
  }, [actionFilter]);

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between rounded-xl border border-slate-800 bg-slate-900/70 p-4">
        <div>
          <h2 className="text-base font-semibold text-white">Recognition & Correction Audit Log</h2>
          <p className="text-xs text-slate-400">
            Every extracted statistic and manual edit is preserved chronologically for future validation.
          </p>
        </div>
        <select
          value={actionFilter}
          onChange={(e) => setActionFilter(e.target.value)}
          className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-sm text-white"
        >
          <option value="">All Events</option>
          <option value="created">Extracted (New)</option>
          <option value="flagged_duplicate">Duplicate Observation</option>
          <option value="manual_correction">Manual Correction</option>
        </select>
      </div>

      <div className="space-y-3">
        {items.length === 0 ? (
          <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-8 text-center text-sm text-slate-500">
            No recognition history recorded yet.
          </div>
        ) : (
          items.map((item) => (
            <div
              key={item.id}
              className="rounded-xl border border-slate-800 bg-slate-900/60 p-4"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <span className="rounded bg-slate-800 px-2 py-0.5 text-xs font-semibold text-amber-300">
                    {item.action}
                  </span>
                  <span className="text-xs text-slate-400">
                    Stat #{item.statistic_id} • Actor: {item.actor}
                  </span>
                </div>
                <span className="text-xs text-slate-500">
                  {new Date(item.created_at).toLocaleString()}
                </span>
              </div>
              {item.note && <p className="mt-2 text-xs text-slate-300">{item.note}</p>}
              <div className="mt-2 grid grid-cols-1 gap-2 text-xs md:grid-cols-2">
                {Object.keys(item.previous_values).length > 0 && (
                  <pre className="overflow-x-auto rounded bg-slate-950 p-2 text-slate-400">
                    Prev: {JSON.stringify(item.previous_values)}
                  </pre>
                )}
                <pre className="overflow-x-auto rounded bg-slate-950 p-2 text-emerald-300/90">
                  New: {JSON.stringify(item.new_values)}
                </pre>
              </div>
            </div>
          ))
        )}
      </div>
    </div>
  );
}
