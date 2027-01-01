"""Lounge access end to end: startup seed, user API, admin curation, MCP tool."""
from datetime import date
from decimal import Decimal

import pytest

from app.models import Bank, Card, CardLoungeRule, LoungeProgram, PaymentMethod, User
from app.services.lounge_seed import RULES, seed_lounge_data
from tests.conftest import call_tool, jwt_headers

# The 11 cards from the design doc's worked example, with catalogue names and networks
CATALOGUE = {
    "hdfc": ("HDFC Bank", [
        ("Tata Neu HDFC Bank Credit Card", "visa"), ("Swiggy HDFC Bank Credit Card", "visa"),
        ("HDFC Diners Club Privilege", "rupay"), ("HDFC Diners Club Black Metal Edition", "rupay"),
    ]),
    "sbi": ("State Bank of India", [("SimplyCLICK SBI Card", "visa"), ("Ola Money SBI Credit Card", "visa")]),
    "axis": ("Axis Bank", [
        ("Airtel Axis Bank Credit Card", "visa"), ("Flipkart Axis Bank Credit Card", "visa"),
        ("Axis Bank Indian Oil Credit Card", "visa"),
    ]),
    "icici": ("ICICI Bank", [("Amazon Pay ICICI Bank Credit Card", "visa")]),
    "amex": ("American Express", [("American Express Membership Rewards Credit Card", "amex")]),
    "hsbc": ("HSBC", [("HSBC Premier Credit Card", "mastercard"), ("HSBC Live+ Credit Card", "visa")]),
}
WORKED_EXAMPLE = [
    "Tata Neu HDFC Bank Credit Card", "Swiggy HDFC Bank Credit Card", "HDFC Diners Club Privilege",
    "SimplyCLICK SBI Card", "Ola Money SBI Credit Card", "Airtel Axis Bank Credit Card",
    "Flipkart Axis Bank Credit Card", "Axis Bank Indian Oil Credit Card", "Amazon Pay ICICI Bank Credit Card",
    "American Express Membership Rewards Credit Card", "HSBC Premier Credit Card",
]


@pytest.fixture
def lounge(db):
    cards = {}
    for code, (bank_name, entries) in CATALOGUE.items():
        bank = Bank(name=bank_name, code=code)
        db.add(bank)
        db.flush()
        for name, network in entries:
            c = Card(bank_id=bank.id, name=name, card_type="credit", card_network=network,
                     reward_type="points", base_reward_rate=Decimal("1"))
            db.add(c)
            db.flush()
            cards[name] = c

    def user(email, card_names, is_admin=False):
        u = User(email=email, name=email.split("@")[0], auth_provider="google", is_admin=is_admin)
        db.add(u)
        db.flush()
        for n in card_names:
            db.add(PaymentMethod(user_id=u.id, card_id=cards[n].id, bank_id=cards[n].bank_id,
                                 payment_type="credit_card", is_active=True))
        return u

    vikram = user("vikram@example.com", WORKED_EXAMPLE)
    priya = user("priya@example.com", ["HSBC Premier Credit Card", "HSBC Live+ Credit Card"])
    admin = user("admin@example.com", [], is_admin=True)
    db.commit()
    seeded = seed_lounge_data(db)
    return {"cards": cards, "vikram": vikram, "priya": priya, "admin": admin, "seeded": seeded}


def _my_cards(client, user, travel_date=None):
    params = {"travel_date": travel_date} if travel_date else {}
    r = client.get("/api/lounge/my-cards", params=params, headers=jwt_headers(user))
    assert r.status_code == 200, r.text
    return r.json()


def _by_name(result):
    return {c["card_name"]: c for c in result["cards"]}


def _rule_body(card_id, **kw):
    body = {"card_id": str(card_id), "scope": "domestic_airport", "visits": 4, "period": "year",
            "confidence": "official_verified", "source_url": "https://bank.example/card-terms",
            "source_excerpt": "4 complimentary domestic lounge visits per year"}
    body.update(kw)
    return body


# ------------------------------------------------------------------ seed

def test_seed_inserts_programmes_rules_and_fixes_diners_networks(db, lounge):
    seeded = lounge["seeded"]
    assert seeded["rules"] == len(RULES) and seeded["missing_cards"] == []
    assert seeded["networks_fixed"] == 2  # Diners Privilege + Diners Black in this catalogue
    assert db.query(LoungeProgram).count() == seeded["programs"] >= 5
    db.refresh(lounge["cards"]["HDFC Diners Club Privilege"])
    assert lounge["cards"]["HDFC Diners Club Privilege"].card_network == "diners"
    assert lounge["cards"]["HSBC Premier Credit Card"].card_network == "mastercard"  # untouched


