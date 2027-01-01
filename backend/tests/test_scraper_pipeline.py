"""Card-benefit scraper: honest fetching, sitemap discovery, quote-checked AI extraction,
per-page results. Runs against a fake bank site and a fake Gemini (no network)."""
import json

import httpx
import pytest

from app.models import (Bank, Brand, Card, PendingEcosystemChange, ScraperPageResult, ScraperPageSnapshot,
                        ScraperRun)
from app.services.scraper import sources
from app.services.scraper.discovery import match_card
from app.services.scraper.extractor import GeminiExtractor, page_text, validate
from app.services.scraper.fetcher import USER_AGENT, PoliteFetcher, classify
from app.services.scraper.service import ScraperService, scraper_status
from app.services.scraper.sources import BankSource
from tests.conftest import jwt_headers

SITE = "https://bank.example"

SWIGGY_PAGE = """<html><head><script>var tracking = "10% off everything";</script></head><body>
<nav>Home Cards Loans</nav>
<h1>Swiggy HDFC Bank Credit Card</h1>
<p>Get 10% cashback on Swiggy app orders.</p>
<p>5% cashback on online spends across top merchants.</p>
<footer>Terms apply</footer></body></html>"""

PAGES = {
    "/robots.txt": (200, "User-agent: *\nDisallow: /credit-cards/private-credit-card\n"),
    "/sitemap.xml": (200, f"""<sitemapindex><sitemap><loc>{SITE}/cards-sitemap.xml</loc></sitemap>
        <sitemap><loc>{SITE}/blog-sitemap.xml</loc></sitemap></sitemapindex>"""),
    "/cards-sitemap.xml": (200, "<urlset>" + "".join(f"<url><loc>{SITE}/credit-cards/{s}</loc></url>" for s in [
        "swiggy-credit-card", "diners-privilege-credit-card", "diners-club-black-credit-card",
        "tata-neu-plus-credit-card", "tata-neu-infinity-credit-card", "swiggy-credit-card-faqs",
        "blocked-one-credit-card", "private-credit-card"]) + "</urlset>"),
    "/credit-cards/swiggy-credit-card": (200, SWIGGY_PAGE),
    "/credit-cards/diners-privilege-credit-card": (200, "<p>" + "Diners Club Privilege benefits. " * 20 + "</p>"),
    "/credit-cards/blocked-one-credit-card": (403, "Forbidden"),
    "/credit-cards/private-credit-card": (200, "never fetched"),
}


def bank_site(request: httpx.Request):
    assert request.headers["user-agent"] == USER_AGENT  # always the honest identity
    if request.url.path == "/blog-sitemap.xml":
        raise AssertionError("blog sitemaps are skipped")
    status, body = PAGES.get(request.url.path, (404, "not found"))
    return httpx.Response(status, text=body)


class FakeGemini:
    def __init__(self, answers=None, status=200):
        self.calls = []
        self.answers = answers or {}
        self.status = status

    def __call__(self, request: httpx.Request):
        prompt = json.loads(request.content)["contents"][0]["parts"][0]["text"]
        card = prompt.split("Card: ", 1)[1].split(" (", 1)[0]
        self.calls.append(card)
        if self.status != 200:
            return httpx.Response(self.status, text="nope")
        payload = {"benefits": self.answers.get(card, [])}
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": json.dumps(payload)}]}}]})


SWIGGY_ANSWER = [
    {"brand": "Swiggy", "benefit_rate": 10, "benefit_type": "cashback",
     "quote": "Get 10% cashback on Swiggy app orders."},
    {"brand": "Zomato", "benefit_rate": 10, "benefit_type": "cashback", "quote": "10% cashback on Zomato orders"},
]


@pytest.fixture
def fake_bank(db, monkeypatch):
    monkeypatch.setitem(sources.BANK_SOURCES, "hdfc", BankSource(
        "hdfc", "HDFC Bank", [f"{SITE}/sitemap.xml"], rf"^{SITE}/credit-cards/[a-z0-9-]+-credit-card$"))
    bank = Bank(name="HDFC Bank", code="hdfc")
    db.add(bank)
    db.flush()
    cards = {}
    for name in ["Swiggy HDFC Bank Credit Card", "HDFC Diners Club Privilege", "Tata Neu HDFC Bank Credit Card",
                 "HDFC Millennia", "HDFC Blocked One", "HDFC Private"]:
        cards[name] = Card(bank_id=bank.id, name=name, card_type="credit")
        db.add(cards[name])
    db.add(Brand(name="Swiggy", code="swiggy"))
    db.commit()
    scraper_status.is_running = False
    return cards


def tools(gemini):
    fetcher = PoliteFetcher(httpx.AsyncClient(transport=httpx.MockTransport(bank_site), follow_redirects=True,
                                              headers={"User-Agent": USER_AGENT}), min_delay=0)
    extractor = GeminiExtractor("test-key", "gemini-test", httpx.AsyncClient(transport=httpx.MockTransport(gemini)))
    return fetcher, extractor


