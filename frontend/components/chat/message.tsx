"use client";
import { CheckCircle2, ChevronDown, Loader2, XCircle } from "lucide-react";
import { useState } from "react";
import ReactMarkdown from "react-markdown";

import { DietBadge } from "@/components/ui/badge";
import { cn, inr } from "@/lib/utils";
import type { ChatMessage } from "@/types/api";

export function MessageBubble({ m }: { m: ChatMessage }) {
  const [open, setOpen] = useState(false);
  const isUser = m.role === "user";
  return (
    <div className={cn("flex animate-rise", isUser ? "justify-end" : "justify-start")}>
      <div className={cn("max-w-[88%] space-y-2", isUser && "items-end")}>
        {!isUser && m.trace && m.trace.length > 0 && (
          <div className="rounded-xl bg-white/70 text-xs ring-1 ring-charcoal/8">
            <button onClick={() => setOpen(!open)} className="flex w-full items-center gap-2 px-3 py-2 text-left text-muted" aria-expanded={open}>
              {m.trace.some((t) => t.status === "running") ? <Loader2 className="h-3.5 w-3.5 animate-spin text-brand-500" /> : <CheckCircle2 className="h-3.5 w-3.5 text-leaf" />}
              <span className="truncate">{m.trace[m.trace.length - 1].label}</span>
              <span className="ml-auto">{m.trace.length} step{m.trace.length > 1 ? "s" : ""}</span>
              <ChevronDown className={cn("h-3.5 w-3.5 transition", open && "rotate-180")} />
            </button>
            {open && (
              <ol className="space-y-1 border-t border-charcoal/8 px-3 py-2">
                {m.trace.map((t, i) => (
                  <li key={i} className="flex items-start gap-2">
                    {t.status === "running" ? <Loader2 className="mt-0.5 h-3 w-3 animate-spin" /> : t.status === "ok" ? <CheckCircle2 className="mt-0.5 h-3 w-3 text-leaf" /> : <XCircle className="mt-0.5 h-3 w-3 text-chili" />}
                    <div>
                      <p className="font-medium text-ink">{t.label} <code className="text-[10px] text-muted">{t.tool}</code> {t.duration_ms !== undefined && <span className="text-muted">· {t.duration_ms} ms</span>}</p>
                      {t.summary && <p className="text-muted">{t.summary}</p>}
                    </div>
                  </li>
                ))}
              </ol>
            )}
          </div>
        )}
        {(m.content || m.streaming) && (
          <div className={cn("prose-chat rounded-2xl px-4 py-2.5 text-sm leading-relaxed", isUser ? "rounded-br-sm bg-brand-500 text-white" : "rounded-bl-sm bg-white ring-1 ring-charcoal/8")}>
            {/* react-markdown does not render raw HTML: catalogue/user text cannot inject markup */}
            <ReactMarkdown>{(m.content || "…").replace(/([^\n])\n(?!\n|- )/g, "$1  \n")}</ReactMarkdown>
          </div>
        )}
        {m.cards && m.cards.length > 0 && (
          <div className="flex gap-2 overflow-x-auto pb-1">
            {m.cards.slice(0, 5).map((c, i) => <FoodCard key={i} c={c} index={i} />)}
          </div>
        )}
      </div>
    </div>
  );
}

function FoodCard({ c, index }: { c: Record<string, unknown>; index: number }) {
  const dishes = (c.dishes as Record<string, unknown>[] | undefined) ?? [c];
  const d = dishes[0] ?? {};
  return (
    <div className="w-52 shrink-0 rounded-xl bg-white p-3 text-xs ring-1 ring-charcoal/8">
      <p className="text-[10px] font-semibold uppercase text-brand-600">Option {index + 1}</p>
      <p className="mt-0.5 line-clamp-2 font-semibold text-charcoal">{String(d.name ?? c.name ?? "")}</p>
      <p className="text-muted">{String(c.restaurant ?? (c.type === "restaurant" ? c.name : "") ?? "")}</p>
      <div className="mt-1.5 flex flex-wrap items-center gap-1">
        {typeof d.diet === "string" && <DietBadge diet={d.diet} jain={Boolean(d.jain_friendly)} />}
        {typeof d.spice_level === "number" && <span>🌶 {d.spice_level}/5</span>}
      </div>
      <p className="mt-1 text-muted">{Array.isArray(d.allergens) && d.allergens.length ? `Contains ${(d.allergens as string[]).join(", ")}` : "No allergens declared"}</p>
      <p className="mt-1.5 flex justify-between font-medium">
        <span>{typeof d.price === "number" ? inr(d.price) : ""}</span>
        <span className="text-muted">{String(d.eta_minutes ?? c.eta_minutes ?? "")} min</span>
      </p>
    </div>
  );
}
