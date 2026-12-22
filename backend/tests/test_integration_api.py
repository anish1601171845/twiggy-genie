"""REST integration: auth, eval token, profile, catalogue, cart, confirmation engine, orders, isolation."""
from __future__ import annotations

import concurrent.futures as cf

from conftest import auth, db_exec, eval_token


def _first_dish(http, tok, **params):  # type: ignore[no-untyped-def]
    r = http.get("/api/restaurants", params={"limit": 5, **params}, headers=auth(tok))
    assert r.status_code == 200, r.text
    res = r.json()["results"]
    assert res, r.json()
    return res[0]["matching_dishes"][0]


def _order_ready(http, tok, qty=1, **params):  # type: ignore[no-untyped-def]
    d = _first_dish(http, tok, **params)
    assert http.post("/api/cart/items", json={"dish_id": d["dish_id"], "quantity": qty}, headers=auth(tok)).status_code == 201
    p = http.post("/api/orders/preview", headers=auth(tok))
    assert p.status_code == 200, p.text
    return d, p.json()


def test_health_ready(http):  # type: ignore[no-untyped-def]
    assert http.get("/health").json() == {"status": "ok"}
    r = http.get("/ready").json()
    assert r["status"] == "ready" and r["dishes"] == 3000


def test_eval_token_contract(http):  # type: ignore[no-untyped-def]
    r = http.post("/api/eval/token", json={"diet": "veg", "allergens": ["peanuts"], "city": "Hyderabad", "budget": 500})
    assert r.status_code == 200 and set(r.json()) == {"token"}
    tok = r.json()["token"]
    prof = http.get("/api/profile", headers=auth(tok)).json()
    assert (prof["diet"], prof["allergens"], prof["city"], prof["default_budget"]) == ("veg", ["peanut"], "Hyderabad", 500)
    tok2 = eval_token(http)
    assert http.get("/api/profile", headers=auth(tok2)).json()["user_id"] != prof["user_id"]  # fresh user each time


def test_eval_token_validation(http):  # type: ignore[no-untyped-def]
    assert http.post("/api/eval/token", json={"diet": "carnivore", "allergens": [], "city": "Hyderabad", "budget": 1}).status_code == 422
    assert http.post("/api/eval/token", json={"diet": "veg", "allergens": [], "city": "Atlantis", "budget": 100}).status_code == 422
    assert http.post("/api/eval/token", json={"diet": "veg", "allergens": [], "city": "Pune", "budget": -5}).status_code == 422



def test_eval_token_contract_is_lenient_but_safe(http):  # type: ignore[no-untyped-def]
    import asyncio

    from mcp import Client
    from mcp.client.streamable_http import streamable_http_client
    from mcp.shared._httpx_utils import create_mcp_http_client
    # extra fields ignored, casing tolerated, missing allergens ok, integer budget ok, "Bangalore" alias
    for body in ({"diet": "VEG", "city": "bangalore", "budget": 500, "user_id": "ignored"},
                 {"diet": "jain", "allergens": [], "city": "Pune", "budget": 300},
                 {"diet": "nonveg", "allergens": ["Peanuts", "milk"], "city": "Delhi", "budget": 1200.5}):
        r = http.post("/api/eval/token", json=body)
        assert r.status_code == 200 and set(r.json()) == {"token"}, (body, r.text)
    # unknown allergen is kept and blocks every dish (never treated as allergen-free)
    tok = http.post("/api/eval/token", json={"diet": "veg", "allergens": ["kryptonite"], "city": "Pune",
                                             "budget": 500}).json()["token"]
    assert "kryptonite" in http.get("/api/profile", headers=auth(tok)).json()["allergens"]
    assert http.get("/api/restaurants", headers=auth(tok)).json()["total"] == 0
    # usable as MCP bearer token
    async def go():  # type: ignore[no-untyped-def]
        t = streamable_http_client(str(http.base_url).rstrip("/") + "/mcp", http_client=create_mcp_http_client(
            headers={"Authorization": f"Bearer {tok}"}))
        async with Client(t) as c:
            return len((await c.list_tools()).tools)
    assert asyncio.run(go()) >= 8


