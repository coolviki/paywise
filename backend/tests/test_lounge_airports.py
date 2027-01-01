"""Lounge access Phase 2: airports, lounges, and which of a user's cards work at each."""
from datetime import date
from types import SimpleNamespace as NS

import pytest

from app.models import Airport, CardLoungeRule, Lounge, LoungeAcceptance, PaymentMethod, User
from app.services.lounge_directory import AIRPORTS, LOUNGES, SOURCES
from app.services.lounge_seed import SEED_UPDATES, apply_seed_updates, seed_lounge_data
from app.services.lounge_service import (
    airport_lounges_for_user,
    haversine_km,
    nearest_airports,
    search_airports,
    spend_window,
)
from tests.conftest import call_tool, jwt_headers

CONNAUGHT_PLACE = (28.6315, 77.2167)
TRAVEL = date(2027, 1, 15)


@pytest.fixture
def ravi(db, lounge):
    """A user holding the IndianOil Axis Premium card the seed added to the catalogue."""
    from app.models import Card
    premium = db.query(Card).filter_by(name="IndianOil Axis Bank Premium Credit Card").one()
    u = User(email="ravi@example.com", name="Ravi", auth_provider="google")
    db.add(u)
    db.flush()
    db.add(PaymentMethod(user_id=u.id, card_id=premium.id, bank_id=premium.bank_id,
                         payment_type="credit_card", is_active=True))
    db.commit()
    return u


def _lounge(result, key):
    return next(l for l in result["lounges"] if l["key"] == key)


def _cards(lounge_result):
    return {c["card_name"]: c for c in lounge_result["cards"]}


# ------------------------------------------------------------ directory data

def test_directory_data_is_consistent():
    iatas = {a[0] for a in AIRPORTS}
    keys = [l[0] for l in LOUNGES]
    assert len(iatas) == 15 and len(keys) == len(set(keys))
    for key, iata, terminal, side, name, operator, listed_in in LOUNGES:
        assert iata in iatas, key
        assert key.startswith(f"{iata}-"), key
        assert side in ("domestic", "international"), key
        assert listed_in and set(listed_in) <= set(SOURCES), key
        assert all(len(excerpt) > 10 for excerpt in listed_in.values()), key
    for source in SOURCES.values():
        assert bool(source.get("program")) != bool(source.get("lounge_set"))
        assert source["url"].startswith("https://")


def test_directory_is_seeded_once(db, lounge):
    seeded = lounge["seeded"]
    assert (seeded["airports"], seeded["lounges"]) == (15, len(LOUNGES))
    assert seeded["acceptance"] == sum(len(l[6]) for l in LOUNGES)
    assert db.query(Airport).count() == 15
    again = seed_lounge_data(db)
    assert (again["airports"], again["lounges"], again["acceptance"], again["cards"]) == (0, 0, 0, 0)
    assert db.query(LoungeAcceptance).count() == seeded["acceptance"]


def test_acceptance_links_to_programmes_and_bank_lists(db, lounge):
    rows = (db.query(LoungeAcceptance).join(Lounge).filter(Lounge.key == "DEL-T3-D-encalm").all())
    by_source = {r.seed_key.split(":")[1]: r for r in rows}
    assert by_source["mc_india"].program.code == "mastercard_in_domestic"
    assert by_source["mc_india"].lounge_set is None
    assert by_source["axis_set_b"].lounge_set == "axis_set_b" and by_source["axis_set_b"].program_id is None
    assert by_source["sbi_set_a"].effective_from == date(2026, 1, 10)
    assert "Encalm" in by_source["hdfc_dcp"].source_excerpt


def test_premium_card_and_rule_are_added(db, lounge):
    assert lounge["seeded"]["cards"] == 2  # IndianOil Axis Premium + Tata Neu Infinity
    rule = db.query(CardLoungeRule).filter_by(seed_key="axis-indianoil-premium-domestic").one()
    assert (rule.visits, rule.period, rule.lounge_set) == (2, "quarter", "axis_set_b")
    assert rule.spend_condition == {"amount": 50000, "window": "previous_calendar_months", "months": 3}
    assert rule.card.bank.name == "Axis Bank"


def test_seed_updates_skip_rules_an_admin_reviewed(db, lounge):
    diners = db.query(CardLoungeRule).filter_by(seed_key="hdfc-diners-privilege-domestic-2026-07").one()
    indianoil = db.query(CardLoungeRule).filter_by(seed_key="axis-indianoil-none").one()
    # Simulate rows from the earlier release: no lounge set, old note; an admin reviewed the IndianOil one
    diners.lounge_set = None
    indianoil.notes = "Edited by admin"
    indianoil.verified_by = lounge["admin"].id
    db.commit()
    assert apply_seed_updates(db) == 1
    db.commit()
    db.refresh(diners)
    db.refresh(indianoil)
    assert diners.lounge_set == "hdfc_diners_privilege"
    assert indianoil.notes == "Edited by admin"
    assert set(SEED_UPDATES) >= {"axis-indianoil-none"}


