"""Restaurant page matching against fixed sitemap paths (no network)."""
import asyncio
import time

import pytest

from app.services.llm_search.base import Platform
from app.services.llm_search.sitemap_index import SOURCES, SitemapIndex, rank_paths, resolve_city

DISTRICT_NCR = [
    "ncr/hard-rock-cafe-connaught-place-new-delhi",
    "ncr/haldirams-connaught-place-new-delhi",
    "ncr/connaught-place-social-connaught-place-new-delhi",
    "ncr/hauz-khas-social-hauz-khas-village-new-delhi",
    "ncr/noida-social-sector-18-noida",
    "ncr/social-mg-road",
    "ncr/wok-in-the-clouds-khan-market-new-delhi",
    "ncr/cafe-delhi-heights-khan-market-new-delhi",
    "ncr/cafe-delhi-heights-dlf-cyber-city",
    "ncr/the-big-chill-khan-market-new-delhi",
]

EAZYDINER_NCR = [
    "delhi-ncr/odeon-social-connaught-place-cp-central-delhi-604569",
    "delhi-ncr/connaught-place-social-connaught-place-cp-central-delhi-708532",
    "delhi-ncr/cyber-hub-social-cyber-hub-gurgaon-613727",
]

SWIGGY = {
    "delhi": [
        "delhi/nehru-place/social-47792",
        "delhi/connaught-place/connaught-place-social-998797",
        "delhi/hauz-khas/hauz-khas-social-854246",
    ],
    "gurgaon": ["gurgaon/dlf-cyber-city/cyberhub-social-853586"],
}


def rank(paths, name, city="Delhi"):
    _, location = resolve_city(city)
    best = rank_paths(paths, name, location, limit=1)
    return best[0] if best else None


@pytest.mark.parametrize("name,expected", [
    ("Social CP", "ncr/connaught-place-social-connaught-place-new-delhi"),
    ("Social Connaught Place", "ncr/connaught-place-social-connaught-place-new-delhi"),
    ("Social Hauz Khas", "ncr/hauz-khas-social-hauz-khas-village-new-delhi"),
    ("Haldiram's CP", "ncr/haldirams-connaught-place-new-delhi"),
    ("Wok in the Clouds", "ncr/wok-in-the-clouds-khan-market-new-delhi"),
    ("Cafe Delhi Heights Cyber Hub", "ncr/cafe-delhi-heights-dlf-cyber-city"),
    ("Big Chill Cafe Khan Market", "ncr/the-big-chill-khan-market-new-delhi"),
])
def test_district_outlets(name, expected):
    assert rank(DISTRICT_NCR, name) == expected


def test_location_alone_does_not_match_another_restaurant():
    # Used to resolve to Hard Rock Cafe because it shares "connaught place"
    assert rank(DISTRICT_NCR, "Smoke House Deli Connaught Place") is None


def test_location_in_city_field_picks_the_outlet():
    assert rank(DISTRICT_NCR, "Social", "Connaught Place, New Delhi") == \
        "ncr/connaught-place-social-connaught-place-new-delhi"


def test_prefers_outlet_named_after_the_location():
    # Both are Social outlets in CP; the one the user means is "Connaught Place Social"
    assert rank(EAZYDINER_NCR, "Social CP") == \
        "delhi-ncr/connaught-place-social-connaught-place-cp-central-delhi-708532"


def test_trailing_page_id_is_ignored():
    assert rank(SWIGGY["delhi"], "Social CP") == "delhi/connaught-place/connaught-place-social-998797"


@pytest.mark.parametrize("city,canonical,location", [
    ("Delhi", "ncr", []),
    ("Connaught Place, New Delhi", "ncr", ["connaught", "place"]),
    ("Gurugram", "ncr", []),
    ("Bengaluru", "bangalore", []),
    ("Navi Mumbai", "mumbai", []),
    ("Surat", "surat", []),
])
def test_resolve_city(city, canonical, location):
    assert resolve_city(city) == (canonical, location)


def index_with(platform, paths_by_city):
    index = SitemapIndex(platform, SOURCES[platform])
    index._paths = {city: "\n".join(paths) for city, paths in paths_by_city.items()}
    keys = list(paths_by_city) if SOURCES[platform].split_by_city else [None]
    index._loaded_at = {k: time.monotonic() for k in keys}
    return index


def test_swiggy_searches_every_ncr_city_key():
    index = index_with(Platform.SWIGGY_DINEOUT, SWIGGY)
    urls = asyncio.run(index.find(None, "Cyberhub Social", "Gurgaon"))
    assert urls[0] == "https://www.swiggy.com/restaurants/gurgaon/dlf-cyber-city/cyberhub-social-853586/dineout"


def test_eazydiner_url_and_unknown_city():
    index = index_with(Platform.EAZYDINER, {"delhi-ncr": EAZYDINER_NCR, "mumbai": []})
    assert asyncio.run(index.find(None, "Social CP", "New Delhi"))[0] == \
        "https://www.eazydiner.com/delhi-ncr/connaught-place-social-connaught-place-cp-central-delhi-708532"
    assert asyncio.run(index.find(None, "Social CP", "Mumbai")) == []


def test_sitemap_entry_patterns():
    district = SOURCES[Platform.DISTRICT].entry_re.findall(
        "<loc>https://www.district.in/dining/ncr/connaught-place-social-connaught-place-new-delhi</loc>")
    swiggy = SOURCES[Platform.SWIGGY_DINEOUT].entry_re.findall(
        "<loc>https://www.swiggy.com/restaurants/delhi/connaught-place/connaught-place-social-998797/dineout</loc>"
        "<loc>https://www.swiggy.com/restaurants/delhi/connaught-place/connaught-place-social-998797/dineout/menu</loc>")
    assert district == [("ncr/connaught-place-social-connaught-place-new-delhi", "ncr")]
    assert swiggy == [("delhi/connaught-place/connaught-place-social-998797", "delhi")]