# ------------------------------------------------------------------- units

@pytest.mark.parametrize("status,url,text,outcome", [
    (200, f"{SITE}/x", "<p>card</p>" * 5000, "ok"),
    (404, f"{SITE}/x", "", "not_found"),
    (403, f"{SITE}/x", "", "blocked"),
    (406, f"{SITE}/x", "", "blocked"),
    (429, f"{SITE}/x", "", "blocked"),
    (200, f"{SITE}/fortiadc_captcha", "", "blocked"),
    (200, f"{SITE}/x", "<h1>Please complete the captcha</h1>", "blocked"),
    (200, "https://www.kotak.bank.in/error/err.html", "oops", "not_found"),
    (503, f"{SITE}/x", "", "error"),
])
def test_classify(status, url, text, outcome):
    assert classify(status, url, text) == outcome


URLS = [f"{SITE}/credit-cards/{s}-credit-card" for s in
        ["diners-privilege", "diners-club-black", "diners-club-black-metal-edition", "tata-neu-plus",
         "tata-neu-infinity", "swiggy", "millennia"]]


@pytest.mark.parametrize("card,slug", [
    ("HDFC Diners Club Privilege", "diners-privilege"),
    ("HDFC Diners Club Black", "diners-club-black"),
    ("HDFC Diners Club Black Metal Edition", "diners-club-black-metal-edition"),
    ("Tata Neu Infinity HDFC Bank Credit Card", "tata-neu-infinity"),
    ("Swiggy HDFC Bank Credit Card", "swiggy"),
    ("Tata Neu HDFC Bank Credit Card", None),  # Plus or Infinity? Don't guess
    ("HDFC Regalia Gold", None),
    ("HDFC Credit Card", None),
])
def test_match_card(card, slug):
    assert match_card(card, URLS) == (f"{SITE}/credit-cards/{slug}-credit-card" if slug else None)


@pytest.mark.parametrize("card,slug", [
    ("Federal Bank Visa Celesta Credit Card", "visa-celesta"),
    ("Federal Bank Mastercard Celesta Credit Card", "celesta"),
    ("Federal Bank Visa Signet Credit Card", "visa-signet"),
    ("Scapia Federal Bank Credit Card", None),
])
def test_match_card_uses_network_words_to_break_ties(card, slug):
    urls = [f"{SITE}/{s}-credit-card" for s in ["celesta", "visa-celesta", "signet", "visa-signet", "rupay-signet"]]
    assert match_card(card, urls) == (f"{SITE}/{slug}-credit-card" if slug else None)


def test_page_text_drops_scripts_and_navigation():
    text = page_text(SWIGGY_PAGE)
    assert "Get 10% cashback on Swiggy app orders." in text
    assert "tracking" not in text and "Home Cards Loans" not in text and "Terms apply" not in text


def test_validate_keeps_only_quotes_on_the_page():
    text = page_text(SWIGGY_PAGE) + " Earn 5X reward points on SmartBuy. ₹500 voucher on Tata Neu."
    kept, dropped = validate({"benefits": [
        *SWIGGY_ANSWER,
        {"brand": "SmartBuy", "benefit_rate": 5, "benefit_type": "points", "quote": "earn 5x   reward points on smartbuy"},
        {"brand": "Swiggy", "benefit_rate": 15, "benefit_type": "cashback", "quote": "Get 10% cashback on Swiggy app orders."},
        {"brand": "Amazon", "benefit_rate": 5, "quote": "5%"},
        {"brand": "", "benefit_rate": 5, "quote": "Get 10% cashback on Swiggy app orders."},
        {"oops": True},
    ]}, text)
    assert [(p.brand, p.benefit_rate, p.benefit_type) for p in kept] == [("Swiggy", 10, "cashback"), ("SmartBuy", 5, "points")]
    assert len(dropped) == 5
    assert any("quote not on the page" in d and "Zomato" in d for d in dropped)
    assert any("rate 15 not in the quote" in d for d in dropped)


# -------------------------------------------------------------- full runs

def test_run_records_every_page_and_queues_verified_benefits(db, fake_bank):
    gemini = FakeGemini({"Swiggy HDFC Bank Credit Card": SWIGGY_ANSWER})
    fetcher, extractor = tools(gemini)
    out = ScraperService(db).run_sync("hdfc", fetcher=fetcher, extractor=extractor)
    assert out["status"] == "completed", out

    bank = out["banks"]["hdfc"]
    assert bank["product_pages"] == 7  # the -faqs page is left out
    assert (bank["pages"], bank["ok"], bank["blocked"], bank["proposed"], bank["rejected"]) == (4, 2, 1, 1, 1)
    assert set(bank["cards_without_page"]) == {"Tata Neu HDFC Bank Credit Card", "HDFC Millennia"}
    assert bank["check_by_hand"] is None

    results = {r.card_name: r for r in db.query(ScraperPageResult).all()}
    assert results["HDFC Blocked One"].outcome == "blocked" and results["HDFC Blocked One"].http_status == 403
    assert results["HDFC Private"].outcome == "robots_disallowed"
    assert "Zomato" in results["Swiggy HDFC Bank Credit Card"].error
    assert sorted(gemini.calls) == ["HDFC Diners Club Privilege", "Swiggy HDFC Bank Credit Card"]

    pending = db.query(PendingEcosystemChange).one()
    assert pending.card.name == "Swiggy HDFC Bank Credit Card"
    assert (float(pending.benefit_rate), pending.benefit_type) == (10.0, "cashback")
    assert pending.description == '"Get 10% cashback on Swiggy app orders."'
    assert pending.source_url == f"{SITE}/credit-cards/swiggy-credit-card"


