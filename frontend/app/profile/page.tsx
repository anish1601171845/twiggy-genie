"use client";
import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useForm } from "react-hook-form";
import { z } from "zod";

import { ProfileForm } from "@/components/profile-form";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { FieldError, Input, Select } from "@/components/ui/input";
import { useProfile, useRequireAuth } from "@/hooks/use-session";
import { api } from "@/lib/api";
import { CITIES } from "@/lib/constants";
import { inr } from "@/lib/utils";
import type { Profile } from "@/types/api";

const addrSchema = z.object({ label: z.string().min(1).max(40), line1: z.string().min(3).max(255), city: z.string() });

export default function ProfilePage() {
  const { ready } = useRequireAuth();
  const qc = useQueryClient();
  const { data: profile } = useProfile(ready);
  const prefs = useQuery({ queryKey: ["prefs"], queryFn: () => api<Record<string, { key: string; name?: string; score: number }[]>>("/api/preferences"), enabled: ready });
  const approvals = useQuery({ queryKey: ["approvals"], queryFn: () => api<{ pending: { confirmation_id: string; total: number; restaurant: string; approval_code: string }[] }>("/api/confirmations/pending-approvals"), enabled: ready, refetchInterval: 5000 });
  const form = useForm<z.infer<typeof addrSchema>>({ resolver: zodResolver(addrSchema), defaultValues: { label: "Home", city: "Hyderabad" } });
  const addAddr = useMutation({
    mutationFn: (v: z.infer<typeof addrSchema>) => api<Profile>("/api/profile/addresses", { method: "POST", body: { ...v, make_default: true } }),
    onSuccess: (p) => { qc.setQueryData(["profile"], p); form.reset({ label: "Home", city: p.city ?? "Hyderabad", line1: "" }); },
  });
  const setDefault = useMutation({
    mutationFn: (id: string) => api<Profile>(`/api/profile/addresses/${id}/default`, { method: "POST" }),
    onSuccess: (p) => qc.setQueryData(["profile"], p),
  });
  const clearPrefs = useMutation({ mutationFn: () => api("/api/preferences", { method: "DELETE" }), onSuccess: () => prefs.refetch() });

  if (!ready) return null;
  return (
    <div className="mx-auto max-w-3xl space-y-6 px-4 py-6">
      <h1 className="font-display text-3xl font-semibold">Profile</h1>
      {!!approvals.data?.pending.length && (
        <section className="rounded-2xl border-2 border-amber-300 bg-amber-50 p-4" aria-label="Pending approvals">
          <h2 className="font-semibold">Pending high-value approvals</h2>
          <p className="text-xs text-amber-800">Only share a code with an assistant if you intend to approve that exact order.</p>
          {approvals.data.pending.map((a) => (
            <p key={a.confirmation_id} className="mt-2 text-sm">{a.restaurant} · {inr(a.total)} — code <code className="rounded bg-white px-2 py-0.5 text-base font-semibold tracking-widest">{a.approval_code}</code></p>
          ))}
        </section>
      )}
      <section className="rounded-2xl bg-white p-6 ring-1 ring-charcoal/8">
        <h2 className="mb-4 font-display text-xl font-semibold">Diet, allergies &amp; budget</h2>
        <ProfileForm profile={profile} />
      </section>
      <section className="rounded-2xl bg-white p-6 ring-1 ring-charcoal/8">
        <h2 className="font-display text-xl font-semibold">Delivery addresses</h2>
        <ul className="mt-3 space-y-2">
          {profile?.addresses.map((a) => (
            <li key={a.address_id} className="flex items-center justify-between rounded-xl bg-cream/60 p-3 text-sm">
              <span><b>{a.label}</b> — {a.line1} {a.is_demo_location && <Badge tone="warn">demo location</Badge>}</span>
              {a.is_default ? <Badge tone="ok">Default</Badge> : <Button size="sm" variant="outline" onClick={() => setDefault.mutate(a.address_id)}>Make default</Button>}
            </li>
          ))}
        </ul>
        <form onSubmit={form.handleSubmit((v) => addAddr.mutate(v))} className="mt-4 grid gap-2 sm:grid-cols-[120px_1fr_140px_auto]">
          <Input aria-label="Label" {...form.register("label")} />
          <div><Input aria-label="Address" placeholder="Flat, street, area" {...form.register("line1")} /><FieldError>{form.formState.errors.line1?.message}</FieldError></div>
          <Select aria-label="City" {...form.register("city")}>{CITIES.map((c) => <option key={c}>{c}</option>)}</Select>
          <Button type="submit">Add</Button>
        </form>
        <p className="mt-2 text-xs text-muted">Addresses without coordinates use a labelled city-centre demo location for ETA.</p>
      </section>
      <section className="rounded-2xl bg-white p-6 ring-1 ring-charcoal/8">
        <div className="flex items-center justify-between">
          <h2 className="font-display text-xl font-semibold">What Genie learned</h2>
          <Button size="sm" variant="outline" onClick={() => clearPrefs.mutate()}>Clear</Button>
        </div>
        <p className="text-xs text-muted">Used only to rank suggestions. Never overrides your restrictions, never reorders automatically.</p>
        <div className="mt-3 grid gap-3 text-sm sm:grid-cols-3">
          {(["frequent_dishes", "cuisines", "time_slots"] as const).map((k) => (
            <div key={k}>
              <p className="font-medium capitalize">{k.replace("_", " ")}</p>
              <ul className="text-muted">{prefs.data?.[k]?.map((p) => <li key={p.key}>{p.name ?? p.key} ({p.score})</li>)}{!prefs.data?.[k]?.length && <li>—</li>}</ul>
            </div>
          ))}
        </div>
      </section>
    </div>
  );
}
