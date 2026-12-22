"use client";
import { useRouter } from "next/navigation";

import { ProfileForm } from "@/components/profile-form";
import { useProfile, useRequireAuth } from "@/hooks/use-session";

export default function Onboarding() {
  const { ready } = useRequireAuth();
  const { data } = useProfile(ready);
  const router = useRouter();
  return (
    <div className="mx-auto max-w-2xl px-4 py-10">
      <h1 className="font-display text-3xl font-semibold">Tell Genie about you</h1>
      <p className="mt-1 text-muted">Your diet and allergies are applied to every search, cart and order — by Genie and by any connected AI assistant.</p>
      <div className="mt-6 rounded-2xl bg-white p-6 ring-1 ring-charcoal/8">
        {ready && <ProfileForm profile={data} submitLabel="Start ordering" onSaved={() => router.push("/genie")} />}
      </div>
    </div>
  );
}
