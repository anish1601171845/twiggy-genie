import { ArrowRight, BadgeCheck, Languages, ShieldCheck, Sparkles, Timer } from "lucide-react";
import Link from "next/link";

const FEATURES = [
  { icon: Sparkles, title: "Just say what you crave", body: "“Something spicy under ₹300 in 30 minutes, no peanuts, I’m vegetarian.” Genie handles the rest." },
  { icon: ShieldCheck, title: "Safety in code, not vibes", body: "Diet, allergy, budget and availability rules are enforced by the backend on every step — for Genie and every MCP client." },
  { icon: BadgeCheck, title: "You always confirm", body: "Genie shows the exact bill and waits for your yes. Orders above ₹2,000 need a second approval." },
  { icon: Languages, title: "English, Hindi, Hinglish, Telugu", body: "Type or speak naturally — “Mujhe spicy veg khana chahiye” works too." },
  { icon: Timer, title: "Live tracking", body: "Watch your (simulated) order move from kitchen to doorstep in real time." },
];

export default function Landing() {
  return (
    <div>
      <section className="relative overflow-hidden">
        <div className="pointer-events-none absolute -right-32 -top-32 h-96 w-96 rounded-full bg-brand-200/50 blur-3xl" />
        <div className="mx-auto grid max-w-7xl gap-10 px-4 py-16 md:grid-cols-2 md:py-24">
          <div className="animate-rise">
            <p className="mb-3 inline-flex items-center gap-2 rounded-full bg-white px-3 py-1 text-xs font-medium text-brand-700 ring-1 ring-brand-200">
              <Sparkles className="h-3.5 w-3.5" /> Your AI food companion
            </p>
            <h1 className="font-display text-5xl font-semibold leading-[1.05] md:text-6xl">
              You Crave.<br />Genie Finds.<br /><span className="text-brand-500">You Confirm.</span>
            </h1>
            <p className="mt-5 max-w-md text-lg text-ink">
              Order food in plain language. Genie searches 120 kitchens across six cities, respects every restriction, and never places an order without your yes.
            </p>
            <div className="mt-8 flex flex-wrap gap-3">
              <Link href="/signup" className="inline-flex h-12 items-center gap-2 rounded-full bg-brand-500 px-6 font-medium text-white hover:bg-brand-600">
                Get started <ArrowRight className="h-4 w-4" />
              </Link>
              <Link href="/login" className="inline-flex h-12 items-center rounded-full border border-charcoal/15 bg-white px-6 font-medium hover:bg-brand-50">
                I have an account
              </Link>
            </div>
          </div>
          <div className="animate-rise rounded-3xl bg-charcoal p-5 text-cream shadow-2xl [animation-delay:120ms]" aria-label="Example conversation">
            <div className="space-y-3 text-sm">
              <p className="ml-auto w-fit max-w-[85%] rounded-2xl rounded-br-sm bg-brand-500 px-4 py-2.5">Get me paneer biryani, make it two</p>
              <p className="w-fit max-w-[85%] rounded-2xl rounded-bl-sm bg-white/10 px-4 py-2.5">
                2 × Paneer Biryani from Tiffin Express — <b>₹755.30</b> incl. delivery, fees &amp; GST. ETA ~27 min. Reply <b>yes</b> to place it.
              </p>
              <p className="ml-auto w-fit rounded-2xl rounded-br-sm bg-brand-500 px-4 py-2.5">Actually something less spicy</p>
              <p className="w-fit max-w-[85%] rounded-2xl rounded-bl-sm bg-white/10 px-4 py-2.5">Swapped for a milder biryani (spice 2/5). New total ₹635.60 — want me to place it?</p>
            </div>
          </div>
        </div>
      </section>
      <section className="mx-auto grid max-w-7xl gap-4 px-4 pb-20 sm:grid-cols-2 lg:grid-cols-5">
        {FEATURES.map(({ icon: Icon, title, body }) => (
          <div key={title} className="rounded-2xl bg-white p-5 ring-1 ring-charcoal/8">
            <Icon className="h-6 w-6 text-brand-500" />
            <h2 className="mt-3 font-semibold">{title}</h2>
            <p className="mt-1 text-sm text-muted">{body}</p>
          </div>
        ))}
      </section>
      <footer className="border-t border-charcoal/8 py-6 text-center text-xs text-muted">
        Demo platform. Orders, payments and delivery are simulated. Allergen data comes from restaurant metadata and is not a medical guarantee.
      </footer>
    </div>
  );
}
