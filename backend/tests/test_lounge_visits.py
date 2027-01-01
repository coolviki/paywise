"""Airport visits: admins record what happened with a card at a lounge, and the latest
visit beats the official lists for that card at that lounge."""
from datetime import date, timedelta

import pytest

from app.models import Lounge, LoungeVisit
from app.services.lounge_service import airport_lounges_for_user
from tests.conftest import jwt_headers
from tests.test_lounge_airports import TRAVEL, _cards, _lounge, ravi  # noqa: F401 - fixture

HSBC = "HSBC Premier Credit Card"
PREMIUM = "IndianOil Axis Bank Premium Credit Card"


def _visit(db, lounge_key, card, outcome, visited_on, notes=None):
    lounge = db.query(Lounge).filter_by(key=lounge_key).one()
    db.add(LoungeVisit(lounge_id=lounge.id, card_id=card.id, outcome=outcome, visited_on=visited_on, notes=notes))
    db.commit()


def _at(db, user, iata, terminal, key, side="domestic"):
    result = airport_lounges_for_user(db, user.id, iata, side=side, terminal=terminal, travel_date=TRAVEL)
    return _cards(_lounge(result, key))


# ------------------------------------------------------------------ matching

def test_free_visit_confirms_a_card_the_lists_dont(db, lounge):
    # DEL T2 Encalm isn't on the Mastercard list, so HSBC Premier is "ask at the desk"
    assert _at(db, lounge["vikram"], "DEL", "T2", "DEL-T2-D-encalm")[HSBC]["match"] == "not_confirmed"
    _visit(db, "DEL-T2-D-encalm", lounge["cards"][HSBC], "let_in_free", date(2027, 1, 3), "Swiped, ₹2 charge refunded")
    hsbc = _at(db, lounge["vikram"], "DEL", "T2", "DEL-T2-D-encalm")[HSBC]
    assert hsbc["match"] == "confirmed"
    assert hsbc["last_visit"] == {"outcome": "let_in_free", "visited_on": "2027-01-03",
                                  "notes": "Swiped, ₹2 charge refunded",
                                  "text": "Let in free on 3 Jan 2027 (a PayWise visit)"}
    assert hsbc["headline"] == "Free · unlimited"  # the rule still says how many visits


def test_refusal_overrides_an_official_list(db, lounge):
    _visit(db, "DEL-T3-D-encalm", lounge["cards"][HSBC], "refused", date(2027, 1, 2), "Desk said Mastercard ended")
    cards = _at(db, lounge["vikram"], "DEL", "T3", "DEL-T3-D-encalm")
    assert cards[HSBC]["match"] == "not_confirmed"
    assert cards[HSBC]["last_visit"]["text"] == "Refused on 2 Jan 2027 (a PayWise visit)"
    assert cards[HSBC]["accepted_via"] is not None  # the list is still shown; the visit wins
    # Only that lounge: other lounges on the list still confirm the card
    assert _at(db, lounge["vikram"], "DEL", "T1", "DEL-T1-D-encalm")[HSBC]["match"] == "confirmed"


def test_latest_visit_wins(db, lounge):
    card = lounge["cards"][HSBC]
    _visit(db, "DEL-T3-D-encalm", card, "refused", date(2026, 12, 1))
    _visit(db, "DEL-T3-D-encalm", card, "let_in_free", date(2027, 1, 5))
    assert _at(db, lounge["vikram"], "DEL", "T3", "DEL-T3-D-encalm")[HSBC]["match"] == "confirmed"
    # Recorded later but for an earlier date: still loses to the newer visit
    _visit(db, "DEL-T3-D-encalm", card, "charged", date(2026, 11, 1))
    assert _at(db, lounge["vikram"], "DEL", "T3", "DEL-T3-D-encalm")[HSBC]["last_visit"]["outcome"] == "let_in_free"


def test_visit_applies_to_every_holder_of_the_card(db, lounge):
    _visit(db, "DEL-T2-D-encalm", lounge["cards"][HSBC], "let_in_free", date(2027, 1, 3))
    assert _at(db, lounge["priya"], "DEL", "T2", "DEL-T2-D-encalm")[HSBC]["match"] == "confirmed"