def test_unchanged_pages_skip_the_ai_next_time(db, fake_bank):
    gemini = FakeGemini({"Swiggy HDFC Bank Credit Card": SWIGGY_ANSWER})
    ScraperService(db).run_sync("hdfc", *tools(gemini))
    calls = len(gemini.calls)
    out = ScraperService(db).run_sync("hdfc", *tools(gemini))
    assert len(gemini.calls) == calls
    assert out["banks"]["hdfc"]["unchanged"] == 2
    assert db.query(PendingEcosystemChange).count() == 1  # no duplicate proposal
    # The page changes: read again
    PAGES["/credit-cards/swiggy-credit-card"] = (200, SWIGGY_PAGE.replace("10%", "12%"))
    try:
        ScraperService(db).run_sync("hdfc", *tools(gemini))
        assert gemini.calls.count("Swiggy HDFC Bank Credit Card") == 2
    finally:
        PAGES["/credit-cards/swiggy-credit-card"] = (200, SWIGGY_PAGE)


def test_ai_failure_is_recorded_and_the_run_completes(db, fake_bank):
    out = ScraperService(db).run_sync("hdfc", *tools(FakeGemini(status=402)))
    assert out["status"] == "completed"
    assert any("credits depleted" in e for e in out["errors"])
    swiggy = db.query(ScraperPageResult).filter_by(card_name="Swiggy HDFC Bank Credit Card").one()
    assert "credits depleted" in swiggy.error
    # Not marked as extracted, so the next run (with credits) reads it
    assert db.query(ScraperPageSnapshot).filter(ScraperPageSnapshot.extracted_at.isnot(None)).count() == 0


def test_no_gemini_key_still_records_pages(db, fake_bank, monkeypatch):
    from app.core.config import settings
    monkeypatch.setattr(settings, "gemini_api_key", None)
    fetcher, _ = tools(FakeGemini())
    out = ScraperService(db).run_sync("hdfc", fetcher=fetcher)
    assert out["banks"]["hdfc"]["ok"] == 2
    swiggy = db.query(ScraperPageResult).filter_by(card_name="Swiggy HDFC Bank Credit Card").one()
    assert "no GEMINI_API_KEY" in swiggy.error


def test_blocked_sitemap_and_manual_banks_are_flagged(db, fake_bank, monkeypatch):
    monkeypatch.setitem(sources.BANK_SOURCES, "hdfc", BankSource(
        "hdfc", "HDFC Bank", [f"{SITE}/credit-cards/blocked-one-credit-card"], r".*"))
    out = ScraperService(db).run_sync("hdfc", *tools(FakeGemini()))
    assert "Couldn't read the bank's sitemap (blocked)" in out["banks"]["hdfc"]["check_by_hand"]
    kotak = ScraperService(db).run_sync("kotak", *tools(FakeGemini()))
    assert "no sitemap" in kotak["banks"]["kotak"]["check_by_hand"]


def test_unknown_bank_and_status_endpoint(client, db, fake_bank):
    assert "Unknown bank" in ScraperService(db).run_sync("nope")["error"]
    ScraperService(db).run_sync("hdfc", *tools(FakeGemini({"Swiggy HDFC Bank Credit Card": SWIGGY_ANSWER})))
    from app.models import User
    admin = User(email="scraper-admin@example.com", name="Admin", auth_provider="google", is_admin=True)
    db.add(admin)
    db.commit()
    status = client.get("/api/admin/scraper/status", headers=jwt_headers(admin)).json()
    latest = status["latest_run"]
    assert latest["status"] == "completed" and latest["bank"] == "hdfc"
    assert latest["banks"]["hdfc"]["proposed"] == 1
    assert {p["outcome"] for p in latest["pages"]} == {"ok", "blocked", "robots_disallowed"}
    assert db.query(ScraperRun).count() == 1


def test_sources_cover_every_bank_once():
    codes = {"hdfc", "icici", "sbi", "axis", "kotak", "idfc", "amex", "rbl", "indusind", "yes", "au",
             "federal", "bob", "sc", "hsbc"}
    assert set(sources.BANK_SOURCES) == codes
    for s in sources.BANK_SOURCES.values():
        assert bool(s.manual_reason) != bool(s.sitemaps and s.product_pattern), s.code
