"use client";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { MessageSquarePlus, Send, ShoppingBag, Volume2, VolumeX, X } from "lucide-react";
import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";

import { CartPanel } from "@/components/cart-panel";
import { MessageBubble } from "@/components/chat/message";
import { speak, VOICE_LANGS, VoiceButton } from "@/components/chat/voice";
import { Button } from "@/components/ui/button";
import { useCart, useProfile, useRequireAuth } from "@/hooks/use-session";
import { api, ApiError, streamSSE } from "@/lib/api";
import { cn } from "@/lib/utils";
import { upsertTrace, useChat } from "@/stores/chat";
import type { Cart, ChatMessage, PendingConfirmation } from "@/types/api";

const SUGGESTIONS = [
  "Order something spicy under ₹300 that arrives in 30 minutes, no peanuts, I'm vegetarian",
  "Get me paneer biryani",
  "Recommend something for dinner",
  "Mujhe 300 rupaye ke andar spicy veg khana chahiye",
  "Track my order",
];

export default function GeniePage() {
  const { ready } = useRequireAuth();
  const qc = useQueryClient();
  const { data: profile } = useProfile(ready);
  const { data: cart } = useCart(ready);
  const chat = useChat();
  const [input, setInput] = useState("");
  const [lang, setLang] = useState("en-IN");
  const [voiceOut, setVoiceOut] = useState(false);
  const [cartOpen, setCartOpen] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const endRef = useRef<HTMLDivElement>(null);
  const abortRef = useRef<AbortController | null>(null);

  const sessions = useQuery({
    queryKey: ["sessions"],
    queryFn: () => api<{ sessions: { session_id: string; title: string }[] }>("/api/chat/sessions"),
    enabled: ready,
  });

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth" }); // braces: scrollIntoView may return a Promise in new browsers
  }, [chat.messages]);

  const send = useCallback(
    async (message: string, action?: "approve" | "reject" | "approve_high_value") => {
      if (chat.busy || (!message.trim() && !action)) return;
      setError(null);
      const shown = action === "approve" ? "✅ Yes, place the order" : action === "reject" ? "Not now" : action === "approve_high_value" ? "✅ Approve high-value order" : message;
      chat.push({ role: "user", content: shown });
      chat.push({ role: "assistant", content: "", trace: [], streaming: true });
      chat.setBusy(true);
      setInput("");
      const ctrl = new AbortController();
      abortRef.current = ctrl;
      let reply = "";
      try {
        await streamSSE(
          "/api/chat",
          {
            method: "POST",
            signal: ctrl.signal,
            body: {
              message: action ? "" : message,
              session_id: chat.sessionId,
              action,
              confirmation_id: action ? useChat.getState().pending?.confirmation_id : undefined,
              language: lang === "te-IN" ? "te" : lang === "hi-IN" ? "hinglish" : undefined,
            },
          },
          (event, raw) => {
            const data = raw as Record<string, unknown>;
            if (event === "message_start") chat.setSession(String(data.session_id));
            else if (event === "tool_start")
              chat.patchLast((m) => ({ ...m, trace: upsertTrace(m.trace, { tool: String(data.tool), label: String(data.label), status: "running", arguments: data.arguments as Record<string, unknown> }) }));
            else if (event === "tool_result")
              chat.patchLast((m) => ({ ...m, trace: upsertTrace(m.trace, { tool: String(data.tool), label: "", status: data.ok ? "ok" : "error", summary: String(data.summary ?? ""), duration_ms: Number(data.duration_ms) }) }));
            else if (event === "cart_updated") qc.setQueryData(["cart"], data as unknown as Cart);
            else if (event === "token") {
              reply += String(data.text);
              chat.patchLast((m) => ({ ...m, content: reply }));
            } else if (event === "order_placed") qc.invalidateQueries({ queryKey: ["orders"] });
            else if (event === "error") setError(String(data.message ?? "Something went wrong"));
            else if (event === "message_end") {
              chat.setPending((data.pending as PendingConfirmation | null) ?? null);
              chat.patchLast((m) => ({ ...m, streaming: false, cards: (data.cards as Record<string, unknown>[]) ?? [] }));
              qc.invalidateQueries({ queryKey: ["cart"] });
              qc.invalidateQueries({ queryKey: ["sessions"] });
              if (voiceOut) speak(String(data.reply ?? ""), lang);
            }
          },
        );
      } catch (e) {
        if (!(e instanceof DOMException && e.name === "AbortError")) setError(e instanceof ApiError ? e.message : "Connection lost. Nothing was ordered — please retry.");
        chat.patchLast((m) => ({ ...m, streaming: false, content: m.content || "_Connection interrupted._" }));
      } finally {
        chat.setBusy(false);
      }
    },
    [chat, lang, qc, voiceOut],
  );

  async function openSession(id: string) {
    const s = await api<{ session_id: string; pending: PendingConfirmation | null; messages: { role: "user" | "assistant"; content: string; data?: Record<string, unknown> }[] }>(`/api/chat/sessions/${id}`);
    chat.setSession(s.session_id);
    chat.setPending(s.pending);
    chat.setMessages(s.messages.map((m): ChatMessage => ({ role: m.role, content: m.content, cards: (m.data?.cards as Record<string, unknown>[]) ?? [] })));
  }

  if (!ready) return null;
  const pending = chat.pending;

  return (
    <div className="mx-auto grid h-[calc(100vh-3.5rem)] max-w-7xl grid-cols-1 md:grid-cols-[230px_1fr] lg:grid-cols-[230px_1fr_340px]">
      <aside className="hidden flex-col gap-3 border-r border-charcoal/8 p-3 md:flex" aria-label="Conversations">
        <Button variant="dark" onClick={() => chat.reset()}><MessageSquarePlus className="h-4 w-4" /> New chat</Button>
        <div className="flex-1 overflow-y-auto">
          <p className="px-2 pb-1 text-xs font-semibold uppercase text-muted">History</p>
          {sessions.data?.sessions.map((s) => (
            <button key={s.session_id} onClick={() => openSession(s.session_id)} className={cn("block w-full truncate rounded-lg px-2 py-1.5 text-left text-sm hover:bg-brand-50", s.session_id === chat.sessionId && "bg-brand-50 font-medium")}>
              {s.title}
            </button>
          ))}
        </div>
        {profile && (
          <div className="rounded-xl bg-white p-3 text-xs ring-1 ring-charcoal/8">
            <p className="font-semibold">Your restrictions</p>
            <p className="mt-1 text-muted">{profile.diet} · {profile.allergens.length ? `no ${profile.allergens.join(", ")}` : "no allergies"}</p>
            <p className="text-muted">Budget {profile.default_budget ? `₹${profile.default_budget}` : "—"} · {profile.city}</p>
            <Link href="/profile" className="mt-1 inline-block text-brand-600 underline">Edit</Link>
          </div>
        )}
      </aside>

      <section className="flex min-h-0 flex-col" aria-label="Genie chat">
        <div className="flex-1 space-y-4 overflow-y-auto p-4">
          {chat.messages.length === 0 && (
            <div className="mx-auto mt-10 max-w-lg text-center">
              <h1 className="font-display text-3xl font-semibold">What are you craving?</h1>
              <p className="mt-2 text-sm text-muted">Genie finds safe options, builds your cart and waits for your yes.</p>
              <div className="mt-6 flex flex-wrap justify-center gap-2">
                {SUGGESTIONS.map((s) => (
                  <button key={s} onClick={() => send(s)} className="rounded-full bg-white px-3 py-1.5 text-left text-xs ring-1 ring-charcoal/10 hover:bg-brand-50">{s}</button>
                ))}
              </div>
            </div>
          )}
          {chat.messages.map((m, i) => <MessageBubble key={i} m={m} />)}
          {error && (
            <div role="alert" className="flex items-center gap-2 rounded-xl bg-red-50 p-3 text-sm text-chili">
              {error}
              <button className="ml-auto" onClick={() => setError(null)} aria-label="Dismiss"><X className="h-4 w-4" /></button>
            </div>
          )}
          <div ref={endRef} />
        </div>
        {pending && (
          <div className="mx-4 mb-2 flex flex-wrap items-center gap-2 rounded-xl bg-brand-50 p-2 text-sm ring-1 ring-brand-200 lg:hidden">
            <span className="font-medium">Approve ₹{pending.total}?</span>
            <Button size="sm" disabled={chat.busy} onClick={() => send("", pending.requires_high_value && pending.high_value_prompted ? "approve_high_value" : "approve")}>Yes, place it</Button>
            <Button size="sm" variant="outline" disabled={chat.busy} onClick={() => send("", "reject")}>Not now</Button>
          </div>
        )}
        <form onSubmit={(e) => { e.preventDefault(); send(input); }} className="sticky bottom-0 flex items-center gap-2 border-t border-charcoal/8 bg-cream p-3">
          <VoiceButton lang={lang} onTranscript={setInput} />
          <select value={lang} onChange={(e) => setLang(e.target.value)} aria-label="Voice language" className="hidden h-10 rounded-full border border-charcoal/15 bg-white px-2 text-xs sm:block">
            {VOICE_LANGS.map((l) => <option key={l.code} value={l.code}>{l.label}</option>)}
          </select>
          <label htmlFor="chat-input" className="sr-only">Message Genie</label>
          <input id="chat-input" value={input} onChange={(e) => setInput(e.target.value)} placeholder="Tell Genie what you'd like…" maxLength={2000} className="h-11 flex-1 rounded-full border border-charcoal/15 bg-white px-4 text-sm focus:border-brand-400 focus:outline-none" />
          <button type="button" onClick={() => setVoiceOut(!voiceOut)} aria-pressed={voiceOut} aria-label="Read replies aloud" className="hidden h-10 w-10 items-center justify-center rounded-full hover:bg-brand-50 sm:flex">
            {voiceOut ? <Volume2 className="h-4 w-4" /> : <VolumeX className="h-4 w-4" />}
          </button>
          <Button type="submit" size="icon" disabled={chat.busy || !input.trim()} aria-label="Send"><Send className="h-4 w-4" /></Button>
          <button type="button" onClick={() => setCartOpen(true)} className="relative flex h-10 w-10 items-center justify-center rounded-full bg-white ring-1 ring-charcoal/10 lg:hidden" aria-label="Open cart">
            <ShoppingBag className="h-4 w-4" />
            {!!cart?.item_count && <span className="absolute -right-1 -top-1 rounded-full bg-brand-500 px-1.5 text-[10px] text-white">{cart.item_count}</span>}
          </button>
        </form>
      </section>

      <aside className={cn("overflow-y-auto border-l border-charcoal/8 bg-white lg:block", cartOpen ? "fixed inset-0 z-50 block" : "hidden")} aria-label="Live cart">
        <div className="flex items-center justify-between border-b border-charcoal/8 p-4">
          <h2 className="font-display text-lg font-semibold">Live cart</h2>
          <button className="lg:hidden" onClick={() => setCartOpen(false)} aria-label="Close cart"><X className="h-5 w-5" /></button>
        </div>
        <CartPanel
          pending={pending}
          busy={chat.busy}
          onApprove={() => send("", "approve")}
          onReject={() => send("", "reject")}
          onApproveHighValue={() => send("", "approve_high_value")}
        />
      </aside>
    </div>
  );
}