def test_tata_neu_infinity_card_rules_and_benefits(db, client, lounge):
    from app.models import Brand, Card, CardEcosystemBenefit
    generic = db.query(Card).filter_by(name="Tata Neu HDFC Bank Credit Card").one()
    infinity = db.query(Card).filter_by(name="Tata Neu Infinity HDFC Bank Credit Card").one()
    assert infinity.bank_id == generic.bank_id

    # A user switches from the generic card to Infinity
    u = User(email="neu@example.com", name="Neu", auth_provider="google")
    db.add(u)
    db.flush()
    db.add(PaymentMethod(user_id=u.id, card_id=infinity.id, bank_id=infinity.bank_id,
                         payment_type="credit_card", is_active=True))
    db.commit()
    card = client.get("/api/lounge/my-cards", params={"travel_date": "2027-01-15"},
                      headers=jwt_headers(u)).json()["cards"][0]
    assert card["status"] == "conditional"
    assert card["headline"] == "Free if you spent ₹50,000 between 1 Oct 2026 and 31 Dec 2026"
    by_scope = {a["scope"]: a for a in card["access"]}
    assert by_scope["domestic_airport"]["visits_label"] == "2 per quarter"
    assert by_scope["international_airport"]["status"] == "unknown"

    # Brand benefits are copied when the seed creates the card
    brand = Brand(name="Tata Group", code="tata")
    db.add(brand)
    db.flush()
    db.delete(infinity)
    db.add(CardEcosystemBenefit(card_id=generic.id, brand_id=brand.id, benefit_rate=5,
                                benefit_type="neucoins", description="5% NeuCoins", is_active=True))
    db.commit()
    assert seed_lounge_data(db)["cards"] == 1
    recreated = db.query(Card).filter_by(name="Tata Neu Infinity HDFC Bank Credit Card").one()
    assert [(b.benefit_type, float(b.benefit_rate)) for b in recreated.ecosystem_benefits] == [("neucoins", 5.0)]


def test_previous_calendar_months_window():
    r = NS(period="quarter", spend_condition={"amount": 50000, "window": "previous_calendar_months", "months": 3})
    assert spend_window(r, date(2027, 1, 15)) == (date(2026, 10, 1), date(2026, 12, 31))
    assert spend_window(r, date(2027, 3, 31)) == (date(2026, 12, 1), date(2027, 2, 28))


# -------------------------------------------------------------- finding airports

def test_haversine_sanity():
    assert 14 < haversine_km(*CONNAUGHT_PLACE, 28.55563, 77.09519) < 16  # CP to IGI
    assert haversine_km(10, 10, 10, 10) == 0


def test_nearest_airports(db, lounge):
    near_cp = nearest_airports(db, *CONNAUGHT_PLACE)
    assert near_cp[0]["iata"] == "DEL" and near_cp[0]["at_airport"] is False
    at_igi = nearest_airports(db, 28.5562, 77.1000)
    assert at_igi[0]["at_airport"] is True
    # North Goa is close to both Goa airports
    assert {a["iata"] for a in nearest_airports(db, 15.55, 73.85)} >= {"GOI", "GOX"}
    assert nearest_airports(db, 0.0, 0.0) == []  # nothing within 150 km


@pytest.mark.parametrize("query,first", [
    ("DEL", "DEL"), ("del", "DEL"), ("Delhi", "DEL"), ("New Delhi airport", "DEL"),
    ("Kempegowda", "BLR"), ("Bangalore T1", "BLR"), ("bombay", "BOM"), ("Cochin", "COK"),
    ("Chandigarh International", "IXC"),
])
def test_search_airports(db, lounge, query, first):
    assert search_airports(db, query)[0]["iata"] == first


def test_search_airports_ambiguous_and_missing(db, lounge):
    assert {a["iata"] for a in search_airports(db, "Goa")} == {"GOI", "GOX"}
    assert search_airports(db, "Patna") == []
    assert search_airports(db, "  ") == []


# ------------------------------------------------------------- cards at lounges

