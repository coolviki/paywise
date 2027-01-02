"""Users' "Did your card work here?" reports: private until an admin approves them."""
from datetime import timedelta

import pytest

from app.models import Lounge, LoungeReport, LoungeVisit, PaymentMethod
from app.services import lounge_reports
from app.services.lounge_reports import india_today
from app.services.lounge_service import airport_lounges_for_user
from tests.conftest import jwt_headers
from tests.test_lounge_airports import _cards, _lounge

HSBC = "HSBC Premier Credit Card"  # held by vikram and priya; not on the DEL T2 lounge's list
KEY = "DEL-T2-D-encalm"
NOTE = "Desk said my card was not on the machine"
URL, ADMIN_URL = "/api/lounge/reports", "/api/admin/lounge/reports"


@pytest.fixture
def s(client, db, lounge):
    """Small helper around the API for two holders of the same card and an admin."""
    class S:
        vikram, priya, admin = (jwt_headers(lounge[k]) for k in ("vikram", "priya", "admin"))
        lounge_id = str(db.query(Lounge).filter_by(key=KEY).one().id)
        card_id = str(lounge["cards"][HSBC].id)

        def body(self, **changes):
            return {"lounge_id": self.lounge_id, "card_id": self.card_id, "outcome": "let_in_free",
                    "visited_on": india_today().isoformat(), "notes": NOTE, **changes}

        def send(self, who=None, **changes):
            return client.post(URL, headers=who or self.vikram, json=self.body(**changes))

        def edit(self, report_id, who=None, **changes):
            return client.put(f"{URL}/{report_id}", headers=who or self.vikram, json=self.body(**changes))

        def page(self, who):
            r = client.get("/api/lounge/airports/DEL", params={"terminal": "T2"}, headers=who)
            assert r.status_code == 200, r.text
            return r

        def seen(self, who):
            l = _lounge(self.page(who).json(), KEY)
            return _cards(l)[HSBC], l["my_reports"]

        def pending(self):
            return client.get(ADMIN_URL, headers=self.admin).json()

        def approve(self, item, **changes):
            return client.post(f"{ADMIN_URL}/{item['id']}/approve", headers=self.admin,
                               json={"revision": item["revision"], "notes": item["notes"], **changes})
    return S()


def test_reporter_sees_it_at_once_and_nobody_else_does(s):
    r = s.send()
    assert r.status_code == 201, r.text
    card, mine = s.seen(s.vikram)
    assert card["match"] == "confirmed" and card["last_visit"]["text"].endswith("(your report)")
    assert [(m["id"], m["status"], m["notes"]) for m in mine] == [(r.json()["id"], "pending", NOTE)]

    card, mine = s.seen(s.priya)
    assert (card["match"], card["last_visit"], mine) == ("not_confirmed", None, [])
    assert NOTE not in s.page(s.priya).text


def test_approval_shares_it_anonymously(s, client, db, lounge):
    s.send()
    item, = s.pending()
    assert item["notes"] == NOTE and item["airport"]["iata"] == "DEL"
    r = s.approve(item, notes="Card machine issue")
    assert r.status_code == 200, r.text
    card, _ = s.seen(s.priya)
    assert card["match"] == "confirmed"
    assert card["last_visit"]["notes"] == "Card machine issue"  # the admin's wording, not the original
    assert card["last_visit"]["text"].endswith("(a PayWise visit)")
    assert NOTE not in s.page(s.priya).text
    assert s.pending() == []
    assert s.seen(s.vikram)[1][0]["status"] == "approved"
    assert db.query(LoungeVisit).one().reported_by is None

    visits = client.get("/api/admin/lounge/visits", headers=s.admin)
    for text in (str(item), r.text, visits.text, s.page(s.priya).text):
        assert str(lounge["vikram"].id) not in text and "vikram" not in text and "user_id" not in text


def test_rejected_report_stays_private_to_the_reporter(s, client):
    s.send()
    item, = s.pending()
    assert client.post(f"{ADMIN_URL}/{item['id']}/reject", headers=s.admin,
                       json={"revision": item["revision"]}).status_code == 204
    assert s.seen(s.vikram)[1][0]["status"] == "rejected"
    assert s.seen(s.priya)[0]["last_visit"] is None
    assert s.pending() == []


def test_editing_an_approved_report_needs_approval_again(s):
    rid = s.send().json()["id"]
    s.approve(s.pending()[0])
    # Saving without changes doesn't unshare it
    assert s.edit(rid).json()["status"] == "approved"
    assert s.seen(s.priya)[0]["match"] == "confirmed"

    assert s.edit(rid, outcome="refused", notes=None).json()["status"] == "pending"
    assert s.seen(s.vikram)[0]["match"] == "not_confirmed"
    assert s.seen(s.priya)[0]["last_visit"] is None
    s.approve(s.pending()[0])
    assert s.seen(s.priya)[0]["last_visit"]["outcome"] == "refused"


