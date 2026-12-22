"use client";
import { LogOut, MapPin, Menu, Receipt, Sparkles, User, UtensilsCrossed, X } from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useState } from "react";

import { Logo } from "@/components/logo";
import { useProfile } from "@/hooks/use-session";
import { api } from "@/lib/api";
import { cn } from "@/lib/utils";
import { useAuth } from "@/stores/auth";

const LINKS = [
  { href: "/genie", label: "Genie", icon: Sparkles },
  { href: "/restaurants", label: "Restaurants", icon: UtensilsCrossed },
  { href: "/orders", label: "Orders", icon: Receipt },
  { href: "/profile", label: "Profile", icon: User },
];

export function AppShell({ children }: { children: React.ReactNode }) {
  const token = useAuth((s) => s.accessToken);
  const refresh = useAuth((s) => s.refreshToken);
  const logout = useAuth((s) => s.logout);
  const { data: profile } = useProfile(!!token);
  const path = usePathname();
  const router = useRouter();
  const [open, setOpen] = useState(false);

  async function signOut() {
    try {
      await api("/api/auth/logout", { method: "POST", body: { refresh_token: refresh } });
    } catch {}
    logout();
    router.push("/");
  }

  return (
    <div className="flex min-h-screen flex-col">
      <header className="sticky top-0 z-40 border-b border-charcoal/8 bg-cream/90 backdrop-blur">
        <div className="mx-auto flex h-14 max-w-7xl items-center gap-3 px-4">
          <Link href="/" className="flex items-center gap-2" aria-label="Twiggy Genie home">
            <Logo />
            <span className="font-display text-lg font-semibold">
              Twiggy <span className="text-brand-500">Genie</span>
            </span>
          </Link>
          {token && profile?.city && (
            <span className="ml-2 hidden items-center gap-1 rounded-full bg-white px-2.5 py-1 text-xs text-ink ring-1 ring-charcoal/10 sm:flex">
              <MapPin className="h-3.5 w-3.5 text-brand-500" /> {profile.city}
            </span>
          )}
          <nav className="ml-auto hidden items-center gap-1 md:flex" aria-label="Main">
            {token &&
              LINKS.map(({ href, label, icon: Icon }) => (
                <Link
                  key={href}
                  href={href}
                  className={cn(
                    "flex items-center gap-1.5 rounded-full px-3 py-1.5 text-sm",
                    path?.startsWith(href) ? "bg-charcoal text-cream" : "hover:bg-brand-50",
                  )}
                >
                  <Icon className="h-4 w-4" /> {label}
                </Link>
              ))}
            {token ? (
              <button onClick={signOut} className="ml-1 rounded-full p-2 hover:bg-brand-50" aria-label="Sign out">
                <LogOut className="h-4 w-4" />
              </button>
            ) : (
              <>
                <Link href="/login" className="rounded-full px-3 py-1.5 text-sm hover:bg-brand-50">Log in</Link>
                <Link href="/signup" className="rounded-full bg-brand-500 px-4 py-1.5 text-sm font-medium text-white hover:bg-brand-600">Sign up</Link>
              </>
            )}
          </nav>
          <button className="ml-auto rounded-full p-2 md:hidden" onClick={() => setOpen(!open)} aria-label="Toggle menu" aria-expanded={open}>
            {open ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
          </button>
        </div>
        {open && (
          <nav className="border-t border-charcoal/8 bg-cream px-4 py-2 md:hidden" aria-label="Mobile">
            {(token ? LINKS : [{ href: "/login", label: "Log in", icon: User }, { href: "/signup", label: "Sign up", icon: Sparkles }]).map(
              ({ href, label, icon: Icon }) => (
                <Link key={href} href={href} onClick={() => setOpen(false)} className="flex items-center gap-2 rounded-lg px-2 py-2.5">
                  <Icon className="h-4 w-4" /> {label}
                </Link>
              ),
            )}
            {token && (
              <button onClick={signOut} className="flex w-full items-center gap-2 rounded-lg px-2 py-2.5">
                <LogOut className="h-4 w-4" /> Sign out
              </button>
            )}
          </nav>
        )}
      </header>
      <main className="flex-1">{children}</main>
    </div>
  );
}
