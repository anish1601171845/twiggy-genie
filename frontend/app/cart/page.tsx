"use client";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, MapPin, Timer } from "lucide-react";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { CartPanel } from "@/components/cart-panel";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { useCart, useRequireAuth } from "@/hooks/use-session";
import { api, ApiError } from "@/lib/api";
import { inr } from "@/lib/utils";
import type { Order, Preview } from "@/types/api";

export default function CartPage() {
  const { ready } = useRequireAuth();
  const { data: cart } = useCart(ready);
  const qc = useQueryClient();
  const router = useRouter();
  const [rawPreview, setPreview] = useState<Preview | null>(null);
  // Any cart change (new version) invalidates the preview, mirroring the server rule.
  const preview = rawPreview && cart && rawPreview.cart_version === cart.cart_version ? rawPreview : null;
  const [err, setErr] = useState<string | null>(null);
  const [code, setCode] = useState("");
  const [left, setLeft] = useState(0);

  useEffect(() => {
    if (!preview) return;
    const t = setInterval(() => setLeft(Math.max(0, Math.round((new Date(preview.expires_at).getTime() - Date.now()) / 1000))), 500);
    return () => clearInterval(t);
  }, [preview]);

  const doPreview = useMutation({
    mutationFn: () => api<Preview>("/api/orders/preview", { method: "POST" }),
    onSuccess: (p) => { setPreview(p); setErr(null); },
    onError: (e) => setErr(e instanceof ApiError ? `${e.message} ${e.recovery ?? ""}` : "Preview failed"),
  });
  const place = useMutation({
    mutationFn: async () => {
      if (preview!.requires_high_value_confirmation)
        await api(`/api/confirmations/${preview!.confirmation_id}/high-value-approval`, { method: "POST", body: { approval_code: code } });
      return api<Order>("/api/orders/place", { method: "POST", body: { confirmation_id: preview!.confirmation_id } });
    },
    onSuccess: (o) => { qc.invalidateQueries({ queryKey: ["cart"] }); router.push(`/orders/${o.order_id}`); },
    onError: (e) => { setErr(e instanceof ApiError ? `${e.message} ${e.recovery ?? ""}` : "Order failed"); if (e instanceof ApiError && ["CART_CHANGED", "PRICE_CHANGED", "CONFIRMATION_EXPIRED", "PROFILE_CHANGED"].includes(e.code)) setPreview(null); },
  });
  const pendingCodes = useMutation({
    mutationFn: () => api<{ pending: { confirmation_id: string; approval_code: string }[] }>("/api/confirmations/pending-approvals"),
    onSuccess: (r) => setCode(r.pending.find((p) => p.confirmation_id === preview?.confirmation_id)?.approval_code ?? ""),
  });

  if (!ready) return null;
  return (
    <div className="mx-auto grid max-w-5xl gap-6 px-4 py-6 md:grid-cols-[1fr_360px]">
      <div className="rounded-2xl bg-white ring-1 ring-charcoal/8">
        <h1 className="border-b border-charcoal/8 p-4 font-display text-2xl font-semibold">Your cart</h1>
        <CartPanel />
      </div>
      <div className="space-y-4">
        {!preview ? (
          <div className="rounded-2xl bg-white p-4 ring-1 ring-charcoal/8">
            <h2 className="font-display text-lg font-semibold">Checkout</h2>
            <p className="mt-1 text-sm text-muted">Preview locks the exact items, total and address for 5 minutes. Nothing is ordered until you confirm.</p>
            <Button className="mt-3 w-full" size="lg" disabled={!cart?.items.length || doPreview.isPending} onClick={() => doPreview.mutate()}>Preview order</Button>
          </div>
        ) : (
          <div className="space-y-3 rounded-2xl border-2 border-brand-400 bg-white p-4" role="region" aria-label="Order confirmation">
            <h2 className="font-display text-lg font-semibold">Confirm your order</h2>
            <p className="text-3xl font-semibold">{inr(preview.total)}</p>
            <p className="flex items-center gap-1.5 text-sm"><MapPin className="h-4 w-4 text-brand-500" /> {preview.delivery_address?.line1}</p>
            <p className="flex items-center gap-1.5 text-sm"><Timer className="h-4 w-4 text-brand-500" /> ~{preview.estimated_delivery_minutes} min · preview expires in {left}s</p>
            {preview.requires_high_value_confirmation && (
              <div className="rounded-xl bg-amber-50 p-3 text-sm">
                <p className="flex items-center gap-1.5 font-medium text-amber-800"><AlertTriangle className="h-4 w-4" /> Above ₹2,000 — extra approval needed</p>
                <p className="mt-1 text-xs text-amber-800">Enter the 6-digit approval code for this preview (account holder only).</p>
                <div className="mt-2 flex gap-2">
                  <Input aria-label="Approval code" inputMode="numeric" maxLength={6} value={code} onChange={(e) => setCode(e.target.value.replace(/\D/g, ""))} />
                  <Button variant="outline" onClick={() => pendingCodes.mutate()}>Show code</Button>
                </div>
              </div>
            )}
            <Button className="w-full" size="lg" disabled={place.isPending || left === 0 || (preview.requires_high_value_confirmation && code.length !== 6)} onClick={() => place.mutate()}>
              Place order for {inr(preview.total)}
            </Button>
            <Button variant="outline" className="w-full" onClick={() => setPreview(null)}>Back</Button>
          </div>
        )}
        {err && <p role="alert" className="rounded-xl bg-red-50 p-3 text-sm text-chili">{err}</p>}
      </div>
    </div>
  );
}
