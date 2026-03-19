"use client";

import { useEffect, useState } from "react";
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
  PieChart,
  Pie,
  Cell,
  Legend,
} from "recharts";
import { Loader2 } from "lucide-react";
import { getDashboardSources } from "@/lib/api";

/* ------------------------------------------------------------------ */
/*  Constants                                                         */
/* ------------------------------------------------------------------ */
const COLORS = [
  "#2563eb",
  "#16a34a",
  "#d97706",
  "#dc2626",
  "#8b5cf6",
  "#06b6d4",
  "#ec4899",
  "#f97316",
];

/* ------------------------------------------------------------------ */
/*  Types                                                             */
/* ------------------------------------------------------------------ */
interface ByFormat {
  detected_format: string;
  cnt: number;
  total_loaded: number;
  total_rejected: number;
}

interface ByTable {
  target_table: string;
  cnt: number;
  total_loaded: number;
}

interface SourcesData {
  by_format: ByFormat[];
  by_table: ByTable[];
}

/* ------------------------------------------------------------------ */
/*  Helpers                                                           */
/* ------------------------------------------------------------------ */
function cleanFormat(raw: string): string {
  return raw.replace(/^FORMAT_/i, "");
}

function cleanTable(raw: string): string {
  return raw.replace(/^tb_?/i, "");
}

/* ------------------------------------------------------------------ */
/*  Custom pie-chart label                                            */
/* ------------------------------------------------------------------ */
// eslint-disable-next-line @typescript-eslint/no-explicit-any
function renderPieLabel(props: any) {
  const { name, percent } = props;
  return `${name ?? ""} (${((percent ?? 0) * 100).toFixed(0)}%)`;
}

