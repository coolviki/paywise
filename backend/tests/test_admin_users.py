"""Admin → Users: who is active, with masked emails and their saved cards."""
from datetime import datetime, timedelta

import pytest

from app.models import PaymentMethod, User
from app.models.mcp_key import McpApiKey
from app.services.admin_users import mask_email
from tests.conftest import jwt_headers

URL = "/api/admin/users/active"


@pytest.mark.parametrize("email,masked", [
    ("vikram@gmail.com", "vi•••••@gmail.com"),
    ("ravi@gmail.com", "r•••••@gmail.com"),
    ("a@gmail.com", "•••••@gmail.com"),
])
def test_mask_email(email, masked):
    assert mask_email(email) == masked


def test_admin_only(client, db, lounge):
    assert client.get(URL, headers=jwt_headers(lounge["vikram"])).status_code == 403
    assert client.get(URL).status_code in (401, 403)


def test_lists_active_users_with_cards_and_masked_emails(client, db, lounge):
    now = datetime.utcnow()
    lounge["priya"].name = "Priya Shah"
    lounge["priya"].last_login = now - timedelta(days=2)
    pm = db.query(PaymentMethod).filter_by(user_id=lounge["priya"].id).first()
    pm.last_four_digits, pm.nickname = "4321", "secret nick"
    removed = db.query(PaymentMethod).filter_by(user_id=lounge["priya"].id).all()[-1]
    db.add(PaymentMethod(user_id=lounge["priya"].id, bank_id=removed.bank_id,
                         payment_type="debit_card", is_active=True))
    db.add(PaymentMethod(user_id=lounge["priya"].id, bank_id=removed.bank_id,
                         payment_type="wallet", is_active=False))
    # Old login, but uses the Claude connector
    lounge["vikram"].last_login = now - timedelta(days=200)
    db.add(McpApiKey(user_id=lounge["vikram"].id, name="k", key_prefix="pw_live_x", key_hash="h",
                     last_used_at=now - timedelta(days=1)))
    db.add(User(email="gone@example.com", name="Gone", auth_provider="google",
                last_login=now - timedelta(days=60)))
    db.commit()

    res = client.get(URL, headers=jwt_headers(lounge["admin"]))
    assert res.status_code == 200
    body = res.json()
    assert body["total_users"] == 4
    assert [u["email_masked"] for u in body["users"]] == ["vi•••••@example.com", "pr•••••@example.com"]
    vikram, priya = body["users"]
    assert vikram["name"] is None  # the name was just the email's first part
    assert priya["name"] == "Priya Shah"
    assert sorted(c["type"] for c in priya["cards"]) == ["credit_card", "credit_card", "debit_card"]
    assert "HSBC Premier Credit Card" in [c["name"] for c in priya["cards"]]
    for secret in ("priya@", "vikram@", "4321", "secret nick"):
        assert secret not in res.text

    wider = client.get(URL, params={"days": 90}, headers=jwt_headers(lounge["admin"])).json()
    assert len(wider["users"]) == 3
