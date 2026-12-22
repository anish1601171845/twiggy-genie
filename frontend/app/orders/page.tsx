"use client";
import { useQuery } from "@tanstack/react-query";
import Link from "next/link";

import { Badge } from "@/components/ui/badge";
import { useRequireAuth } from "@/hooks/use-session";
import { api } from "@/lib/api";
import { inr, STATUS_LABEL } from "@/lib/utils";
import type { Order } from "@/types/api";

export default function Orders() {
  const { ready } = useRequireAuth();
  const { data } = useQuery({ queryKey: ["orders"], queryFn: () => api<{ orders: Order[] }>("/api/orders"), enabled: ready, refetchInterval: 10_000 });
  if (!ready) return null;
  return (
    <div className="mx-auto max-w-3xl px-4 py-6">
      <h1 className="font-display text-3xl font-semibold">Your orders</h1>
      <ul className="mt-4 space-y-3">
        {data?.orders.map((o) => (
          <li key={o.order_id}>
            <Link href={`/orders/${o.order_id}`} className="block rounded-2xl bg-white p-4 ring-1 ring-charcoal/8 hover:shadow-md">
              <div className="flex items-center justify-between">
                <p className="font-semibold">{o.restaurant.name}</p>
                <Badge tone={o.status === "CANCELLED" ? "danger" : o.status === "DELIVERED" ? "ok" : "brand"}>{STATUS_LABEL[o.status]}</Badge>
              </div>
              <p className="mt-1 text-sm text-muted">{o.items.map((i) => `${i.quantity} × ${i.name}`).join(", ")}</p>
              <p className="mt-1 text-sm">{inr(o.total)} · {new Date(o.placed_at).toLocaleString("en-IN")}</p>
            </Link>
          </li>
        ))}
      </ul>
      {data?.orders.length === 0 && <p className="mt-6 text-muted">No orders yet. <Link className="text-brand-600 underline" href="/genie">Ask Genie</Link></p>}
    </div>
  );
}
