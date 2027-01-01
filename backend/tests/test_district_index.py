"""District slug matching against a fixed sitemap index (no network)."""
import asyncio
import time

import pytest

from app.services.llm_search.district_index import DistrictIndex
from app.services.llm_search.district_scraper import DistrictScraper

NCR = [
    "hard-rock-cafe-connaught-place-new-delhi",
    "haldirams-connaught-place-new-delhi",
    "connaught-place-social-connaught-place-new-delhi",
    "hauz-khas-social-hauz-khas-village-new-delhi",
    "noida-social-sector-18-noida",
    "social-mg-road",
    "wok-in-the-clouds-khan-market-new-delhi",
    "cafe-delhi-heights-khan-market-new-delhi",
    "cafe-delhi-heights-dlf-cyber-city",
    "the-big-chill-khan-market-new-delhi",
]


def find(name, city="ncr"):
    index = DistrictIndex()
    index._slugs = {"ncr": NCR}
    index._loaded_at = time.monotonic()
    return asyncio.run(index.find(None, name, city))


@pytest.mark.parametrize("name,expected", [
    ("Social CP", "connaught-place-social-connaught-place-new-delhi"),
    ("Social Connaught Place", "connaught-place-social-connaught-place-new-delhi"),
    ("Social Hauz Khas", "hauz-khas-social-hauz-khas-village-new-delhi"),
    ("Haldiram's CP", "haldirams-connaught-place-new-delhi"),
    ("Wok in the Clouds", "wok-in-the-clouds-khan-market-new-delhi"),
    ("Cafe Delhi Heights Cyber Hub", "cafe-delhi-heights-dlf-cyber-city"),
    ("Big Chill Cafe Khan Market", "the-big-chill-khan-market-new-delhi"),
])
def test_finds_outlet(name, expected):
    assert find(name) == expected


def test_location_alone_does_not_match_another_restaurant():
    # Used to resolve to Hard Rock Cafe because it shares "connaught place"
    assert find("Smoke House Deli Connaught Place") is None


def test_unknown_city_returns_none():
    assert find("Social CP", city="mumbai") is None


def test_scraper_uses_index_before_guessing(monkeypatch):
    async def fake_find(self, client, name, city):
        return "connaught-place-social-connaught-place-new-delhi"

    monkeypatch.setattr(DistrictIndex, "find", fake_find)
    url = asyncio.run(DistrictScraper().search_restaurant("Social CP", "New Delhi"))
    assert url == "https://www.district.in/dining/ncr/connaught-place-social-connaught-place-new-delhi"


def test_rupee_sign_survives_offer_parsing():
    html = r'\"title\":\"Flat ₹350 OFF on HDFC Credit Cards & more\"'
    offers = DistrictScraper()._parse_offers(html, "https://www.district.in/dining/ncr/x")
    assert offers[0].discount_text == "Flat ₹350 OFF on HDFC Credit Cards & more"
    assert offers[0].max_discount == 350
