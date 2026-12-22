"""Deterministic multilingual intent + slot parser (English, Hindi/Hinglish, Telugu romanized/script).

Used as the primary parser when no LLM is configured and as the fallback when the LLM fails.
When an LLM is configured, its output is merged with this parser: safety-relevant slots
(allergens, diet) are UNIONED / tightened, never loosened.
"""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field

from app.guardrails.allergens import SYNONYMS as ALLERGEN_SYNONYMS

INTENTS = (
    "SEARCH_FOOD", "RECOMMEND_FOOD", "BROWSE_MENU", "ADD_ITEM", "UPDATE_QUANTITY", "REMOVE_ITEM", "SWAP_ITEM",
    "VIEW_CART", "PREVIEW_ORDER", "CONFIRM_ORDER", "REJECT_ORDER", "TRACK_ORDER", "CANCEL_ORDER", "REORDER",
    "CLARIFY", "GENERAL_QUESTION", "SET_CONSTRAINTS", "ORDER_FOOD",
)

NUM_WORDS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
    "a couple": 2, "couple": 2, "single": 1, "double": 2, "ek": 1, "do": 2, "teen": 3, "char": 4, "chaar": 4,
    "paanch": 5, "panch": 5, "okati": 1, "okka": 1, "rendu": 2, "moodu": 3, "mudu": 3, "nalugu": 4, "aidu": 5,
}

_NEG = r"(no|not|without|avoid|allerg\w*|nahi|nahin|nai|mat|bina|vaddu|vadhu|ledu|undakudadhu|undakudadu|kudadhu|free)"
_YES = re.compile(
    r"^\s*(yes|yeah|yep|yup|y|ok(ay)?|sure|confirm(ed)?|go ahead|do it|place it|place (the )?order|proceed|"
    r"haan|haa|ha|han|ji haan|theek hai|thik hai|kar do|order kar do|kardo|avunu|sare|cheyyi|pettu|ok place it)"
    r"\b[\s!.,]*(please|pls|plz|ji|place it|go ahead|confirm)?[\s!.]*$", re.I)
_NO = re.compile(r"^\s*(no|nope|nah|don'?t|do not|cancel( it)?|stop|leave it|not now|nahi|nahin|mat karo|"
                 r"rehne do|vaddu|ledu|vadhu|wait)\b", re.I)
_TRACK = re.compile(r"\b(track|where('?s| is) my (order|food)|order status|status of|kahan hai|kaha hai|ekkada|"
                    r"how long|eta)\b", re.I)
_CANCEL_ORDER = re.compile(r"\bcancel\b.*\b(order|ord_\w+)\b|\b(order|ord_\w+)\b.*\bcancel\b", re.I)
_VIEW_CART = re.compile(r"\b(show|view|what'?s in|see)\b.*\bcart\b|^\s*cart\s*$|\bmy cart\b", re.I)
_PREVIEW = re.compile(r"\b(final bill|show (the )?bill|bill dikha|checkout|check out|preview|total kitna|"
                      r"how much (is it|total)|ready to order)\b", re.I)
_RECOMMEND = re.compile(r"\b(recommend|suggest|what should i (eat|order)|surprise me|kya khau|kya khaun|"
                        r"emi tinali|ideas?)\b", re.I)
_MENU = re.compile(r"\b(menu)\b", re.I)
_REORDER = re.compile(r"\b(reorder|re-order|same as last time|my usual|order again|repeat (my )?(last )?order)\b", re.I)
_REMOVE = re.compile(r"\b(remove|delete|take out|drop|hata do|hatao|teesey|teeseyi)\b", re.I)
_SWAP = re.compile(r"\b(instead|swap|replace|change (it|that) to|actually|rather|badle|badal)\b", re.I)
_QTY = re.compile(r"\b(make it|make that|change (it|quantity) to|quantity|qty|set (it )?to|kar do)\s+"
                  r"(\d+|one|two|three|four|five|six|seven|eight|nine|ten|ek|do|teen|char|paanch|rendu|moodu)\b", re.I)
_MORE = re.compile(r"\b(one more|add another|another one|aur ek|inko do|plus one)\b", re.I)
_ADD = re.compile(r"\b(also add|add (a|an|one|another|some)?|plus|along with|saath mein|kuda)\b", re.I)
_ORDER = re.compile(r"\b(order|get me|i want|i'?d like|bring|deliver|send me|chahiye|chaiye|mangwa|mangao|"
                    r"kavali|kaavali|pampu|i need|i'?m craving|craving|hungry|bhook|aakali)\b", re.I)
