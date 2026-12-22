"use client";
import { useAuth } from "@/stores/auth";
import type { ApiErrorBody } from "@/types/api";

export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export class ApiError extends Error {
  constructor(
    public status: number,
    public code: string,
    message: string,
    public recovery?: string,
    public metadata?: Record<string, unknown>,
  ) {
    super(message);
  }
}

async function refresh(): Promise<boolean> {
  const { refreshToken, setTokens, logout } = useAuth.getState();
  if (!refreshToken) return false;
  const r = await fetch(`${API_URL}/api/auth/refresh`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ refresh_token: refreshToken }),
  });
  if (!r.ok) {
    logout();
    return false;
  }
  const j = await r.json();
  setTokens(j.access_token, j.refresh_token);
  return true;
}

export async function api<T>(path: string, init: { method?: string; body?: unknown; auth?: boolean } = {}): Promise<T> {
  const doFetch = () => {
    const token = useAuth.getState().accessToken;
    return fetch(`${API_URL}${path}`, {
      method: init.method ?? "GET",
      headers: {
        "Content-Type": "application/json",
        Accept: "application/json",
        ...(init.auth !== false && token ? { Authorization: `Bearer ${token}` } : {}),
      },
      body: init.body !== undefined ? JSON.stringify(init.body) : undefined,
    });
  };
  let r = await doFetch();
  if (r.status === 401 && init.auth !== false && (await refresh())) r = await doFetch();
  const text = await r.text();
  const data = text ? JSON.parse(text) : null;
  if (!r.ok) {
    const e = (data as ApiErrorBody | null)?.error;
    throw new ApiError(r.status, e?.code ?? "HTTP_" + r.status, e?.message ?? r.statusText, e?.recovery, e?.metadata);
  }
  return data as T;
}

/** Minimal SSE client over fetch (EventSource cannot send Authorization headers). */
export async function streamSSE(
  path: string,
  init: { method?: string; body?: unknown; lastEventId?: string; signal?: AbortSignal },
  onEvent: (event: string, data: unknown, id?: string) => void,
): Promise<void> {
  const token = useAuth.getState().accessToken;
  const r = await fetch(`${API_URL}${path}`, {
    method: init.method ?? "GET",
    signal: init.signal,
    headers: {
      Accept: "text/event-stream",
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...(init.lastEventId ? { "Last-Event-ID": init.lastEventId } : {}),
    },
    body: init.body !== undefined ? JSON.stringify(init.body) : undefined,
  });
  if (!r.ok || !r.body) {
    let msg = r.statusText;
    try {
      msg = ((await r.json()) as ApiErrorBody).error.message;
    } catch {}
    throw new ApiError(r.status, "STREAM_FAILED", msg);
  }
  const reader = r.body.getReader();
  const decoder = new TextDecoder();
  let buf = "";
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    buf += decoder.decode(value, { stream: true });
    let idx;
    while ((idx = buf.indexOf("\n\n")) >= 0) {
      const raw = buf.slice(0, idx);
      buf = buf.slice(idx + 2);
      let event = "message";
      let id: string | undefined;
      const data: string[] = [];
      for (const line of raw.split("\n")) {
        if (line.startsWith("event:")) event = line.slice(6).trim();
        else if (line.startsWith("data:")) data.push(line.slice(5).trimStart());
        else if (line.startsWith("id:")) id = line.slice(3).trim();
      }
      if (data.length) {
        try {
          onEvent(event, JSON.parse(data.join("\n")), id);
        } catch {
          onEvent(event, data.join("\n"), id);
        }
      }
    }
  }
}