def test_free_visit_confirms_an_unchecked_card(db, lounge):
    swiggy = "Swiggy HDFC Bank Credit Card"
    _visit(db, "DEL-T3-D-encalm", lounge["cards"][swiggy], "let_in_free", date(2027, 1, 3))
    card = _at(db, lounge["vikram"], "DEL", "T3", "DEL-T3-D-encalm")[swiggy]
    assert (card["match"], card["status"]) == ("confirmed", "unknown")
    assert card["headline"] == "Let in free on 3 Jan 2027 (a PayWise visit)"


def test_card_whose_rule_says_no_access_stays_hidden(db, lounge):
    airtel = "Airtel Axis Bank Credit Card"
    _visit(db, "DEL-T3-D-encalm", lounge["cards"][airtel], "let_in_free", date(2027, 1, 3))
    assert airtel not in _at(db, lounge["vikram"], "DEL", "T3", "DEL-T3-D-encalm")


def test_bank_list_card_refused_at_one_lounge(db, ravi):  # noqa: F811
    from app.models import Card
    premium = db.query(Card).filter_by(name=PREMIUM).one()
    _visit(db, "BOM-T1B-D-oasis", premium, "charged", date(2027, 1, 2))
    assert _at(db, ravi, "BOM", "T1B", "BOM-T1B-D-oasis")[PREMIUM]["match"] == "not_confirmed"


# ----------------------------------------------------------------------- API

def test_admin_records_a_visit_and_users_see_it(client, lounge):
    admin, user = jwt_headers(lounge["admin"]), jwt_headers(lounge["vikram"])
    airports = client.get("/api/admin/lounge/airports", headers=admin).json()
    delhi = next(a for a in airports if a["iata"] == "DEL")
    t2 = next(l for l in delhi["lounges"] if l["key"] == "DEL-T2-D-encalm")
    card_id = str(lounge["cards"][HSBC].id)

    r = client.post("/api/admin/lounge/visits", headers=admin, json={
        "lounge_id": t2["id"], "card_id": card_id, "outcome": "let_in_free",
        "visited_on": "2027-01-01", "notes": "  Went in with a swipe  "})
    assert r.status_code == 201, r.text
    body = r.json()
    assert (body["outcome_label"], body["notes"], body["card_name"]) == ("Let in free", "Went in with a swipe", HSBC)
    assert body["airport"]["iata"] == "DEL" and body["rule_hint"] is None

    seen = client.get("/api/lounge/airports/DEL", params={"terminal": "T2", "travel_date": "2027-01-15"},
                      headers=user).json()
    assert _cards(_lounge(seen, "DEL-T2-D-encalm"))[HSBC]["match"] == "confirmed"

    listed = client.get("/api/admin/lounge/visits", headers=admin).json()
    assert [v["id"] for v in listed] == [body["id"]]
    assert client.delete(f"/api/admin/lounge/visits/{body['id']}", headers=admin).status_code == 204
    assert client.get("/api/admin/lounge/visits", headers=admin).json() == []
    assert client.delete(f"/api/admin/lounge/visits/{body['id']}", headers=admin).status_code == 404


@pytest.mark.parametrize("card,outcome,hint", [
    ("Airtel Axis Bank Credit Card", "let_in_free", "no domestic lounge access"),
    ("Swiggy HDFC Bank Credit Card", "let_in_free", None),  # rule exists but needs a check
    ("HSBC Live+ Credit Card", "let_in_free", "hasn't checked this card"),
    (HSBC, "refused", "Bank changed it"),
    (HSBC, "let_in_free", None),
])
def test_visit_rule_hints(client, lounge, card, outcome, hint):
    admin = jwt_headers(lounge["admin"])
    encalm = next(l for a in client.get("/api/admin/lounge/airports", headers=admin).json() if a["iata"] == "DEL"
                  for l in a["lounges"] if l["key"] == "DEL-T3-D-encalm")
    r = client.post("/api/admin/lounge/visits", headers=admin, json={
        "lounge_id": encalm["id"], "card_id": str(lounge["cards"][card].id), "outcome": outcome,
        "visited_on": "2027-01-01"})
    assert r.status_code == 201, r.text
    if hint is None:
        assert r.json()["rule_hint"] is None
    else:
        assert hint in r.json()["rule_hint"]


