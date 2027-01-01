"""Direct page parsing and the LLM fallback (no network)."""
import asyncio
import json

import pytest

import app.services.llm_search.direct_search as direct_search
from app.services.llm_search.base import Platform, RestaurantOffer, SearchResult
from app.services.llm_search.direct_scrapers import ScrapeResult, parse_eazydiner, parse_swiggy
from app.services.llm_search.district_scraper import DistrictScraper

URL = "https://example.test/restaurant"


def next_data_html(page_props):
    payload = json.dumps({"props": {"pageProps": page_props}})
    return f'<html><script id="__NEXT_DATA__" type="application/json">{payload}</script></html>'


EAZYDINER_PAGE = {"detailPageV2": {"data": {"name": "The Darzi Bar & Kitchen", "offers": {
    "best_deals": {"title": "50% Off On Entire Bill.", "offer_type": "prime",
                   "discount": {"type": "percentage", "value": 50, "maximum_discount": None, "minimum_transaction": 0}},
    "best_walkin": {"discount": {"type": "flat", "value": 300, "maximum_discount": None, "minimum_transaction": 3699}},
    "payment_offers": {"coupons": [
        {"name": "HSBC Premier Credit Card Offer", "coupon_code": "HSBC1500", "payment_method": ["cc"],
         "bank_code": "hsbc", "title": "Flat 30% Off",
         "discount": {"type": "percentage", "value": 30, "maximum_discount": 1500, "minimum_transaction": 3000},
         "offer_details_1": ["30% off upto ₹1500", "Once per card per month."],
         "offer_details_2": ["Valid on HSBC Premier Mastercard Credit Card."],
         "terms_conditions": ["This coupon offers 30% Off up to ₹1500.", "Valid till 31 Jan, 2027."]},
        {"name": "EazyDiner IndusInd Bank Platinum Card", "title": "Flat ₹0 Off",
         "discount": {"type": "flat", "value": 0}, "offer_details_1": ["Use Indusind Reward Points"]},
        {"name": "Mobikwik Offer", "title": "Cashback upto ₹500",
         "discount": {"type": "cashback", "value": 500}},
        {"name": "UPI Offer", "coupon_code": "UPI1000", "title": "Flat 1% Off",
         "discount": {"type": "percentage", "value": 1, "maximum_discount": 1000, "minimum_transaction": 1},
         "offer_details_1": ["1% Off upto ₹1000"]},
    ]},
}}}}


def test_eazydiner_offers():
    offers = parse_eazydiner(next_data_html(EAZYDINER_PAGE), URL, "Darzi")
    by_type = {o.offer_type: o for o in offers}
    assert [o.offer_type for o in offers] == ["pre-booked", "walk-in", "bank_offer", "coupon"]

    assert by_type["pre-booked"].discount_text == "50% Off On Entire Bill"
    assert "Prime members only" in by_type["pre-booked"].conditions

    walkin = by_type["walk-in"]
    assert (walkin.discount_text, walkin.max_discount, walkin.min_order) == ("Flat ₹300 off on walk-in", 300, 3699)

    hsbc = by_type["bank_offer"]
    assert hsbc.discount_text == "30% off upto ₹1500 with HSBC Premier Credit Card Offer"
    assert (hsbc.bank_name, hsbc.discount_percentage, hsbc.max_discount, hsbc.min_order) == ("HSBC", 30, 1500, 3000)
    assert (hsbc.card_type, hsbc.coupon_code, hsbc.platform_url) == ("credit", "HSBC1500", URL)
    assert "Valid till 31 Jan, 2027." in hsbc.conditions

    assert by_type["coupon"].bank_name is None  # UPI isn't a bank card


def test_eazydiner_non_restaurant_page():
    assert parse_eazydiner(next_data_html({"detailPageV2": {}}), URL, "x") is None
    assert parse_eazydiner("<html>no data</html>", URL, "x") is None


def swiggy_page(tabs, addons):
    deal_widget = {"@type": "type.googleapis.com/swiggy.presentation.dinersone.v1.DealAndOfferInfo",
                   "dayWiseOfferInfo": [{"tabsOfferInfo": {"offersTab": tabs},
                                         "addOnOffer": {"offers": addons}}]}
    nearby = {"@type": "type.googleapis.com/swiggy.gandalf.widgets.v2.GridWidget",
              "gridElements": {"infoWithStyle": {"restaurants": [{"info": {"vendorOffer": {"info": {"title": "60% Off"}}}}]}}}
    return next_data_html({"widgetResponse": {"cards": [{"card": {"card": deal_widget}}, {"card": {"card": nearby}}]}})


