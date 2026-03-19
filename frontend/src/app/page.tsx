"use client";

import { useState, useEffect, Suspense } from "react";
import {
  Activity,
  Upload,
  Database,
  Shield,
  AlertTriangle,
  CheckCircle,
  Settings,
} from "lucide-react";
import { getHealth } from "@/lib/api";
import UploadModal from "@/components/UploadModal";
import OverviewPanel from "@/components/OverviewPanel";
import SourcesPanel from "@/components/SourcesPanel";
import QualityPanel from "@/components/QualityPanel";
import AnomaliesPanel from "@/components/AnomaliesPanel";
import CorrectionsPanel from "@/components/CorrectionsPanel";
import RulesPanel from "@/components/RulesPanel";

/* ─── Tab definitions ─────────────────────────────────────────────────── */

const tabs = [
  { id: "overview", label: "Overview", icon: Activity },
  { id: "sources", label: "Sources", icon: Database },
  { id: "quality", label: "Quality", icon: Shield },
  { id: "anomalies", label: "Anomalies", icon: AlertTriangle },
  { id: "corrections", label: "Corrections", icon: CheckCircle },
  { id: "rules", label: "Rules", icon: Settings },
] as const;

type TabId = (typeof tabs)[number]["id"];

/* ─── Health status type ──────────────────────────────────────────────── */

interface HealthStatus {
  status: string;
  database: string;
  llm_provider: string;
  version: string;
}

/* ─── Panel renderer ──────────────────────────────────────────────────── */

function ActivePanel({ tabId }: { tabId: TabId }) {
  switch (tabId) {
    case "overview":
      return <OverviewPanel />;
    case "sources":
      return <SourcesPanel />;
    case "quality":
      return <QualityPanel />;
    case "anomalies":
      return <AnomaliesPanel />;
    case "corrections":
      return <CorrectionsPanel />;
    case "rules":
      return <RulesPanel />;
  }
}

/* ─── Main dashboard page ─────────────────────────────────────────────── */

export default function DashboardPage() {
  const [activeTab, setActiveTab] = useState<TabId>("overview");
  const [health, setHealth] = useState<HealthStatus | null>(null);
  const [healthError, setHealthError] = useState(false);
  const [uploadOpen, setUploadOpen] = useState(false);

  /* Poll health every 30 s */
  useEffect(() => {
    let cancelled = false;

    async function poll() {
      try {
        const data = await getHealth();
        if (!cancelled) {
          setHealth(data);
          setHealthError(false);
        }
      } catch {
        if (!cancelled) setHealthError(true);
      }
    }

    poll(); // initial fetch
    const id = setInterval(poll, 30_000);
    return () => {
      cancelled = true;
      clearInterval(id);
    };
  }, []);

  /* Determine health dot colour */
  const healthColor = healthError
    ? "bg-danger"
    : health?.status === "healthy"
      ? "bg-success"
      : "bg-warning";

  const healthLabel = healthError
    ? "Unreachable"
    : health?.status === "healthy"
      ? "Healthy"
      : health?.status ?? "Connecting...";

  return (
    <div className="flex flex-col min-h-screen bg-background">
      {/* ── Header ─────────────────────────────────────────────────────── */}
      <header className="sticky top-0 z-30 flex items-center justify-between border-b border-card-border bg-card px-6 py-3 shadow-sm">
        {/* Logo / Title */}
        <div className="flex items-center gap-3">
          <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-primary text-white">
            <Activity size={20} />
          </div>
          <div>
            <h1 className="text-lg font-bold leading-tight tracking-tight text-foreground">
              epaCC
            </h1>
            <p className="text-xs text-muted">
              Smart Health Data Mapping
            </p>
          </div>
        </div>

        {/* Right side: health + upload */}
        <div className="flex items-center gap-4">
          {/* Health indicator */}
          <div className="flex items-center gap-2 rounded-full border border-card-border bg-muted-bg px-3 py-1.5 text-xs font-medium text-muted">
            <span
              className={`inline-block h-2 w-2 rounded-full ${healthColor}`}
            />
            {healthLabel}
            {health?.version && (
              <span className="ml-1 opacity-60">v{health.version}</span>
            )}
          </div>

          {/* Upload button */}
          <button
            onClick={() => setUploadOpen(true)}
            className="flex items-center gap-2 rounded-lg bg-primary px-4 py-2 text-sm font-semibold text-white shadow-sm transition-colors hover:bg-primary/90 active:bg-primary/80"
          >
            <Upload size={16} />
            Upload File
          </button>
        </div>
      </header>

      {/* ── Tab navigation ─────────────────────────────────────────────── */}
      <nav className="border-b border-card-border bg-card px-6">
        <div className="flex gap-1 overflow-x-auto">
          {tabs.map((tab) => {
            const Icon = tab.icon;
            const isActive = activeTab === tab.id;
            return (
              <button
                key={tab.id}
                onClick={() => setActiveTab(tab.id)}
                className={`relative flex items-center gap-2 whitespace-nowrap px-4 py-3 text-sm font-medium transition-colors ${
                  isActive
                    ? "text-primary"
                    : "text-muted hover:text-foreground"
                }`}
              >
                <Icon size={16} />
                {tab.label}
                {/* Active underline */}
                {isActive && (
                  <span className="absolute inset-x-0 bottom-0 h-0.5 rounded-full bg-primary" />
                )}
              </button>
            );
          })}
        </div>
      </nav>

      {/* ── Panel content ──────────────────────────────────────────────── */}
      <main className="flex-1 p-6">
        <Suspense
          fallback={
            <div className="flex items-center justify-center py-24 text-muted">
              Loading...
            </div>
          }
        >
          <ActivePanel tabId={activeTab} />
        </Suspense>
      </main>

      {/* ── Upload modal ───────────────────────────────────────────────── */}
      {uploadOpen && <UploadModal onClose={() => setUploadOpen(false)} />}
    </div>
  );
}