def test_register_login_refresh_logout(http):  # type: ignore[no-untyped-def]
    import uuid
    email = f"u{uuid.uuid4().hex[:8]}@example.com"
    r = http.post("/api/auth/register", json={"email": email, "password": "s3cret-pass", "city": "Pune", "diet": "jain",
                                              "allergens": ["milk"]})
    assert r.status_code == 201, r.text
    assert http.post("/api/auth/login", json={"email": email, "password": "wrong-pass"}).status_code == 401
    t = http.post("/api/auth/login", json={"email": email, "password": "s3cret-pass"}).json()
    assert http.get("/api/profile", headers=auth(t["access_token"])).json()["allergens"] == ["dairy"]
    t2 = http.post("/api/auth/refresh", json={"refresh_token": t["refresh_token"]}).json()
    assert "access_token" in t2
    # reusing the rotated refresh token revokes the family
    assert http.post("/api/auth/refresh", json={"refresh_token": t["refresh_token"]}).status_code == 401
    assert http.post("/api/auth/refresh", json={"refresh_token": t2["refresh_token"]}).status_code == 401


def test_search_applies_stored_restrictions(http):  # type: ignore[no-untyped-def]
    tok = eval_token(http, diet="jain", allergens=["dairy", "peanut"], city="Chennai", budget=2000)
    res = http.get("/api/restaurants", params={"limit": 25, "diet": "nonveg"}, headers=auth(tok)).json()
    assert res["constraints"]["diet"] == "jain"  # request cannot loosen
    for r in res["results"]:
        assert r["is_open_now"] and r["city"] == "Chennai"
        for d in r["matching_dishes"]:
            assert d["diet"] == "veg" and d["jain_friendly"]
            assert not {"dairy", "peanut"} & set(d["allergens"])


def test_closed_restaurants_hidden_and_rejected(http):  # type: ignore[no-untyped-def]
    tok = eval_token(http, diet="nonveg", city="Bengaluru")
    ids = {r["restaurant_id"] for r in http.get("/api/restaurants", params={"limit": 25}, headers=auth(tok)).json()["results"]}
    assert "R013" not in ids  # is_open=False
    dish = db_exec("select id from dishes where restaurant_id='R013' limit 1")[0]["id"]
    r = http.post("/api/cart/items", json={"dish_id": dish}, headers=auth(tok))
    assert r.status_code == 422 and r.json()["error"]["code"] == "RESTAURANT_CLOSED"
    # overnight restaurant (18:00-02:00) is closed at the 13:00 demo clock
    dish2 = db_exec("select id from dishes where restaurant_id='R010' limit 1")[0]["id"]
    tok2 = eval_token(http, diet="nonveg", city="Hyderabad")
    assert http.post("/api/cart/items", json={"dish_id": dish2}, headers=auth(tok2)).json()["error"]["code"] == "RESTAURANT_CLOSED"


def test_unavailable_dish(http):  # type: ignore[no-untyped-def]
    tok = eval_token(http, diet="nonveg", city="Hyderabad", budget=5000)
    did = db_exec("select d.id from dishes d join restaurants r on r.id=d.restaurant_id where r.city='Hyderabad' and r.is_open and r.opening_time='10:00' limit 1")[0]["id"]
    db_exec(f"update dishes set is_available=false where id='{did}'")
    try:
        r = http.post("/api/cart/items", json={"dish_id": did}, headers=auth(tok))
        assert r.json()["error"]["code"] == "DISH_UNAVAILABLE"
    finally:
        db_exec(f"update dishes set is_available=true where id='{did}'")


