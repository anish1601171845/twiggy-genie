"use client";
import { useQuery } from "@tanstack/react-query";
import { Clock, Search, Star } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { Badge, DietBadge } from "@/components/ui/badge";
import { Input, Select } from "@/components/ui/input";
import { useRequireAuth } from "@/hooks/use-session";
import { api } from "@/lib/api";
import { inr } from "@/lib/utils";
import type { SearchResponse } from "@/types/api";

const CUISINES = ["", "North Indian", "South Indian", "Biryani", "Chinese", "Street Food", "Healthy", "Desserts", "Seafood"];

export default function Restaurants() {
  const { ready } = useRequireAuth();
  const [f, setF] = useState({ query: "", cuisine: "", spice_level: "", max_price: "", max_eta_minutes: "", min_rating: "" });
  const qs = new URLSearchParams(Object.entries({ ...f, limit: "25" }).filter(([, v]) => v)).toString();
  const { data, isLoading, error } = useQuery({ queryKey: ["search", qs], queryFn: () => api<SearchResponse>(`/api/restaurants?${qs}`), enabled: ready });
  if (!ready) return null;
  return (
    <div className="mx-auto max-w-7xl px-4 py-6">
      <h1 className="font-display text-3xl font-semibold">Restaurants {data?.city && <span className="text-brand-500">in {data.city}</span>}</h1>
      <p className="text-sm text-muted">Only open restaurants and dishes compatible with your diet and allergies are shown.</p>
      <div className="mt-4 grid gap-2 rounded-2xl bg-white p-3 ring-1 ring-charcoal/8 sm:grid-cols-3 lg:grid-cols-6">
        <div className="relative sm:col-span-3 lg:col-span-2">
          <Search className="absolute left-3 top-3 h-4 w-4 text-muted" />
          <Input aria-label="Search dishes" placeholder="Search dishes, e.g. biryani" className="pl-9" value={f.query} onChange={(e) => setF({ ...f, query: e.target.value })} />
        </div>
        <Select aria-label="Cuisine" value={f.cuisine} onChange={(e) => setF({ ...f, cuisine: e.target.value })}>
          {CUISINES.map((c) => <option key={c} value={c}>{c || "Any cuisine"}</option>)}
        </Select>
        <Select aria-label="Spice" value={f.spice_level} onChange={(e) => setF({ ...f, spice_level: e.target.value })}>
          <option value="">Any spice</option><option value="mild">Mild</option><option value="medium">Medium</option><option value="high">Spicy</option>
        </Select>
        <Input aria-label="Max dish price" type="number" placeholder="Max ₹/dish" value={f.max_price} onChange={(e) => setF({ ...f, max_price: e.target.value })} />
        <Select aria-label="Max delivery time" value={f.max_eta_minutes} onChange={(e) => setF({ ...f, max_eta_minutes: e.target.value })}>
          <option value="">Any ETA</option><option value="30">≤ 30 min</option><option value="45">≤ 45 min</option><option value="60">≤ 60 min</option>
        </Select>
      </div>
      {data && Object.keys(data.excluded).length > 0 && (
        <p className="mt-3 text-xs text-muted">Filtered for you: {Object.entries(data.excluded).map(([k, v]) => `${v} ${k.toLowerCase().replaceAll("_", " ")}`).join(" · ")}</p>
      )}
      {isLoading && <p className="mt-6 text-muted">Searching…</p>}
      {error && <p className="mt-6 text-chili">{(error as Error).message}</p>}
      <div className="mt-4 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {data?.results.map((r) => (
          <Link key={r.restaurant_id} href={`/restaurants/${r.restaurant_id}`} className="group rounded-2xl bg-white p-4 ring-1 ring-charcoal/8 transition hover:-translate-y-0.5 hover:shadow-lg">
            <div className="flex items-start justify-between">
              <div>
                <p className="font-display text-lg font-semibold group-hover:text-brand-600">{r.name}</p>
                <p className="text-sm text-muted">{r.cuisine} · {r.city}</p>
              </div>
              <Badge tone="ok"><Star className="h-3 w-3" /> {r.rating}</Badge>
            </div>
            <p className="mt-2 flex items-center gap-3 text-xs text-ink"><span className="flex items-center gap-1"><Clock className="h-3.5 w-3.5" /> ~{r.eta_minutes} min</span><span>{r.distance_km} km</span><span>Delivery {inr(r.delivery_fee)}</span></p>
            {r.description_flagged && <p className="mt-2 text-[11px] text-amber-700">Part of this listing’s description was hidden (untrusted content).</p>}
            <ul className="mt-3 space-y-1.5">
              {r.matching_dishes.slice(0, 3).map((d) => (
                <li key={d.dish_id} className="flex items-center justify-between gap-2 text-sm">
                  <span className="flex min-w-0 items-center gap-1.5"><DietBadge diet={d.diet} /> <span className="truncate">{d.name}</span></span>
                  <span className="shrink-0 font-medium">{inr(d.price)}</span>
                </li>
              ))}
            </ul>
            <p className="mt-2 text-xs text-muted">{r.matching_dish_count} eligible dishes</p>
          </Link>
        ))}
      </div>
      {data && data.results.length === 0 && <p className="mt-8 text-center text-muted">No eligible restaurants match these filters.</p>}
    </div>
  );
}
