import { AlertTriangle, CheckCircle2, HelpCircle, ShieldCheck } from "lucide-react";

import type { Cart } from "@/types/api";

/** Shows which deterministic checks passed; distinguishes declared vs unknown allergen data. */
export function SafetyPanel({ cart, confirmationState }: { cart: Cart; confirmationState: string }) {
  const codes = new Set(cart.validation.problems.map((p) => p.code));
  const unknown = cart.items.some((i) => i.allergen_information_status === "unknown");
  const rows = [
    { label: `Diet: ${cart.constraints.diet}`, ok: !codes.has("DIET_VIOLATION") },
    {
      label: cart.constraints.allergens.length ? `Avoiding ${cart.constraints.allergens.join(", ")}` : "No allergies on profile",
      ok: !codes.has("ALLERGEN_VIOLATION") && !codes.has("ALLERGEN_INFORMATION_UNKNOWN"),
      unknown,
    },
    { label: cart.constraints.budget_paise ? `Budget ₹${cart.constraints.budget_paise / 100}` : "No budget set", ok: !codes.has("BUDGET_EXCEEDED") },
    { label: "Open & available", ok: !codes.has("RESTAURANT_CLOSED") && !codes.has("DISH_UNAVAILABLE") },
    ...(cart.constraints.max_eta_minutes ? [{ label: `Arrives within ${cart.constraints.max_eta_minutes} min`, ok: !codes.has("ETA_EXCEEDED") }] : []),
  ];
  return (
    <div className="rounded-xl bg-cream p-3 text-xs" aria-label="Safety checks">
      <p className="mb-2 flex items-center gap-1.5 font-semibold text-ink"><ShieldCheck className="h-4 w-4 text-leaf" /> Safety checks (server-verified)</p>
      <ul className="space-y-1">
        {rows.map((r) => (
          <li key={r.label} className="flex items-center gap-1.5">
            {r.ok ? <CheckCircle2 className="h-3.5 w-3.5 text-leaf" /> : <AlertTriangle className="h-3.5 w-3.5 text-chili" />}
            <span>{r.label}</span>
            {"unknown" in r && r.unknown && <HelpCircle className="h-3.5 w-3.5 text-amber-600" aria-label="some allergen info unknown" />}
          </li>
        ))}
        <li className="flex items-center gap-1.5 text-muted">Confirmation: {confirmationState}</li>
      </ul>
      <p className="mt-2 text-[11px] text-muted">Allergen data comes from restaurant metadata and is not a medical guarantee.</p>
    </div>
  );
}
