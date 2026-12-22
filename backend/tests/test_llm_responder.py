"""LLM reply grounding: the validator rejects any rewrite that changes facts."""
from __future__ import annotations

from app.agent.responder import validate

DRAFT = ("Here's your order preview:\n- 2 × Paneer Biryani — ₹686\nSubtotal ₹686 · delivery ₹30 · platform ₹5 · "
         "GST ₹34.30\n**Total payable: ₹755.30**\nReply **yes** to place this order.")


def test_faithful_rewrite_accepted():
    ok = ("Your preview is ready! 2 × Paneer Biryani for ₹686. Delivery ₹30, platform ₹5, GST ₹34.30 — "
          "total **₹755.30**. Reply **yes** to place it.")
    assert validate(DRAFT, ok, order_placed=False, awaiting_approval=True) is None


def test_invented_or_dropped_price_rejected():
    assert validate(DRAFT, DRAFT.replace("₹755.30", "₹700"), False, True).startswith(("dropped_prices", "invented"))
    assert validate(DRAFT, DRAFT + " Today only ₹50 off!", False, True).startswith("invented_prices")


def test_false_placement_claim_rejected():
    bad = DRAFT + "\nYour order has been placed!"
    assert validate(DRAFT, bad, order_placed=False, awaiting_approval=True) == "false_placement_claim"
    fine = DRAFT + "\nI haven't placed anything yet."
    assert validate(DRAFT, fine, order_placed=False, awaiting_approval=True) is None


def test_approval_request_must_survive():
    no_ask = DRAFT.replace("Reply **yes** to place this order.", "Enjoy!")
    assert validate(DRAFT, no_ask, False, True) == "missing_approval_request"


def test_high_value_phrase_and_order_id_preserved():
    hv = "Total ₹2,500. Reply exactly **CONFIRM 2500** to approve."
    assert validate(hv, "Total ₹2,500 — to approve, reply CONFIRM 2500.", False, True) is None
    assert validate(hv, "Total ₹2,500 — just say yes.", False, True) == "missing_high_value_phrase"
    placed = "Order placed! Order `ord_abc123XYZ` total ₹395.15."
    assert validate(placed, "Done — order placed, total ₹395.15.", True, False) == "dropped_order_id"


def test_llm_cannot_downgrade_recognised_intent():
    from app.agent import intent_parser
    p = intent_parser.parse("Get me paneer biryani", ["Paneer Biryani"])
    assert p.intent == "ORDER_FOOD"  # merge rule in nodes._merge_llm only overrides GENERAL_QUESTION/CLARIFY
    import inspect

    from app.agent.nodes import Genie
    src = inspect.getsource(Genie._merge_llm)
    assert 'if p.intent in ("GENERAL_QUESTION", "CLARIFY"):' in src and 'intent != "CONFIRM_ORDER"' in src