def test_seed_is_idempotent_and_keeps_admin_edits(db, lounge):
    hsbc = db.query(CardLoungeRule).filter_by(seed_key="hsbc-premier-domestic-2027").one()
    hsbc.notes = "Edited by an admin"
    db.commit()
    again = seed_lounge_data(db)
    assert (again["programs"], again["rules"], again["networks_fixed"]) == (0, 0, 0)
    db.refresh(hsbc)
    assert hsbc.notes == "Edited by an admin"
    assert db.query(CardLoungeRule).count() == len(RULES)


def test_seed_skips_cards_missing_from_the_catalogue(db):
    result = seed_lounge_data(db)  # empty catalogue
    assert result["rules"] == 0
    assert "HSBC Premier Credit Card" in result["missing_cards"]


# ------------------------------------------------------- worked example

def test_worked_example_matches_the_design_doc(client, lounge):
    result = _my_cards(client, lounge["vikram"], "2027-01-15")
    assert result["summary"] == {"eligible": 1, "conditional": 1, "unknown": 3, "not_offered": 6}
    names = [c["card_name"] for c in result["cards"]]
    assert names[0] == "HSBC Premier Credit Card"
    assert names[1] == "HDFC Diners Club Privilege"
    cards = _by_name(result)

    hsbc = cards["HSBC Premier Credit Card"]
    assert hsbc["headline"] == "Unlimited domestic and international lounge visits"
    assert [a["program"] for a in hsbc["access"]] == ["mastercard_in_domestic", "loungekey"]
    assert hsbc["access"][1]["guest_visits"] == 8
    assert any("disagree" in w for w in hsbc["warnings"])

    diners = cards["HDFC Diners Club Privilege"]
    assert diners["network"] == "diners"
    assert diners["headline"] == "Free if you spent ₹60,000 between 1 Oct 2026 and 31 Dec 2026"
    assert [(a["scope"], a["visits"]) for a in diners["access"]] == [
        ("domestic_airport", 2), ("international_airport", 1)]
    assert diners["access"][0]["access_method"] == "voucher_prebooked"

    assert cards["Tata Neu HDFC Bank Credit Card"]["headline"] == "Is yours Tata Neu Plus or Infinity? Their lounge rules differ."
    assert cards["Airtel Axis Bank Credit Card"]["headline"] == "Lounge access removed from 12 Apr 2026"
    assert cards["Flipkart Axis Bank Credit Card"]["headline"] == "Lounge access removed from 20 Jun 2025"
    assert cards["Axis Bank Indian Oil Credit Card"]["headline"] == \
        "Only the IndianOil Axis Premium card is in Axis's lounge programme."
    for name in ("Axis Bank Indian Oil Credit Card", "SimplyCLICK SBI Card", "Amazon Pay ICICI Bank Credit Card"):
        assert cards[name]["status"] == "not_offered"
        assert cards[name]["access"][0]["source_url"].startswith("https://")


def test_rule_history_applies_by_travel_date(client, lounge):
    before = _by_name(_my_cards(client, lounge["vikram"], "2026-03-01"))
    assert before["Airtel Axis Bank Credit Card"]["status"] == "eligible"
    assert before["Airtel Axis Bank Credit Card"]["headline"] == "4 per year domestic lounge visits"
    # Diners Privilege's spend rule only started on 1 Jul 2026
    assert before["HDFC Diners Club Privilege"]["status"] == "unknown"


def test_each_user_only_sees_their_own_cards(client, lounge):
    priya = _my_cards(client, lounge["priya"], "2027-01-15")
    names = {c["card_name"] for c in priya["cards"]}
    assert names == {"HSBC Premier Credit Card", "HSBC Live+ Credit Card"}
    assert _by_name(priya)["HSBC Live+ Credit Card"]["headline"] == \
        "We haven't checked this card's lounge access yet"


def test_same_card_saved_twice_is_listed_once(client, db, lounge):
    card = lounge["cards"]["HSBC Premier Credit Card"]
    db.add(PaymentMethod(user_id=lounge["priya"].id, card_id=card.id, bank_id=card.bank_id,
                         payment_type="credit_card", nickname="Second copy", is_active=True))
    db.commit()
    assert len(_my_cards(client, lounge["priya"])["cards"]) == 2


