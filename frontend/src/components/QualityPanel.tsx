"use client";

import { useEffect, useState, useCallback } from "react";
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
  Cell,
} from "recharts";
import {
  ShieldCheck,
  AlertTriangle,
  XCircle,
  Database,
  ChevronDown,
  ChevronRight,
  Loader2,
} from "lucide-react";
import {
  getQuality,
  getQualityDetail,
  type TableQuality,
} from "@/lib/api";

// ── Helpers ──────────────────────────────────────────────────────────────

const COLORS = {
  green: "#16a34a",
  red: "#dc2626",
  yellow: "#d97706",
} as const;

/** "tbImportLabsData" → "Import Labs Data" */
function cleanTableName(raw: string): string {
  const withoutPrefix = raw.replace(/^tb/, "");
  return withoutPrefix.replace(/([A-Z])/g, " $1").trim();
}

/** Returns a Tailwind text-color class based on completeness */
function completenessColor(pct: number): string {
  if (pct >= 95) return "text-green-600";
  if (pct >= 80) return "text-yellow-600";
  return "text-red-600";
}

function completenessBg(pct: number): string {
  if (pct >= 95) return "bg-green-100";
  if (pct >= 80) return "bg-yellow-100";
  return "bg-red-100";
}

// ── Types ────────────────────────────────────────────────────────────────

interface ColumnDetail {
  column: string;
  errors: Record<string, number>;
}

interface ExpandedDetail {
  loading: boolean;
  error: string | null;
  columns: ColumnDetail[];
}

// ── Custom Tooltip ───────────────────────────────────────────────────────

function ChartTooltip({ active, payload, label }: any) {
  if (!active || !payload?.length) return null;
  return (
    <div className="rounded-lg border border-gray-200 bg-white px-3 py-2 shadow-lg text-sm">
      <p className="font-semibold mb-1">{label}</p>
      {payload.map((entry: any) => (
        <div key={entry.dataKey} className="flex items-center gap-2">
          <span
            className="inline-block h-2.5 w-2.5 rounded-full"
            style={{ backgroundColor: entry.fill || entry.color }}
          />
          <span className="text-gray-600 capitalize">
            {entry.dataKey.replace("_pct", "").replace("_", " ")}:
          </span>
          <span className="font-medium">{entry.value.toFixed(1)}%</span>
        </div>
      ))}
    </div>
  );
}

// ── Main Component ───────────────────────────────────────────────────────

