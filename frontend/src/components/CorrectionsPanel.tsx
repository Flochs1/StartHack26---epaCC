"use client";

import { useEffect, useState, useCallback } from "react";
import {
  Check,
  X,
  ArrowRight,
  RefreshCw,
  Loader2,
  AlertCircle,
} from "lucide-react";
import {
  getCorrections,
  approveCorrection,
  rejectCorrection,
  type Correction,
} from "@/lib/api";

/* ------------------------------------------------------------------ */
/*  Status filter tabs                                                 */
/* ------------------------------------------------------------------ */

const STATUS_TABS = [
  { id: "pending", label: "Pending" },
  { id: "approved", label: "Approved" },
  { id: "rejected", label: "Rejected" },
  { id: "all", label: "All" },
] as const;

type StatusFilter = (typeof STATUS_TABS)[number]["id"];

/* ------------------------------------------------------------------ */
/*  Helpers                                                            */
/* ------------------------------------------------------------------ */

function confidenceColor(confidence: number): string {
  if (confidence >= 0.85) return "text-green-700";
  if (confidence >= 0.60) return "text-yellow-700";
  return "text-red-700";
}

function confidenceBarColor(confidence: number): string {
  if (confidence >= 0.85) return "bg-green-500";
  if (confidence >= 0.60) return "bg-yellow-500";
  return "bg-red-500";
}

function confidenceBgColor(confidence: number): string {
  if (confidence >= 0.85) return "bg-green-100";
  if (confidence >= 0.60) return "bg-yellow-100";
  return "bg-red-100";
}

function statusBadge(status: string) {
  const s = status.toLowerCase();
  let cls = "bg-gray-100 text-gray-700";
  if (s === "approved") cls = "bg-green-100 text-green-800";
  else if (s === "rejected") cls = "bg-red-100 text-red-800";
  else if (s === "pending") cls = "bg-yellow-100 text-yellow-800";

  return (
    <span className={`inline-block rounded-full px-2.5 py-0.5 text-xs font-semibold ${cls}`}>
      {status}
    </span>
  );
}

/* ------------------------------------------------------------------ */
/*  Correction Card                                                    */
/* ------------------------------------------------------------------ */

function CorrectionCard({
  correction,
  onAction,
  acting,
}: {
  correction: Correction;
  onAction: (id: number, action: "approve" | "reject") => void;
  acting: number | null;
}) {
  const pct = Math.round(correction.confidence * 100);
  const isPending = correction.status.toLowerCase() === "pending";
  const isActing = acting === correction.id;

  return (
    <div className="rounded-xl border border-gray-200 bg-white p-5 shadow-sm">
      {/* Header: source -> target + status badge */}
      <div className="flex items-start justify-between gap-3">
        <div className="flex items-center gap-2 text-sm font-semibold text-gray-900">
          <span className="rounded bg-blue-50 px-2 py-0.5 font-mono text-blue-800">
            {correction.source_column}
          </span>
          <ArrowRight size={14} className="shrink-0 text-gray-400" />
          <span className="rounded bg-indigo-50 px-2 py-0.5 font-mono text-indigo-800">
            {correction.target_column}
          </span>
        </div>
        {statusBadge(correction.status)}
      </div>

      {/* Target table */}
      <p className="mt-2 text-xs text-gray-500">
        Target table:{" "}
        <span className="font-medium text-gray-700">{correction.target_table}</span>
      </p>

      {/* Confidence */}
      <div className="mt-3">
        <div className="flex items-center justify-between text-xs">
          <span className="font-medium text-gray-600">Confidence</span>
          <span className={`font-bold ${confidenceColor(correction.confidence)}`}>
            {pct}%
          </span>
        </div>
        <div className="mt-1 h-2 w-full overflow-hidden rounded-full bg-gray-100">
          <div
            className={`h-full rounded-full transition-all ${confidenceBarColor(correction.confidence)}`}
            style={{ width: `${pct}%` }}
          />
        </div>
      </div>

      {/* Rationale */}
      <div className="mt-3">
        <p className="text-xs font-medium text-gray-500">Rationale</p>
        <p className="mt-0.5 text-sm leading-relaxed text-gray-700">
          {correction.rationale}
        </p>
      </div>

      {/* Meta row */}
      <div className="mt-3 flex flex-wrap gap-x-4 gap-y-1 text-xs text-gray-500">
        <span>
          Sample:{" "}
          <span className="font-mono font-medium text-gray-700">
            {correction.sample_format}
          </span>
        </span>
        <span>
          Rows held:{" "}
          <span className="font-medium text-gray-700">
            {correction.rows_held.toLocaleString()}
          </span>
        </span>
        <span>
          Job:{" "}
          <span className="font-mono font-medium text-gray-700">
            {correction.job_id.slice(0, 8)}...
          </span>
        </span>
        <span>
          Created:{" "}
          <span className="font-medium text-gray-700">
            {new Date(correction.created_at).toLocaleString()}
          </span>
        </span>
      </div>

      {/* Action buttons */}
      {isPending && (
        <div className="mt-4 flex items-center gap-2 border-t border-gray-100 pt-3">
          <button
            onClick={() => onAction(correction.id, "approve")}
            disabled={isActing}
            className="flex items-center gap-1.5 rounded-lg bg-green-600 px-3.5 py-1.5 text-sm font-semibold text-white shadow-sm transition-colors hover:bg-green-700 disabled:opacity-50"
          >
            {isActing ? (
              <Loader2 size={14} className="animate-spin" />
            ) : (
              <Check size={14} />
            )}
            Approve
          </button>
          <button
            onClick={() => onAction(correction.id, "reject")}
            disabled={isActing}
            className="flex items-center gap-1.5 rounded-lg bg-red-600 px-3.5 py-1.5 text-sm font-semibold text-white shadow-sm transition-colors hover:bg-red-700 disabled:opacity-50"
          >
            {isActing ? (
              <Loader2 size={14} className="animate-spin" />
            ) : (
              <X size={14} />
            )}
            Reject
          </button>
        </div>
      )}
    </div>
  );
}