def test_delhi_t3_domestic_for_the_worked_example(db, lounge):
    result = airport_lounges_for_user(db, lounge["vikram"].id, "DEL", side="domestic", terminal="T3",
                                      today=date(2027, 1, 1), travel_date=TRAVEL)
    assert result["terminals"] == ["T1", "T2", "T3"] and result["terminal"] == "T3"
    encalm = _lounge(result, "DEL-T3-D-encalm")
    cards = _cards(encalm)
    # Order: confirmed first, free before spend-based; then cards we haven't confirmed
    assert [c["card_name"] for c in encalm["cards"]][:2] == ["HSBC Premier Credit Card", "HDFC Diners Club Privilege"]
    hsbc = cards["HSBC Premier Credit Card"]
    assert (hsbc["match"], hsbc["status"], hsbc["headline"]) == ("confirmed", "eligible", "Free · unlimited")
    assert "utkarsh" in hsbc["accepted_via"]["source_url"]
    diners = cards["HDFC Diners Club Privilege"]
    assert (diners["match"], diners["status"]) == ("confirmed", "conditional")
    assert diners["headline"] == "Free if you spent ₹60,000 between 1 Oct 2026 and 31 Dec 2026"
    for name in ("Tata Neu HDFC Bank Credit Card", "Swiggy HDFC Bank Credit Card",
                 "American Express Membership Rewards Credit Card"):
        assert cards[name]["match"] == "unknown"
    assert "Airtel Axis Bank Credit Card" not in cards
    assert encalm["cards_without_access"] == 6
    assert encalm["counts"] == {"confirmed": 2, "not_confirmed": 0, "unknown": 3}


def test_card_not_on_a_lounges_list_is_not_confirmed(db, lounge):
    result = airport_lounges_for_user(db, lounge["vikram"].id, "DEL", side="domestic", terminal="T2",
                                      travel_date=TRAVEL)
    cards = _cards(_lounge(result, "DEL-T2-D-encalm"))
    # T2 isn't on the Mastercard list, but is on HDFC's Diners list
    assert cards["HSBC Premier Credit Card"]["match"] == "not_confirmed"
    assert cards["HSBC Premier Credit Card"]["accepted_via"] is None
    assert cards["HDFC Diners Club Privilege"]["match"] == "confirmed"
    assert [c["match"] for c in _lounge(result, "DEL-T2-D-encalm")["cards"]][:2] == ["confirmed", "not_confirmed"]


def test_international_side_uses_the_international_rule(db, lounge):
    result = airport_lounges_for_user(db, lounge["vikram"].id, "DEL", side="international", travel_date=TRAVEL)
    assert result["terminals"] == ["T3"]
    cards = _cards(_lounge(result, "DEL-T3-I-encalm"))
    # HSBC's international access is via LoungeKey, which has no India list here
    assert cards["HSBC Premier Credit Card"]["match"] == "not_confirmed"
    assert cards["HDFC Diners Club Privilege"]["match"] == "confirmed"
    assert cards["HDFC Diners Club Privilege"]["visits_label"] == "1 per quarter"


def test_bank_lounge_set_confirms_the_indianoil_premium_card(db, ravi):
    result = airport_lounges_for_user(db, ravi.id, "BOM", side="domestic", terminal="T1B", travel_date=TRAVEL)
    oasis = _cards(_lounge(result, "BOM-T1B-D-oasis"))["IndianOil Axis Bank Premium Credit Card"]
    adani = _cards(_lounge(result, "BOM-T1B-D-adani"))["IndianOil Axis Bank Premium Credit Card"]
    assert (oasis["match"], oasis["status"]) == ("confirmed", "conditional")
    assert oasis["spend_text"] == "Free if you spent ₹50,000 between 1 Oct 2026 and 31 Dec 2026"
    assert adani["match"] == "not_confirmed"
    # Lounges with confirmed cards come first
    assert result["lounges"][0]["key"] == "BOM-T1B-D-oasis"
    # No international rule for this card, so it's left out there
    intl = airport_lounges_for_user(db, ravi.id, "BOM", side="international", travel_date=TRAVEL)
    assert all(not l["cards"] for l in intl["lounges"])


@pytest.mark.parametrize("asked,got", [("T3", "T3"), ("t3", "T3"), ("3", "T3"), ("T9", None), (None, None)])
def test_terminal_matching(db, lounge, asked, got):
    result = airport_lounges_for_user(db, lounge["vikram"].id, "DEL", terminal=asked, travel_date=TRAVEL)
    assert result["terminal"] == got
    if got is None:
        assert {l["terminal"] for l in result["lounges"]} == {"T1", "T2", "T3"}


def test_terminal_names_keep_their_case(db, lounge):
    result = airport_lounges_for_user(db, lounge["vikram"].id, "PNQ", terminal="new", travel_date=TRAVEL)
    assert result["terminal"] == "New"
    assert result["terminals"] == ["T1", "New"]


