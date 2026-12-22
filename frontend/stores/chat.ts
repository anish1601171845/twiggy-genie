"use client";
import { create } from "zustand";

import type { ChatMessage, PendingConfirmation, TraceStep } from "@/types/api";

interface ChatState {
  sessionId: string | null;
  messages: ChatMessage[];
  pending: PendingConfirmation | null;
  busy: boolean;
  setSession: (id: string | null) => void;
  setMessages: (m: ChatMessage[]) => void;
  push: (m: ChatMessage) => void;
  patchLast: (fn: (m: ChatMessage) => ChatMessage) => void;
  setPending: (p: PendingConfirmation | null) => void;
  setBusy: (b: boolean) => void;
  reset: () => void;
}

export const useChat = create<ChatState>()((set) => ({
  sessionId: null,
  messages: [],
  pending: null,
  busy: false,
  setSession: (sessionId) => set({ sessionId }),
  setMessages: (messages) => set({ messages }),
  push: (m) => set((s) => ({ messages: [...s.messages, m] })),
  patchLast: (fn) => set((s) => ({ messages: s.messages.map((m, i) => (i === s.messages.length - 1 ? fn(m) : m)) })),
  setPending: (pending) => set({ pending }),
  setBusy: (busy) => set({ busy }),
  reset: () => set({ sessionId: null, messages: [], pending: null, busy: false }),
}));

export function upsertTrace(trace: TraceStep[] | undefined, step: TraceStep): TraceStep[] {
  const t = [...(trace ?? [])];
  const i = t.findLastIndex((x) => x.tool === step.tool && x.status === "running");
  if (step.status !== "running" && i >= 0) t[i] = { ...t[i], ...step, label: t[i].label };
  else t.push(step);
  return t;
}
