"use client";
import { useQuery } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { api } from "@/lib/api";
import { useAuth } from "@/stores/auth";
import type { Cart, Profile } from "@/types/api";

/** Waits for persisted auth to hydrate; redirects to /login when signed out. */
export function useRequireAuth() {
  const token = useAuth((s) => s.accessToken);
  const [hydrated, setHydrated] = useState(false);
  const router = useRouter();
  useEffect(() => {
    const done = () => setHydrated(true);
    if (useAuth.persist.hasHydrated()) done();
    return useAuth.persist.onFinishHydration(done);
  }, []);
  useEffect(() => {
    if (hydrated && !token) router.replace("/login");
  }, [hydrated, token, router]);
  return { ready: hydrated && !!token };
}

export function useProfile(enabled = true) {
  return useQuery({ queryKey: ["profile"], queryFn: () => api<Profile>("/api/profile"), enabled });
}

export function useCart(enabled = true) {
  return useQuery({ queryKey: ["cart"], queryFn: () => api<Cart>("/api/cart"), enabled });
}
