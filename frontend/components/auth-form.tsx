"use client";
import { zodResolver } from "@hookform/resolvers/zod";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";

import { Logo } from "@/components/logo";
import { Button } from "@/components/ui/button";
import { FieldError, Input, Label } from "@/components/ui/input";
import { api, ApiError } from "@/lib/api";
import { useAuth } from "@/stores/auth";

const schema = z.object({
  name: z.string().max(120).optional(),
  email: z.string().email("Enter a valid email"),
  password: z.string().min(8, "At least 8 characters").max(128),
});
type Values = z.infer<typeof schema>;

export function AuthForm({ mode }: { mode: "login" | "signup" }) {
  const setTokens = useAuth((s) => s.setTokens);
  const router = useRouter();
  const [error, setError] = useState<string | null>(null);
  const { register, handleSubmit, formState } = useForm<Values>({ resolver: zodResolver(schema) });

  const onSubmit = handleSubmit(async (v) => {
    setError(null);
    try {
      const path = mode === "login" ? "/api/auth/login" : "/api/auth/register";
      const body = mode === "login" ? { email: v.email, password: v.password } : { ...v, name: v.name ?? "" };
      const t = await api<{ access_token: string; refresh_token: string }>(path, { method: "POST", body, auth: false });
      setTokens(t.access_token, t.refresh_token);
      router.push(mode === "signup" ? "/onboarding" : "/genie");
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Something went wrong");
    }
  });

  return (
    <div className="mx-auto max-w-sm px-4 py-16">
      <div className="mb-6 flex flex-col items-center text-center">
        <Logo className="h-12 w-12" />
        <h1 className="mt-3 font-display text-3xl font-semibold">{mode === "login" ? "Welcome back" : "Create your account"}</h1>
      </div>
      <form onSubmit={onSubmit} className="space-y-4 rounded-2xl bg-white p-6 ring-1 ring-charcoal/8" noValidate>
        {mode === "signup" && (
          <div>
            <Label htmlFor="name">Name</Label>
            <Input id="name" autoComplete="name" {...register("name")} />
          </div>
        )}
        <div>
          <Label htmlFor="email">Email</Label>
          <Input id="email" type="email" autoComplete="email" {...register("email")} />
          <FieldError>{formState.errors.email?.message}</FieldError>
        </div>
        <div>
          <Label htmlFor="password">Password</Label>
          <Input id="password" type="password" autoComplete={mode === "login" ? "current-password" : "new-password"} {...register("password")} />
          <FieldError>{formState.errors.password?.message}</FieldError>
        </div>
        {error && <p role="alert" className="rounded-lg bg-red-50 p-2 text-sm text-chili">{error}</p>}
        <Button type="submit" className="w-full" size="lg" disabled={formState.isSubmitting}>
          {mode === "login" ? "Log in" : "Sign up"}
        </Button>
        <p className="text-center text-sm text-muted">
          {mode === "login" ? (
            <>New here? <Link className="text-brand-600 underline" href="/signup">Create an account</Link></>
          ) : (
            <>Already have an account? <Link className="text-brand-600 underline" href="/login">Log in</Link></>
          )}
        </p>
      </form>
    </div>
  );
}