def test_unknown_airport_and_unchecked_cards(db, lounge):
    assert airport_lounges_for_user(db, lounge["vikram"].id, "PAT") is None
    priya = airport_lounges_for_user(db, lounge["priya"].id, "DEL", terminal="T3", travel_date=TRAVEL)
    cards = _cards(_lounge(priya, "DEL-T3-D-encalm"))
    assert cards["HSBC Live+ Credit Card"]["match"] == "unknown"
    assert cards["HSBC Premier Credit Card"]["match"] == "confirmed"


def test_closed_lounges_and_expired_listings_drop_out(db, lounge):
    encalm = db.query(Lounge).filter_by(key="DEL-T3-D-encalm").one()
    mc = next(a for a in encalm.acceptances if a.seed_key.endswith(":mc_india"))
    mc.effective_to = date(2027, 1, 1)
    db.commit()
    result = airport_lounges_for_user(db, lounge["vikram"].id, "DEL", terminal="T3", travel_date=TRAVEL)
    assert _cards(_lounge(result, "DEL-T3-D-encalm"))["HSBC Premier Credit Card"]["match"] == "not_confirmed"
    encalm.status = "closed"
    db.commit()
    result = airport_lounges_for_user(db, lounge["vikram"].id, "DEL", terminal="T3", travel_date=TRAVEL)
    assert "DEL-T3-D-encalm" not in {l["key"] for l in result["lounges"]}


# -------------------------------------------------------------------- API

def test_airport_api(client, lounge):
    h = jwt_headers(lounge["vikram"])
    near = client.get("/api/lounge/airports/nearby", params={"lat": CONNAUGHT_PLACE[0], "lng": CONNAUGHT_PLACE[1]},
                      headers=h).json()
    assert near["airports"][0]["iata"] == "DEL"
    found = client.get("/api/lounge/airports/search", params={"q": "bengaluru"}, headers=h).json()
    assert found["airports"][0]["iata"] == "BLR"
    delhi = client.get("/api/lounge/airports/del", params={"side": "domestic", "terminal": "T3",
                                                           "travel_date": "2027-01-15"}, headers=h)
    assert delhi.status_code == 200
    assert delhi.json()["lounges"][0]["cards"][0]["card_name"] == "HSBC Premier Credit Card"


def test_airport_api_errors(client, lounge):
    h = jwt_headers(lounge["vikram"])
    assert client.get("/api/lounge/airports/PAT", headers=h).status_code == 404
    assert client.get("/api/lounge/airports/DEL", params={"side": "moon"}, headers=h).status_code == 422
    assert client.get("/api/lounge/airports/nearby", params={"lat": 200, "lng": 0}, headers=h).status_code == 422
    assert client.get("/api/lounge/airports/search", params={"q": "d"}, headers=h).status_code == 422
    assert client.get("/api/lounge/airports/DEL").status_code == 401


# -------------------------------------------------------------------- MCP

def _key(client, user):
    return client.post("/api/mcp-keys", json={"name": "Claude"}, headers=jwt_headers(user)).json()["api_key"]


def test_mcp_find_airport(client, lounge):
    key = _key(client, lounge["vikram"])
    assert [a["iata"] for a in call_tool(client, key, "find_airport", {"query": "Delhi"})["airports"]] == ["DEL"]
    assert "15 major" in call_tool(client, key, "find_airport", {"query": "Patna"})["note"]


def test_mcp_lounge_access_at_an_airport(client, lounge):
    key = _key(client, lounge["vikram"])
    out = call_tool(client, key, "get_lounge_access",
                    {"airport": "Delhi", "terminal": "T3", "travel_date": "2027-01-15"})
    al = out["airport_lounges"]
    assert al["airport"]["iata"] == "DEL" and al["terminal"] == "T3"
    assert al["lounges"][0]["cards"][0]["match"] == "confirmed"
    assert out["app_url"].endswith("/lounge/airport/DEL?side=domestic")
    intl = call_tool(client, key, "get_lounge_access", {"airport": "DEL", "international": True})
    assert intl["airport_lounges"]["side"] == "international"
    goa = call_tool(client, key, "get_lounge_access", {"airport": "Goa"})
    assert goa["airport_lounges"]["airport"]["iata"] in ("GOI", "GOX")
    assert len(goa["other_airports"]) == 1
    nowhere = call_tool(client, key, "get_lounge_access", {"airport": "Patna"})
    assert "airport_lounges" not in nowhere and "No lounge data" in nowhere["airport_note"]
    assert nowhere["app_url"].endswith("/lounge")