def test_user_endpoint_needs_login(client, lounge):
    assert client.get("/api/lounge/my-cards").status_code in (401, 403)


# ---------------------------------------------------------------- admin

def test_admin_endpoints_reject_normal_users(client, lounge):
    headers = jwt_headers(lounge["vikram"])
    for method, path in [("get", "/api/admin/lounge/rules"), ("get", "/api/admin/lounge/coverage"),
                         ("get", "/api/admin/lounge/programs"), ("post", "/api/admin/lounge/rules")]:
        r = getattr(client, method)(path, headers=headers, **({"json": {}} if method == "post" else {}))
        assert r.status_code == 403, (path, r.status_code)


@pytest.mark.parametrize("overrides,fragment", [
    ({"source_excerpt": ""}, "source_excerpt"),
    ({"source_url": "not a url"}, "source_url"),
    ({"visits": 0, "spend_condition": {"amount": 50000}}, "no access"),
    ({"effective_from": "2027-02-01", "effective_to": "2027-01-01"}, "effective_to"),
    ({"period": None}, "period"),
    ({"scope": "moon_base"}, "scope"),
    ({"spend_condition": {"amount": 50000, "window": "rolling_months"}}, "months"),
    ({"visits": -1}, "visits"),
])
def test_rule_validation(client, lounge, overrides, fragment):
    card = lounge["cards"]["HSBC Live+ Credit Card"]
    r = client.post("/api/admin/lounge/rules", json=_rule_body(card.id, **overrides),
                    headers=jwt_headers(lounge["admin"]))
    assert r.status_code == 422, r.text
    assert fragment in r.text


def test_new_rule_reaches_every_holder(client, lounge):
    card = lounge["cards"]["HSBC Live+ Credit Card"]
    r = client.post("/api/admin/lounge/rules", json=_rule_body(card.id), headers=jwt_headers(lounge["admin"]))
    assert r.status_code == 201, r.text
    rule = r.json()
    assert rule["verified_by"] == str(lounge["admin"].id) and rule["review_due"]
    live_plus = _by_name(_my_cards(client, lounge["priya"]))["HSBC Live+ Credit Card"]
    assert (live_plus["status"], live_plus["headline"]) == ("eligible", "4 per year domestic lounge visits")


def test_spend_condition_implies_spend_gated(client, lounge):
    card = lounge["cards"]["HSBC Live+ Credit Card"]
    body = _rule_body(card.id, spend_condition={"amount": 75000, "offset_day": 26})
    rule = client.post("/api/admin/lounge/rules", json=body, headers=jwt_headers(lounge["admin"])).json()
    assert rule["unlock_model"] == "spend_gated"
    assert rule["spend_condition"] == {"amount": 75000, "window": "previous_period", "offset_day": 26, "excludes": []}


def test_supersede_keeps_history(client, db, lounge):
    admin = jwt_headers(lounge["admin"])
    card = lounge["cards"]["HSBC Live+ Credit Card"]
    first = client.post("/api/admin/lounge/rules", json=_rule_body(card.id), headers=admin).json()
    change = _rule_body(card.id, visits=0, period=None, effective_from="2027-04-01",
                        source_excerpt="Lounge access will be discontinued from 1 April 2027")
    del change["card_id"]
    r = client.post(f"/api/admin/lounge/rules/{first['id']}/supersede", json=change, headers=admin)
    assert r.status_code == 201, r.text

    rules = client.get("/api/admin/lounge/rules", params={"card_id": str(card.id)}, headers=admin).json()
    assert [(x["status"], x["effective_to"], x["effective_from"]) for x in rules] == [
        ("superseded", "2027-04-01", None), ("active", None, "2027-04-01")]
    assert _by_name(_my_cards(client, lounge["priya"], "2027-03-31"))["HSBC Live+ Credit Card"]["status"] == "eligible"
    after = _by_name(_my_cards(client, lounge["priya"], "2027-04-01"))["HSBC Live+ Credit Card"]
    assert after["status"] == "not_offered"


