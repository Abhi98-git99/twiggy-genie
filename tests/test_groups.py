"""Group orders through the real server: each person's rules, and only the host can order."""

import uuid

import httpx

RESTAURANT = "R001"
VEG_DISH, PEANUT_DISH, NONVEG_DISH = "D0001", "D0010", "D0002"


class Person:
    """A browser: the host signs in with a cookie, a guest only holds a member key."""

    def __init__(self, base_url: str):
        self.http = httpx.Client(base_url=base_url, timeout=30)

    def signup(self, diet: str = "veg", allergens: tuple[str, ...] = ()):
        email = f"{uuid.uuid4()}@example.com"
        body = {"email": email, "password": "a long password"}
        assert self.http.post("/api/auth/signup", json=body).is_success
        profile = {
            "diet": diet,
            "allergens": list(allergens),
            "city": "Bengaluru",
            "address_line": "City centre",
            "default_budget": None,
        }
        assert self.http.put("/api/profile", json=profile).is_success
        return self

    def join(self, code: str, diet: str, allergens: tuple[str, ...] = ()):
        body = {"name": "Asha", "diet": diet, "allergens": list(allergens)}
        key = self.http.post(f"/api/groups/{code}/join", json=body).json()["member_key"]
        self.http.headers["X-Member-Key"] = key
        return self

    def add(self, code: str, dish: str, quantity: int = 1) -> httpx.Response:
        return self.http.put(f"/api/groups/{code}/items/{dish}", json={"quantity": quantity})


def start(server, **profile) -> tuple[Person, str]:
    host = Person(server).signup(**profile)
    code = host.http.post("/api/groups", json={"restaurant_id": RESTAURANT}).json()["code"]
    return host, code


def preview(host: Person, code: str) -> dict:
    return host.http.post(f"/api/groups/{code}/preview").json()


def place(host: Person, code: str, confirmation_id: str) -> httpx.Response:
    body = {"confirmation_id": confirmation_id}
    return host.http.post(f"/api/groups/{code}/place", json=body)


def test_each_person_has_their_own_rules(server):
    host, code = start(server, diet="veg", allergens=("peanut",))
    guest = Person(server).join(code, "nonveg")
    assert guest.add(code, NONVEG_DISH).is_success  # the host is veg; the guest is not
    refused = host.add(code, NONVEG_DISH)
    assert refused.json()["error_code"] == "DIET_VIOLATION"
    assert host.add(code, PEANUT_DISH).json()["error_code"] == "ALLERGEN_VIOLATION"
    careful = Person(server).join(code, "veg", ("peanut",))
    assert careful.add(code, PEANUT_DISH).status_code == 409


def test_host_orders_once_with_everyones_dishes(server):
    host, code = start(server)
    guest = Person(server).join(code, "nonveg")
    host.add(code, VEG_DISH)
    guest.add(code, NONVEG_DISH, 2)
    guest.add(code, VEG_DISH)
    first = preview(host, code)
    placed = place(host, code, first["confirmation_id"]).json()
    assert placed["placed"] and placed["total"] == first["total"]
    assert place(host, code, first["confirmation_id"]).status_code == 409
    order = host.http.get("/api/orders").json()[0]
    assert {i["dish_id"]: i["quantity"] for i in order["items"]} == {VEG_DISH: 2, NONVEG_DISH: 2}
    seen = guest.http.get(f"/api/groups/{code}").json()
    assert seen["status"] == "PLACED" and "address" not in seen["order"]


def test_only_the_host_can_order_and_changes_void_the_preview(server):
    host, code = start(server)
    guest = Person(server).join(code, "veg")
    guest.add(code, VEG_DISH)
    assert guest.http.post(f"/api/groups/{code}/preview").status_code == 401
    stranger = Person(server).signup()
    assert preview(stranger, code)["detail"] == "Only the host can order."
    shown = preview(host, code)
    guest.add(code, VEG_DISH, 3)
    changed = place(host, code, shown["confirmation_id"]).json()
    assert changed["error_code"] == "CART_CHANGED"
    assert place(host, code, "made-up").json()["error_code"] == "CONFIRMATION_INVALID"


def test_large_group_order_is_confirmed_twice(server):
    host, code = start(server)
    host.add(code, VEG_DISH, 10)
    shown = preview(host, code)
    assert shown["total"] > 2000 and shown["requires_second_confirmation"]
    first = place(host, code, shown["confirmation_id"]).json()
    assert not first["placed"]
    assert place(host, code, first["confirmation_id"]).json()["placed"]


def test_outsiders_see_no_menu_and_add_nothing(server):
    _, code = start(server)
    outsider = Person(server)
    assert outsider.http.get(f"/api/groups/{code}/menu").status_code == 403
    assert outsider.add(code, VEG_DISH).status_code == 403
    assert outsider.http.get("/api/groups/nothing").status_code == 404


def test_suggestions_use_the_weather_the_browser_reports(server):
    host = Person(server).signup()
    reported = {"temperature": 36, "weather_code": 0}
    found = host.http.get("/api/suggestions", params=reported).json()
    assert found["weather"]["condition"] == "hot" and "36" in found["headline"]
    silly = {"temperature": 900, "weather_code": 0}
    assert host.http.get("/api/suggestions", params=silly).status_code == 422
