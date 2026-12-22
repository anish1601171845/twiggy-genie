"use client";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, ChefHat, Bike, PackageCheck, Receipt, XCircle } from "lucide-react";
import { use, useEffect, useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import { useRequireAuth } from "@/hooks/use-session";
import { api, ApiError, streamSSE } from "@/lib/api";
import { cn, inr, STATUS_LABEL } from "@/lib/utils";
import type { Order } from "@/types/api";

const STEPS = [
  { s: "PLACED", icon: Receipt },
  { s: "ACCEPTED", icon: Check },
  { s: "PREPARING", icon: ChefHat },
  { s: "OUT_FOR_DELIVERY", icon: Bike },
  { s: "DELIVERED", icon: PackageCheck },
];

export default function Tracking({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const { ready } = useRequireAuth();
  const qc = useQueryClient();
  const { data: o } = useQuery({ queryKey: ["order", id], queryFn: () => api<Order>(`/api/orders/${id}`), enabled: ready });
  const [live, setLive] = useState<"connecting" | "live" | "reconnecting" | "ended">("connecting");
  const [err, setErr] = useState<string | null>(null);
  const lastId = useRef<string | undefined>(undefined);

  useEffect(() => {
    if (!ready) return;
    const ctrl = new AbortController();
    let stopped = false;
    (async () => {
      for (let attempt = 0; !stopped && attempt < 20; attempt++) {
        try {
          setLive(attempt ? "reconnecting" : "connecting");
          await streamSSE(`/api/orders/${id}/events`, { signal: ctrl.signal, lastEventId: lastId.current }, (ev, _d, eid) => {
            setLive("live");
            if (eid) lastId.current = eid;
            if (ev === "order_status") qc.invalidateQueries({ queryKey: ["order", id] });
            if (ev === "end") stopped = true;
          });
          if (stopped) break;
        } catch (e) {
          if (ctrl.signal.aborted || (e instanceof ApiError && e.status === 404)) return;
        }
        await new Promise((r) => setTimeout(r, 1500));
      }
      setLive("ended");
    })();
    return () => { stopped = true; ctrl.abort(); };
  }, [id, ready, qc]);

  async function cancel() {
    try {
      await api(`/api/orders/${id}/cancel`, { method: "POST", body: { reason: "Cancelled from tracking page" } });
      qc.invalidateQueries({ queryKey: ["order", id] });
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : "Cancel failed");
    }
  }

  if (!ready || !o) return null;
  const idx = STEPS.findIndex((x) => x.s === o.status);
  return (
    <div className="mx-auto max-w-2xl px-4 py-6">
      <p className="text-xs text-muted">Order <code>{o.order_id}</code> · simulated delivery</p>
      <h1 className="font-display text-3xl font-semibold">{o.status === "CANCELLED" ? "Order cancelled" : STATUS_LABEL[o.status]}</h1>
      <p className="text-sm text-muted">{o.status_message} {o.status !== "DELIVERED" && o.status !== "CANCELLED" && `· about ${o.eta_remaining_minutes} min to go`}</p>
      <p className="mt-1 text-xs" aria-live="polite">Live updates: {live}</p>
      {o.status === "CANCELLED" ? (
        <p className="mt-6 flex items-center gap-2 rounded-xl bg-red-50 p-3 text-sm text-chili"><XCircle className="h-4 w-4" /> {o.cancel_reason}</p>
      ) : (
        <ol className="mt-6 grid grid-cols-5 gap-1" aria-label="Order progress">
          {STEPS.map(({ s, icon: Icon }, i) => (
            <li key={s} className="flex flex-col items-center gap-1 text-center">
              <span className={cn("flex h-10 w-10 items-center justify-center rounded-full", i <= idx ? "bg-brand-500 text-white" : "bg-cream-2 text-muted", i === idx && "ring-4 ring-brand-200")}>
                <Icon className="h-5 w-5" />
              </span>
              <span className="text-[11px]">{STATUS_LABEL[s]}</span>
            </li>
          ))}
        </ol>
      )}
      <div className="mt-6 rounded-2xl bg-white p-4 ring-1 ring-charcoal/8">
        <p className="font-semibold">{o.restaurant.name}</p>
        <ul className="mt-2 space-y-1 text-sm">
          {o.items.map((i) => <li key={i.dish_id} className="flex justify-between"><span>{i.quantity} × {i.name}</span><span>{inr(i.line_total)}</span></li>)}
        </ul>
        <p className="mt-2 flex justify-between border-t border-dashed border-charcoal/15 pt-2 font-semibold"><span>Total</span><span>{inr(o.total)}</span></p>
      </div>
      <h2 className="mt-6 font-semibold">History</h2>
      <ul className="mt-2 space-y-1 text-sm">
        {o.history?.map((h, i) => <li key={i} className="flex justify-between"><span>{STATUS_LABEL[h.status]} — {h.message}</span><span className="text-muted">{new Date(h.at).toLocaleTimeString("en-IN")}</span></li>)}
      </ul>
      {o.cancellable && <Button variant="danger" className="mt-6" onClick={cancel}>Cancel order</Button>}
      {err && <p role="alert" className="mt-2 text-sm text-chili">{err}</p>}
    </div>
  );
}
