"use client";
import { create } from "zustand";
import { persist } from "zustand/middleware";

interface AuthState {
  accessToken: string | null;
  refreshToken: string | null;
  setTokens: (access: string, refresh?: string | null) => void;
  logout: () => void;
}

// Tokens live in localStorage for this demo (documented trade-off in SECURITY.md): the app renders
// only escaped text / sanitized Markdown, and access tokens are short-lived with rotating refresh tokens.
export const useAuth = create<AuthState>()(
  persist(
    (set) => ({
      accessToken: null,
      refreshToken: null,
      setTokens: (access, refresh) => set((s) => ({ accessToken: access, refreshToken: refresh ?? s.refreshToken })),
      logout: () => set({ accessToken: null, refreshToken: null }),
    }),
    { name: "twiggy-auth" },
  ),
);
