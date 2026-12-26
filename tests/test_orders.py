"""The order flow, isolation and the confirmation id, against a running server."""

from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import httpx
import pytest

from tests.server import Api, sql


@pytest.fixture
def user(server):
    return Api(server)


def ready_cart(api: Api, dish_id="D0001", quantity=1) -> str:
    assert api.add(dish_id, quantity)["ok"]
    preview = api.preview()
    assert preview["ok"], preview
    return preview["confirmation_id"]


def test_full_order_flow(user):
    confirmation_id = ready_cart(user)
    placed = user.place(confirmation_id)
    assert placed["ok"] and placed["order"]["status"] == "PLACED"
    assert placed["order"]["total"] == 343
    assert user.http.get("/api/cart").json()["cart"]["items"] == []
    assert [o["order_id"] for o in user.orders()] == [placed["order"]["order_id"]]


def test_one_user_cannot_touch_another(server, user):
    other = Api(server)
    confirmation_id = ready_cart(user)
    assert other.place(confirmation_id)["error_code"] == "CONFIRMATION_INVALID"
    order_id = user.place(confirmation_id)["order"]["order_id"]
    assert other.http.get(f"/api/orders/{order_id}").status_code == 404
    assert other.http.get(f"/api/orders/{order_id}/events").status_code == 404
    assert other.http.post(f"/api/orders/{order_id}/cancel").json()["error_code"] == "NOT_FOUND"
    assert other.orders() == []
    assert other.http.get("/api/cart").json()["cart"]["items"] == []


def test_parallel_place_creates_one_order(user):
    confirmation_id = ready_cart(user)
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(user.place, [confirmation_id] * 8))
    assert sum(r["ok"] for r in results) == 1
    assert {r["error_code"] for r in results if not r["ok"]} == {"CONFIRMATION_USED"}
    assert len(user.orders()) == 1


def test_reused_tampered_and_expired_ids_fail(user, dsn):
    first = ready_cart(user)
    assert user.place(first + "x")["error_code"] == "CONFIRMATION_INVALID"
    assert user.place(first)["ok"]
    assert user.place(first)["error_code"] == "CONFIRMATION_USED"
    second = ready_cart(user)
    sql(dsn, "update confirmations set expires_at = now() - interval '1 second'")
    assert user.place(second)["error_code"] == "CONFIRMATION_EXPIRED"
    assert len(user.orders()) == 1


def test_cart_change_invalidates_the_confirmation(user):
    confirmation_id = ready_cart(user)
    user.http.patch("/api/cart/items/D0001", json={"quantity": 2})
    assert user.place(confirmation_id)["error_code"] == "CART_CHANGED"
    assert user.orders() == []


def test_above_2000_needs_a_second_confirmation(user):
    confirmation_id = ready_cart(user, "D0001", 6)  # 6 x 343 = 2058
    first = user.place(confirmation_id)
    assert first["error_code"] == "SECOND_CONFIRMATION_REQUIRED" and first["total"] == 2058
    assert user.orders() == []
    assert user.place(confirmation_id)["error_code"] == "CONFIRMATION_USED"
    assert user.place(first["confirmation_id"])["ok"]


def test_exactly_2000_does_not(server):
    user = Api(server, city="Pune")
    confirmation_id = ready_cart(user, "D0558", 20)
    placed = user.place(confirmation_id)
    assert placed["ok"] and placed["total"] == 2000


@pytest.mark.parametrize("age,allowed", [(30, True), (70, False)])
def test_cancel_only_before_preparing(user, dsn, age, allowed):
    order_id = user.place(ready_cart(user))["order"]["order_id"]
    sql(
        dsn,
        "update orders set placed_at = now() - %s * interval '1 second' where id = %s",
        age,
        order_id,
    )
    result = user.http.post(f"/api/orders/{order_id}/cancel").json()
    assert result["ok"] is allowed
    assert result["order"]["status"] == ("CANCELLED" if allowed else "PREPARING")
    if not allowed:
        assert result["error_code"] == "CANNOT_CANCEL"


def test_stated_limit_sticks_even_when_the_add_is_refused(user):
    refused = user.add("D0001", max_total=300)  # costs 343
    assert refused["error_code"] == "OVER_MAX_TOTAL"
    assert user.add("D0001")["error_code"] == "OVER_MAX_TOTAL"  # retry without the limit
    assert user.add("D0001", max_total=5000)["error_code"] == "OVER_MAX_TOTAL"  # cannot loosen


def test_stated_allergy_and_diet_only_tighten(user):
    assert user.add("D0003", exclude_allergens=["nuts"])["error_code"] == "ALLERGEN_VIOLATION"
    assert user.add("D0003", exclude_allergens=[])["error_code"] == "ALLERGEN_VIOLATION"
    assert user.add("D0002", diet="veg")["error_code"] == "DIET_VIOLATION"
    assert user.add("D0002", diet="nonveg")["error_code"] == "DIET_VIOLATION"


def test_second_restaurant_needs_replace(user):
    assert user.add("D0001")["ok"]
    other = next(
        d["dish_id"]
        for r in user.http.get("/api/search").json()["restaurants"]
        if r["restaurant_id"] != "R001"
        for d in r["dishes"]
    )
    assert user.add(other)["error_code"] == "CART_RESTAURANT_CONFLICT"
    assert user.add(other, replace_cart=True)["ok"]


def test_eval_token_validation(server):
    url = f"{server}/api/eval/token"
    assert httpx.post(url, json={"diet": "veg", "city": "pune"}).status_code == 200
    bad_allergen = httpx.post(url, json={"diet": "veg", "city": "Pune", "allergens": ["mustard"]})
    assert bad_allergen.status_code == 422 and "tree_nut" in bad_allergen.text
    bad_city = httpx.post(url, json={"diet": "veg", "city": "Goa"})
    assert bad_city.status_code == 422 and "Bengaluru" in bad_city.text


def test_web_accounts_and_token_rules(server):
    web = httpx.Client(base_url=server)
    credentials = {"email": f"a{uuid4().hex}@example.com", "password": "correct horse"}
    assert web.post("/api/auth/signup", json=credentials).status_code == 200
    assert web.post("/api/auth/signup", json=credentials).status_code == 409
    assert web.get("/api/me").json()["profile"] is None
    assert web.get("/api/cart").status_code == 409  # no profile yet
    profile = {"diet": "veg", "city": "Delhi", "allergens": ["peanut"]}
    assert web.put("/api/profile", json=profile).json()["lat"] == 28.6139
    token = web.post("/api/tokens", json={"label": "Cursor"}).json()["token"]
    bearer = httpx.Client(base_url=server, headers={"Authorization": f"Bearer {token}"})
    assert bearer.get("/api/cart").status_code == 200
    # An assistant holding the token must not be able to remove the user's allergies.
    assert bearer.put("/api/profile", json={**profile, "allergens": []}).status_code == 401
    assert bearer.delete("/api/cart").status_code == 401
    token_id = web.get("/api/tokens").json()[0]["id"]
    assert web.delete(f"/api/tokens/{token_id}").status_code == 200
    assert bearer.get("/api/cart").status_code == 401
    web.post("/api/auth/logout")
    assert web.get("/api/me").status_code == 401
    assert (
        web.post("/api/auth/login", json={**credentials, "password": "wrong password"}).status_code
        == 401
    )
    assert web.post("/api/auth/login", json=credentials).status_code == 200
