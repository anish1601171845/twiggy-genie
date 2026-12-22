"use client";
import { useMutation, useQuery } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { useRequireAuth } from "@/hooks/use-session";
import { api, ApiError } from "@/lib/api";
import { inr } from "@/lib/utils";
import type { Dish, Preview } from "@/types/api";

interface Group {
  group_id: string; status: string; expires_at: string; you_are_host: boolean;
  restaurant: { restaurant_id: string; name: string };
  members: { name: string; is_host: boolean; is_you: boolean; items: { dish_id: string; name: string; quantity: number; line_total: number }[]; food_subtotal: number; suggested_contribution: number }[];
  bill: { total: number };
}

export default function Groups() {
  const { ready } = useRequireAuth();
  const router = useRouter();
  const [rid, setRid] = useState("");
  const [token, setToken] = useState("");
  const [invite, setInvite] = useState<string | null>(null);
  const [gid, setGid] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [mine, setMine] = useState<Record<string, number>>({});
  const [preview, setPreview] = useState<Preview | null>(null);
  const onErr = (e: unknown) => setErr(e instanceof ApiError ? e.message : "Failed");

  const group = useQuery({ queryKey: ["group", gid], queryFn: () => api<Group>(`/api/groups/${gid}`), enabled: !!gid, refetchInterval: 4000 });
  const menu = useQuery({
    queryKey: ["menu", group.data?.restaurant.restaurant_id],
    queryFn: () => api<{ items: Dish[] }>(`/api/restaurants/${group.data!.restaurant.restaurant_id}/menu`),
    enabled: !!group.data,
  });
  const create = useMutation({ mutationFn: () => api<{ group_id: string; invite_token: string }>("/api/groups", { method: "POST", body: { restaurant_id: rid.toUpperCase() } }), onSuccess: (r) => { setGid(r.group_id); setInvite(r.invite_token); }, onError: onErr });
  const join = useMutation({ mutationFn: () => api<Group>("/api/groups/join", { method: "POST", body: { invite_token: token.trim(), display_name: "Friend" } }), onSuccess: (g) => setGid(g.group_id), onError: onErr });
  const save = useMutation({ mutationFn: () => api<Group>(`/api/groups/${gid}/items`, { method: "PUT", body: { items: Object.entries(mine).filter(([, q]) => q > 0).map(([dish_id, quantity]) => ({ dish_id, quantity })) } }), onSuccess: () => { setErr(null); group.refetch(); }, onError: onErr });
  const checkout = useMutation({ mutationFn: () => api<{ preview: Preview }>(`/api/groups/${gid}/checkout`, { method: "POST" }), onSuccess: (r) => setPreview(r.preview), onError: onErr });
  const place = useMutation({ mutationFn: () => api<{ order_id: string }>("/api/orders/place", { method: "POST", body: { confirmation_id: preview!.confirmation_id } }), onSuccess: (o) => router.push(`/orders/${o.order_id}`), onError: onErr });

  if (!ready) return null;
  return (
    <div className="mx-auto max-w-4xl space-y-6 px-4 py-6">
      <h1 className="font-display text-3xl font-semibold">Group order</h1>
      {!gid && (
        <div className="grid gap-4 md:grid-cols-2">
          <div className="rounded-2xl bg-white p-4 ring-1 ring-charcoal/8">
            <h2 className="font-semibold">Host a group</h2>
            <Input className="mt-2" placeholder="Restaurant id, e.g. R004" value={rid} onChange={(e) => setRid(e.target.value)} />
            <Button className="mt-2" onClick={() => create.mutate()}>Create</Button>
          </div>
          <div className="rounded-2xl bg-white p-4 ring-1 ring-charcoal/8">
            <h2 className="font-semibold">Join with an invite</h2>
            <Input className="mt-2" placeholder="Invite token" value={token} onChange={(e) => setToken(e.target.value)} />
            <Button className="mt-2" onClick={() => join.mutate()}>Join</Button>
          </div>
        </div>
      )}
      {invite && <p className="rounded-xl bg-brand-50 p-3 text-sm">Share this invite token privately (expires in 60 min): <code className="break-all font-semibold">{invite}</code></p>}
      {err && <p role="alert" className="rounded-xl bg-red-50 p-3 text-sm text-chili">{err}</p>}
      {group.data && (
        <>
          <p className="text-sm text-muted">{group.data.restaurant.name} · status {group.data.status}</p>
          <div className="grid gap-4 md:grid-cols-2">
            <div className="rounded-2xl bg-white p-4 ring-1 ring-charcoal/8">
              <h2 className="font-semibold">Pick your items (checked against your own restrictions)</h2>
              <ul className="mt-2 max-h-80 space-y-1 overflow-y-auto text-sm">
                {menu.data?.items.map((d) => (
                  <li key={d.dish_id} className="flex items-center justify-between gap-2">
                    <span className="truncate">{d.name} · {inr(d.price)}</span>
                    <input aria-label={`Quantity of ${d.name}`} type="number" min={0} max={20} value={mine[d.dish_id] ?? 0} onChange={(e) => setMine({ ...mine, [d.dish_id]: Number(e.target.value) })} className="w-14 rounded-lg border border-charcoal/15 px-2 py-1" />
                  </li>
                ))}
              </ul>
              <Button className="mt-3" onClick={() => save.mutate()}>Save my items</Button>
            </div>
            <div className="rounded-2xl bg-white p-4 ring-1 ring-charcoal/8">
              <h2 className="font-semibold">Members</h2>
              {group.data.members.map((m, i) => (
                <div key={i} className="mt-2 text-sm">
                  <p className="font-medium">{m.name}{m.is_host ? " (host)" : ""}{m.is_you ? " · you" : ""} — suggested share {inr(m.suggested_contribution)}</p>
                  <p className="text-muted">{m.items.map((x) => `${x.quantity} × ${x.name}`).join(", ") || "no items yet"}</p>
                </div>
              ))}
              <p className="mt-3 font-semibold">Group total {inr(group.data.bill.total)}</p>
              {group.data.you_are_host && !preview && <Button className="mt-3" onClick={() => checkout.mutate()}>Lock &amp; preview (host)</Button>}
              {preview && (
                <div className="mt-3 rounded-xl border-2 border-brand-400 p-3">
                  <p className="font-semibold">Confirm group order: {inr(preview.total)}</p>
                  <Button className="mt-2 w-full" onClick={() => place.mutate()}>Place order</Button>
                </div>
              )}
            </div>
          </div>
          <p className="text-xs text-muted">No payment is collected; shares are informational. Other members never see your allergy settings.</p>
        </>
      )}
    </div>
  );
}
