"""
Read dine-out offers straight from each platform's restaurant page.

Swiggy Dineout and EazyDiner are Next.js sites that embed the page's offers as
JSON (`__NEXT_DATA__`); District embeds them as escaped JSON in the HTML. The
restaurant's page is located through the platform's sitemap (sitemap_index.py).
"""

import json
import logging
import re
import urllib.parse
from dataclasses import dataclass, field
from typing import List, Optional

import httpx

from .base import PLATFORM_INFO, Platform, RestaurantOffer, detect_bank
from .district_scraper import get_district_scraper
from .sitemap_index import get_sitemap_index

logger = logging.getLogger(__name__)

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.5",
}

_NEXT_DATA_RE = re.compile(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', re.S)


@dataclass
class ScrapeResult:
    url: str
    offers: List[RestaurantOffer] = field(default_factory=list)


_client: Optional[httpx.AsyncClient] = None


def _get_client() -> httpx.AsyncClient:
    global _client
    if _client is None or _client.is_closed:
        _client = httpx.AsyncClient(timeout=20.0, follow_redirects=True, headers=HEADERS)
    return _client


def _next_data(html: str) -> Optional[dict]:
    m = _NEXT_DATA_RE.search(html)
    if not m:
        return None
    try:
        return json.loads(m.group(1))
    except json.JSONDecodeError:
        return None


def _app_link(platform: Platform, restaurant_name: str) -> Optional[str]:
    template = PLATFORM_INFO.get(platform, {}).get("app_link")
    if not template:
        return None
    try:
        return template.format(restaurant=urllib.parse.quote(restaurant_name), city_slug="")
    except KeyError:
        return None


def _rupees(text: str, pattern: str) -> Optional[float]:
    m = re.search(pattern, text, re.IGNORECASE)
    return float(m.group(1).replace(",", "")) if m else None


def _percent(text: str) -> Optional[float]:
    m = re.search(r"(\d+(?:\.\d+)?)\s*%", text)
    return float(m.group(1)) if m else None


def _money(value) -> str:
    return f"₹{int(value):,}" if float(value).is_integer() else f"₹{value:,}"


# ---------------------------------------------------------------- EazyDiner

def parse_eazydiner(html: str, url: str, restaurant_name: str) -> Optional[List[RestaurantOffer]]:
    """Offers on an EazyDiner restaurant page, or None if it isn't one."""
    data = _next_data(html)
    page = (((data or {}).get("props") or {}).get("pageProps") or {}).get("detailPageV2") or {}
    details = page.get("data")
    if not isinstance(details, dict) or not details.get("name"):
        return None
    offers_data = details.get("offers") or {}
    app_link = _app_link(Platform.EAZYDINER, restaurant_name)
    offers: List[RestaurantOffer] = []

    def add(**kwargs):
        offers.append(RestaurantOffer(
            platform=Platform.EAZYDINER, platform_display_name="EazyDiner",
            platform_url=url, source_url=url, app_link=app_link, **kwargs))

    deals = offers_data.get("best_deals")
    for deal in deals if isinstance(deals, list) else [deals] if deals else []:
        disc = deal.get("discount") or {}
        conditions = ["Book a table on EazyDiner before visiting"]
        if deal.get("offer_type") == "prime":
            conditions.append("EazyDiner Prime members only")
        if (disc.get("minimum_transaction") or 0) > 1:
            conditions.append(f"Min bill {_money(disc['minimum_transaction'])}")
        add(offer_type="pre-booked",
            discount_text=(deal.get("title") or deal.get("discount_value") or "").rstrip("."),
            discount_percentage=disc.get("value") if disc.get("type") == "percentage" else None,
            max_discount=disc.get("maximum_discount") or (disc.get("value") if disc.get("type") == "flat" else None),
            min_order=disc.get("minimum_transaction") or None,
            conditions="; ".join(conditions))

    walkin = offers_data.get("best_walkin")
    if walkin and (walkin.get("discount") or {}).get("value"):
        disc = walkin["discount"]
        flat = disc.get("type") == "flat"
        text = f"Flat {_money(disc['value'])} off on walk-in" if flat else f"{disc['value']:g}% off on walk-in"
        conditions = ["Pay the bill through the EazyDiner app"]
        if (disc.get("minimum_transaction") or 0) > 1:
            conditions.append(f"Min bill {_money(disc['minimum_transaction'])}")
        add(offer_type="walk-in", discount_text=text,
            discount_percentage=None if flat else disc["value"],
            max_discount=disc["value"] if flat else disc.get("maximum_discount"),
            min_order=disc.get("minimum_transaction") or None,
            conditions="; ".join(conditions))

    for coupon in (offers_data.get("payment_offers") or {}).get("coupons") or []:
        disc = coupon.get("discount") or {}
        title = coupon.get("title") or ""
        if not disc.get("value") or "cashback" in title.lower():
            continue  # reward points / cashback, not an instant discount
        name = (coupon.get("name") or "").strip()
        details_1 = coupon.get("offer_details_1") or []
        headline = details_1[0].strip() if details_1 else title
        bank = detect_bank(name) or detect_bank(coupon.get("bank_code") or "")
        is_card = bank or re.search(r"\bcards?\b", name, re.IGNORECASE)
        terms = coupon.get("terms_conditions") or []
        validity = next((t for t in terms if t.lower().startswith("valid till")), None)
        conditions = [*details_1[1:], *(coupon.get("offer_details_2") or []), *(coupon.get("offer_details_3") or [])]
        if validity:
            conditions.append(validity)
        methods = set(coupon.get("payment_method") or [])
        add(offer_type="bank_offer" if is_card else "coupon",
            discount_text=f"{headline} with {name}" if name else headline,
            discount_percentage=disc.get("value") if disc.get("type") == "percentage" else None,
            max_discount=disc.get("maximum_discount") or (disc.get("value") if disc.get("type") == "flat" else None),
            min_order=disc.get("minimum_transaction") if (disc.get("minimum_transaction") or 0) > 1 else None,
            bank_name=bank or (name if is_card else None),
            card_type="credit" if methods == {"cc"} else "debit" if methods == {"dc"} else None,
            coupon_code=coupon.get("coupon_code"),
            conditions="; ".join(c.strip() for c in conditions if c and c.strip()) or None)
    return offers


# ----------------------------------------------------------- Swiggy Dineout

_SWIGGY_TAB_TYPES = {"PREBOOK": "pre-booked", "WALK-IN": "walk-in"}


def parse_swiggy(html: str, url: str, restaurant_name: str) -> Optional[List[RestaurantOffer]]:
    """Offers on a Swiggy Dineout restaurant page, or None if it isn't one.

    Only the restaurant's own DealAndOfferInfo widget is read: the same page also
    lists nearby restaurants with their own deals.
    """
    data = _next_data(html)
    page = ((data or {}).get("props") or {}).get("pageProps") or {}
    cards = (page.get("widgetResponse") or {}).get("cards")
    if not cards:
        return None  # delisted outlets keep their sitemap entry but render no widgets
    app_link = _app_link(Platform.SWIGGY_DINEOUT, restaurant_name)
    offers: List[RestaurantOffer] = []
    seen = set()

    def add(offer_type: str, discount_text: str, **kwargs):
        key = (offer_type, discount_text, kwargs.get("coupon_code"))
        if key in seen:
            return
        seen.add(key)
        offers.append(RestaurantOffer(
            platform=Platform.SWIGGY_DINEOUT, platform_display_name="Swiggy Dineout",
            offer_type=offer_type, discount_text=discount_text,
            discount_percentage=_percent(discount_text),
            platform_url=url, source_url=url, app_link=app_link, **kwargs))

    for card in cards:
        widget = (card.get("card") or {}).get("card") or {}
        if not widget.get("@type", "").endswith("DealAndOfferInfo"):
            continue
        for day in widget.get("dayWiseOfferInfo") or []:
            for tab in (day.get("tabsOfferInfo") or {}).get("offersTab") or []:
                tab_type = _SWIGGY_TAB_TYPES.get((tab.get("tabInfo") or {}).get("id"), "restaurant")
                for o in (tab.get("tabOffers") or {}).get("offers") or []:
                    if o.get("isAvailable") is False or not o.get("title"):
                        continue
                    # A free table reservation's discount applies without buying a deal
                    offer_type = "restaurant" if (o.get("type") or "").upper() == "RESERVATION" else tab_type
                    add(offer_type, o["title"].strip(), conditions=o.get("description"),
                        max_discount=_rupees(o["title"], r"(?:flat|up\s*to)\s*₹\s*([\d,]+)"))

            for o in (day.get("addOnOffer") or {}).get("offers") or []:
                title = (o.get("title") or "").rstrip("*").strip()
                if not title or title.lower().startswith("cashback"):
                    continue  # cashback isn't an instant discount
                tnc = " ".join((o.get("tnc") or {}).get("texts") or [])
                subtext = (o.get("secondarySubtext") or {}).get("title") or ""
                code = re.search(r"coupon code ([A-Z0-9]+)", f"{subtext} {tnc}")
                card_m = re.search(r"payable using (?:an? )?(.+?) (?:are|is) eligible", tnc)
                card_name = card_m.group(1).strip() if card_m else o.get("description") or ""
                bank = detect_bank(card_name) or detect_bank(tnc)
                conditions = [subtext] if subtext else []
                per = re.search(r"Applicable [^.]*?per [^.]*?(?:month|week|day)", tnc)
                if per:
                    conditions.append(per.group(0))
                add("bank_offer" if bank else "coupon",
                    f"{title} on {card_name}" if card_m else title,
                    bank_name=bank,
                    coupon_code=code.group(1) if code else None,
                    max_discount=_rupees(tnc, r"maximum discount of ₹\s*([\d,]+)")
                    or _rupees(title, r"flat\s*₹\s*([\d,]+)"),
                    min_order=_rupees(subtext, r"amount of ₹\s*([\d,]+)"),
                    conditions="; ".join(conditions) or None)
    return offers


# ----------------------------------------------------------------- District

def parse_district(html: str, url: str, restaurant_name: str) -> Optional[List[RestaurantOffer]]:
    if len(html) < 5000:
        return None
    return get_district_scraper()._parse_offers(html, url)


PARSERS = {
    Platform.SWIGGY_DINEOUT: parse_swiggy,
    Platform.EAZYDINER: parse_eazydiner,
    Platform.DISTRICT: parse_district,
}


async def scrape_platform(platform: Platform, restaurant_name: str, city: str) -> Optional[ScrapeResult]:
    """Find the restaurant's page on the platform and read its offers.

    Returns None when the restaurant can't be found there. A page that exists
    but lists no offers comes back with an empty offer list.
    """
    client = _get_client()
    candidates = await get_sitemap_index(platform).find(client, restaurant_name, city)
    logger.info(f"[DIRECT:{platform.value}] {restaurant_name!r}, {city!r} -> {candidates}")
    for url in candidates:
        try:
            response = await client.get(url)
        except httpx.HTTPError as e:
            logger.warning(f"[DIRECT:{platform.value}] Fetch failed for {url}: {e}")
            continue
        if response.status_code != 200:
            continue
        offers = PARSERS[platform](response.text, str(response.url), restaurant_name)
        if offers is not None:
            logger.info(f"[DIRECT:{platform.value}] {len(offers)} offers at {response.url}")
            return ScrapeResult(url=str(response.url), offers=offers)
    return None