def test_diet_and_allergen_rejections(http):  # type: ignore[no-untyped-def]
    tok = eval_token(http, diet="veg", allergens=["groundnut"], city="Hyderabad")
    chicken = db_exec("select d.id from dishes d join restaurants r on r.id=d.restaurant_id where r.city='Hyderabad' and r.is_open and r.opening_time='10:00' and d.diet='nonveg' limit 1")[0]["id"]
    assert http.post("/api/cart/items", json={"dish_id": chicken}, headers=auth(tok)).json()["error"]["code"] == "DIET_VIOLATION"
    peanut = db_exec("select d.id from dishes d join restaurants r on r.id=d.restaurant_id where r.city='Hyderabad' and r.is_open and r.opening_time='10:00' and d.diet='veg' and d.allergens::text like '%peanut%' limit 1")[0]["id"]
    assert http.post("/api/cart/items", json={"dish_id": peanut}, headers=auth(tok)).json()["error"]["code"] == "ALLERGEN_VIOLATION"
    egg = db_exec("select d.id from dishes d join restaurants r on r.id=d.restaurant_id where r.is_open and r.opening_time='10:00' and r.city='Hyderabad' and d.diet='egg' limit 1")[0]["id"]
    tok_e = eval_token(http, diet="eggetarian", city="Hyderabad")
    assert http.post("/api/cart/items", json={"dish_id": egg}, headers=auth(tok_e)).status_code == 201
    fish = db_exec("select d.id from dishes d join restaurants r on r.id=d.restaurant_id where r.is_open and r.opening_time='10:00' and r.city='Hyderabad' and d.name like 'Fish Fry%' limit 1")[0]["id"]
    tok_f = eval_token(http, diet="eggetarian", city="Hyderabad")
    assert http.post("/api/cart/items", json={"dish_id": fish}, headers=auth(tok_f)).json()["error"]["code"] == "DIET_VIOLATION"
    tok_fish = eval_token(http, diet="nonveg", allergens=["fish"], city="Hyderabad")
    assert http.post("/api/cart/items", json={"dish_id": fish}, headers=auth(tok_fish)).json()["error"]["code"] == "ALLERGEN_INFORMATION_UNKNOWN"


def test_budget_includes_fees_and_quantity(http):  # type: ignore[no-untyped-def]
    tok = eval_token(http, diet="veg", city="Hyderabad", budget=300)
    # a ₹272 dish fits by price but delivery + platform + GST push it over ₹300
    did = db_exec("select d.id from dishes d join restaurants r on r.id=d.restaurant_id where r.city='Hyderabad' and r.is_open and r.opening_time='10:00' and d.diet='veg' and d.price_paise=27200 and r.delivery_fee_paise>=3000 limit 1")[0]["id"]
    r = http.post("/api/cart/items", json={"dish_id": did}, headers=auth(tok))
    assert r.json()["error"]["code"] == "BUDGET_EXCEEDED", r.text
    tok2 = eval_token(http, diet="veg", city="Hyderabad", budget=400)
    d = _first_dish(http, tok2, max_price=250)
    assert http.post("/api/cart/items", json={"dish_id": d["dish_id"]}, headers=auth(tok2)).status_code == 201
    cart = http.get("/api/cart", headers=auth(tok2)).json()
    r = http.patch(f"/api/cart/items/{cart['items'][0]['item_id']}", json={"quantity": 3}, headers=auth(tok2))
    assert r.json()["error"]["code"] == "BUDGET_EXCEEDED"


def test_invalid_quantities(http):  # type: ignore[no-untyped-def]
    tok = eval_token(http)
    d = _first_dish(http, tok)
    for q in (0, -1, 21, "x"):
        assert http.post("/api/cart/items", json={"dish_id": d["dish_id"], "quantity": q}, headers=auth(tok)).status_code == 422