def test_visit_validation(client, lounge):
    admin = jwt_headers(lounge["admin"])
    encalm = next(l for a in client.get("/api/admin/lounge/airports", headers=admin).json() if a["iata"] == "DEL"
                  for l in a["lounges"])
    base = {"lounge_id": encalm["id"], "card_id": str(lounge["cards"][HSBC].id), "outcome": "let_in_free",
            "visited_on": "2027-01-01"}
    tomorrow = (date.today() + timedelta(days=1)).isoformat()
    assert client.post("/api/admin/lounge/visits", headers=admin, json={**base, "visited_on": tomorrow}).status_code == 422
    assert client.post("/api/admin/lounge/visits", headers=admin, json={**base, "outcome": "maybe"}).status_code == 422
    assert client.post("/api/admin/lounge/visits", headers=admin,
                       json={**base, "card_id": str(lounge["admin"].id)}).status_code == 404
    assert client.post("/api/admin/lounge/visits", headers=admin,
                       json={**base, "lounge_id": str(lounge["admin"].id)}).status_code == 404
    # Admins only
    user = jwt_headers(lounge["vikram"])
    assert client.post("/api/admin/lounge/visits", headers=user, json=base).status_code == 403
    assert client.get("/api/admin/lounge/airports", headers=user).status_code == 403


def test_admin_adds_a_missing_lounge(client, lounge, db):
    admin = jwt_headers(lounge["admin"])
    r = client.post("/api/admin/lounge/lounges", headers=admin, json={
        "iata": "del", "terminal": "1", "side": "domestic", "name": "Bird Lounge", "operator": " Bird "})
    assert r.status_code == 201, r.text
    new = r.json()
    assert (new["key"], new["terminal"], new["operator"]) == ("DEL-T1-D-bird-lounge", "T1", "Bird")
    dup = client.post("/api/admin/lounge/lounges", headers=admin, json={
        "iata": "DEL", "terminal": "t1", "side": "domestic", "name": "Bird lounge"})
    assert dup.status_code == 409
    assert client.post("/api/admin/lounge/lounges", headers=admin, json={
        "iata": "PAT", "terminal": "T1", "side": "domestic", "name": "X Lounge"}).status_code == 404

    # Nobody is confirmed at a new lounge until a visit says so
    result = airport_lounges_for_user(db, lounge["vikram"].id, "DEL", terminal="T1", travel_date=TRAVEL)
    bird = _cards(_lounge(result, "DEL-T1-D-bird-lounge"))
    assert bird[HSBC]["match"] == "not_confirmed"
    client.post("/api/admin/lounge/visits", headers=admin, json={
        "lounge_id": new["id"], "card_id": str(lounge["cards"][HSBC].id), "outcome": "let_in_free",
        "visited_on": "2027-01-01"})
    result = airport_lounges_for_user(db, lounge["vikram"].id, "DEL", terminal="T1", travel_date=TRAVEL)
    assert _cards(_lounge(result, "DEL-T1-D-bird-lounge"))[HSBC]["match"] == "confirmed"


def test_reseeding_keeps_visits_and_added_lounges(client, lounge, db):
    from app.services.lounge_seed import seed_lounge_data
    admin = jwt_headers(lounge["admin"])
    new = client.post("/api/admin/lounge/lounges", headers=admin, json={
        "iata": "DEL", "terminal": "T1", "side": "domestic", "name": "Bird Lounge"}).json()
    _visit(db, "DEL-T2-D-encalm", lounge["cards"][HSBC], "let_in_free", date(2027, 1, 3))
    seed_lounge_data(db)
    db.commit()
    assert db.query(LoungeVisit).count() == 1
    assert db.query(Lounge).filter_by(key=new["key"]).count() == 1
