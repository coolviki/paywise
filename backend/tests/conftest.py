"""Test fixtures. Needs PostgreSQL (the schema uses JSONB):

    TEST_DATABASE_URL=postgresql://user:pass@localhost/paywise_test pytest
"""
import json
import os
import uuid
from datetime import date, timedelta
from decimal import Decimal

import pytest

TEST_DB = os.environ.get("TEST_DATABASE_URL", "postgresql://pw:pw@localhost/paywise_test")
os.environ["DATABASE_URL"] = TEST_DB  # must be set before the app is imported

from fastapi.testclient import TestClient  # noqa: E402

from app.core.database import Base, SessionLocal, engine  # noqa: E402
from app.core.security import create_access_token  # noqa: E402
from app.main import app  # noqa: E402
from app.models import (  # noqa: E402
    Bank, Brand, BrandKeyword, Campaign, Card, CardEcosystemBenefit, Offer, PaymentMethod, User,
)


@pytest.fixture(autouse=True)
def clean_db():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    yield


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as c:  # runs lifespan -> starts MCP session manager
        yield c


@pytest.fixture
def db():
    session = SessionLocal()
    yield session
    session.close()


def _user(db, email, name):
    u = User(email=email, name=name, auth_provider="google")
    db.add(u)
    db.flush()
    return u


@pytest.fixture
def seed(db):
    return seed_data(db)


def seed_data(db):
    """Two users with different cards. Alice: HDFC Diners Black + Tata Neu Infinity.
    Bob: SBI Cashback only."""
    hdfc = Bank(name="HDFC Bank", code="HDFC")
    sbi = Bank(name="SBI Card", code="SBI")
    db.add_all([hdfc, sbi])
    db.flush()

    diners = Card(bank_id=hdfc.id, name="HDFC Diners Club Black", card_type="credit",
                  reward_type="points", base_reward_rate=Decimal("3.33"), annual_fee=Decimal("10000"))
    neu = Card(bank_id=hdfc.id, name="Tata Neu Infinity HDFC", card_type="credit",
               reward_type="NeuCoins", base_reward_rate=Decimal("1.5"), annual_fee=Decimal("1499"))
    sbi_cb = Card(bank_id=sbi.id, name="SBI Cashback", card_type="credit",
                  reward_type="cashback", base_reward_rate=Decimal("5"), annual_fee=Decimal("999"))
    db.add_all([diners, neu, sbi_cb])
    db.flush()

    taj = Brand(name="Taj Hotels", code="TAJ")
    db.add(taj)
    db.flush()
    db.add(BrandKeyword(brand_id=taj.id, keyword="taj"))
    db.add(CardEcosystemBenefit(card_id=neu.id, brand_id=taj.id, benefit_rate=Decimal("10"),
                                benefit_type="NeuCoins", description="10% NeuCoins at Tata brands",
                                is_active=True))
    db.add(Campaign(card_id=diners.id, brand_id=taj.id, benefit_rate=Decimal("5"),
                    benefit_type="points", description="Diners 5X at Taj",
                    start_date=date.today() - timedelta(days=1),
                    end_date=date.today() + timedelta(days=30), is_active=True))
    db.add(Offer(card_id=sbi_cb.id, title="Flat 10% off at Croma", description="Croma weekend",
                 discount_type="percentage", discount_value=Decimal("10"), is_active=True,
                 valid_until=date.today() + timedelta(days=5)))
    db.add(Offer(card_id=diners.id, title="Rs 1000 off at Croma", description="Croma electronics",
                 discount_type="flat", discount_value=Decimal("1000"), is_active=True,
                 valid_until=date.today() + timedelta(days=5)))
    db.add(Offer(card_id=diners.id, title="Expired Croma deal", discount_type="flat",
                 discount_value=Decimal("500"), is_active=True,
                 valid_until=date.today() - timedelta(days=1)))

    alice = _user(db, "alice@example.com", "Alice")
    bob = _user(db, "bob@example.com", "Bob")
    for user, card, bank in [(alice, diners, hdfc), (alice, neu, hdfc), (bob, sbi_cb, sbi)]:
        db.add(PaymentMethod(user_id=user.id, card_id=card.id, bank_id=bank.id,
                             payment_type="credit_card", is_active=True))
    db.commit()
    return {"alice": alice, "bob": bob}


def jwt_headers(user):
    return {"Authorization": f"Bearer {create_access_token({'sub': str(user.id)})}"}


MCP_HEADERS = {"Accept": "application/json, text/event-stream", "Content-Type": "application/json"}


def mcp_call(client, api_key, method, params=None):
    headers = dict(MCP_HEADERS)
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    body = {"jsonrpc": "2.0", "id": str(uuid.uuid4()), "method": method, "params": params or {}}
    return client.post("/mcp", json=body, headers=headers)


def call_tool(client, api_key, name, arguments=None):
    r = mcp_call(client, api_key, "tools/call", {"name": name, "arguments": arguments or {}})
    assert r.status_code == 200, r.text
    result = r.json()["result"]
    assert not result.get("isError"), result
    if "structuredContent" in result:
        return result["structuredContent"]
    return json.loads(result["content"][0]["text"])


# --------------------------------------------------------------- lounge access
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
    """Catalogue with the 11 worked-example cards (+ a couple more), lounge data seeded.
    vikram holds the 11, priya two HSBC cards, admin none."""
    from app.services.lounge_seed import seed_lounge_data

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