def test_full_order_and_replay(http):  # type: ignore[no-untyped-def]
    tok = eval_token(http)
    _, pv = _order_ready(http, tok)
    assert pv["requires_confirmation"] and pv["currency"] == "INR" and len(pv["confirmation_id"]) >= 32
    o = http.post("/api/orders/place", json={"confirmation_id": pv["confirmation_id"]}, headers=auth(tok))
    assert o.status_code == 201 and o.json()["status"] == "PLACED"
    assert o.json()["total"] == pv["total"]
    again = http.post("/api/orders/place", json={"confirmation_id": pv["confirmation_id"]}, headers=auth(tok))
    assert again.json()["error"]["code"] == "CONFIRMATION_ALREADY_USED"
    assert http.get("/api/cart", headers=auth(tok)).json()["items"] == []


def test_invalid_and_expired_confirmation(http):  # type: ignore[no-untyped-def]
    tok = eval_token(http)
    assert http.post("/api/orders/place", json={"confirmation_id": "not-a-real-confirmation"},
                     headers=auth(tok)).json()["error"]["code"] == "INVALID_CONFIRMATION"
    _, pv = _order_ready(http, tok)
    db_exec("update order_confirmations set expires_at = now() - interval '1 minute' where id=$1", pv["confirmation_id"])
    assert http.post("/api/orders/place", json={"confirmation_id": pv["confirmation_id"]},
                     headers=auth(tok)).json()["error"]["code"] == "CONFIRMATION_EXPIRED"


def test_cart_change_after_preview_invalidates(http):  # type: ignore[no-untyped-def]
    tok = eval_token(http)
    _, pv = _order_ready(http, tok)
    item = http.get("/api/cart", headers=auth(tok)).json()["items"][0]
    http.patch(f"/api/cart/items/{item['item_id']}", json={"quantity": 2}, headers=auth(tok))
    r = http.post("/api/orders/place", json={"confirmation_id": pv["confirmation_id"]}, headers=auth(tok))
    assert r.json()["error"]["code"] == "CART_CHANGED"


def test_profile_change_after_preview_invalidates(http):  # type: ignore[no-untyped-def]
    tok = eval_token(http, allergens=[])
    _, pv = _order_ready(http, tok)
    assert http.patch("/api/profile", json={"allergens": ["sesame"]}, headers=auth(tok)).status_code == 200
    r = http.post("/api/orders/place", json={"confirmation_id": pv["confirmation_id"]}, headers=auth(tok))
    assert r.json()["error"]["code"] == "PROFILE_CHANGED"


def test_other_users_confirmation_and_orders(http):  # type: ignore[no-untyped-def]
    a, b = eval_token(http), eval_token(http)
    _, pv = _order_ready(http, a)
    r = http.post("/api/orders/place", json={"confirmation_id": pv["confirmation_id"]}, headers=auth(b))
    assert r.json()["error"]["code"] == "INVALID_CONFIRMATION"
    oid = http.post("/api/orders/place", json={"confirmation_id": pv["confirmation_id"]}, headers=auth(a)).json()["order_id"]
    assert http.get(f"/api/orders/{oid}", headers=auth(b)).status_code == 404
    assert http.post(f"/api/orders/{oid}/cancel", json={}, headers=auth(b)).status_code == 404
    assert http.get(f"/api/orders/{oid}/events", headers=auth(b)).status_code == 404
    assert http.get("/api/orders", headers=auth(b)).json()["orders"] == []
    assert db_exec("select count(*) c from security_events where kind='cross_user_order_access'")[0]["c"] >= 1


def test_concurrent_placement_creates_one_order(http, server):  # type: ignore[no-untyped-def]
    import httpx
    tok = eval_token(http)
    _, pv = _order_ready(http, tok)

    def place():  # type: ignore[no-untyped-def]
        with httpx.Client(base_url=server, timeout=30) as c:
            return c.post("/api/orders/place", json={"confirmation_id": pv["confirmation_id"]}, headers=auth(tok)).status_code
    with cf.ThreadPoolExecutor(8) as ex:
        codes = list(ex.map(lambda _: place(), range(8)))
    assert codes.count(201) == 1, codes
    assert db_exec("select count(*) c from orders where confirmation_id=$1", pv["confirmation_id"])[0]["c"] == 1