/* ------------------------------------------------------------------ */
/*  Main component                                                    */
/* ------------------------------------------------------------------ */
export default function SourcesPanel() {
  const [data, setData] = useState<SourcesData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    getDashboardSources()
      .then((d) => {
        if (!cancelled) setData(d);
      })
      .catch((err) => {
        if (!cancelled) setError(err instanceof Error ? err.message : String(err));
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  /* Loading -------------------------------------------------------- */
  if (loading) {
    return (
      <div className="flex items-center justify-center py-24 text-gray-500">
        <Loader2 className="mr-2 h-5 w-5 animate-spin" />
        Loading sources data...
      </div>
    );
  }

  /* Error ---------------------------------------------------------- */
  if (error || !data) {
    return (
      <div className="rounded-xl border border-red-200 bg-red-50 p-6 text-red-700">
        <h3 className="font-semibold">Failed to load sources</h3>
        <p className="mt-1 text-sm">{error ?? "Unknown error"}</p>
      </div>
    );
  }

  /* Derived data --------------------------------------------------- */
  const pieData = data.by_format.map((f) => ({
    name: cleanFormat(f.detected_format),
    value: f.cnt,
  }));

  const barData = data.by_table.map((t) => ({
    name: cleanTable(t.target_table),
    loaded: t.total_loaded,
  }));

  /* Render --------------------------------------------------------- */
  return (
    <div className="space-y-10">
      {/* ── By Format ─────────────────────────────────────────────── */}
      <section>
        <h2 className="mb-4 text-lg font-semibold text-gray-900">
          By Format
        </h2>

        <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
          {/* Pie chart */}
          <div className="rounded-xl border border-gray-200 bg-white p-4 shadow-sm">
            {pieData.length > 0 ? (
              <ResponsiveContainer width="100%" height={320}>
                <PieChart>
                  <Pie
                    data={pieData}
                    dataKey="value"
                    nameKey="name"
                    cx="50%"
                    cy="50%"
                    outerRadius={110}
                    label={renderPieLabel}
                  >
                    {pieData.map((_, idx) => (
                      <Cell
                        key={`cell-${idx}`}
                        fill={COLORS[idx % COLORS.length]}
                      />
                    ))}
                  </Pie>
                  <Tooltip />
                  <Legend />
                </PieChart>
              </ResponsiveContainer>
            ) : (
              <p className="py-16 text-center text-gray-400">
                No format data available
              </p>
            )}
          </div>

          {/* Table */}
          <div className="overflow-x-auto rounded-xl border border-gray-200 bg-white shadow-sm">
            <table className="min-w-full text-sm">
              <thead className="border-b border-gray-200 bg-gray-50 text-left text-xs font-medium uppercase tracking-wider text-gray-500">
                <tr>
                  <th className="px-4 py-3">Format</th>
                  <th className="px-4 py-3 text-right">Count</th>
                  <th className="px-4 py-3 text-right">Total Loaded</th>
                  <th className="px-4 py-3 text-right">Total Rejected</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-100">
                {data.by_format.map((f) => (
                  <tr key={f.detected_format} className="hover:bg-gray-50">
                    <td className="px-4 py-3 font-medium text-gray-900">
                      {cleanFormat(f.detected_format)}
                    </td>
                    <td className="px-4 py-3 text-right tabular-nums text-gray-700">
                      {f.cnt.toLocaleString()}
                    </td>
                    <td className="px-4 py-3 text-right tabular-nums text-gray-700">
                      {f.total_loaded.toLocaleString()}
                    </td>
                    <td className="px-4 py-3 text-right tabular-nums text-red-600">
                      {f.total_rejected.toLocaleString()}
                    </td>
                  </tr>
                ))}
                {data.by_format.length === 0 && (
                  <tr>
                    <td
                      colSpan={4}
                      className="px-4 py-6 text-center text-gray-400"
                    >
                      No format data
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </div>
      </section>

      {/* ── By Target Table ───────────────────────────────────────── */}
      <section>
        <h2 className="mb-4 text-lg font-semibold text-gray-900">
          By Target Table
        </h2>

        <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
          {/* Bar chart */}
          <div className="rounded-xl border border-gray-200 bg-white p-4 shadow-sm">
            {barData.length > 0 ? (
              <ResponsiveContainer width="100%" height={320}>
                <BarChart
                  data={barData}
                  margin={{ top: 8, right: 16, left: 0, bottom: 0 }}
                >
                  <XAxis
                    dataKey="name"
                    tick={{ fontSize: 12 }}
                    tickLine={false}
                    axisLine={false}
                  />
                  <YAxis
                    tick={{ fontSize: 12 }}
                    tickLine={false}
                    axisLine={false}
                    tickFormatter={(v: number) => v.toLocaleString()}
                  />
                  <Tooltip
                    formatter={(value) => [
                      Number(value).toLocaleString(),
                      "Rows Loaded",
                    ]}
                  />
                  <Bar dataKey="loaded" radius={[6, 6, 0, 0]}>
                    {barData.map((_, idx) => (
                      <Cell
                        key={`bar-${idx}`}
                        fill={COLORS[idx % COLORS.length]}
                      />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            ) : (
              <p className="py-16 text-center text-gray-400">
                No table data available
              </p>
            )}
          </div>

          {/* Table */}
          <div className="overflow-x-auto rounded-xl border border-gray-200 bg-white shadow-sm">
            <table className="min-w-full text-sm">
              <thead className="border-b border-gray-200 bg-gray-50 text-left text-xs font-medium uppercase tracking-wider text-gray-500">
                <tr>
                  <th className="px-4 py-3">Target Table</th>
                  <th className="px-4 py-3 text-right">Count</th>
                  <th className="px-4 py-3 text-right">Total Loaded</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-100">
                {data.by_table.map((t) => (
                  <tr key={t.target_table} className="hover:bg-gray-50">
                    <td className="px-4 py-3 font-medium text-gray-900">
                      {cleanTable(t.target_table)}
                    </td>
                    <td className="px-4 py-3 text-right tabular-nums text-gray-700">
                      {t.cnt.toLocaleString()}
                    </td>
                    <td className="px-4 py-3 text-right tabular-nums text-gray-700">
                      {t.total_loaded.toLocaleString()}
                    </td>
                  </tr>
                ))}
                {data.by_table.length === 0 && (
                  <tr>
                    <td
                      colSpan={3}
                      className="px-4 py-6 text-center text-gray-400"
                    >
                      No table data
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </div>
      </section>
    </div>
  );
}