_SEARCH = re.compile(r"\b(show me|find|search|options|list|any|which|kaun|ekkada dorukutundi|dikhao|chupinchu)\b", re.I)
_BUDGET = re.compile(
    r"(?:under|below|within|less than|upto|up to|max(?:imum)?|budget(?: of| is)?|keep it under|andar|ke andar|"
    r"lopu|lopala|tak)\s*(?:₹|rs\.?|inr|rupees?)?\s*(\d{2,6})|(?:₹|rs\.?|inr)\s*(\d{2,6})\s*(?:ke andar|tak|lopu|"
    r"lopala|se kam|max)?|(\d{2,6})\s*(?:₹|rs\.?|inr|rupees?|rupaye|rupaiye|rupayala|rupayalu)\s*"
    r"(?:ke andar|tak|lopu|lopala|se kam|max|budget)?", re.I)
_ETA = re.compile(r"(?:in|within|under|by|less than|lopu|andar)?\s*(\d{1,3})\s*(?:min|mins|minutes|minute|nimishal\w*|"
                  r"minute\w*)", re.I)
_ORDER_ID = re.compile(r"\b(ord_[A-Za-z0-9_\-]{6,40})\b")
_REST_ID = re.compile(r"\b(R\d{3})\b", re.I)
_DISH_ID = re.compile(r"\b(D\d{4})\b", re.I)

SPICY = re.compile(r"\b(spicy|spice|hot|teekha|tikha|teekhi|masaledar|karam|kaaram|karanga|fiery|chatpata)\b", re.I)
LESS_SPICY = re.compile(r"\b(less spicy|not (so |too |very )?spicy|mild|kam teekha|kam spicy|thoda kam|no spice|"
                        r"bland|karam takkuva|takkuva karam|non[- ]?spicy)\b", re.I)
DIET_PATTERNS = [
    ("jain", re.compile(r"\bjain\b", re.I)),
    ("eggetarian", re.compile(r"\b(eggetarian|eggitarian|egg is (fine|ok))\b", re.I)),
    ("veg", re.compile(r"\b(i'?m (a )?veg(etarian)?|vegetarian|pure veg|veg only|only veg|shakahari|"
                       r"veg (food|khana|dish|meal|options?)|sakahari|veg\b)", re.I)),
    ("nonveg", re.compile(r"\b(non[- ]?veg|chicken|mutton|fish|prawn|egg biryani)\b", re.I)),
]
MEAL = re.compile(r"\b(breakfast|nashta|tiffin|lunch|dinner|supper|snacks?|evening snack|late[- ]night|midnight)\b", re.I)
MEAL_MAP = {"breakfast": "breakfast", "nashta": "breakfast", "tiffin": "breakfast", "lunch": "lunch",
            "dinner": "dinner", "supper": "dinner", "snack": "snacks", "snacks": "snacks", "evening snack": "snacks",
            "late night": "late_night", "late-night": "late_night", "midnight": "late_night"}
CUISINES = ["north indian", "south indian", "chinese", "biryani", "street food", "healthy", "desserts", "seafood"]
TELUGU = re.compile(r"[\u0C00-\u0C7F]")
DEVANAGARI = re.compile(r"[\u0900-\u097F]")
HINGLISH_MARKERS = re.compile(r"\b(mujhe|chahiye|nahi|khana|ke andar|kar do|kya|hai|wala|rupaye|teekha|bhook)\b", re.I)
TELUGU_MARKERS = re.compile(r"\b(naaku|kavali|lopu|undakudadhu|rupayala|karam|avunu|vaddu|emi|cheyyi)\b", re.I)

# Telugu/Hindi script keywords -> romanized tokens so the regexes above apply.
SCRIPT_MAP = {
    "నాకు": "naaku", "కావాలి": "kavali", "లోపు": "lopu", "రూపాయల": "rupayala", "వద్దు": "vaddu",
    "అవును": "avunu", "కారం": "karam", "పల్లీలు": "pallilu", "వేరుశెనగ": "verusenaga", "ఉండకూడదు": "undakudadhu",
    "శాకాహారం": "vegetarian", "మాంసాహారం": "nonveg",
    "मुझे": "mujhe", "चाहिए": "chahiye", "नहीं": "nahi", "मूंगफली": "moongphali", "हाँ": "haan", "हां": "haan",
    "शाकाहारी": "vegetarian", "तीखा": "teekha", "रुपये": "rupaye", "के अंदर": "ke andar", "खाना": "khana",
}