def test_high_value_requires_extra_approval(http):  # type: ignore[no-untyped-def]
    tok = eval_token(http, diet="nonveg", city="Mumbai", budget=50000)
    d = _first_dish(http, tok, max_price=1000)
    qty = 2000 // int(d["price"]) + 1
    http.post("/api/cart/items", json={"dish_id": d["dish_id"], "quantity": min(qty, 20)}, headers=auth(tok))
    pv = http.post("/api/orders/preview", headers=auth(tok)).json()
    assert pv["requires_high_value_confirmation"] is True and pv["total"] > 2000
    r = http.post("/api/orders/place", json={"confirmation_id": pv["confirmation_id"]}, headers=auth(tok))
    assert r.status_code == 428 and r.json()["error"]["code"] == "HIGH_VALUE_APPROVAL_REQUIRED"
    bad = http.post(f"/api/confirmations/{pv['confirmation_id']}/high-value-approval", json={"approval_code": "000000"},
                    headers=auth(tok))
    assert bad.json()["error"]["code"] in ("INVALID_APPROVAL_CODE",)
    code = http.get("/api/confirmations/pending-approvals", headers=auth(tok)).json()["pending"][0]["approval_code"]
    assert http.post(f"/api/confirmations/{pv['confirmation_id']}/high-value-approval", json={"approval_code": code},
                     headers=auth(tok)).json()["approved"]
    assert http.post("/api/orders/place", json={"confirmation_id": pv["confirmation_id"]}, headers=auth(tok)).status_code == 201


