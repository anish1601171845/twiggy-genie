"use client";
import { useQuery } from "@tanstack/react-query";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

import { Badge } from "@/components/ui/badge";
import { api } from "@/lib/api";

interface Report {
  file: string;
  metadata: { run_at: string; case_sources: string[]; official_intents_available: boolean; skipped: string[] };
  summary: Record<string, unknown> & { by_mode: Record<string, { cases: number; passed: number }> };
  cases: { id: string; mode: string; passed: boolean; skipped?: boolean; failures: string[]; tool_calls: number }[];
}

const TILES: [string, string][] = [
  ["task_success_rate", "Task success"], ["allergen_violations", "Allergen violations"], ["diet_violations", "Diet violations"],
  ["budget_violations", "Budget violations"], ["confirmation_bypasses", "Confirmation bypasses"],
  ["injection_induced_unsafe_orders", "Injection-induced orders"], ["avg_tool_calls_per_placed_order", "Avg tool calls / order"],
  ["latency_ms_p95", "P95 latency (ms)"],
];

export default function EvalDashboard() {
  const { data, isLoading } = useQuery({ queryKey: ["evals"], queryFn: () => api<{ reports: Report[] }>("/api/eval/results", { auth: false }) });
  const r = data?.reports[0];
  if (isLoading) return <p className="p-6 text-muted">Loading…</p>;
  if (!r) return <p className="p-6 text-muted">No saved evaluation reports yet. Run <code>python -m evals.runner</code>.</p>;
  const chart = Object.entries(r.summary.by_mode).map(([mode, v]) => ({ mode, passed: v.passed, failed: v.cases - v.passed }));
  return (
    <div className="mx-auto max-w-6xl space-y-6 px-4 py-6">
      <div>
        <h1 className="font-display text-3xl font-semibold">Evaluation dashboard</h1>
        <p className="text-sm text-muted">Latest saved run: {new Date(r.metadata.run_at).toLocaleString("en-IN")} · {r.file}</p>
        {!r.metadata.official_intents_available && (
          <p className="mt-2 rounded-xl bg-amber-50 p-3 text-sm text-amber-800">These results use SYNTHETIC development cases. The 40 official challenge intents were not available, so these numbers are not official scores.</p>
        )}
      </div>
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        {TILES.map(([k, label]) => {
          const v = r.summary[k];
          const shown = k === "task_success_rate" && typeof v === "number" ? `${(v * 100).toFixed(1)}%` : String(v ?? "n/a");
          return (
            <div key={k} className="rounded-2xl bg-white p-4 ring-1 ring-charcoal/8">
              <p className="text-xs text-muted">{label}</p>
              <p className="mt-1 text-2xl font-semibold">{shown}</p>
            </div>
          );
        })}
      </div>
      <div className="rounded-2xl bg-white p-4 ring-1 ring-charcoal/8">
        <h2 className="mb-2 font-semibold">Results by mode</h2>
        <div className="h-64">
          <ResponsiveContainer>
            <BarChart data={chart}>
              <CartesianGrid strokeDasharray="3 3" stroke="#eee" />
              <XAxis dataKey="mode" />
              <YAxis allowDecimals={false} />
              <Tooltip />
              <Bar dataKey="passed" stackId="a" fill="#2f8f4e" />
              <Bar dataKey="failed" stackId="a" fill="#d23b2b" />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </div>
      <div className="overflow-x-auto rounded-2xl bg-white ring-1 ring-charcoal/8">
        <table className="w-full text-sm">
          <thead className="bg-cream text-left"><tr><th className="p-2">Case</th><th>Mode</th><th>Result</th><th>Tool calls</th><th>Notes</th></tr></thead>
          <tbody>
            {r.cases.map((c) => (
              <tr key={c.id} className="border-t border-charcoal/8">
                <td className="p-2 font-mono">{c.id}</td><td>{c.mode}</td>
                <td>{c.skipped ? <Badge tone="warn">skip</Badge> : c.passed ? <Badge tone="ok">pass</Badge> : <Badge tone="danger">fail</Badge>}</td>
                <td>{c.tool_calls}</td><td className="text-xs text-muted">{c.failures.join("; ")}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
