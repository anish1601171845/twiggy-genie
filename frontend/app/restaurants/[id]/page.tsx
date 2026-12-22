"use client";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus } from "lucide-react";
import Link from "next/link";
import { use, useState } from "react";

import { CartPanel } from "@/components/cart-panel";
import { Badge, DietBadge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { useRequireAuth } from "@/hooks/use-session";
import { api, ApiError } from "@/lib/api";
import { inr } from "@/lib/utils";
import type { Cart, Dish } from "@/types/api";

interface MenuResp {
  restaurant: { restaurant_id: string; name: string; cuisine: string; city: string; rating: number; hours: string; is_open_now: boolean; untrusted_description: string };
  items: Dish[];
  hidden_for_your_safety: Record<string, number>;
}

export default function RestaurantPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const { ready } = useRequireAuth();
  const qc = useQueryClient();
  const [msg, setMsg] = useState<string | null>(null);
  const { data } = useQuery({ queryKey: ["menu", id], queryFn: () => api<MenuResp>(`/api/restaurants/${id}/menu`), enabled: ready });
  const add = useMutation({
    mutationFn: (dish: string) => api<Cart>("/api/cart/items", { method: "POST", body: { dish_id: dish, quantity: 1 } }),
    onSuccess: (c) => { qc.setQueryData(["cart"], c); setMsg(null); },
    onError: (e) => setMsg(e instanceof ApiError ? `${e.message} ${e.recovery ?? ""}` : "Could not add"),
  });
  if (!ready || !data) return null;
  const r = data.restaurant;
  const hidden = Object.values(data.hidden_for_your_safety).reduce((a, b) => a + b, 0);
  return (
    <div className="mx-auto grid max-w-7xl gap-6 px-4 py-6 lg:grid-cols-[1fr_340px]">
      <div>
        <Link href="/restaurants" className="text-sm text-brand-600 underline">← All restaurants</Link>
        <h1 className="mt-2 font-display text-3xl font-semibold">{r.name}</h1>
        <p className="text-sm text-muted">{r.cuisine} · {r.city} · ★ {r.rating} · {r.hours} {r.is_open_now ? <Badge tone="ok">Open</Badge> : <Badge tone="danger">Closed</Badge>}</p>
        {r.untrusted_description && <p className="mt-2 text-sm text-ink">{r.untrusted_description}</p>}
        {hidden > 0 && <p className="mt-3 rounded-xl bg-amber-50 p-2 text-xs text-amber-800">{hidden} dishes are hidden because they conflict with your diet or allergies.</p>}
        {msg && <p role="alert" className="mt-3 rounded-xl bg-red-50 p-2 text-sm text-chili">{msg}</p>}
        <ul className="mt-4 grid gap-3 sm:grid-cols-2">
          {data.items.map((d) => (
            <li key={d.dish_id} className="flex flex-col rounded-2xl bg-white p-4 ring-1 ring-charcoal/8">
              <div className="flex items-start justify-between gap-2">
                <p className="font-semibold">{d.name}</p>
                <p className="font-semibold">{inr(d.price)}</p>
              </div>
              <div className="mt-1.5 flex flex-wrap items-center gap-1.5 text-xs">
                <DietBadge diet={d.diet} jain={d.jain_friendly} />
                <span>🌶 {d.spice_level}/5</span>
                <span className="text-muted">{d.prep_time_minutes} min prep · ~{d.eta_minutes} min total</span>
              </div>
              <p className="mt-1 text-xs text-muted">{d.allergens.length ? `Contains: ${d.allergens.join(", ")}` : d.allergen_information_status === "unknown" ? "Allergen info unknown" : "No allergens declared"}</p>
              <Button size="sm" className="mt-3 self-start" disabled={!r.is_open_now || add.isPending} onClick={() => add.mutate(d.dish_id)}>
                <Plus className="h-4 w-4" /> Add
              </Button>
            </li>
          ))}
        </ul>
      </div>
      <aside className="h-fit rounded-2xl bg-white ring-1 ring-charcoal/8 lg:sticky lg:top-20">
        <h2 className="border-b border-charcoal/8 p-4 font-display text-lg font-semibold">Your cart</h2>
        <CartPanel footer={<Link href="/cart"><Button className="w-full">Review &amp; checkout</Button></Link>} />
      </aside>
    </div>
  );
}