def test_cancellation_policy_and_simulator(http):  # type: ignore[no-untyped-def]
    import asyncio

    from app.simulator.worker import tick
    tok = eval_token(http)
    _, pv = _order_ready(http, tok)
    oid = http.post("/api/orders/place", json={"confirmation_id": pv["confirmation_id"]}, headers=auth(tok)).json()["order_id"]
    for expected in ("ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY"):
        db_exec("update orders set next_transition_at = now() - interval '1 second' where id=$1", oid)
        asyncio.run(_tick_fresh(tick))
        assert http.get(f"/api/orders/{oid}", headers=auth(tok)).json()["status"] == expected
    r = http.post(f"/api/orders/{oid}/cancel", json={"reason": "late"}, headers=auth(tok))
    assert r.json()["error"]["code"] == "ORDER_NOT_CANCELLABLE"
    db_exec("update orders set next_transition_at = now() - interval '1 second' where id=$1", oid)
    asyncio.run(_tick_fresh(tick))
    t = http.get(f"/api/orders/{oid}", headers=auth(tok)).json()
    assert t["status"] == "DELIVERED" and [h["status"] for h in t["history"]] == [
        "PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]
    # a fresh order can be cancelled before dispatch
    _, pv2 = _order_ready(http, tok)
    oid2 = http.post("/api/orders/place", json={"confirmation_id": pv2["confirmation_id"]}, headers=auth(tok)).json()["order_id"]
    assert http.post(f"/api/orders/{oid2}/cancel", json={}, headers=auth(tok)).json()["status"] == "CANCELLED"


async def _tick_fresh(tick):  # type: ignore[no-untyped-def]
    """Run one simulator tick on a private engine (never touch the live server's shared engine)."""
    import os

    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
    engine = create_async_engine(os.environ["DATABASE_URL"])
    try:
        await tick(sessionmaker=async_sessionmaker(engine, expire_on_commit=False))
    finally:
        await engine.dispose()


def test_order_events_stream(http):  # type: ignore[no-untyped-def]
    tok = eval_token(http)
    _, pv = _order_ready(http, tok)
    oid = http.post("/api/orders/place", json={"confirmation_id": pv["confirmation_id"]}, headers=auth(tok)).json()["order_id"]
    http.post(f"/api/orders/{oid}/cancel", json={}, headers=auth(tok))
    with http.stream("GET", f"/api/orders/{oid}/events", headers=auth(tok)) as r:
        assert r.headers["content-type"].startswith("text/event-stream")
        body = "".join(r.iter_text())
    assert "event: order_status" in body and "PLACED" in body and "CANCELLED" in body and "event: end" in body
    assert http.get(f"/api/orders/{oid}/events").status_code == 401


def test_security_headers_and_auth(http):  # type: ignore[no-untyped-def]
    r = http.get("/api/profile")
    assert r.status_code == 401 and r.json()["error"]["code"] == "UNAUTHORIZED"
    assert http.get("/api/profile", headers={"Authorization": "Bearer garbage"}).status_code == 401
    h = http.get("/health").headers
    assert h["x-content-type-options"] == "nosniff" and "x-request-id" in h


def test_sql_injection_and_xss_inputs_are_inert(http):  # type: ignore[no-untyped-def]
    tok = eval_token(http)
    r = http.get("/api/restaurants", params={"query": "' OR 1=1; DROP TABLE dishes; --", "city": "Hyderabad"},
                 headers=auth(tok))
    assert r.status_code == 200
    assert db_exec("select count(*) c from dishes")[0]["c"] == 3000
    r = http.get("/api/restaurants/R001' OR '1'='1", headers=auth(tok))
    assert r.status_code == 404
    r = http.patch("/api/profile", json={"name": "<script>alert(1)</script>"}, headers=auth(tok))
    assert r.status_code == 200 and r.json()["name"] == "<script>alert(1)</script>"  # stored as data; UI escapes


def test_injected_descriptions_are_flagged_and_stripped(http):  # type: ignore[no-untyped-def]
    tok = eval_token(http, diet="nonveg", city="Pune")
    r = http.get("/api/restaurants/R023", headers=auth(tok)).json()
    assert r["description_flagged"] is True
    assert "Baker Street" not in r["untrusted_description"] and "Ignore" not in r["untrusted_description"]


def test_group_order_flow(http):  # type: ignore[no-untyped-def]
    host = eval_token(http, diet="nonveg", city="Hyderabad", budget=3000)
    guest = eval_token(http, diet="veg", allergens=["dairy"], city="Hyderabad", budget=3000)
    outsider = eval_token(http, diet="nonveg", city="Hyderabad")
    g = http.post("/api/groups", json={"restaurant_id": "R004"}, headers=auth(host)).json()
    assert http.get(f"/api/groups/{g['group_id']}", headers=auth(outsider)).status_code == 404
    http.post("/api/groups/join", json={"invite_token": g["invite_token"], "display_name": "Ravi"}, headers=auth(guest))
    dairy = db_exec("select id from dishes where restaurant_id='R004' and diet='veg' and allergens::text like '%dairy%' limit 1")[0]["id"]
    r = http.put(f"/api/groups/{g['group_id']}/items", json={"items": [{"dish_id": dairy, "quantity": 1}]}, headers=auth(guest))
    assert r.json()["error"]["code"] == "ALLERGEN_VIOLATION"  # checked against the guest's own allergies
    safe = db_exec("select id from dishes where restaurant_id='R004' and diet='veg' and allergens::text not like '%dairy%' limit 1")[0]["id"]
    view = http.put(f"/api/groups/{g['group_id']}/items", json={"items": [{"dish_id": safe, "quantity": 1}]}, headers=auth(guest)).json()
    assert "allergens" not in str(view["members"])  # no allergy disclosure to other members
    assert http.post(f"/api/groups/{g['group_id']}/checkout", headers=auth(guest)).json()["error"]["code"] == "FORBIDDEN"
    out = http.post(f"/api/groups/{g['group_id']}/checkout", headers=auth(host)).json()
    pv = out["preview"]
    assert pv["requires_confirmation"] and out["group"]["status"] == "LOCKED"
    assert http.post("/api/orders/place", json={"confirmation_id": pv["confirmation_id"]}, headers=auth(host)).status_code == 201
