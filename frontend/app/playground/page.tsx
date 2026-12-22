"use client";
import { useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import { useRequireAuth } from "@/hooks/use-session";
import { API_URL } from "@/lib/api";
import { useAuth } from "@/stores/auth";

interface Tool { name: string; description: string; inputSchema: { properties?: Record<string, unknown>; required?: string[] } }

const SAMPLES: Record<string, unknown> = {
  search_restaurants: { query: "biryani", spice_level: "high", limit: 3 },
  get_menu: { restaurant_id: "R004" },
  add_to_cart: { dish_id: "D0004", quantity: 1 },
  place_order: { confirmation_id: "paste-from-preview_order" },
  track_order: { order_id: "ord_..." },
  cancel_order: { order_id: "ord_...", reason: "testing" },
};

/** Developer-only playground: speaks raw JSON-RPC to /mcp with YOUR token (sees only your data). */
export default function Playground() {
  const { ready } = useRequireAuth();
  const token = useAuth((s) => s.accessToken);
  const [tools, setTools] = useState<Tool[]>([]);
  const [sel, setSel] = useState<string>("search_restaurants");
  const [args, setArgs] = useState(JSON.stringify(SAMPLES.search_restaurants, null, 2));
  const [out, setOut] = useState<string>("");
  const [ms, setMs] = useState<number | null>(null);

  async function rpc(method: string, params?: unknown) {
    const r = await fetch(`${API_URL}/mcp`, {
      method: "POST",
      headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json", Accept: "application/json, text/event-stream", "MCP-Protocol-Version": "2025-06-18" },
      body: JSON.stringify({ jsonrpc: "2.0", id: Date.now(), method, params }),
    });
    return r.json();
  }
  useEffect(() => {
    if (ready && token) rpc("tools/list").then((j) => setTools(j.result?.tools ?? []));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [ready, token]);
  function pick(name: string) {
    setSel(name);
    setArgs(JSON.stringify(SAMPLES[name] ?? {}, null, 2));
  }

  async function call() {
    const t0 = performance.now();
    try {
      const j = await rpc("tools/call", { name: sel, arguments: JSON.parse(args) });
      setOut(JSON.stringify(j.result?.structuredContent ?? j.result ?? j.error, null, 2));
    } catch (e) {
      setOut(String(e));
    }
    setMs(Math.round(performance.now() - t0));
  }
  if (!ready) return null;
  const tool = tools.find((t) => t.name === sel);
  return (
    <div className="mx-auto grid max-w-7xl gap-4 px-4 py-6 lg:grid-cols-[260px_1fr_1fr]">
      <aside className="rounded-2xl bg-white p-3 ring-1 ring-charcoal/8">
        <h1 className="font-display text-xl font-semibold">MCP playground</h1>
        <p className="text-xs text-muted">Developer tool. Uses your own token against <code>/mcp</code>.</p>
        <ul className="mt-3 space-y-0.5">
          {tools.map((t) => (
            <li key={t.name}><button onClick={() => pick(t.name)} className={`w-full rounded-lg px-2 py-1 text-left font-mono text-xs ${sel === t.name ? "bg-brand-100" : "hover:bg-brand-50"}`}>{t.name}</button></li>
          ))}
        </ul>
      </aside>
      <section className="space-y-2">
        <p className="text-sm">{tool?.description}</p>
        <details className="text-xs"><summary className="cursor-pointer">Input schema</summary><pre className="mt-1 max-h-60 overflow-auto rounded-lg bg-charcoal p-2 text-cream">{JSON.stringify(tool?.inputSchema, null, 2)}</pre></details>
        <label htmlFor="args" className="text-sm font-medium">Arguments (JSON)</label>
        <textarea id="args" value={args} onChange={(e) => setArgs(e.target.value)} rows={10} className="w-full rounded-xl border border-charcoal/15 bg-white p-2 font-mono text-xs" />
        <Button onClick={call}>Call {sel}</Button>
      </section>
      <section>
        <p className="text-sm font-medium">Structured response {ms !== null && <span className="text-muted">· {ms} ms</span>}</p>
        <pre className="mt-1 max-h-[70vh] overflow-auto rounded-xl bg-charcoal p-3 text-xs text-cream">{out || "—"}</pre>
      </section>
    </div>
  );
}
