import { cva, type VariantProps } from "class-variance-authority";
import * as React from "react";

import { cn } from "@/lib/utils";

const badgeVariants = cva("inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-xs font-medium", {
  variants: {
    tone: {
      neutral: "bg-cream-2 text-ink",
      veg: "bg-green-50 text-leaf ring-1 ring-green-200",
      egg: "bg-amber-50 text-amber-700 ring-1 ring-amber-200",
      nonveg: "bg-red-50 text-chili ring-1 ring-red-200",
      warn: "bg-amber-100 text-amber-800",
      danger: "bg-red-100 text-red-800",
      ok: "bg-green-100 text-green-800",
      brand: "bg-brand-100 text-brand-700",
    },
  },
  defaultVariants: { tone: "neutral" },
});

export function Badge({ className, tone, ...props }: React.HTMLAttributes<HTMLSpanElement> & VariantProps<typeof badgeVariants>) {
  return <span className={cn(badgeVariants({ tone }), className)} {...props} />;
}

export function DietBadge({ diet, jain }: { diet: string; jain?: boolean }) {
  const tone = diet === "veg" ? "veg" : diet === "egg" ? "egg" : "nonveg";
  return (
    <Badge tone={tone} aria-label={`${diet} dish`}>
      <span className={cn("h-2 w-2 rounded-sm border", tone === "veg" ? "border-leaf bg-leaf" : tone === "egg" ? "border-amber-600 bg-amber-500" : "border-chili bg-chili")} />
      {diet}
      {jain ? " · Jain" : ""}
    </Badge>
  );
}