export default function QualityPanel() {
  const [tables, setTables] = useState<TableQuality[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [expanded, setExpanded] = useState<Record<string, ExpandedDetail>>({});

  // Fetch quality overview
  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError(null);
    getQuality()
      .then((data) => {
        if (!cancelled) setTables(data.tables);
      })
      .catch((err) => {
        if (!cancelled) setError(err.message ?? "Failed to load quality data");
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  // Expand / collapse table detail
  const toggleTable = useCallback(
    (tableName: string) => {
      setExpanded((prev) => {
        // Already expanded → collapse
        if (prev[tableName]) {
          const next = { ...prev };
          delete next[tableName];
          return next;
        }
        // Expand → fetch detail
        const next = {
          ...prev,
          [tableName]: { loading: true, error: null, columns: [] },
        };
        getQualityDetail(tableName)
          .then((data) => {
            setExpanded((p) => ({
              ...p,
              [tableName]: { loading: false, error: null, columns: data.columns },
            }));
          })
          .catch((err) => {
            setExpanded((p) => ({
              ...p,
              [tableName]: {
                loading: false,
                error: err.message ?? "Failed to load detail",
                columns: [],
              },
            }));
          });
        return next;
      });
    },
    []
  );

  // ── Derived data ─────────────────────────────────────────────────────

  const totalTables = tables.length;
  const avgCompleteness =
    totalTables > 0
      ? tables.reduce((sum, t) => sum + t.completeness_pct, 0) / totalTables
      : 0;
  const totalErrors = tables.reduce((sum, t) => sum + t.error_rows, 0);
  const totalWarnings = tables.reduce((sum, t) => sum + t.warning_rows, 0);

  // Chart data: percentages per table
  const chartData = tables.map((t) => {
    const total = t.total_rows || 1;
    return {
      name: cleanTableName(t.table_name),
      rawName: t.table_name,
      clean_pct: (t.clean_rows / total) * 100,
      error_pct: (t.error_rows / total) * 100,
      warning_pct: (t.warning_rows / total) * 100,
      completeness_pct: t.completeness_pct,
    };
  });

  // ── Loading state ────────────────────────────────────────────────────

  if (loading) {
    return (
      <div className="flex items-center justify-center gap-3 py-24 text-gray-500">
        <Loader2 className="h-5 w-5 animate-spin" />
        <span>Loading quality data...</span>
      </div>
    );
  }

  // ── Error state ──────────────────────────────────────────────────────

  if (error) {
    return (
      <div className="rounded-xl border border-red-200 bg-red-50 p-6 text-center text-red-700">
        <XCircle className="mx-auto mb-2 h-8 w-8" />
        <p className="font-semibold">Error loading quality data</p>
        <p className="text-sm mt-1">{error}</p>
      </div>
    );
  }

  // ── Empty state ──────────────────────────────────────────────────────

  if (tables.length === 0) {
    return (
      <div className="rounded-xl border border-gray-200 bg-gray-50 p-10 text-center text-gray-500">
        <Database className="mx-auto mb-2 h-8 w-8" />
        <p>No quality data available yet.</p>
      </div>
    );
  }

  // ── Render ───────────────────────────────────────────────────────────

  return (
    <div className="space-y-6">
      {/* ── Summary Bar ─────────────────────────────────────────────────── */}
      <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
        <SummaryCard
          icon={<Database className="h-5 w-5 text-blue-600" />}
          label="Tables"
          value={totalTables}
          bg="bg-blue-50"
        />
        <SummaryCard
          icon={<ShieldCheck className="h-5 w-5 text-green-600" />}
          label="Avg Completeness"
          value={`${avgCompleteness.toFixed(1)}%`}
          bg={completenessBg(avgCompleteness)}
        />
        <SummaryCard
          icon={<XCircle className="h-5 w-5 text-red-600" />}
          label="Total Errors"
          value={totalErrors.toLocaleString()}
          bg="bg-red-50"
        />
        <SummaryCard
          icon={<AlertTriangle className="h-5 w-5 text-yellow-600" />}
          label="Total Warnings"
          value={totalWarnings.toLocaleString()}
          bg="bg-yellow-50"
        />
      </div>

      {/* ── Stacked Horizontal Bar Chart ────────────────────────────────── */}
      <div className="rounded-xl border border-gray-200 bg-white p-5">
        <h3 className="mb-4 text-sm font-semibold text-gray-700 uppercase tracking-wide">
          Row Quality by Table
        </h3>
        <ResponsiveContainer width="100%" height={Math.max(chartData.length * 48, 120)}>
          <BarChart
            data={chartData}
            layout="vertical"
            margin={{ top: 0, right: 40, bottom: 0, left: 0 }}
            barCategoryGap="20%"
          >
            <XAxis
              type="number"
              domain={[0, 100]}
              tickFormatter={(v: number) => `${v}%`}
              tick={{ fontSize: 12, fill: "#6b7280" }}
            />
            <YAxis
              type="category"
              dataKey="name"
              width={160}
              tick={{ fontSize: 13, fill: "#374151" }}
            />
            <Tooltip content={<ChartTooltip />} cursor={{ fill: "rgba(0,0,0,0.04)" }} />
            <Bar dataKey="clean_pct" stackId="quality" name="Clean" fill={COLORS.green} radius={[0, 0, 0, 0]} />
            <Bar dataKey="warning_pct" stackId="quality" name="Warning" fill={COLORS.yellow} />
            <Bar dataKey="error_pct" stackId="quality" name="Error" fill={COLORS.red} radius={[0, 4, 4, 0]} />
          </BarChart>
        </ResponsiveContainer>
      </div>

      {/* ── Clickable Table List ────────────────────────────────────────── */}
      <div className="rounded-xl border border-gray-200 bg-white">
        <h3 className="px-5 pt-5 pb-3 text-sm font-semibold text-gray-700 uppercase tracking-wide">
          Table Details
        </h3>
        <ul className="divide-y divide-gray-100">
          {tables.map((t) => {
            const detail = expanded[t.table_name];
            const isOpen = !!detail;
            return (
              <li key={t.table_name}>
                {/* Table Row Header */}
                <button
                  onClick={() => toggleTable(t.table_name)}
                  className="flex w-full items-center gap-3 px-5 py-3.5 text-left hover:bg-gray-50 transition-colors"
                >
                  {isOpen ? (
                    <ChevronDown className="h-4 w-4 shrink-0 text-gray-400" />
                  ) : (
                    <ChevronRight className="h-4 w-4 shrink-0 text-gray-400" />
                  )}
                  <span className="flex-1 font-medium text-gray-800">
                    {cleanTableName(t.table_name)}
                  </span>

                  {/* Stats chips */}
                  <span className="text-xs text-gray-500">
                    {t.total_rows.toLocaleString()} rows
                  </span>
                  <span
                    className={`rounded-full px-2.5 py-0.5 text-xs font-semibold ${completenessColor(
                      t.completeness_pct
                    )} ${completenessBg(t.completeness_pct)}`}
                  >
                    {t.completeness_pct.toFixed(1)}%
                  </span>
                  {t.error_rows > 0 && (
                    <span className="rounded-full bg-red-100 px-2.5 py-0.5 text-xs font-semibold text-red-700">
                      {t.error_rows.toLocaleString()} errors
                    </span>
                  )}
                  {t.warning_rows > 0 && (
                    <span className="rounded-full bg-yellow-100 px-2.5 py-0.5 text-xs font-semibold text-yellow-700">
                      {t.warning_rows.toLocaleString()} warnings
                    </span>
                  )}
                </button>

                {/* Expanded Detail */}
                {isOpen && (
                  <div className="border-t border-gray-100 bg-gray-50 px-5 py-4">
                    {detail.loading && (
                      <div className="flex items-center gap-2 text-sm text-gray-500">
                        <Loader2 className="h-4 w-4 animate-spin" />
                        Loading column details...
                      </div>
                    )}
                    {detail.error && (
                      <p className="text-sm text-red-600">{detail.error}</p>
                    )}
                    {!detail.loading && !detail.error && detail.columns.length === 0 && (
                      <p className="text-sm text-gray-500">No column-level errors found.</p>
                    )}
                    {!detail.loading && detail.columns.length > 0 && (
                      <div className="space-y-3">
                        {detail.columns.map((col) => {
                          const errorEntries = Object.entries(col.errors);
                          if (errorEntries.length === 0) return null;
                          return (
                            <div key={col.column}>
                              <p className="text-sm font-medium text-gray-700 mb-1.5">
                                {col.column}
                              </p>
                              <div className="flex flex-wrap gap-1.5">
                                {errorEntries.map(([code, count]) => (
                                  <span
                                    key={code}
                                    className="inline-flex items-center gap-1 rounded-md bg-white border border-gray-200 px-2 py-0.5 text-xs"
                                  >
                                    <span className="font-mono text-red-600">{code}</span>
                                    <span className="text-gray-400">x</span>
                                    <span className="font-semibold text-gray-700">{count}</span>
                                  </span>
                                ))}
                              </div>
                            </div>
                          );
                        })}
                      </div>
                    )}
                  </div>
                )}
              </li>
            );
          })}
        </ul>
      </div>
    </div>
  );
}

// ── Summary Card ─────────────────────────────────────────────────────────

function SummaryCard({
  icon,
  label,
  value,
  bg,
}: {
  icon: React.ReactNode;
  label: string;
  value: string | number;
  bg: string;
}) {
  return (
    <div className={`rounded-xl ${bg} p-4 flex items-center gap-3`}>
      <div className="shrink-0">{icon}</div>
      <div>
        <p className="text-xs text-gray-500 uppercase tracking-wide">{label}</p>
        <p className="text-xl font-bold text-gray-900">{value}</p>
      </div>
    </div>
  );
}