/* ------------------------------------------------------------------ */
/*  Main component                                                     */
/* ------------------------------------------------------------------ */

export default function CorrectionsPanel() {
  const [corrections, setCorrections] = useState<Correction[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [activeTab, setActiveTab] = useState<StatusFilter>("pending");
  const [acting, setActing] = useState<number | null>(null);

  /* Fetch corrections for active tab */
  const fetchData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const { corrections: list } = await getCorrections(activeTab);
      setCorrections(list);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setLoading(false);
    }
  }, [activeTab]);

  useEffect(() => {
    fetchData();
  }, [fetchData]);

  /* Handle approve / reject */
  async function handleAction(id: number, action: "approve" | "reject") {
    setActing(id);
    try {
      if (action === "approve") {
        await approveCorrection(id);
      } else {
        await rejectCorrection(id);
      }
      await fetchData();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setActing(null);
    }
  }

  /* ── Render ─────────────────────────────────────────────────────── */

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between">
        <h2 className="text-lg font-semibold text-gray-900">
          Correction Queue
        </h2>
        <button
          onClick={fetchData}
          disabled={loading}
          className="flex items-center gap-1.5 rounded-lg border border-gray-200 bg-white px-3 py-1.5 text-sm font-medium text-gray-700 shadow-sm transition-colors hover:bg-gray-50 disabled:opacity-50"
        >
          <RefreshCw size={14} className={loading ? "animate-spin" : ""} />
          Refresh
        </button>
      </div>

      {/* Status tabs */}
      <div className="flex gap-1 rounded-lg border border-gray-200 bg-gray-50 p-1">
        {STATUS_TABS.map((tab) => {
          const isActive = activeTab === tab.id;
          return (
            <button
              key={tab.id}
              onClick={() => setActiveTab(tab.id)}
              className={`rounded-md px-4 py-1.5 text-sm font-medium transition-colors ${
                isActive
                  ? "bg-white text-gray-900 shadow-sm"
                  : "text-gray-500 hover:text-gray-700"
              }`}
            >
              {tab.label}
            </button>
          );
        })}
      </div>

      {/* Error banner */}
      {error && (
        <div className="flex items-center gap-2 rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-700">
          <AlertCircle size={16} className="shrink-0" />
          {error}
        </div>
      )}

      {/* Loading */}
      {loading && (
        <div className="flex items-center justify-center py-24 text-gray-500">
          <Loader2 className="mr-2 h-5 w-5 animate-spin" />
          Loading corrections...
        </div>
      )}

      {/* Empty state */}
      {!loading && !error && corrections.length === 0 && (
        <div className="flex flex-col items-center justify-center rounded-xl border border-gray-200 bg-white py-16 text-center">
          <Check size={40} className="mb-3 text-gray-300" />
          <p className="text-sm font-medium text-gray-500">
            No {activeTab === "all" ? "" : activeTab} corrections found.
          </p>
          <p className="mt-1 text-xs text-gray-400">
            Corrections appear when the mapping engine detects column mismatches during import.
          </p>
        </div>
      )}

      {/* Card grid */}
      {!loading && corrections.length > 0 && (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
          {corrections.map((c) => (
            <CorrectionCard
              key={c.id}
              correction={c}
              onAction={handleAction}
              acting={acting}
            />
          ))}
        </div>
      )}
    </div>
  );
}