def test_supersede_must_move_forward_and_keep_scope(client, lounge):
    admin = jwt_headers(lounge["admin"])
    airtel_removed = next(r for r in client.get("/api/admin/lounge/rules", headers=admin).json()
                          if r["seed_key"] == "airtel-axis-domestic-removed-2026-04")
    body = _rule_body(lounge["cards"]["Airtel Axis Bank Credit Card"].id, effective_from="2026-01-01")
    del body["card_id"]
    r = client.post(f"/api/admin/lounge/rules/{airtel_removed['id']}/supersede", json=body, headers=admin)
    assert r.status_code == 422
    body.update(effective_from="2027-06-01", scope="international_airport")
    r = client.post(f"/api/admin/lounge/rules/{airtel_removed['id']}/supersede", json=body, headers=admin)
    assert r.status_code == 422 and "scope" in r.text


def test_verify_correct_and_retire(client, lounge):
    admin = jwt_headers(lounge["admin"])
    card = lounge["cards"]["HSBC Live+ Credit Card"]
    rule = client.post("/api/admin/lounge/rules", json=_rule_body(card.id, review_due="2026-01-01"),
                       headers=admin).json()
    verified = client.post(f"/api/admin/lounge/rules/{rule['id']}/verify", headers=admin).json()
    assert verified["review_due"] > date.today().isoformat()

    fixed = _rule_body(card.id, visits=8)
    del fixed["card_id"]
    corrected = client.put(f"/api/admin/lounge/rules/{rule['id']}", json=fixed, headers=admin).json()
    assert corrected["visits"] == 8

    assert client.delete(f"/api/admin/lounge/rules/{rule['id']}", headers=admin).status_code == 204
    assert _by_name(_my_cards(client, lounge["priya"]))["HSBC Live+ Credit Card"]["status"] == "unknown"
    assert client.get("/api/admin/lounge/rules", params={"card_id": str(card.id)}, headers=admin).json() == []
    with_retired = client.get("/api/admin/lounge/rules", params={"card_id": str(card.id), "include_retired": True},
                              headers=admin).json()
    assert [r["status"] for r in with_retired] == ["retired"]


def test_one_rule_per_card_scope_and_dates(client, lounge):
    admin = jwt_headers(lounge["admin"])
    card = lounge["cards"]["HSBC Live+ Credit Card"]
    first = client.post("/api/admin/lounge/rules", json=_rule_body(card.id, effective_to="2027-04-01"), headers=admin)
    assert first.status_code == 201
    clash = client.post("/api/admin/lounge/rules", json=_rule_body(card.id, visits=8), headers=admin)
    assert clash.status_code == 409 and "Bank changed it" in clash.json()["detail"]
    # Another lounge type, or dates after the first ends, are fine
    assert client.post("/api/admin/lounge/rules", json=_rule_body(card.id, scope="international_airport"),
                       headers=admin).status_code == 201
    later = client.post("/api/admin/lounge/rules", json=_rule_body(card.id, effective_from="2027-04-01"), headers=admin)
    assert later.status_code == 201
    # Editing a rule doesn't clash with itself, but can't be stretched over its neighbour
    fixed = _rule_body(card.id, visits=6, effective_to="2027-04-01")
    del fixed["card_id"]
    assert client.put(f"/api/admin/lounge/rules/{first.json()['id']}", json=fixed, headers=admin).status_code == 200
    fixed["effective_to"] = "2027-06-01"
    assert client.put(f"/api/admin/lounge/rules/{first.json()['id']}", json=fixed, headers=admin).status_code == 409


def test_seeded_rule_can_be_edited_in_place(client, lounge):
    admin = jwt_headers(lounge["admin"])
    swiggy = lounge["cards"]["Swiggy HDFC Bank Credit Card"]
    seeded = client.get("/api/admin/lounge/rules", params={"card_id": str(swiggy.id)}, headers=admin).json()[0]
    # Adding a second rule is refused; editing the seeded one works
    body = _rule_body(swiggy.id, visits=0, period=None, source_excerpt="No airport lounge benefit is listed for this card.")
    assert client.post("/api/admin/lounge/rules", json=body, headers=admin).status_code == 409
    del body["card_id"]
    r = client.put(f"/api/admin/lounge/rules/{seeded['id']}", json=body, headers=admin)
    assert r.status_code == 200 and r.json()["seed_key"] == "swiggy-hdfc-domestic-unconfirmed"
    assert _by_name(_my_cards(client, lounge["vikram"]))["Swiggy HDFC Bank Credit Card"]["status"] == "not_offered"


