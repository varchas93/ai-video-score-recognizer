"use client";

import { useCallback, useEffect, useState } from "react";
import { LayoutDashboard, Film, MonitorPlay, Trophy, History, Crosshair, Target } from "lucide-react";
import { api, WS_BASE } from "@/lib/api";
import type { DashboardSummary, VideoSource } from "@/lib/types";
import { EliminationPanelTab } from "@/components/EliminationPanelTab";
import { OverviewTab } from "@/components/OverviewTab";
import { VideoManagerTab } from "@/components/VideoManagerTab";
import { RecognitionMonitorTab } from "@/components/RecognitionMonitorTab";
import { PlayerStatisticsTab } from "@/components/PlayerStatisticsTab";
import { RecognitionHistoryTab } from "@/components/RecognitionHistoryTab";

type TabId = "elim" | "overview" | "videos" | "monitor" | "statistics" | "history";

export default function HomePage() {
  const [activeTab, setActiveTab] = useState<TabId>("elim");
  const [summary, setSummary] = useState<DashboardSummary | null>(null);
  const [videos, setVideos] = useState<VideoSource[]>([]);
  const [selectedVideoId, setSelectedVideoId] = useState<number | null>(null);
  const [demoLoading, setDemoLoading] = useState(false);

  const refreshAll = useCallback(async () => {
    try {
      const [s, v] = await Promise.all([api.getSummary(), api.listVideos()]);
      setSummary(s);
      setVideos(v);
      if (v.length > 0 && selectedVideoId === null) {
        setSelectedVideoId(v[0].id);
      }
    } catch {
      // Backend might still be starting up
    }
  }, [selectedVideoId]);

  useEffect(() => {
    refreshAll();
    const timer = setInterval(refreshAll, 4000);
    return () => clearInterval(timer);
  }, [refreshAll]);

  useEffect(() => {
    let ws: WebSocket | null = null;
    try {
      ws = new WebSocket(`${WS_BASE}/ws/events`);
      ws.onmessage = () => {
        refreshAll();
      };
    } catch {
      // Fallback polling stays active
    }
    return () => ws?.close();
  }, [refreshAll]);

  async function handleRunDemo() {
    setDemoLoading(true);
    try {
      const created = await api.runDemoSample();
      setSelectedVideoId(created.id);
      await refreshAll();
      setActiveTab("monitor");
    } finally {
      setDemoLoading(false);
    }
  }

  function handleInspectVideo(id: number) {
    setSelectedVideoId(id);
    setActiveTab("monitor");
  }

  const tabs: { id: TabId; label: string; icon: typeof LayoutDashboard }[] = [
    { id: "elim", label: "Elimination Panel", icon: Target },
    { id: "overview", label: "Dashboard", icon: LayoutDashboard },
    { id: "videos", label: "Video Manager", icon: Film },
    { id: "monitor", label: "Recognition Monitor", icon: MonitorPlay },
    { id: "statistics", label: "Player Statistics", icon: Trophy },
    { id: "history", label: "Recognition History", icon: History },
  ];

  return (
    <div className="min-h-screen bg-[#0b0f19] text-slate-100">
      <header className="border-b border-slate-800 bg-slate-950/80 backdrop-blur">
        <div className="mx-auto flex max-w-7xl flex-col gap-4 px-6 py-4 md:flex-row md:items-center md:justify-between">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-amber-500/15 border border-amber-500/30 text-amber-400">
              <Crosshair className="h-5 w-5" />
            </div>
            <div>
              <h1 className="text-lg font-bold tracking-tight text-white">
                AI Video Score Recognizer
              </h1>
              <p className="text-xs text-slate-400">
                Esports Broadcast Recognition • BGMI / PUBG MVP
              </p>
            </div>
          </div>

          <nav className="flex flex-wrap gap-1.5">
            {tabs.map((tab) => {
              const Icon = tab.icon;
              const active = activeTab === tab.id;
              return (
                <button
                  key={tab.id}
                  onClick={() => setActiveTab(tab.id)}
                  className={`inline-flex items-center gap-2 rounded-lg px-3.5 py-2 text-xs font-medium transition ${
                    active
                      ? "bg-amber-500 text-slate-950 font-semibold"
                      : "text-slate-300 hover:bg-slate-800/80 hover:text-white"
                  }`}
                >
                  <Icon className="h-3.5 w-3.5" />
                  {tab.label}
                </button>
              );
            })}
          </nav>
        </div>
      </header>

      <main className="mx-auto max-w-7xl px-6 py-8">
        {activeTab === "elim" && <EliminationPanelTab />}
        {activeTab === "overview" && (
          <OverviewTab
            summary={summary}
            videos={videos}
            onRunDemo={handleRunDemo}
            onGoToVideos={() => setActiveTab("videos")}
            onInspectVideo={handleInspectVideo}
            demoLoading={demoLoading}
          />
        )}
        {activeTab === "videos" && (
          <VideoManagerTab
            videos={videos}
            onRefresh={refreshAll}
            onInspectVideo={handleInspectVideo}
          />
        )}
        {activeTab === "monitor" && (
          <RecognitionMonitorTab
            videos={videos}
            selectedVideoId={selectedVideoId}
            onSelectVideo={setSelectedVideoId}
          />
        )}
        {activeTab === "statistics" && (
          <PlayerStatisticsTab videos={videos} onDataChanged={refreshAll} />
        )}
        {activeTab === "history" && <RecognitionHistoryTab />}
      </main>
    </div>
  );
}
