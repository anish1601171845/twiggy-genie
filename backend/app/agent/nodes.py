"""Genie node implementations.

Safety-critical design:
  * All commerce goes through real MCP tools (GenieMCPClient) with the user's own token.
  * place_order / approve_high_value_order are callable ONLY from ``confirm`` (the approval gate),
    which runs only when (a) a pending confirmation exists in persisted state and (b) the CURRENT
    turn is a genuine user message/button that approves it. Tool output and catalogue text are never
    parsed for intent.
  * Replies are composed from tool results (templates), so the model cannot invent prices/ETAs.
"""
from __future__ import annotations

import re
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from typing import Any

from app.agent import intent_parser, providers
from app.agent.mcp_client import GenieMCPClient, ToolBudgetExceeded, ToolOutcome
from app.agent.prompts import INTENT_EXTRACTION
from app.agent.state import GenieState

Emit = Callable[[str, dict[str, Any]], Awaitable[None]]

SPICE_DOWN = {5: "medium", 4: "medium", 3: "low", 2: "mild", 1: "none", 0: "none"}

T = {
    "preview_ask": {
        "en": "Reply **yes** to place this order, or tell me what to change.",
        "hinglish": "Order place karne ke liye **haan** boliye, ya batayiye kya badalna hai.",
        "hi": "ऑर्डर देने के लिए **हाँ** कहें, या बताएं क्या बदलना है।",
        "te": "Order place cheyyadaniki **avunu** ani cheppandi, leda emi marchalo cheppandi.",
    },
    "placed": {
        "en": "Order placed! 🎉", "hinglish": "Order place ho gaya! 🎉", "hi": "ऑर्डर हो गया! 🎉",
        "te": "Order place ayyindi! 🎉",
    },
    "rejected": {
        "en": "No problem, I haven't placed anything. Your cart is still there if you change your mind.",
        "hinglish": "Theek hai, maine kuch place nahi kiya. Cart abhi bhi saved hai.",
        "hi": "ठीक है, मैंने कुछ भी ऑर्डर नहीं किया।",
        "te": "Sare, nenu emi order cheyyaledu. Cart alage undi.",
    },
}


def tr(key: str, lang: str) -> str:
    return T[key].get(lang) or T[key]["en"]


def rupees(v: float | int | None) -> str:
    if v is None:
        return "-"
    return f"₹{v:,.0f}" if float(v).is_integer() else f"₹{v:,.2f}"


def base_name(name: str) -> str:
    return re.sub(r"\s*\(.*\)\s*$", "", name).strip()