SWIGGY_TABS = [
    {"tabInfo": {"id": "PREBOOK"}, "tabOffers": {"offers": [
        {"type": "Pre-Book", "title": "Flat 50% off on Total Bill", "description": "Mon-Sun, booking fee ₹25", "isAvailable": True},
        {"type": "RESERVATION", "title": "Flat 25% off on total bill", "description": "Mon-Sun", "isAvailable": True},
        {"type": "Pre-Book", "title": "Flat 60% off", "isAvailable": False},
    ]}},
    {"tabInfo": {"id": "WALK-IN"}, "tabOffers": {"offers": [
        {"title": "Flat 25% off on total bill", "description": "Pay bill via Swiggy to get offer", "isAvailable": True},
    ]}},
]
SWIGGY_ADDONS = [
    {"title": "Flat 10% off*", "description": "use HDFCINFINIA",
     "secondarySubtext": {"title": "Use coupon code HDFCINFINIA | Avail on final payable amount of ₹3500 or more"},
     "tnc": {"texts": ["Applicable twice per user per calendar month",
                       "User will get a maximum discount of ₹500 per transaction",
                       "Transaction amount (amount after deduction of restaurant discounts) of ₹3500 or more "
                       "payable using an HDFC Bank Infinia Credit Card are eligible for the discount"]}},
    {"title": "Cashback ₹130", "description": "use PAYTMNEW"},
]


def test_swiggy_offers():
    offers = parse_swiggy(swiggy_page(SWIGGY_TABS, SWIGGY_ADDONS), URL, "Darzi")
    summary = [(o.offer_type, o.discount_text) for o in offers]
    assert summary == [
        ("pre-booked", "Flat 50% off on Total Bill"),
        ("restaurant", "Flat 25% off on total bill"),
        ("walk-in", "Flat 25% off on total bill"),
        ("bank_offer", "Flat 10% off on HDFC Bank Infinia Credit Card"),
    ]  # unavailable deal, cashback and the nearby restaurant's 60% are left out
    hdfc = offers[-1]
    assert (hdfc.bank_name, hdfc.coupon_code, hdfc.max_discount, hdfc.min_order) == ("HDFC", "HDFCINFINIA", 500, 3500)
    assert "twice per user per calendar month" in hdfc.conditions


def test_swiggy_delisted_page():
    assert parse_swiggy(next_data_html({"errorCode": None}), URL, "x") is None


def test_rupee_sign_survives_district_parsing():
    html = r'\"title\":\"Flat ₹350 OFF on HDFC Credit Cards & more\"'
    offers = DistrictScraper()._parse_offers(html, "https://www.district.in/dining/ncr/x")
    assert offers[0].discount_text == "Flat ₹350 OFF on HDFC Credit Cards & more"
    assert offers[0].max_discount == 350


@pytest.mark.parametrize("title,pct,cap", [
    ("10% OFF up to ₹1,000 on HSBC TravelOne Credit Card", 10, 1000),
    ("10% OFF for up to ₹3,000 using RBL Bank NOVA Credit Card", 10, 3000),
    ("Flat ₹1,500 OFF using Eligible Visa Infinite Privilege Credit Card", None, 1500),
    ("10% OFF for up to ₹400 on HSBC Select Credit Cards", 10, 400),
])
def test_district_amounts_with_thousands_separators(title, pct, cap):
    html = rf'\"title\":\"{title}\"'
    offers = DistrictScraper()._parse_offers(html, "https://www.district.in/dining/ncr/x")
    assert (offers[0].discount_percentage, offers[0].max_discount) == (pct, cap)


def test_district_html_fallback_amounts():
    html = "<div>" + "x" * 10 + "</div><div>20% off up to ₹1,500 on HDFC Credit Cards, min bill ₹2,500</div>"
    offers = DistrictScraper()._parse_offers_html(html, "https://www.district.in/dining/ncr/x")
    assert offers[0].max_discount == 1500
    assert "Min ₹2,500" in offers[0].conditions


def test_llm_text_offer_amounts():
    from app.services.llm_search.perplexity import PerplexityProvider
    line = "OFFER: EazyDiner | bank_offer | 25% off up to Rs 1,000 | IndusInd Bank | No min bill"
    parsed = PerplexityProvider(api_key="x")._parse_offer_line(line, "Social", "Delhi")
    assert (parsed.discount_percentage, parsed.max_discount) == (25, 1000)


@pytest.mark.parametrize("text,bank", [
    ("30% OFF for up to ₹1,000 on Premier Credit Cards", "HSBC"),
    ("30% off upto ₹1500 with HSBC Premier Credit Card Offer", "HSBC"),
    ("Flat ₹500 OFF on AU Credit Cards", "AU Bank"),
    ("Flat ₹125 OFF on AU Bank Credit Cards", "AU Bank"),
    ("10% Off upto ₹750 with South Indian Bank Debit Cards", "South Indian Bank"),
    ("Flat ₹350 OFF on Credit Cards", None),
    ("15% OFF up to ₹500 on Ananta Credit Card", None),
])
def test_detect_bank(text, bank):
    from app.services.llm_search.base import detect_bank
    assert detect_bank(text) == bank


