"use client";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Clock, Minus, Plus, ShoppingBag, Trash2 } from "lucide-react";

import { SafetyPanel } from "@/components/safety-panel";
import { DietBadge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { useCart } from "@/hooks/use-session";
import { api, ApiError } from "@/lib/api";
import { inr } from "@/lib/utils";
import type { Cart, PendingConfirmation } from "@/types/api";

export function CartPanel({
  pending,
  onApprove,
  onReject,
  onApproveHighValue,
  busy,
  footer,
}: {
  pending?: PendingConfirmation | null;
  onApprove?: () => void;
  onReject?: () => void;
  onApproveHighValue?: () => void;
  busy?: boolean;
  footer?: React.ReactNode;
}) {
  const qc = useQueryClient();
  const { data: cart, isLoading } = useCart();
  const mutate = useMutation({
    mutationFn: async ({ item, qty }: { item: string; qty: number }) =>
      qty <= 0
        ? api<Cart>(`/api/cart/items/${item}`, { method: "DELETE" })
        : api<Cart>(`/api/cart/items/${item}`, { method: "PATCH", body: { quantity: qty } }),
    onSuccess: (c) => qc.setQueryData(["cart"], c),
    onError: (e) => alert(e instanceof ApiError ? `${e.message}\n${e.recovery ?? ""}` : "Update failed"),
  });

  if (isLoading) return <div className="p-4 text-sm text-muted">Loading cart…</div>;
  if (!cart || cart.items.length === 0)
    return (
      <div className="flex flex-col items-center gap-2 p-6 text-center text-sm text-muted">
        <ShoppingBag className="h-8 w-8 text-brand-200" />
        Your cart is empty.
      </div>
    );
  return (
    <div className="space-y-3 p-4" aria-live="polite">
      <div>
        <p className="text-xs uppercase tracking-wide text-muted">From</p>
        <p className="font-display text-lg font-semibold">{cart.restaurant?.name}</p>
      </div>
      <ul className="space-y-2">
        {cart.items.map((i) => (
          <li key={i.item_id} className="rounded-xl bg-cream/60 p-2.5">
            <div className="flex items-start justify-between gap-2">
              <div>
                <p className="text-sm font-medium">{i.name}</p>
                <div className="mt-1 flex flex-wrap gap-1">
                  <DietBadge diet={i.diet} />
                  <span className="text-[11px] text-muted">🌶 {i.spice_level}/5</span>
                  <span className="text-[11px] text-muted">
                    {i.allergens.length ? `Contains ${i.allergens.join(", ")}` : i.allergen_information_status === "unknown" ? "Allergens unknown" : "No allergens declared"}
                  </span>
                </div>
              </div>
              <p className="text-sm font-semibold">{inr(i.line_total)}</p>
            </div>
            <div className="mt-2 flex items-center gap-2">
              <button aria-label={`Decrease ${i.name}`} className="rounded-full bg-white p-1 ring-1 ring-charcoal/10" onClick={() => mutate.mutate({ item: i.item_id, qty: i.quantity - 1 })}>
                {i.quantity === 1 ? <Trash2 className="h-3.5 w-3.5" /> : <Minus className="h-3.5 w-3.5" />}
              </button>
              <span className="w-6 text-center text-sm" aria-label="quantity">{i.quantity}</span>
              <button aria-label={`Increase ${i.name}`} className="rounded-full bg-white p-1 ring-1 ring-charcoal/10" onClick={() => mutate.mutate({ item: i.item_id, qty: i.quantity + 1 })}>
                <Plus className="h-3.5 w-3.5" />
              </button>
              <span className="ml-auto text-xs text-muted">{inr(i.unit_price)} each</span>
            </div>
          </li>
        ))}
      </ul>
      <dl className="space-y-1 border-t border-dashed border-charcoal/15 pt-2 text-sm">
        <Row k="Subtotal" v={inr(cart.bill.subtotal)} />
        <Row k="Delivery fee" v={inr(cart.bill.delivery_fee)} />
        <Row k="Platform fee" v={inr(cart.bill.platform_fee)} />
        <Row k="GST (5%)" v={inr(cart.bill.tax)} />
        <div className="flex justify-between pt-1 text-base font-semibold"><dt>Total payable</dt><dd>{inr(cart.bill.total)}</dd></div>
        {cart.budget_remaining !== null && (
          <Row k="Budget remaining" v={<span className={cart.budget_remaining < 0 ? "text-chili" : "text-leaf"}>{inr(cart.budget_remaining)}</span>} />
        )}
      </dl>
      {cart.eta && (
        <p className="flex items-center gap-1.5 text-sm text-ink">
          <Clock className="h-4 w-4 text-brand-500" /> ~{cart.eta.total_minutes} min · {cart.eta.distance_km} km
          {cart.eta.source !== "coordinates" && <span className="text-[11px] text-muted">(demo location)</span>}
        </p>
      )}
      <SafetyPanel cart={cart} confirmationState={pending ? (pending.requires_high_value ? "awaiting high-value approval" : "awaiting your approval") : "not previewed"} />
      {pending && (
        <div className="space-y-2 rounded-xl border-2 border-brand-400 bg-brand-50 p-3" role="region" aria-label="Order approval">
          <p className="text-sm font-semibold">Ready to order for {inr(pending.total)}?</p>
          {pending.requires_high_value && pending.high_value_prompted ? (
            <Button className="w-full" disabled={busy} onClick={onApproveHighValue}>Approve high-value order ({inr(pending.total)})</Button>
          ) : (
            <Button className="w-full" disabled={busy} onClick={onApprove}>Yes, place order</Button>
          )}
          <Button variant="outline" className="w-full" disabled={busy} onClick={onReject}>Not now</Button>
        </div>
      )}
      {footer}
    </div>
  );
}

function Row({ k, v }: { k: string; v: React.ReactNode }) {
  return (
    <div className="flex justify-between text-ink">
      <dt>{k}</dt>
      <dd>{v}</dd>
    </div>
  );
}
