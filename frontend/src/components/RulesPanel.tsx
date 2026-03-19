"use client";

import { useEffect, useState, useCallback } from "react";
import {
  ChevronDown,
  ChevronRight,
  Trash2,
  ArrowRight,
  RefreshCw,
  Loader2,
  AlertCircle,
  BookOpen,
} from "lucide-react";
import { getRules, deleteRule, type MappingRule } from "@/lib/api";

/* ------------------------------------------------------------------ */
/*  Confidence helpers                                                 */
/* ------------------------------------------------------------------ */

function confidenceColor(confidence: number): string {
  if (confidence >= 0.85) return "text-green-700";
  if (confidence >= 0.60) return "text-yellow-700";
  return "text-red-700";
}

/* ------------------------------------------------------------------ */
/*  Rule Card                                                          */
/* ------------------------------------------------------------------ */

function RuleCard({
  rule,
  onDelete,
  deleting,
}: {
  rule: MappingRule;
  onDelete: (fingerprint: string) => void;
  deleting: string | null;
}) {
  const [expanded, setExpanded] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);

  const isDeleting = deleting === rule.schema_fingerprint;
  const truncatedFp =
    rule.schema_fingerprint.length > 12
      ? rule.schema_fingerprint.slice(0, 12) + "..."
      : rule.schema_fingerprint;

  function handleDeleteClick() {
    if (confirmDelete) {
      onDelete(rule.schema_fingerprint);
      setConfirmDelete(false);
    } else {
      setConfirmDelete(true);
    }
  }

  /* Reset confirmation if user clicks away */
  function handleBlurDelete() {
    setTimeout(() => setConfirmDelete(false), 200);
  }

  return (
    <div className="rounded-xl border border-gray-200 bg-white shadow-sm">
      {/* Header */}
      <div className="flex items-center gap-3 p-4">
        {/* Expand toggle */}
        <button
          onClick={() => setExpanded((prev) => !prev)}
          className="flex h-7 w-7 shrink-0 items-center justify-center rounded-md text-gray-400 transition-colors hover:bg-gray-100 hover:text-gray-600"
          aria-label={expanded ? "Collapse" : "Expand"}
        >
          {expanded ? <ChevronDown size={16} /> : <ChevronRight size={16} />}
        </button>

        {/* Info */}
        <button
          onClick={() => setExpanded((prev) => !prev)}
          className="flex min-w-0 flex-1 items-start gap-4 text-left"
        >
          <div className="min-w-0 flex-1">
            <p className="truncate font-mono text-sm font-semibold text-gray-900">
              {truncatedFp}
            </p>
            <div className="mt-1 flex flex-wrap gap-x-4 gap-y-1 text-xs text-gray-500">
              <span>
                Confirmed by:{" "}
                <span className="font-medium text-gray-700">
                  {rule.confirmed_by || "---"}
                </span>
              </span>
              <span>
                Imports:{" "}
                <span className="font-medium text-gray-700">
                  {rule.import_count}
                </span>
              </span>
              <span>
                Mappings:{" "}
                <span className="font-medium text-gray-700">
                  {rule.mappings.length}
                </span>
              </span>
              {rule.confirmed_at && (
                <span>
                  Confirmed at:{" "}
                  <span className="font-medium text-gray-700">
                    {new Date(rule.confirmed_at).toLocaleString()}
                  </span>
                </span>
              )}
            </div>
          </div>
        </button>

        {/* Delete button */}
        <button
          onClick={handleDeleteClick}
          onBlur={handleBlurDelete}
          disabled={isDeleting}
          className={`flex shrink-0 items-center gap-1.5 rounded-lg px-3 py-1.5 text-sm font-medium transition-colors disabled:opacity-50 ${
            confirmDelete
              ? "bg-red-600 text-white hover:bg-red-700"
              : "border border-red-200 text-red-600 hover:bg-red-50"
          }`}
        >
          {isDeleting ? (
            <Loader2 size={14} className="animate-spin" />
          ) : (
            <Trash2 size={14} />
          )}
          {confirmDelete ? "Confirm?" : "Delete"}
        </button>
      </div>

      {/* Expanded: mappings table */}
      {expanded && (
        <div className="border-t border-gray-100 px-4 pb-4 pt-3">
          <p className="mb-2 text-xs font-medium uppercase tracking-wider text-gray-500">
            Column Mappings
          </p>
          <div className="overflow-x-auto rounded-lg border border-gray-200">
            <table className="min-w-full text-sm">
              <thead className="border-b border-gray-200 bg-gray-50 text-left text-xs font-medium uppercase tracking-wider text-gray-500">
                <tr>
                  <th className="px-4 py-2">Source Column</th>
                  <th className="px-4 py-2" />
                  <th className="px-4 py-2">Target Column</th>
                  <th className="px-4 py-2 text-right">Confidence</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-100">
                {rule.mappings.map((m, i) => {
                  const pct = Math.round(m.confidence * 100);
                  return (
                    <tr key={i} className="hover:bg-gray-50">
                      <td className="whitespace-nowrap px-4 py-2 font-mono text-gray-900">
                        {m.source_column}
                      </td>
                      <td className="px-2 py-2 text-gray-400">
                        <ArrowRight size={14} />
                      </td>
                      <td className="whitespace-nowrap px-4 py-2 font-mono text-gray-900">
                        {m.target_column}
                      </td>
                      <td
                        className={`whitespace-nowrap px-4 py-2 text-right font-semibold ${confidenceColor(m.confidence)}`}
                      >
                        {pct}%
                      </td>
                    </tr>
                  );
                })}
                {rule.mappings.length === 0 && (
                  <tr>
                    <td colSpan={4} className="px-4 py-4 text-center text-gray-400">
                      No mappings in this rule.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}

/* ------------------------------------------------------------------ */
/*  Main component                                                     */
/* ------------------------------------------------------------------ */

export default function RulesPanel() {
  const [rules, setRules] = useState<MappingRule[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [deleting, setDeleting] = useState<string | null>(null);

  /* Fetch rules */
  const fetchData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const { rules: list } = await getRules();
      setRules(list);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchData();
  }, [fetchData]);

  /* Handle delete */
  async function handleDelete(fingerprint: string) {
    setDeleting(fingerprint);
    try {
      await deleteRule(fingerprint);
      await fetchData();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setDeleting(null);
    }
  }

  /* ── Render ─────────────────────────────────────────────────────── */

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-lg font-semibold text-gray-900">
            Mapping Rules Cache
          </h2>
          {!loading && !error && (
            <p className="mt-0.5 text-sm text-gray-500">
              {rules.length} {rules.length === 1 ? "rule" : "rules"} cached
            </p>
          )}
        </div>
        <button
          onClick={fetchData}
          disabled={loading}
          className="flex items-center gap-1.5 rounded-lg border border-gray-200 bg-white px-3 py-1.5 text-sm font-medium text-gray-700 shadow-sm transition-colors hover:bg-gray-50 disabled:opacity-50"
        >
          <RefreshCw size={14} className={loading ? "animate-spin" : ""} />
          Refresh
        </button>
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
          Loading rules...
        </div>
      )}

      {/* Empty state */}
      {!loading && !error && rules.length === 0 && (
        <div className="flex flex-col items-center justify-center rounded-xl border border-gray-200 bg-white py-16 text-center">
          <BookOpen size={40} className="mb-3 text-gray-300" />
          <p className="text-sm font-medium text-gray-500">
            No cached rules yet.
          </p>
          <p className="mt-1 text-xs text-gray-400">
            Import a file to generate mapping rules.
          </p>
        </div>
      )}

      {/* Rules list */}
      {!loading && rules.length > 0 && (
        <div className="space-y-3">
          {rules.map((rule) => (
            <RuleCard
              key={rule.schema_fingerprint}
              rule={rule}
              onDelete={handleDelete}
              deleting={deleting}
            />
          ))}
        </div>
      )}
    </div>
  );
}