@dataclass
class ParsedIntent:
    intent: str = "GENERAL_QUESTION"
    dish_query: str | None = None
    quantity: int | None = None
    budget: float | None = None
    max_eta_minutes: int | None = None
    spice: str | None = None  # "high" | "less" | None
    diet: str | None = None
    allergens: list[str] = field(default_factory=list)
    cuisine: str | None = None
    city: str | None = None
    order_id: str | None = None
    choice: int | None = None  # "the second one" -> 1
    meal: str | None = None  # breakfast|lunch|snacks|dinner|late_night
    restaurant_id: str | None = None
    dish_id: str | None = None
    language: str = "en"
    confidence: float = 0.6
    source: str = "rules"

    def as_dict(self) -> dict:
        return asdict(self)


def detect_language(text: str) -> str:
    if TELUGU.search(text) or TELUGU_MARKERS.search(text):
        return "te"
    if DEVANAGARI.search(text):
        return "hi"
    if HINGLISH_MARKERS.search(text):
        return "hinglish"
    return "en"


def _romanize(text: str) -> str:
    for k, v in SCRIPT_MAP.items():
        text = text.replace(k, f" {v} ")
    return text


def _num(tok: str) -> int | None:
    tok = tok.lower().strip()
    if tok.isdigit():
        return int(tok)
    return NUM_WORDS.get(tok)


def extract_allergens(text: str) -> list[str]:
    """Allergens mentioned together with a negation/allergy marker, e.g. 'no peanuts', 'peanut nahi'."""
    t = text.lower()
    found: set[str] = set()
    if not re.search(_NEG, t, re.I) and "allerg" not in t:
        return []
    for word, canon in sorted(ALLERGEN_SYNONYMS.items(), key=lambda kv: -len(kv[0])):
        if canon == "dairy" and word in {"paneer", "butter", "cheese", "cream"}:
            # "no paneer" is a dish preference, only an allergen if paired with allergy words
            if not re.search(rf"allerg\w*[^.]*\b{word}|\b{word}\b[^.]*allerg", t):
                continue
        if re.search(rf"\b{re.escape(word)}s?\b", t):
            found.add(canon)
    if re.search(r"\bnuts?\b", t) and not re.search(r"\b(tree ?nuts?|peanuts?|groundnuts?)\b", t):
        found.update({"peanut", "tree_nut"})  # ambiguous "nuts" -> safest interpretation
    return sorted(found)


def extract_dish_query(text: str, dish_vocab: list[str]) -> str | None:
    t = text.lower()
    best = None
    for name in sorted(dish_vocab, key=len, reverse=True):
        if name.lower() in t:
            best = name
            break
    if best:
        return best
    keywords = {w for n in dish_vocab for w in re.findall(r"[a-z]+", n.lower()) if len(w) > 3}
    hits = [w for w in re.findall(r"[a-z]+", t) if w in keywords and w not in {"masala", "special", "regular"}]
    return " ".join(dict.fromkeys(hits)) or None