def test_an_ended_version_cannot_be_superseded(client, lounge):
    admin = jwt_headers(lounge["admin"])
    old_airtel = next(r for r in client.get("/api/admin/lounge/rules", headers=admin).json()
                      if r["seed_key"] == "airtel-axis-domestic-until-2026-04")
    body = _rule_body(lounge["cards"]["Airtel Axis Bank Credit Card"].id, effective_from="2026-09-01")
    del body["card_id"]
    r = client.post(f"/api/admin/lounge/rules/{old_airtel['id']}/supersede", json=body, headers=admin)
    assert r.status_code == 409


def test_unknown_card_or_programme_is_rejected(client, lounge):
    admin = jwt_headers(lounge["admin"])
    card = lounge["cards"]["HSBC Live+ Credit Card"]
    r = client.post("/api/admin/lounge/rules", json=_rule_body(card.id, program_id="00000000-0000-0000-0000-000000000000"),
                    headers=admin)
    assert r.status_code == 422
    r = client.post("/api/admin/lounge/rules", json=_rule_body("00000000-0000-0000-0000-000000000000"), headers=admin)
    assert r.status_code == 404


def test_coverage_ranks_held_cards_and_shows_state(client, lounge):
    items = client.get("/api/admin/lounge/coverage", headers=jwt_headers(lounge["admin"])).json()
    by_name = {i["card_name"]: i for i in items}
    assert items[0]["card_name"] == "HSBC Premier Credit Card"  # held by 2 users
    assert by_name["HSBC Premier Credit Card"]["holders"] == 2
    assert by_name["HSBC Premier Credit Card"]["state"] == "conflicting"
    assert by_name["HSBC Live+ Credit Card"]["state"] == "not_checked"
    assert by_name["Tata Neu HDFC Bank Credit Card"]["state"] == "needs_check"
    assert by_name["Airtel Axis Bank Credit Card"]["state"] == "checked"
    assert "HDFC Diners Club Black Metal Edition" not in by_name  # nobody holds it
    everything = client.get("/api/admin/lounge/coverage", params={"include_unheld": True},
                            headers=jwt_headers(lounge["admin"])).json()
    assert len(everything) == sum(len(v[1]) for v in CATALOGUE.values())


def test_admin_preview_and_programmes(client, lounge):
    admin = jwt_headers(lounge["admin"])
    card = lounge["cards"]["HDFC Diners Club Privilege"]
    preview = client.get(f"/api/admin/lounge/cards/{card.id}/preview", params={"travel_date": "2027-01-15"},
                         headers=admin).json()
    assert preview["status"] == "conditional"
    programs = client.get("/api/admin/lounge/programs", headers=admin).json()
    assert "hdfc_voucher" in {p["code"] for p in programs}
    r = client.post("/api/admin/lounge/programs", json={"code": "hdfc_voucher", "name": "Dup",
                                                         "access_method": "card_swipe"}, headers=admin)
    assert r.status_code == 409
    r = client.post("/api/admin/lounge/programs", json={"code": "encalm_direct", "name": "Encalm lounges",
                                                         "access_method": "card_swipe"}, headers=admin)
    assert r.status_code == 201


# ------------------------------------------------------------------ MCP

def _key(client, user):
    r = client.post("/api/mcp-keys", json={"name": "Claude"}, headers=jwt_headers(user))
    assert r.status_code == 201, r.text
    return r.json()["api_key"]


def test_mcp_get_lounge_access(client, lounge):
    out = call_tool(client, _key(client, lounge["vikram"]), "get_lounge_access", {"travel_date": "2027-01-15"})
    assert out["summary"]["eligible"] == 1
    assert out["cards"][0]["card_name"] == "HSBC Premier Credit Card"
    assert out["cards"][0]["access"][0]["how_to_use"]
    assert "Confirm with the bank" in out["disclaimer"]


def test_mcp_lounge_access_is_per_user_and_validates_dates(client, lounge):
    out = call_tool(client, _key(client, lounge["priya"]), "get_lounge_access")
    assert {c["card_name"] for c in out["cards"]} == {"HSBC Premier Credit Card", "HSBC Live+ Credit Card"}
    bad = call_tool(client, _key(client, lounge["priya"]), "get_lounge_access", {"travel_date": "15/01/2027"})
    assert "YYYY-MM-DD" in bad["error"]
    nobody = call_tool(client, _key(client, lounge["admin"]), "get_lounge_access")
    assert nobody["cards"] == [] and "Add cards" in nobody["note"]
