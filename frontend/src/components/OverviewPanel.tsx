"use client";

import { useEffect, useState } from "react";
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
} from "recharts";
import {
  FileUp,
  CheckCircle2,
  AlertTriangle,
  XCircle,
  Loader2,
} from "lucide-react";
import {
  getDashboardOverview,
  type DashboardOverview,
} from "@/lib/api";

/* ------------------------------------------------------------------ */
/*  KPI Card                                                          */
/* ------------------------------------------------------------------ */
function KpiCard({
  icon,
  label,
  value,
  color,
}: {
  icon: React.ReactNode;
  label: string;
  value: number;
  color: string;
}) {
  const bg: Record<string, string> = {
    blue: "bg-blue-50 text-blue-700 border-blue-200",
    green: "bg-green-50 text-green-700 border-green-200",
    yellow: "bg-yellow-50 text-yellow-700 border-yellow-200",
    red: "bg-red-50 text-red-700 border-red-200",
  };

  const iconBg: Record<string, string> = {
    blue: "bg-blue-100 text-blue-600",
    green: "bg-green-100 text-green-600",
    yellow: "bg-yellow-100 text-yellow-600",
    red: "bg-red-100 text-red-600",
  };

  return (
    <div
      className={`rounded-xl border p-5 shadow-sm ${bg[color] ?? "bg-gray-50 text-gray-700 border-gray-200"}`}
    >
      <div className="flex items-center gap-3">
        <div
          className={`flex h-10 w-10 items-center justify-center rounded-lg ${iconBg[color] ?? "bg-gray-100 text-gray-600"}`}
        >
          {icon}
        </div>
        <div>
          <p className="text-2xl font-bold leading-none">{value}</p>
          <p className="mt-1 text-sm font-medium opacity-80">{label}</p>
        </div>
      </div>
    </div>
  );
}

/* ------------------------------------------------------------------ */
/*  Status badge                                                      */
/* ------------------------------------------------------------------ */
function StatusBadge({ status }: { status: string }) {
  const s = status.toLowerCase();
  let cls = "bg-gray-100 text-gray-700";
  if (s === "completed") cls = "bg-green-100 text-green-800";
  else if (s === "failed") cls = "bg-red-100 text-red-800";
  else if (s === "pending" || s === "queued") cls = "bg-yellow-100 text-yellow-800";
  else if (s === "processing") cls = "bg-blue-100 text-blue-800";

  return (
    <span className={`inline-block rounded-full px-2.5 py-0.5 text-xs font-semibold ${cls}`}>
      {status}
    </span>
  );
}

/* ------------------------------------------------------------------ */
/*  Main component                                                    */
/* ------------------------------------------------------------------ */
export default function OverviewPanel() {
  const [data, setData] = useState<DashboardOverview | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    getDashboardOverview()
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
        Loading dashboard...
      </div>
    );
  }

  /* Error ---------------------------------------------------------- */
  if (error || !data) {
    return (
      <div className="rounded-xl border border-red-200 bg-red-50 p-6 text-red-700">
        <h3 className="font-semibold">Failed to load dashboard</h3>
        <p className="mt-1 text-sm">{error ?? "Unknown error"}</p>
      </div>
    );
  }

  /* Chart data ----------------------------------------------------- */
  const chartData = Object.entries(data.table_row_counts).map(([key, value]) => ({
    name: key.replace(/^tb_?/i, ""),
    rows: value,
  }));

  const recentImports = data.recent_imports.slice(0, 10);

  /* Render --------------------------------------------------------- */
  return (
    <div className="space-y-8">
      {/* KPI cards */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <KpiCard
          icon={<FileUp className="h-5 w-5" />}
          label="Total Imports"
          value={data.total_imports}
          color="blue"
        />
        <KpiCard
          icon={<CheckCircle2 className="h-5 w-5" />}
          label="Successful"
          value={data.successful_imports}
          color="green"
        />
        <KpiCard
          icon={<AlertTriangle className="h-5 w-5" />}
          label="Pending Corrections"
          value={data.pending_corrections}
          color="yellow"
        />
        <KpiCard
          icon={<XCircle className="h-5 w-5" />}
          label="Unresolved Errors"
          value={data.unresolved_errors}
          color="red"
        />
      </div>

      {/* Recent imports table */}
      <section>
        <h2 className="mb-3 text-lg font-semibold text-gray-900">
          Recent Imports
        </h2>
        <div className="overflow-x-auto rounded-xl border border-gray-200 bg-white shadow-sm">
          <table className="min-w-full text-sm">
            <thead className="border-b border-gray-200 bg-gray-50 text-left text-xs font-medium uppercase tracking-wider text-gray-500">
              <tr>
                <th className="px-4 py-3">Filename</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3">Target Table</th>
                <th className="px-4 py-3 text-right">Rows Loaded</th>
                <th className="px-4 py-3 text-right">Errors</th>
                <th className="px-4 py-3">Created At</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-100">
              {recentImports.map((imp) => (
                <tr key={imp.job_id} className="hover:bg-gray-50">
                  <td className="whitespace-nowrap px-4 py-3 font-medium text-gray-900">
                    {imp.filename}
                  </td>
                  <td className="px-4 py-3">
                    <StatusBadge status={imp.status} />
                  </td>
                  <td className="px-4 py-3 text-gray-600">
                    {imp.target_table ?? "-"}
                  </td>
                  <td className="px-4 py-3 text-right tabular-nums text-gray-700">
                    {imp.rows_loaded.toLocaleString()}
                  </td>
                  <td className="px-4 py-3 text-right tabular-nums text-gray-700">
                    {imp.errors_count}
                  </td>
                  <td className="whitespace-nowrap px-4 py-3 text-gray-500">
                    {new Date(imp.created_at).toLocaleString()}
                  </td>
                </tr>
              ))}
              {recentImports.length === 0 && (
                <tr>
                  <td
                    colSpan={6}
                    className="px-4 py-6 text-center text-gray-400"
                  >
                    No imports yet
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </section>

      {/* Table row counts bar chart */}
      {chartData.length > 0 && (
        <section>
          <h2 className="mb-3 text-lg font-semibold text-gray-900">
            Rows per Table
          </h2>
          <div className="rounded-xl border border-gray-200 bg-white p-4 shadow-sm">
            <ResponsiveContainer width="100%" height={320}>
              <BarChart
                data={chartData}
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
                  formatter={(value) => [Number(value).toLocaleString(), "Rows"]}
                />
                <Bar dataKey="rows" fill="#2563eb" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </section>
      )}
    </div>
  );
}