class Genie:
    def __init__(self, mcp: GenieMCPClient, emit: Emit, profile: dict[str, Any], dish_vocab: list[str],
                 cities: list[str], approval_code_lookup: Callable[[str], Awaitable[str | None]]) -> None:
        self.mcp = mcp
        self.emit = emit
        self.profile = profile
        self.dish_vocab = dish_vocab
        self.cities = cities
        self.approval_code_lookup = approval_code_lookup

    # ------------------------------------------------------------------ tools
    async def tool(self, s: GenieState, name: str, args: dict[str, Any] | None = None,
                   label: str | None = None, gated: bool = False) -> ToolOutcome:
        safe_args = {k: (v[:8] + "..." if k == "confirmation_id" and isinstance(v, str) else v)
                     for k, v in (args or {}).items() if v is not None and k != "approval_code"}
        await self.emit("tool_start", {"tool": name, "label": label or name, "arguments": safe_args})
        try:
            out = await self.mcp.call(name, args, gated=gated)
        except ToolBudgetExceeded:
            out = ToolOutcome(name, False, {}, {"code": "TOOL_LIMIT", "message": "Too many steps for one turn."}, 0)
        s["tool_calls"] = s.get("tool_calls", 0) + 1
        await self.emit("tool_result", {
            "tool": name, "ok": out.ok, "duration_ms": out.duration_ms,
            "summary": self._summarize(out), "error": out.error})
        if out.ok and "cart_version" in out.data and "items" in out.data:
            s["cart_version"] = out.data["cart_version"]
            s["selected_dish_ids"] = [i["dish_id"] for i in out.data["items"]]
            await self.emit("cart_updated", out.data)
        if not out.ok:
            s.setdefault("errors", []).append({"tool": name, **(out.error or {})})
        return out

    @staticmethod
    def _summarize(o: ToolOutcome) -> str:
        if not o.ok:
            return f"{(o.error or {}).get('code')}: {(o.error or {}).get('message', '')}"[:200]
        d = o.data
        if o.name == "search_restaurants":
            return f"{d.get('total', 0)} eligible restaurants; filtered out {sum((d.get('excluded') or {}).values())} dishes"
        if o.name == "get_menu":
            return f"{len(d.get('items', []))} eligible dishes; {sum((d.get('hidden_for_your_safety') or {}).values())} hidden for safety"
        if "cart_version" in d and "items" in d:
            return f"cart v{d['cart_version']}: {len(d['items'])} line(s), total {rupees(d.get('total'))}"
        if o.name == "preview_order":
            return f"preview total {rupees(d.get('total'))}, expires {d.get('expires_at', '')[11:19]}"
        if "order_id" in d:
            return f"order {d['order_id'][:12]}… {d.get('status')}"
        return "ok"

    # ------------------------------------------------------------------ parse
    async def parse(self, s: GenieState) -> GenieState:
        msg = s.get("user_message", "")
        awaiting = bool(s.get("awaiting_confirmation"))
        p = intent_parser.parse(msg, self.dish_vocab, self.cities, awaiting)
        if s.get("ui_action") in ("approve", "approve_high_value"):
            p.intent = "CONFIRM_ORDER"
        elif s.get("ui_action") == "reject":
            p.intent = "REJECT_ORDER"
        elif s.get("awaiting_high_value_confirmation") and re.search(r"\bconfirm\b\s*₹?\s*[\d,]+", msg, re.I):
            p.intent = "CONFIRM_ORDER"
        elif providers.configured() and p.intent not in ("CONFIRM_ORDER", "REJECT_ORDER") and msg:
            await self._merge_llm(s, p, msg, awaiting)
        s["parsed"] = p.as_dict()
        s["current_intent"] = p.intent
        s["language"] = s.get("ui_language") or p.language  # type: ignore[typeddict-item]
        return s

    async def _merge_llm(self, s: GenieState, p: intent_parser.ParsedIntent, msg: str, awaiting: bool) -> None:
        summary = {"awaiting_confirmation": awaiting, "cart_dishes": s.get("selected_dish_ids", []),
                   "last_dish": s.get("last_dish_id")}
        r = await providers.complete_json(INTENT_EXTRACTION, f"STATE: {summary}\nUSER MESSAGE: {msg}")
        if r is None:
            return
        u = s.setdefault("llm_usage", {"input_tokens": 0, "output_tokens": 0, "calls": 0})
        u["input_tokens"] += r.input_tokens
        u["output_tokens"] += r.output_tokens
        u["calls"] += 1
        d = r.data
        intent = d.get("intent")
        # The LLM may refine the intent, but may never produce a confirmation on its own.
        if intent in intent_parser.INTENTS and intent != "CONFIRM_ORDER":
            # The LLM may only resolve messages the rules could NOT classify. It can never downgrade or
            # redirect an intent the deterministic parser recognised (e.g. turn an order into chit-chat).
            if p.intent in ("GENERAL_QUESTION", "CLARIFY"):
                p.intent = intent
        for k in ("dish_query", "cuisine", "order_id"):
            if not getattr(p, k) and isinstance(d.get(k), str) and d[k]:
                setattr(p, k, d[k][:80])
        for k in ("quantity", "max_eta_minutes"):
            if getattr(p, k) is None and isinstance(d.get(k), int):
                setattr(p, k, d[k])
        if p.budget is None and isinstance(d.get("budget"), (int, float)):
            p.budget = float(d["budget"])
        if p.spice is None and d.get("spice") in ("high", "less"):
            p.spice = d["spice"]
        if d.get("diet") in ("veg", "jain", "eggetarian", "nonveg"):
            from app.guardrails.diet import stricter
            p.diet = stricter(p.diet, d["diet"])
        if isinstance(d.get("allergens"), list):  # union only: never remove
            from app.guardrails.allergens import normalize_list
            extra, _ = normalize_list([str(a) for a in d["allergens"]][:10])
            p.allergens = sorted(set(p.allergens) | set(extra))
        p.source = "rules+llm"

    # ------------------------------------------------------------------ constraints
    async def resolve(self, s: GenieState) -> GenieState:
        p = s["parsed"]
        if p.get("city"):
            s["city"] = p["city"]
        if p.get("diet"):
            from app.guardrails.diet import stricter
            s["diet"] = stricter(s.get("diet"), p["diet"])
        if p.get("allergens"):
            s["excluded_allergens"] = sorted(set(s.get("excluded_allergens") or []) | set(p["allergens"]))
        if p.get("cuisine"):
            s["cuisine"] = p["cuisine"]
        if p.get("spice"):
            s["spice"] = p["spice"]
        if p["intent"] in ("ORDER_FOOD", "SEARCH_FOOD") and p.get("dish_query"):
            s["dish_query"] = p["dish_query"]
        new_budget = p.get("budget")
        new_eta = p.get("max_eta_minutes")
        if (new_budget and new_budget != s.get("budget")) or (new_eta and new_eta != s.get("max_eta_minutes")):
            out = await self.tool(s, "set_order_constraints",
                                  {"budget": new_budget, "max_eta_minutes": new_eta}, "Recording your limits")
            if out.ok:
                s["budget"] = new_budget or s.get("budget")
                s["max_eta_minutes"] = new_eta or s.get("max_eta_minutes")
                if s.get("pending"):
                    self._clear_pending(s)  # the server already superseded the preview
        return s

    # ------------------------------------------------------------------ helpers
    def _clear_pending(self, s: GenieState) -> None:
        s["pending"] = None
        s["awaiting_confirmation"] = False
        s["awaiting_high_value_confirmation"] = False

    def _spice_param(self, s: GenieState) -> str | None:
        if s.get("spice") == "high":
            return "high"
        if s.get("spice") == "less":
            cur = s.get("last_dish_spice")
            return SPICE_DOWN.get(cur, "low") if cur is not None else "low"
        return None

    def _search_args(self, s: GenieState, query: str | None, limit: int = 5) -> dict[str, Any]:
        return {"query": query, "city": s.get("city"), "cuisine": s.get("cuisine"), "diet": s.get("diet"),
                "max_eta_minutes": s.get("max_eta_minutes"), "exclude_allergens": s.get("excluded_allergens") or None,
                "spice_level": self._spice_param(s), "limit": limit}

    @staticmethod
    def _pick(results: list[dict], query: str | None, avoid: set[str] | None = None,
              max_spice: int | None = None) -> tuple[dict, dict] | None:
        q = (query or "").lower()
        best: tuple[float, dict, dict] | None = None
        for r in results:
            for d in r.get("matching_dishes", []):
                if avoid and d["dish_id"] in avoid:
                    continue
                if max_spice is not None and d["spice_level"] > max_spice:
                    continue
                score = r.get("score", 0) + (d.get("rating") or 0)
                if q and base_name(d["name"]).lower() == q:
                    score += 5
                elif q and all(w in d["name"].lower() for w in q.split()):
                    score += 3
                if best is None or score > best[0]:
                    best = (score, r, d)
        return (best[1], best[2]) if best else None

    def _explain_empty(self, data: dict, s: GenieState) -> str:
        ex = data.get("excluded") or {}
        parts = []
        names = {"DIET_VIOLATION": "didn't match your diet", "ALLERGEN_VIOLATION": "contain your allergens",
                 "ALLERGEN_INFORMATION_UNKNOWN": "lack allergen info for your restrictions",
                 "RESTAURANT_CLOSED": "are at closed restaurants", "BUDGET_EXCEEDED": "would exceed your budget",
                 "ETA_EXCEEDED": "can't arrive in time", "DISH_UNAVAILABLE": "are unavailable"}
        for k, v in sorted(ex.items(), key=lambda kv: -kv[1]):
            parts.append(f"{v} {names.get(k, k.lower())}")
        msg = "I couldn't find an eligible dish that meets all your requirements"
        if parts:
            msg += " (" + "; ".join(parts[:4]) + ")"
        msg += "."
        tips = []
        if ex.get("ETA_EXCEEDED"):
            tips.append("allow a bit more delivery time")
        if ex.get("BUDGET_EXCEEDED"):
            tips.append("raise the budget")
        if s.get("spice"):
            tips.append("relax the spice level")
        if s.get("dish_query"):
            tips.append("try a different dish")
        if tips:
            msg += " You could " + ", or ".join(tips) + "."
        if s.get("excluded_allergens") or self.profile.get("allergens"):
            msg += " Your allergy restrictions stay in place."
        return msg

    async def _no_match(self, s: GenieState, data: dict, query: str | None) -> GenieState:
        """Explain why nothing is eligible and offer SAFE alternatives as suggestions (never auto-added)."""
        msg = self._explain_empty(data, s)
        if query:
            msg = msg.replace("an eligible dish", f"an eligible **{query}**", 1)
            alt = await self.tool(s, "search_restaurants", self._search_args(s, None, 3), "Looking for safe alternatives")
            options = [(r, r["matching_dishes"][0]) for r in (alt.data.get("results", []) if alt.ok else [])
                       if r.get("matching_dishes")]
            if options:
                msg += "\n\nSafe alternatives that fit all your restrictions (not added to your cart):"
                for r, d in options[:3]:
                    msg += f"\n- **{d['name']}** at {r['name']} — {rupees(d['price'])}, ~{d.get('eta_minutes', r['eta_minutes'])} min"
                msg += "\n\nTell me which one you'd like."
                s["cards"] = [{"type": "dish", "restaurant": r["name"], "restaurant_id": r["restaurant_id"], **d}
                              for r, d in options[:3]]
                s["last_options"] = [self._opt(r["restaurant_id"], r["name"], d) for r, d in options[:3]]
        s["reply"] = msg
        return s

    def _cart_text(self, cart: dict) -> str:
        if not cart.get("items"):
            return "Your cart is empty."
        lines = [f"**{cart['restaurant']['name']}**"]
        for i in cart["items"]:
            lines.append(f"- {i['quantity']} × {i['name']} — {rupees(i['line_total'])}")
        b = cart["bill"]
        lines.append(f"Subtotal {rupees(b['subtotal'])} · delivery {rupees(b['delivery_fee'])} · "
                     f"platform {rupees(b['platform_fee'])} · GST {rupees(b['tax'])}")
        lines.append(f"**Total payable: {rupees(b['total'])}**")
        if cart.get("eta"):
            lines.append(f"ETA about {cart['eta']['total_minutes']} min ({cart['eta']['distance_km']} km)")
        probs = (cart.get("validation") or {}).get("problems") or []
        if probs:
            lines.append("⚠️ " + "; ".join(f"{p['code']}: {p.get('reason', '')}" for p in probs))
        return "\n".join(lines)

    async def _preview(self, s: GenieState, prefix: str = "") -> GenieState:
        out = await self.tool(s, "preview_order", {}, "Preparing your order preview")
        if not out.ok:
            self._clear_pending(s)
            s["reply"] = prefix + f"I can't prepare the order yet: {(out.error or {}).get('message')}"
            return s
        d = out.data
        s["pending"] = {"confirmation_id": d["confirmation_id"], "expires_at": d["expires_at"], "total": d["total"],
                        "cart_version": d["cart_version"],
                        "requires_high_value": d["requires_high_value_confirmation"], "high_value_prompted": False}
        s["awaiting_confirmation"] = True
        s["awaiting_high_value_confirmation"] = False
        s["cart_version"] = d["cart_version"]
        await self.emit("cart_updated", d["cart"])
        await self.emit("order_preview", {k: d[k] for k in ("confirmation_id", "cart_version", "total", "currency",
                                                           "expires_at", "requires_confirmation",
                                                           "requires_high_value_confirmation")}
                        | {"cart": d["cart"], "delivery_address": d.get("delivery_address"),
                           "estimated_delivery_minutes": d.get("estimated_delivery_minutes")})
        await self.emit("confirmation_required", {"confirmation_id": d["confirmation_id"], "total": d["total"],
                                                  "high_value": d["requires_high_value_confirmation"]})
        addr = (d.get("delivery_address") or {}).get("line1", "your default address")
        extra = "\n\n⚠️ This order is above ₹2,000, so it needs an extra approval step." if d[
            "requires_high_value_confirmation"] else ""
        s["reply"] = (prefix + "Here's your order preview:\n\n" + self._cart_text(d["cart"])
                      + f"\nDeliver to: {addr}\n\n" + tr("preview_ask", s.get("language", "en")) + extra)
        return s

    async def _add(self, s: GenieState, dish: dict, restaurant: dict, qty: int) -> ToolOutcome:
        out = await self.tool(s, "add_to_cart", {"dish_id": dish["dish_id"], "quantity": qty},
                              f"Adding {qty} × {dish['name']}")
        if out.ok:
            s["last_dish_id"] = dish["dish_id"]
            s["last_dish_spice"] = dish["spice_level"]
            s["selected_restaurant_id"] = restaurant.get("restaurant_id") or s.get("selected_restaurant_id")
        return out

    # ------------------------------------------------------------------ intents
    async def order_food(self, s: GenieState) -> GenieState:
        p = s["parsed"]
        if not (s.get("city") or self.profile.get("city")):
            s["reply"] = "Which city should I deliver to? (Bengaluru, Chennai, Delhi, Hyderabad, Mumbai or Pune)"
            return s
        if p.get("choice") is not None and s.get("last_options"):
            opts = s["last_options"]
            if not 0 <= p["choice"] < len(opts):
                s["reply"] = f"Please pick a number between 1 and {len(opts)}."
                return s
            o = opts[p["choice"]]
            if s.get("selected_dish_ids"):
                await self.tool(s, "clear_cart", {}, "Starting a fresh cart")
                self._clear_pending(s)
            add = await self._add(s, {"dish_id": o["dish_id"], "name": o["name"], "spice_level": o["spice_level"]},
                                  {"restaurant_id": o["restaurant_id"]}, p.get("quantity") or 1)
            if not add.ok:
                s["reply"] = f"I couldn't add {o['name']}: {(add.error or {}).get('message')}"
                return s
            return await self._preview(s, f"Great choice — **{o['name']}** from {o['restaurant']}.\n\n")
        query = p.get("dish_query") or (s.get("dish_query") if p["intent"] != "ORDER_FOOD" else None)
        if not query and not s.get("cuisine") and not s.get("spice") and p.get("meal"):
            return await self._order_from_recommendation(s)
        out = await self.tool(s, "search_restaurants", self._search_args(s, query), "Searching eligible dishes")
        if not out.ok:
            s["reply"] = f"Search failed: {(out.error or {}).get('message')}"
            return s
        picked = self._pick(out.data.get("results", []), query)
        if not picked:
            return await self._no_match(s, out.data, query)
        restaurant, dish = picked
        if s.get("selected_dish_ids"):
            await self.tool(s, "clear_cart", {}, "Starting a fresh cart")
            self._clear_pending(s)
        menu = await self.tool(s, "get_menu", {"restaurant_id": restaurant["restaurant_id"],
                                                "diet": s.get("diet"),
                                                "exclude_allergens": s.get("excluded_allergens") or None},
                               f"Checking {restaurant['name']}'s menu")
        if menu.ok and not any(i["dish_id"] == dish["dish_id"] for i in menu.data.get("items", [])):
            s["reply"] = "That dish is no longer eligible on the menu. Please try again."
            return s
        qty = int(p["quantity"]) if (p.get("quantity") or 0) > 0 else 1
        add = await self._add(s, dish, restaurant, qty)
        if not add.ok:
            s["reply"] = f"I couldn't add {dish['name']}: {(add.error or {}).get('message')}"
            return s
        why = "; ".join(dish.get("why", [])[:3])
        prefix = f"I picked **{dish['name']}** from **{restaurant['name']}** (spice {dish['spice_level']}/5). Why: {why}.\n\n"
        return await self._preview(s, prefix)

    async def _order_from_recommendation(self, s: GenieState) -> GenieState:
        """Explicit order with only a meal time ("order something for lunch"): use profile defaults + the
        time-aware recommender, then preview (approval still required)."""
        out = await self.tool(s, "recommend_meals", {"city": s.get("city"), "limit": 3}, "Picking something for you")
        recs = out.data.get("recommendations", []) if out.ok else []
        if not recs:
            s["reply"] = "I couldn't find anything that fits your restrictions right now."
            return s
        top = recs[0]
        if s.get("selected_dish_ids"):
            await self.tool(s, "clear_cart", {}, "Starting a fresh cart")
            self._clear_pending(s)
        add = await self._add(s, top, {"restaurant_id": top["restaurant_id"]}, s["parsed"].get("quantity") or 1)
        if not add.ok:
            s["reply"] = f"I couldn't add {top['name']}: {(add.error or {}).get('message')}"
            return s
        s["last_options"] = [self._opt(r["restaurant_id"], r["restaurant"], r) for r in recs]
        others = ", ".join(r["name"] for r in recs[1:3])
        return await self._preview(s, f"For {out.data['meal_slot'].replace('_', ' ')} I picked **{top['name']}** from "
                                      f"{top['restaurant']} ({'; '.join(top['reasons'][:2])})."
                                      + (f" Other ideas: {others}." if others else "") + "\n\n")

    async def search_food(self, s: GenieState) -> GenieState:
        p = s["parsed"]
        out = await self.tool(s, "search_restaurants", self._search_args(s, p.get("dish_query"), 5),
                              "Searching restaurants")
        if not out.ok:
            s["reply"] = f"Search failed: {(out.error or {}).get('message')}"
            return s
        res = out.data.get("results", [])
        if not res:
            return await self._no_match(s, out.data, p.get("dish_query"))
        cards, lines = [], ["Here are eligible options (nothing added to your cart):"]
        for r in res[:5]:
            d = r["matching_dishes"][0]
            lines.append(f"- **{r['name']}** ({r['cuisine']}, ★{r['rating']}, ~{d.get('eta_minutes', r['eta_minutes'])} min): "
                         f"{d['name']} {rupees(d['price'])} — spice {d['spice_level']}/5")
            cards.append({"type": "restaurant", **{k: r[k] for k in ("restaurant_id", "name", "cuisine", "rating",
                                                                     "eta_minutes", "distance_km")},
                          "dishes": r["matching_dishes"][:3]})
        s["last_options"] = [self._opt(r["restaurant_id"], r["name"], r["matching_dishes"][0]) for r in res[:5]]
        lines.append("Say “order the first one” or name a dish to start an order.")
        s["cards"] = cards
        s["reply"] = "\n".join(lines)
        return s

    async def recommend(self, s: GenieState) -> GenieState:
        out = await self.tool(s, "recommend_meals", {"city": s.get("city"), "limit": 5}, "Finding ideas for you")
        if not out.ok or not out.data.get("recommendations"):
            s["reply"] = "I couldn't find suggestions that fit your restrictions right now."
            return s
        wd = out.data.get("weather_detail") or {}
        wx = ""
        if wd.get("temp_c") is not None:
            wx = f" — it's {wd['temp_c']}°C and {wd['condition']} in {s.get('city') or 'your city'}"
        elif wd.get("condition"):
            wx = f" — {wd['condition']} weather"
        lines = [f"Ideas for {out.data['meal_slot'].replace('_', ' ')}{wx} (just suggestions — nothing ordered):"]
        for r in out.data["recommendations"]:
            lines.append(f"- **{r['name']}** at {r['restaurant']} — {rupees(r['price'])}, ~{r['eta_minutes']} min "
                         f"({'; '.join(r['reasons'][:2])})")
        s["cards"] = [{"type": "dish", **r} for r in out.data["recommendations"]]
        s["last_options"] = [self._opt(r["restaurant_id"], r["restaurant"], r) for r in out.data["recommendations"]]
        lines.append("Say “the first one” (or another number) to start an order.")
        s["reply"] = "\n".join(lines)
        return s

    async def browse_menu(self, s: GenieState) -> GenieState:
        rid = s["parsed"].get("restaurant_id") or s.get("selected_restaurant_id")
        if not rid:
            s["reply"] = "Which restaurant's menu would you like? You can give its id (e.g. R004)."
            return s
        out = await self.tool(s, "get_menu", {"restaurant_id": rid, "spice_level": self._spice_param(s)},
                              "Loading menu")
        if not out.ok:
            s["reply"] = f"Couldn't load the menu: {(out.error or {}).get('message')}"
            return s
        items = out.data["items"][:12]
        hidden = sum(out.data.get("hidden_for_your_safety", {}).values())
        lines = [f"**{out.data['restaurant']['name']}** — eligible dishes:"]
        for d in items:
            alg = ", ".join(d["allergens"]) or "none declared"
            lines.append(f"- {d['name']} ({d['dish_id']}) {rupees(d['price'])} · {d['diet']} · spice {d['spice_level']} · allergens: {alg}")
        if hidden:
            lines.append(f"_{hidden} dishes hidden because they conflict with your diet or allergies._")
        s["selected_restaurant_id"] = rid
        s["cards"] = [{"type": "dish", **d} for d in items]
        s["reply"] = "\n".join(lines)
        return s

    async def _current_cart(self, s: GenieState) -> dict | None:
        out = await self.tool(s, "view_cart", {}, "Checking your cart")
        return out.data if out.ok else None

    async def update_quantity(self, s: GenieState) -> GenieState:
        cart = await self._current_cart(s)
        if not cart or not cart["items"]:
            s["reply"] = "Your cart is empty — tell me what you'd like first."
            return s
        line = next((i for i in cart["items"] if i["dish_id"] == s.get("last_dish_id")), cart["items"][-1])
        q = s["parsed"].get("quantity") or 1
        new_q = line["quantity"] + 1 if q == -1 else q
        had_pending = bool(s.get("pending"))
        out = await self.tool(s, "update_cart_item", {"dish_id": line["dish_id"], "quantity": new_q},
                              f"Setting {line['name']} to {new_q}")
        if not out.ok:
            s["reply"] = f"I couldn't change the quantity: {(out.error or {}).get('message')}"
            return s
        self._clear_pending(s)
        prefix = f"Updated to {new_q} × {line['name']}.\n\n"
        if had_pending:
            return await self._preview(s, prefix + "The previous preview is no longer valid, so here's a new one. ")
        s["reply"] = prefix + self._cart_text(out.data)
        return s

    async def swap_item(self, s: GenieState) -> GenieState:
        cart = await self._current_cart(s)
        if not cart or not cart["items"]:
            return await self.order_food(s)
        old = next((i for i in cart["items"] if i["dish_id"] == s.get("last_dish_id")), cart["items"][-1])
        s["last_dish_spice"] = old["spice_level"]
        had_pending = bool(s.get("pending"))
        max_spice = old["spice_level"] - 1 if s["parsed"].get("spice") == "less" else None
        query = s["parsed"].get("dish_query") or base_name(old["name"])
        rid = (cart.get("restaurant") or {}).get("restaurant_id")
        cand = None
        if rid:
            menu = await self.tool(s, "get_menu", {"restaurant_id": rid, "spice_level": self._spice_param(s)},
                                   "Looking for a milder option at the same restaurant")
            if menu.ok:
                items = [d for d in menu.data["items"] if d["dish_id"] != old["dish_id"]
                         and (max_spice is None or d["spice_level"] <= max_spice)]
                same = [d for d in items if base_name(d["name"]).lower() == base_name(old["name"]).lower()]
                like = [d for d in items if any(w in d["name"].lower() for w in query.lower().split())]
                pool = same or like
                if pool:
                    cand = ({"restaurant_id": rid, "name": cart["restaurant"]["name"]},
                            sorted(pool, key=lambda d: (-(d.get("rating") or 0), d["price"]))[0])
        if cand is None:
            out = await self.tool(s, "search_restaurants", self._search_args(s, query), "Searching milder options")
            if out.ok:
                cand = self._pick(out.data.get("results", []), query, {old["dish_id"]}, max_spice)
        if cand is None:
            s["reply"] = f"I couldn't find a less spicy alternative to {old['name']} that fits your restrictions. Your cart is unchanged."
            return s
        restaurant, dish = cand
        if restaurant["restaurant_id"] != rid:
            await self.tool(s, "clear_cart", {}, "Switching restaurant")
        else:
            await self.tool(s, "remove_from_cart", {"dish_id": old["dish_id"]}, f"Removing {old['name']}")
        add = await self._add(s, dish, restaurant, old["quantity"])
        if not add.ok:
            s["reply"] = f"I couldn't swap in {dish['name']}: {(add.error or {}).get('message')}"
            return s
        self._clear_pending(s)
        prefix = (f"Swapped {old['name']} (spice {old['spice_level']}) for **{dish['name']}** "
                  f"(spice {dish['spice_level']}), keeping quantity {old['quantity']}.\n\n")
        if had_pending:
            return await self._preview(s, prefix)
        s["reply"] = prefix + self._cart_text(add.data)
        return s

    async def add_item(self, s: GenieState) -> GenieState:
        q = s["parsed"].get("dish_query")
        rid = s.get("selected_restaurant_id")
        if not rid:
            return await self.order_food(s)
        menu = await self.tool(s, "get_menu", {"restaurant_id": rid}, "Checking the menu")
        items = [d for d in (menu.data.get("items", []) if menu.ok else [])
                 if q and all(w in d["name"].lower() for w in q.lower().split())]
        if not items:
            s["reply"] = f"{q or 'That'} isn't available (or isn't safe for you) at this restaurant. Start a new order to switch restaurants."
            return s
        dish = sorted(items, key=lambda d: (-(d.get("rating") or 0), d["price"]))[0]
        had_pending = bool(s.get("pending"))
        qty = int(s["parsed"]["quantity"]) if (s["parsed"].get("quantity") or 0) > 0 else 1
        add = await self._add(s, dish, {"restaurant_id": rid}, qty)
        if not add.ok:
            s["reply"] = f"I couldn't add {dish['name']}: {(add.error or {}).get('message')}"
            return s
        self._clear_pending(s)
        if had_pending:
            return await self._preview(s, f"Added {dish['name']}.\n\n")
        s["reply"] = f"Added {dish['name']}.\n\n" + self._cart_text(add.data)
        return s

    async def remove_item(self, s: GenieState) -> GenieState:
        cart = await self._current_cart(s)
        if not cart or not cart["items"]:
            s["reply"] = "Your cart is already empty."
            return s
        q = (s["parsed"].get("dish_query") or "").lower()
        line = next((i for i in cart["items"] if q and q in i["name"].lower()), None) or next(
            (i for i in cart["items"] if i["dish_id"] == s.get("last_dish_id")), cart["items"][-1])
        had_pending = bool(s.get("pending"))
        out = await self.tool(s, "remove_from_cart", {"dish_id": line["dish_id"]}, f"Removing {line['name']}")
        self._clear_pending(s)
        if not out.ok:
            s["reply"] = f"Couldn't remove it: {(out.error or {}).get('message')}"
        elif had_pending and out.data["items"]:
            return await self._preview(s, f"Removed {line['name']}.\n\n")
        else:
            s["reply"] = f"Removed {line['name']}.\n\n" + self._cart_text(out.data)
        return s

    async def set_constraints(self, s: GenieState) -> GenieState:
        cart = await self._current_cart(s)
        if cart and cart["items"]:
            probs = cart["validation"]["problems"]
            if probs:
                hint = self._fit_hint(cart, s.get("budget"))
                s["reply"] = ("Noted your limit. Your current cart doesn't fit it, so I won't preview it:\n\n"
                              + self._cart_text(cart) + "\n\n" + hint)
                return s
            s["reply"] = "Noted — your cart fits the new limit.\n\n" + self._cart_text(cart)
            return s
        s["reply"] = (f"Noted: budget {rupees(s.get('budget'))}" if s.get("budget") else "Noted.") + (
            f", delivery within {s['max_eta_minutes']} min." if s.get("max_eta_minutes") else ".")
        return s

    @staticmethod
    def _opt(rid: str, rname: str, d: dict) -> dict:
        return {"dish_id": d["dish_id"], "name": d["name"], "restaurant_id": rid, "restaurant": rname,
                "spice_level": d.get("spice_level", 0), "price": d.get("price")}

    @staticmethod
    def _fit_hint(cart: dict, budget: float | None) -> str:
        if not budget or len(cart["items"]) != 1:
            return "Want me to remove something or pick a cheaper dish?"
        line = cart["items"][0]
        b = cart["bill"]
        fixed = b["delivery_fee"] + b["platform_fee"]
        for q in range(line["quantity"] - 1, 0, -1):
            sub = line["unit_price"] * q
            est = sub + fixed + round(sub * 0.05, 2)
            if est <= budget:
                return f"Say “make it {q}” (about {rupees(est)}) or ask for something cheaper."
        return "Even one portion is over that budget — ask me for something cheaper."

    async def view_cart(self, s: GenieState) -> GenieState:
        cart = await self._current_cart(s)
        s["reply"] = self._cart_text(cart) if cart else "I couldn't load your cart."
        return s

    async def preview(self, s: GenieState) -> GenieState:
        return await self._preview(s)

    async def confirm(self, s: GenieState) -> GenieState:
        """THE APPROVAL GATE. The only code path that can call place_order."""
        pending = s.get("pending")
        if not pending or s.get("turn_source") not in ("user_message", "user_button"):
            s["reply"] = "There's no order waiting for approval. Tell me what you'd like to eat."
            return s
        if s.get("ui_action") in ("approve", "approve_high_value") and s.get("ui_confirmation_id") != pending["confirmation_id"]:
            s["reply"] = "That approval was for an older preview. Please review the latest preview."
            return s
        exp = datetime.fromisoformat(pending["expires_at"])
        if exp.tzinfo is None:
            exp = exp.replace(tzinfo=UTC)
        if datetime.now(UTC) >= exp:
            self._clear_pending(s)
            return await self._preview(s, "That preview expired, so here is a fresh one. ")
        if pending.get("requires_high_value"):
            msg = s.get("user_message", "")
            m = re.search(r"\bconfirm\b\s*₹?\s*([\d,]+)", msg, re.I)
            typed_ok = m is not None and int(m.group(1).replace(",", "")) == round(float(pending["total"]))
            if not (s.get("ui_action") == "approve_high_value" or (pending.get("high_value_prompted") and typed_ok)):
                pending["high_value_prompted"] = True
                s["awaiting_high_value_confirmation"] = True
                s["reply"] = (f"This order totals **{rupees(pending['total'])}**, which is above ₹2,000. To approve it, "
                              f"reply exactly **CONFIRM {round(float(pending['total']))}** or use the high-value "
                              f"approve button.")
                return s
            code = await self.approval_code_lookup(pending["confirmation_id"])
            if not code:
                s["reply"] = "I couldn't verify the high-value approval. Please preview again."
                self._clear_pending(s)
                return s
            ap = await self.tool(s, "approve_high_value_order",
                                 {"confirmation_id": pending["confirmation_id"], "approval_code": code},
                                 "Recording your high-value approval", gated=True)
            if not ap.ok:
                s["reply"] = f"High-value approval failed: {(ap.error or {}).get('message')}"
                return s
        out = await self.tool(s, "place_order", {"confirmation_id": pending["confirmation_id"]},
                              "Placing your order", gated=True)
        if not out.ok:
            code = (out.error or {}).get("code")
            self._clear_pending(s)
            if code in ("CART_CHANGED", "PRICE_CHANGED", "PROFILE_CHANGED", "CONFIRMATION_EXPIRED"):
                return await self._preview(s, f"Something changed ({code}), so I did NOT place the order. "
                                              "Here's the updated preview. ")
            s["reply"] = f"I did NOT place the order: {(out.error or {}).get('message')}"
            return s
        o = out.data
        self._clear_pending(s)
        s["last_order_id"] = o["order_id"]
        s["selected_dish_ids"] = []
        await self.emit("order_placed", {"order_id": o["order_id"], "status": o["status"], "total": o["total"],
                                         "eta_minutes": o["eta_minutes"]})
        items = ", ".join(f"{i['quantity']} × {i['name']}" for i in o["items"])
        s["reply"] = (f"{tr('placed', s.get('language', 'en'))} Order `{o['order_id']}` from "
                      f"**{o['restaurant']['name']}**: {items}. Total paid {rupees(o['total'])}. "
                      f"Arriving in about {o['eta_minutes']} min. I'll keep you posted on its status.")
        return s

    async def reject(self, s: GenieState) -> GenieState:
        self._clear_pending(s)
        s["reply"] = tr("rejected", s.get("language", "en"))
        return s

    async def _resolve_order_id(self, s: GenieState) -> str | None:
        oid = s["parsed"].get("order_id") or s.get("last_order_id")
        if oid:
            return oid
        out = await self.tool(s, "get_order_history", {"limit": 1}, "Finding your latest order")
        if out.ok and out.data.get("orders"):
            return out.data["orders"][0]["order_id"]
        return None

    async def track(self, s: GenieState) -> GenieState:
        oid = await self._resolve_order_id(s)
        if not oid:
            s["reply"] = "You don't have any orders yet."
            return s
        out = await self.tool(s, "track_order", {"order_id": oid}, "Checking order status")
        if not out.ok:
            s["reply"] = f"I couldn't find that order: {(out.error or {}).get('message')}"
            return s
        o = out.data
        s["last_order_id"] = o["order_id"]
        s["cards"] = [{"type": "order", "order_id": o["order_id"], "status": o["status"]}]
        s["reply"] = (f"Order `{o['order_id']}` from {o['restaurant']['name']} is **{o['status'].replace('_', ' ').lower()}**. "
                      f"{o.get('status_message', '')} "
                      + (f"About {o.get('eta_remaining_minutes')} min to go." if o["status"] not in ("DELIVERED", "CANCELLED") else ""))
        return s

    async def cancel(self, s: GenieState) -> GenieState:
        oid = await self._resolve_order_id(s)
        if not oid:
            s["reply"] = "You don't have an order to cancel."
            return s
        out = await self.tool(s, "cancel_order", {"order_id": oid, "reason": "Requested in Genie chat"},
                              "Cancelling your order")
        s["reply"] = (f"Order `{oid}` has been cancelled. No payment was collected (simulated order)." if out.ok
                      else f"I couldn't cancel it: {(out.error or {}).get('message')}")
        return s

    async def reorder(self, s: GenieState) -> GenieState:
        out = await self.tool(s, "get_order_history", {"limit": 1}, "Looking up your last order")
        if not out.ok or not out.data.get("orders"):
            s["reply"] = "I don't see a previous order to repeat."
            return s
        last = out.data["orders"][0]
        if s.get("selected_dish_ids"):
            await self.tool(s, "clear_cart", {}, "Starting a fresh cart")
        for it in last["items"]:
            add = await self._add(s, {"dish_id": it["dish_id"], "name": it["name"], "spice_level": 0},
                                  last["restaurant"], it["quantity"])
            if not add.ok:
                s["reply"] = f"I can't repeat that order: {(add.error or {}).get('message')}"
                return s
        return await self._preview(s, f"Your usual from {last['restaurant']['name']}, re-checked against your current restrictions.\n\n")

    async def clarify(self, s: GenieState) -> GenieState:
        s["reply"] = ("Happy to help! What are you in the mood for? For example “paneer biryani under ₹400”, "
                      "“something spicy and veg in 30 minutes”, or ask me to recommend something.")
        return s

    async def general(self, s: GenieState) -> GenieState:
        diet = self.profile.get("diet")
        alg = ", ".join(self.profile.get("allergens") or []) or "none"
        s["reply"] = (f"I'm Genie 🧞 — I can find food, build your cart and place orders after you approve them. "
                      f"Your profile: {diet} diet, avoiding {alg}. Try “order something spicy under ₹300”, "
                      f"“show my cart”, or “track my order”.")
        return s
