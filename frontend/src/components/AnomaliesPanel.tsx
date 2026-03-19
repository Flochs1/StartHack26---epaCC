"use client";

import { useCallback, useEffect, useState } from "react";
import {
  AlertTriangle,
  CheckCircle,
  Filter,
  ChevronLeft,
  ChevronRight,
} from "lucide-react";
import { type Anomaly, getAnomalies, resolveAnomaly } from "@/lib/api";

const PAGE_SIZE = 20;

const SEVERITY_OPTIONS = ["all", "critical", "high", "medium", "low"] as const;
const RESOLVED_OPTIONS = ["all", "unresolved", "resolved"] as const;

const severityBadge: Record<string, string> = {
  critical: "bg-red-100 text-red-800 border-red-300",
  high: "bg-orange-100 text-orange-800 border-orange-300",
  medium: "bg-yellow-100 text-yellow-800 border-yellow-300",
  low: "bg-blue-100 text-blue-800 border-blue-300",
};

export default function AnomaliesPanel() {
  // ── Filters ──────────────────────────────────────────────────────────
  const [severity, setSeverity] = useState<string>("all");
  const [errorCode, setErrorCode] = useState("");
  const [tableName, setTableName] = useState("");
  const [resolvedFilter, setResolvedFilter] = useState<string>("all");

  // ── Data ─────────────────────────────────────────────────────────────
  const [anomalies, setAnomalies] = useState<Anomaly[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(0);
  const [loading, setLoading] = useState(true);
  const [resolvingId, setResolvingId] = useState<number | null>(null);

  // ── Fetch ────────────────────────────────────────────────────────────
  const fetchData = useCallback(async () => {
    setLoading(true);
    try {
      const params: Record<string, string> = {
        limit: String(PAGE_SIZE),
        offset: String(page * PAGE_SIZE),
      };
      if (severity !== "all") params.severity = severity;
      if (errorCode.trim()) params.error_code = errorCode.trim();
      if (tableName.trim()) params.target_table = tableName.trim();
      if (resolvedFilter === "resolved") params.resolved = "1";
      else if (resolvedFilter === "unresolved") params.resolved = "0";

      const data = await getAnomalies(params);
      setAnomalies(data.anomalies);
      setTotal(data.total);
    } catch (err) {
      console.error("Failed to fetch anomalies", err);
      setAnomalies([]);
      setTotal(0);
    } finally {
      setLoading(false);
    }
  }, [severity, errorCode, tableName, resolvedFilter, page]);

  useEffect(() => {
    fetchData();
  }, [fetchData]);

  // Reset to first page when filters change
  useEffect(() => {
    setPage(0);
  }, [severity, errorCode, tableName, resolvedFilter]);

  // ── Resolve handler ──────────────────────────────────────────────────
  const handleResolve = async (id: number) => {
    setResolvingId(id);
    try {
      await resolveAnomaly(id);
      await fetchData();
    } catch (err) {
      console.error("Failed to resolve anomaly", err);
    } finally {
      setResolvingId(null);
    }
  };

  // ── Pagination ───────────────────────────────────────────────────────
  const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE));

  const pageNumbers = (() => {
    const pages: number[] = [];
    const start = Math.max(0, page - 2);
    const end = Math.min(totalPages - 1, page + 2);
    for (let i = start; i <= end; i++) pages.push(i);
    return pages;
  })();

  // ── Render ───────────────────────────────────────────────────────────
  return (
    <div className="rounded-xl border border-gray-200 bg-white shadow-sm">
      {/* Header */}
      <div className="flex items-center justify-between border-b border-gray-200 px-6 py-4">
        <div className="flex items-center gap-3">
          <AlertTriangle className="h-5 w-5 text-amber-500" />
          <h2 className="text-lg font-semibold text-gray-900">Anomalies</h2>
          <span className="inline-flex items-center rounded-full bg-gray-100 px-2.5 py-0.5 text-xs font-medium text-gray-700">
            {total}
          </span>
        </div>
      </div>

      {/* Filter bar */}
      <div className="border-b border-gray-100 bg-gray-50/60 px-6 py-3">
        <div className="flex flex-wrap items-center gap-3">
          <Filter className="h-4 w-4 text-gray-400" />

          {/* Severity */}
          <select
            value={severity}
            onChange={(e) => setSeverity(e.target.value)}
            className="rounded-md border border-gray-300 bg-white px-3 py-1.5 text-sm text-gray-700 shadow-sm focus:border-blue-400 focus:outline-none focus:ring-1 focus:ring-blue-400"
          >
            {SEVERITY_OPTIONS.map((s) => (
              <option key={s} value={s}>
                {s === "all" ? "All Severities" : s.charAt(0).toUpperCase() + s.slice(1)}
              </option>
            ))}
          </select>

          {/* Error code */}
          <input
            type="text"
            placeholder="Error code..."
            value={errorCode}
            onChange={(e) => setErrorCode(e.target.value)}
            className="rounded-md border border-gray-300 bg-white px-3 py-1.5 text-sm text-gray-700 shadow-sm placeholder:text-gray-400 focus:border-blue-400 focus:outline-none focus:ring-1 focus:ring-blue-400"
          />

          {/* Table name */}
          <input
            type="text"
            placeholder="Table name..."
            value={tableName}
            onChange={(e) => setTableName(e.target.value)}
            className="rounded-md border border-gray-300 bg-white px-3 py-1.5 text-sm text-gray-700 shadow-sm placeholder:text-gray-400 focus:border-blue-400 focus:outline-none focus:ring-1 focus:ring-blue-400"
          />

          {/* Resolved toggle */}
          <select
            value={resolvedFilter}
            onChange={(e) => setResolvedFilter(e.target.value)}
            className="rounded-md border border-gray-300 bg-white px-3 py-1.5 text-sm text-gray-700 shadow-sm focus:border-blue-400 focus:outline-none focus:ring-1 focus:ring-blue-400"
          >
            {RESOLVED_OPTIONS.map((r) => (
              <option key={r} value={r}>
                {r === "all" ? "All Status" : r.charAt(0).toUpperCase() + r.slice(1)}
              </option>
            ))}
          </select>
        </div>
      </div>

      {/* Table */}
      <div className="overflow-x-auto">
        {loading ? (
          <div className="flex items-center justify-center py-20">
            <div className="h-6 w-6 animate-spin rounded-full border-2 border-gray-300 border-t-blue-500" />
            <span className="ml-3 text-sm text-gray-500">Loading anomalies...</span>
          </div>
        ) : anomalies.length === 0 ? (
          <div className="flex flex-col items-center justify-center py-20 text-gray-400">
            <CheckCircle className="mb-3 h-10 w-10" />
            <p className="text-sm font-medium text-gray-500">No anomalies found</p>
            <p className="mt-1 text-xs text-gray-400">
              Try adjusting your filters or check back later.
            </p>
          </div>
        ) : (
          <table className="w-full text-left text-sm">
            <thead>
              <tr className="border-b border-gray-200 bg-gray-50 text-xs font-medium uppercase tracking-wider text-gray-500">
                <th className="px-4 py-3">ID</th>
                <th className="px-4 py-3">Severity</th>
                <th className="px-4 py-3">Error Code</th>
                <th className="px-4 py-3">Table</th>
                <th className="px-4 py-3">Column</th>
                <th className="px-4 py-3">Row</th>
                <th className="px-4 py-3">Current Value</th>
                <th className="px-4 py-3">Suggested Fix</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-100">
              {anomalies.map((a) => {
                const sev = a.severity?.toLowerCase() ?? "low";
                return (
                  <tr
                    key={a.id}
                    className="transition-colors hover:bg-gray-50/70"
                  >
                    <td className="whitespace-nowrap px-4 py-3 font-mono text-xs text-gray-500">
                      {a.id}
                    </td>
                    <td className="px-4 py-3">
                      <span
                        className={`inline-flex rounded-full border px-2 py-0.5 text-xs font-medium capitalize ${
                          severityBadge[sev] ?? severityBadge.low
                        }`}
                      >
                        {sev}
                      </span>
                    </td>
                    <td className="whitespace-nowrap px-4 py-3 font-mono text-xs text-gray-700">
                      {a.error_code}
                    </td>
                    <td className="whitespace-nowrap px-4 py-3 text-gray-700">
                      {a.target_table}
                    </td>
                    <td className="whitespace-nowrap px-4 py-3 text-gray-700">
                      {a.target_column}
                    </td>
                    <td className="whitespace-nowrap px-4 py-3 font-mono text-xs text-gray-500">
                      {a.row_index}
                    </td>
                    <td className="max-w-[160px] truncate px-4 py-3 text-gray-600" title={a.current_value ?? ""}>
                      {a.current_value ?? <span className="italic text-gray-300">null</span>}
                    </td>
                    <td className="max-w-[160px] truncate px-4 py-3 text-gray-600" title={a.suggested_fix ?? ""}>
                      {a.suggested_fix ?? <span className="italic text-gray-300">--</span>}
                    </td>
                    <td className="px-4 py-3">
                      {a.resolved ? (
                        <span className="inline-flex items-center gap-1 text-xs font-medium text-green-600">
                          <CheckCircle className="h-3.5 w-3.5" />
                          Resolved
                        </span>
                      ) : (
                        <span className="inline-flex items-center gap-1 text-xs font-medium text-amber-600">
                          <AlertTriangle className="h-3.5 w-3.5" />
                          Unresolved
                        </span>
                      )}
                    </td>
                    <td className="px-4 py-3">
                      {!a.resolved && (
                        <button
                          onClick={() => handleResolve(a.id)}
                          disabled={resolvingId === a.id}
                          className="inline-flex items-center gap-1 rounded-md bg-blue-600 px-2.5 py-1 text-xs font-medium text-white shadow-sm transition-colors hover:bg-blue-700 disabled:cursor-not-allowed disabled:opacity-50"
                        >
                          {resolvingId === a.id ? (
                            <>
                              <div className="h-3 w-3 animate-spin rounded-full border border-white/30 border-t-white" />
                              Resolving...
                            </>
                          ) : (
                            <>
                              <CheckCircle className="h-3 w-3" />
                              Resolve
                            </>
                          )}
                        </button>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        )}
      </div>

      {/* Pagination */}
      {!loading && anomalies.length > 0 && (
        <div className="flex items-center justify-between border-t border-gray-200 px-6 py-3">
          <p className="text-xs text-gray-500">
            Showing {page * PAGE_SIZE + 1}--{Math.min((page + 1) * PAGE_SIZE, total)} of {total}
          </p>

          <div className="flex items-center gap-1">
            <button
              onClick={() => setPage((p) => Math.max(0, p - 1))}
              disabled={page === 0}
              className="inline-flex items-center rounded-md p-1.5 text-gray-500 transition-colors hover:bg-gray-100 disabled:cursor-not-allowed disabled:opacity-30"
              aria-label="Previous page"
            >
              <ChevronLeft className="h-4 w-4" />
            </button>

            {pageNumbers.map((pn) => (
              <button
                key={pn}
                onClick={() => setPage(pn)}
                className={`min-w-[28px] rounded-md px-2 py-1 text-xs font-medium transition-colors ${
                  pn === page
                    ? "bg-blue-600 text-white"
                    : "text-gray-600 hover:bg-gray-100"
                }`}
              >
                {pn + 1}
              </button>
            ))}

            <button
              onClick={() => setPage((p) => Math.min(totalPages - 1, p + 1))}
              disabled={page >= totalPages - 1}
              className="inline-flex items-center rounded-md p-1.5 text-gray-500 transition-colors hover:bg-gray-100 disabled:cursor-not-allowed disabled:opacity-30"
              aria-label="Next page"
            >
              <ChevronRight className="h-4 w-4" />
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