def test_admin_cannot_approve_a_version_they_have_not_seen(s):
    rid = s.send().json()["id"]
    stale, = s.pending()
    s.edit(rid, notes="something else")
    assert s.approve(stale).status_code == 409
    assert s.seen(s.priya)[0]["last_visit"] is None
    fresh, = s.pending()
    assert s.approve(fresh).status_code == 200
    assert s.approve(fresh).status_code == 409  # only once


def test_deleting_a_report_removes_the_shared_copy(s, client, db):
    rid = s.send().json()["id"]
    s.approve(s.pending()[0])
    assert client.delete(f"{URL}/{rid}", headers=s.vikram).status_code == 204
    assert s.seen(s.vikram) == (s.seen(s.priya)[0], [])
    assert db.query(LoungeVisit).count() == db.query(LoungeReport).count() == 0


def test_admin_deleting_the_visit_unshares_the_report(s, client):
    s.send()
    visit = s.approve(s.pending()[0]).json()
    assert client.delete(f"/api/admin/lounge/visits/{visit['id']}", headers=s.admin).status_code == 204
    assert s.seen(s.vikram)[1][0]["status"] == "rejected"


def test_a_later_shared_visit_beats_an_older_own_report(s, db, lounge):
    s.send(visited_on=(india_today() - timedelta(days=5)).isoformat())
    db.add(LoungeVisit(lounge_id=s.lounge_id, card_id=s.card_id, outcome="refused", visited_on=india_today()))
    db.commit()
    assert s.seen(s.vikram)[0]["last_visit"]["outcome"] == "refused"


def test_only_the_author_can_change_or_delete(s, client):
    rid = s.send().json()["id"]
    for who in (s.priya, s.admin):
        assert s.edit(rid, who=who, outcome="refused").status_code == 404
        assert client.delete(f"{URL}/{rid}", headers=who).status_code == 404
    assert client.get(ADMIN_URL, headers=s.priya).status_code == 403
    item, = s.pending()
    for action in ("approve", "reject"):
        assert client.post(f"{ADMIN_URL}/{rid}/{action}", headers=s.vikram,
                           json={"revision": item["revision"]}).status_code == 403
    assert client.post(URL, json=s.body()).status_code in (401, 403)


def test_validation(s, db, lounge):
    assert s.send(card_id=str(lounge["cards"]["HSBC Live+ Credit Card"].id)).status_code == 422  # not vikram's
    assert s.send(visited_on=(india_today() + timedelta(days=1)).isoformat()).status_code == 422
    assert s.send(visited_on=(india_today() - timedelta(days=400)).isoformat()).status_code == 422
    assert s.send(outcome="maybe").status_code == 422
    assert s.send(notes="x" * 501).status_code == 422
    assert s.send(lounge_id=s.card_id).status_code == 404
    first = s.send()
    assert first.status_code == 201
    assert s.send().status_code == 409  # same card, lounge and day
    # A card removed from the wallet can't get new reports, but the old one is still editable
    db.query(PaymentMethod).filter_by(user_id=lounge["vikram"].id, card_id=s.card_id).update({"is_active": False})
    db.commit()
    assert s.send(visited_on=(india_today() - timedelta(days=1)).isoformat()).status_code == 422
    assert s.edit(first.json()["id"], outcome="charged").status_code == 200


def test_daily_limit_counts_edits_and_deleted_reports(s, client, monkeypatch):
    monkeypatch.setattr(lounge_reports, "DAILY_LIMIT", 3)
    day = lambda n: (india_today() - timedelta(days=n)).isoformat()  # noqa: E731
    rid = s.send(visited_on=day(1)).json()["id"]
    assert client.delete(f"{URL}/{rid}", headers=s.vikram).status_code == 204
    rid = s.send(visited_on=day(2)).json()["id"]
    assert s.send(visited_on=day(2)).status_code == 409  # a failed attempt costs nothing
    assert s.edit(rid, visited_on=day(2), outcome="refused").status_code == 200
    assert s.send(visited_on=day(3)).status_code == 429
    assert s.edit(rid, visited_on=day(2), outcome="charged").status_code == 429
    assert client.delete(f"{URL}/{rid}", headers=s.vikram).status_code == 204  # deleting always works
    assert s.send(who=s.priya, visited_on=day(3)).status_code == 201  # per user
    monkeypatch.setattr(lounge_reports, "india_today", lambda: india_today() + timedelta(days=1))
    assert s.send(visited_on=day(3)).status_code == 201  # a new day


def test_my_cards_lists_every_saved_card(s, lounge, db):
    names = [c["card_name"] for c in s.page(s.vikram).json()["my_cards"]]
    assert "Airtel Axis Bank Credit Card" in names  # no lounge access by rule, still reportable
    assert airport_lounges_for_user(db, lounge["vikram"].id, "DEL")["lounges"][0].get("my_reports") is None


def test_deleting_an_account_removes_its_reports(s, client, db):
    s.send()
    assert client.delete("/api/users/me", headers=s.vikram).status_code == 204
    assert db.query(LoungeReport).count() == 0