# ------------------------------------------------------------ fallback logic

def offer(platform, text, **kw):
    return RestaurantOffer(platform=platform, platform_display_name="x", offer_type=kw.pop("offer_type", "bank_offer"),
                           discount_text=text, **kw)


class FakeLLM:
    provider_name = "fake"

    def __init__(self, offers):
        self.offers = offers
        self.calls = []

    async def search_restaurant_offers(self, restaurant_name, city, platforms=None, parallel=True, page_url=None):
        self.calls.append((platforms, page_url))
        return SearchResult(restaurant_name=restaurant_name, city=city, offers=self.offers, provider="fake")


def run(monkeypatch, scraped, llm, platform=Platform.EAZYDINER):
    async def fake_scrape(p, name, city):
        return scraped

    monkeypatch.setattr(direct_search, "scrape_platform", fake_scrape)
    return asyncio.run(direct_search.DirectFirstProvider(llm).search_restaurant_offers("Social", "Delhi", [platform]))


def test_page_offers_skip_the_llm(monkeypatch):
    llm = FakeLLM([])
    page = ScrapeResult(url=URL, offers=[offer(Platform.EAZYDINER, "30% off with HSBC", discount_percentage=30)])
    result = run(monkeypatch, page, llm)
    assert [o.discount_text for o in result.offers] == ["30% off with HSBC"]
    assert result.sources == [URL] and llm.calls == []


def test_not_found_falls_back_to_llm(monkeypatch):
    llm = FakeLLM([offer(Platform.EAZYDINER, "20% off with Axis", discount_percentage=20)])
    result = run(monkeypatch, None, llm)
    assert llm.calls == [([Platform.EAZYDINER], None)]
    assert len(result.offers) == 1


def test_empty_page_falls_back_with_its_url(monkeypatch):
    llm = FakeLLM([])
    run(monkeypatch, ScrapeResult(url=URL, offers=[]), llm, Platform.DISTRICT)
    assert llm.calls == [([Platform.DISTRICT], URL)]


def test_llm_placeholders_and_other_platforms_are_dropped(monkeypatch):
    llm = FakeLLM([
        offer(Platform.SWIGGY_DINEOUT, "No location-specific restaurant discount for Social was publicly verified.",
              offer_type="restaurant", discount_percentage=0.0, max_discount=0.0),
        offer(Platform.SWIGGY_DINEOUT, "Discount available", offer_type="restaurant"),
        offer(Platform.EAZYDINER, "25% off with IndusInd", discount_percentage=25),
        offer(Platform.SWIGGY_DINEOUT, "Flat 10% off with HDFC Infinia", discount_percentage=10),
    ])
    result = run(monkeypatch, None, llm, Platform.SWIGGY_DINEOUT)
    assert [o.discount_text for o in result.offers] == ["Flat 10% off with HDFC Infinia"]


def test_works_without_an_llm(monkeypatch):
    result = run(monkeypatch, None, None)
    assert result.offers == []


def test_single_platform_errors_propagate_for_retry(monkeypatch):
    class BrokenLLM(FakeLLM):
        async def search_restaurant_offers(self, *a, **kw):
            raise RuntimeError("upstream down")

    with pytest.raises(RuntimeError):
        run(monkeypatch, None, BrokenLLM([]))


def test_perplexity_fallback_request(monkeypatch):
    import httpx
    from app.services.llm_search.perplexity import PerplexityProvider

    sent = {}

    def handler(request):
        sent.update(json.loads(request.content))
        content = json.dumps({"offers": [{"platform": "eazydiner", "offer_type": "bank_offer",
                                          "discount_text": "20% off up to ₹500 with Axis", "discount_percentage": 20,
                                          "bank_name": "Axis"}], "summary": "ok"})
        return httpx.Response(200, json={"choices": [{"message": {"content": content}}], "citations": [URL]})

    provider = PerplexityProvider(api_key="test")
    provider._client = httpx.AsyncClient(base_url=provider.BASE_URL, transport=httpx.MockTransport(handler))
    result = asyncio.run(provider.search_restaurant_offers("Social", "Connaught Place, New Delhi",
                                                           [Platform.EAZYDINER], page_url=URL))

    assert sent["search_domain_filter"] == ["eazydiner.com"]
    prompt = sent["messages"][1]["content"]
    assert URL in prompt and "exact outlet" in prompt and "- Swiggy Dineout:" not in prompt
    assert [o.bank_name for o in result.offers] == ["Axis"]
