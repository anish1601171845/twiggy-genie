"use client";
import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";

import { Button } from "@/components/ui/button";
import { FieldError, Input, Label, Select } from "@/components/ui/input";
import { api, ApiError } from "@/lib/api";
import { ALLERGENS, CITIES, DIETS } from "@/lib/constants";
import type { Profile } from "@/types/api";

const schema = z.object({
  name: z.string().max(120).optional(),
  city: z.enum(CITIES as [string, ...string[]], { message: "Pick a city" }),
  diet: z.enum(["veg", "jain", "eggetarian", "nonveg"]),
  allergens: z.array(z.string()),
  default_budget: z.union([z.coerce.number().positive().max(100000), z.literal("")]).optional(),
  spice_preference: z.enum(["", "low", "medium", "high"]).optional(),
});
type Values = z.input<typeof schema>;

export function ProfileForm({ profile, onSaved, submitLabel = "Save profile" }: { profile?: Profile; onSaved?: () => void; submitLabel?: string }) {
  const qc = useQueryClient();
  const [msg, setMsg] = useState<string | null>(null);
  const { register, handleSubmit, reset, formState } = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: { diet: "veg", allergens: [], city: "Hyderabad" },
  });
  useEffect(() => {
    if (profile)
      reset({
        name: profile.name,
        city: profile.city ?? "Hyderabad",
        diet: profile.diet,
        allergens: profile.allergens,
        default_budget: profile.default_budget ?? "",
        spice_preference: (profile.spice_preference as Values["spice_preference"]) ?? "",
      });
  }, [profile, reset]);

  const save = useMutation({
    mutationFn: (v: Values) =>
      api<Profile>("/api/profile", {
        method: "PATCH",
        body: {
          name: v.name,
          city: v.city,
          diet: v.diet,
          allergens: v.allergens,
          default_budget: v.default_budget === "" || v.default_budget === undefined ? undefined : Number(v.default_budget),
          spice_preference: v.spice_preference || undefined,
        },
      }),
    onSuccess: (p) => {
      qc.setQueryData(["profile"], p);
      qc.invalidateQueries({ queryKey: ["cart"] });
      setMsg("Saved. Any open order preview was invalidated because your restrictions changed.");
      onSaved?.();
    },
    onError: (e) => setMsg(e instanceof ApiError ? e.message : "Could not save"),
  });

  return (
    <form onSubmit={handleSubmit((v) => save.mutate(v))} className="space-y-5" noValidate>
      <div className="grid gap-4 sm:grid-cols-2">
        <div>
          <Label htmlFor="name">Name</Label>
          <Input id="name" {...register("name")} />
        </div>
        <div>
          <Label htmlFor="city">City</Label>
          <Select id="city" {...register("city")}>
            {CITIES.map((c) => <option key={c}>{c}</option>)}
          </Select>
          <FieldError>{formState.errors.city?.message}</FieldError>
        </div>
      </div>
      <fieldset>
        <legend className="mb-2 text-sm font-medium text-ink">Diet</legend>
        <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
          {DIETS.map((d) => (
            <label key={d.value} className="flex cursor-pointer items-center gap-2 rounded-xl border border-charcoal/12 bg-white px-3 py-2 text-sm has-[:checked]:border-brand-500 has-[:checked]:bg-brand-50">
              <input type="radio" value={d.value} {...register("diet")} className="accent-brand-500" /> {d.label}
            </label>
          ))}
        </div>
      </fieldset>
      <fieldset>
        <legend className="mb-1 text-sm font-medium text-ink">Allergies (always enforced)</legend>
        <p className="mb-2 text-xs text-muted">Genie never removes these during ordering. Dishes without allergen information for an allergy are hidden.</p>
        <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
          {ALLERGENS.map((a) => (
            <label key={a.value} className="flex cursor-pointer items-center gap-2 rounded-xl border border-charcoal/12 bg-white px-3 py-2 text-sm has-[:checked]:border-chili has-[:checked]:bg-red-50">
              <input type="checkbox" value={a.value} {...register("allergens")} className="accent-chili" /> {a.label}
            </label>
          ))}
        </div>
      </fieldset>
      <div className="grid gap-4 sm:grid-cols-2">
        <div>
          <Label htmlFor="budget">Default budget (₹, final total)</Label>
          <Input id="budget" type="number" min={1} step="1" placeholder="e.g. 500" {...register("default_budget")} />
          <FieldError>{formState.errors.default_budget?.message as string | undefined}</FieldError>
        </div>
        <div>
          <Label htmlFor="spice">Spice preference</Label>
          <Select id="spice" {...register("spice_preference")}>
            <option value="">No preference</option>
            <option value="low">Mild</option>
            <option value="medium">Medium</option>
            <option value="high">Spicy</option>
          </Select>
        </div>
      </div>
      {msg && <p role="status" className="rounded-lg bg-brand-50 p-2 text-sm">{msg}</p>}
      <Button type="submit" size="lg" disabled={save.isPending}>{submitLabel}</Button>
    </form>
  );
}