def parse(text: str, dish_vocab: list[str] | None = None, cities: list[str] | None = None,
          awaiting_confirmation: bool = False) -> ParsedIntent:
    raw = text or ""
    lang = detect_language(raw)
    t = _romanize(raw).strip()
    tl = t.lower()
    p = ParsedIntent(language=lang)

    # Slots
    for m in _BUDGET.finditer(t):
        val = next(g for g in m.groups() if g)
        v = int(val)
        if 20 <= v <= 100000 and not re.search(rf"{val}\s*(min|mins|minutes)", tl):
            p.budget = float(v)
            break
    for m in _ETA.finditer(t):
        v = int(m.group(1))
        if 10 <= v <= 240:
            p.max_eta_minutes = v
            break
    if LESS_SPICY.search(t):
        p.spice = "less"
    elif SPICY.search(t):
        p.spice = "high"
    for diet, rx in DIET_PATTERNS:
        if rx.search(t):
            if diet == "nonveg" and not re.search(r"\bnon[- ]?veg\b", tl):
                continue  # mentioning chicken is a dish query, not a diet declaration
            p.diet = diet
            break
    p.allergens = extract_allergens(t)
    if mm := MEAL.search(t):
        p.meal = MEAL_MAP.get(mm.group(1).lower(), "lunch")
    for c in CUISINES:
        if c in tl:
            p.cuisine = c.title()
            break
    for c in cities or []:
        if re.search(rf"\b{c.lower()}\b", tl) or (c == "Bengaluru" and "bangalore" in tl):
            p.city = c
    if m1 := _ORDER_ID.search(t):
        p.order_id = m1.group(1)
    if m2 := _REST_ID.search(t):
        p.restaurant_id = m2.group(1).upper()
    if m3 := _DISH_ID.search(t):
        p.dish_id = m3.group(1).upper()
    p.dish_query = extract_dish_query(t, dish_vocab or [])
    if m4 := re.search(r"\b(first|1st|second|2nd|third|3rd|pehla|pehli|doosra|dusra|teesra|modatidi|rendodi)\b(\s+(one|option|dish))?"
                      r"|\boption\s*(\d)\b|\b(number|no\.?)\s*(\d)\b", tl):
        word = m4.group(1) or ""
        idx = {"first": 0, "1st": 0, "pehla": 0, "pehli": 0, "modatidi": 0, "second": 1, "2nd": 1, "doosra": 1,
               "dusra": 1, "rendodi": 1, "third": 2, "3rd": 2, "teesra": 2}.get(word)
        if idx is None:
            num = m4.group(4) or m4.group(6)
            idx = int(num) - 1 if num else None
        p.choice = idx
    if mq := _QTY.search(t):
        p.quantity = _num(mq.group(4))
    else:
        m5 = re.search(r"\b(\d{1,2}|two|three|four|five|do|teen|rendu|moodu)\s+(plates?|portions?|x\b|of)", tl)
        if m5:
            p.quantity = _num(m5.group(1))

    # Intent (ordered by specificity)
    if awaiting_confirmation and _YES.search(t):
        p.intent, p.confidence = "CONFIRM_ORDER", 0.95
    elif awaiting_confirmation and _NO.search(t) and not _CANCEL_ORDER.search(t):
        p.intent, p.confidence = "REJECT_ORDER", 0.9
    elif not awaiting_confirmation and _YES.search(t):
        p.intent, p.confidence = "CONFIRM_ORDER", 0.9  # the approval gate will refuse: nothing pending
    elif _CANCEL_ORDER.search(t) and not awaiting_confirmation:
        p.intent = "CANCEL_ORDER"
    elif _TRACK.search(t):
        p.intent = "TRACK_ORDER"
    elif _REORDER.search(t):
        p.intent = "REORDER"
    elif _QTY.search(t) or _MORE.search(t):
        p.intent = "UPDATE_QUANTITY"
        if _MORE.search(t) and not p.quantity:
            p.quantity = -1  # relative +1
    elif _REMOVE.search(t):
        p.intent = "REMOVE_ITEM"
    elif _SWAP.search(t) or (p.spice == "less" and not _ORDER.search(t)):
        p.intent = "SWAP_ITEM"
    elif _PREVIEW.search(t):
        p.intent = "PREVIEW_ORDER"
    elif _VIEW_CART.search(t):
        p.intent = "VIEW_CART"
    elif _MENU.search(t):
        p.intent = "BROWSE_MENU"
    elif _RECOMMEND.search(t):
        p.intent = "RECOMMEND_FOOD"
    elif _ADD.search(t) and p.dish_query:
        p.intent = "ADD_ITEM"
    elif _ORDER.search(t):
        p.intent = "ORDER_FOOD"
    elif _SEARCH.search(t) and (p.dish_query or p.cuisine or p.spice or p.budget):
        p.intent = "SEARCH_FOOD"
    elif re.search(r"\b(keep it|budget|under|max|limit)\b", tl) and (p.budget or p.max_eta_minutes):
        p.intent = "SET_CONSTRAINTS"
    elif awaiting_confirmation and (_YES.search(t.split(",")[0]) if t else False):
        p.intent = "CONFIRM_ORDER"
    elif p.dish_query or p.cuisine or (p.spice and (p.budget or p.diet)) or (p.meal and re.search(r"\bsomething\b", tl)):
        p.intent = "ORDER_FOOD" if not _SEARCH.search(t) else "SEARCH_FOOD"
    elif p.budget or p.max_eta_minutes:
        p.intent = "SET_CONSTRAINTS"
    else:
        p.intent = "GENERAL_QUESTION"
    if p.choice is not None and p.intent in ("ORDER_FOOD", "GENERAL_QUESTION", "CLARIFY", "SEARCH_FOOD", "ADD_ITEM"):
        p.intent = "ORDER_FOOD"
    if p.intent == "ORDER_FOOD" and p.choice is None and not (p.dish_query or p.cuisine or p.spice or p.budget
                                                             or p.diet or p.dish_id or p.meal):
        p.intent, p.confidence = "CLARIFY", 0.5
    return p
