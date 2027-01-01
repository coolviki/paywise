"""
Offer parsing for District.in restaurant pages.
District offers aren't well-indexed by search engines, so we read the page
directly; direct_scrapers.py finds the page through District's sitemaps.
"""

import re
import json
import logging
from typing import List, Optional
from bs4 import BeautifulSoup

from .base import RestaurantOffer, Platform, PLATFORM_INFO, detect_bank, parse_amount

logger = logging.getLogger(__name__)


class DistrictScraper:
    """Parses offers from District.in restaurant pages."""

    def _parse_offers(self, html: str, source_url: str) -> List[RestaurantOffer]:
        """Parse offers from District restaurant page.

        District is a Next.js app that embeds offer data in escaped JSON format.
        The JSON uses double-escaped quotes like \\" instead of ".
        """
        offers = []
        platform_info = PLATFORM_INFO.get(Platform.DISTRICT, {})

        # Extract city_slug from source_url to build proper app_link
        # URL format: https://www.district.in/dining/{city_slug}/{restaurant-slug}
        city_slug = "ncr"  # Default
        url_match = re.search(r'/dining/([^/]+)/', source_url)
        if url_match:
            city_slug = url_match.group(1)

        # Build app_link with proper city_slug substitution
        app_link = None
        if platform_info.get("app_link"):
            try:
                app_link = platform_info["app_link"].format(city_slug=city_slug)
            except KeyError:
                app_link = platform_info.get("app_link")

        try:
            # Strategy 1: Parse escaped JSON for restaurant offers (allOffers)
            # Pattern matches: \"allOffers\":[{...}],\"bankOffers
            all_offers_pattern = r'\\"allOffers\\":\s*(\[.*?\])\s*,\s*\\"bankOffers'
            all_offers_match = re.search(all_offers_pattern, html)

            if all_offers_match:
                escaped_json = all_offers_match.group(1)
                # Unescape the JSON: \\" -> " and \\n -> space
                unescaped = escaped_json.replace('\\"', '"').replace('\\\\n', ' ').replace('\\n', ' ')

                try:
                    all_offers_data = json.loads(unescaped)
                    logger.info(f"[DISTRICT] Found {len(all_offers_data)} restaurant offers in JSON")

                    for offer_data in all_offers_data:
                        offer_title = offer_data.get("offerTitle", "").strip()
                        title = offer_data.get("title", "")
                        subtitle = offer_data.get("subTitle", "")

                        # Parse "FLAT 10% OFF" style
                        pct_match = re.search(r'(\d+)%', offer_title)
                        discount_pct = float(pct_match.group(1)) if pct_match else None

                        # Clean up the offer text
                        discount_text = f"{offer_title} ({title})" if title else offer_title

                        offers.append(RestaurantOffer(
                            platform=Platform.DISTRICT,
                            platform_display_name="District",
                            offer_type="restaurant",
                            discount_text=discount_text,
                            discount_percentage=discount_pct,
                            conditions=subtitle if subtitle else None,
                            platform_url=source_url,
                            app_link=app_link,
                        ))
                except json.JSONDecodeError as e:
                    logger.warning(f"[DISTRICT] Failed to parse allOffers JSON: {e}")

            # Strategy 2: Parse bank offers from escaped JSON
            # Pattern matches: \"title\":\"15% OFF up to ₹1500 on Amex...\"
            bank_offer_pattern = r'\\"title\\":\\"((?:Flat|[0-9]+%)[^\\]*(?:OFF|off)[^\\]*)\\"'
            bank_matches = re.findall(bank_offer_pattern, html, re.IGNORECASE)

            logger.info(f"[DISTRICT] Found {len(bank_matches)} potential bank offer matches")

            seen_bank_offers = set()
            for offer_text in bank_matches:
                # Decode unicode escapes (₹ is \u20b9). Only touch the \uXXXX
                # sequences: unicode_escape on the whole string mangles a literal ₹.
                offer_text = re.sub(r'\\u([0-9a-fA-F]{4})', lambda m: chr(int(m.group(1), 16)), offer_text)

                # Skip if we've seen this exact text
                if offer_text in seen_bank_offers:
                    continue
                seen_bank_offers.add(offer_text)

                # Detect bank/card name
                bank_name = self._detect_bank(offer_text)

                # Skip generic offers without bank name (like "Flat ₹50 OFF using MobiKwik")
                if not bank_name and 'mobikwik' not in offer_text.lower():
                    # Check if it's a credit/debit card offer
                    if 'credit' not in offer_text.lower() and 'debit' not in offer_text.lower():
                        continue

                # Parse discount percentage
                pct_match = re.search(r'(\d+)%', offer_text)
                discount_pct = float(pct_match.group(1)) if pct_match else None

                # Parse max discount (flat amount or "up to" amount)
                flat_match = re.search(r'₹\s*(\d[\d,]*)', offer_text)
                max_discount = parse_amount(flat_match.group(1)) if flat_match else None

                upto_match = re.search(r'up\s*to\s*₹?\s*(\d[\d,]*)', offer_text, re.IGNORECASE)
                if upto_match:
                    max_discount = parse_amount(upto_match.group(1))

                logger.info(f"[DISTRICT] Bank offer: {offer_text[:60]}... (bank={bank_name})")

                offers.append(RestaurantOffer(
                    platform=Platform.DISTRICT,
                    platform_display_name="District",
                    offer_type="bank_offer",
                    discount_text=offer_text,
                    discount_percentage=discount_pct,
                    max_discount=max_discount,
                    bank_name=bank_name if bank_name else "Credit/Debit Card",
                    platform_url=source_url,
                    app_link=app_link,
                ))

        except Exception as e:
            logger.error(f"[DISTRICT] Error parsing JSON offers: {e}", exc_info=True)

        # Strategy 2: Fallback to HTML parsing if no JSON offers found
        if not offers:
            logger.info("[DISTRICT] No JSON offers found, falling back to HTML parsing")
            offers = self._parse_offers_html(html, source_url, app_link)

        return offers

    def _parse_offers_html(self, html: str, source_url: str, app_link: Optional[str] = None) -> List[RestaurantOffer]:
        """Fallback HTML parsing for offers."""
        offers = []
        soup = BeautifulSoup(html, "html.parser")

        text_blocks = soup.find_all(['div', 'span', 'p', 'li', 'h3', 'h4'])
        seen_offers = set()

        for block in text_blocks:
            text = block.get_text(strip=True)
            text_lower = text.lower()

            if len(text) < 10 or len(text) > 500:
                continue

            if any(keyword in text_lower for keyword in ['off', 'discount', 'cashback', 'save', '₹']):
                pct_match = re.search(r'(\d+(?:\.\d+)?)\s*%', text)
                discount_pct = float(pct_match.group(1)) if pct_match else None

                max_match = re.search(r'(?:up\s*to|max|upto)\s*₹?\s*(\d[\d,]*)', text_lower)
                max_discount = parse_amount(max_match.group(1)) if max_match else None

                if not max_discount:
                    flat_match = re.search(r'(?:flat\s*)?₹\s*(\d[\d,]*)\s*off', text_lower)
                    if flat_match:
                        max_discount = parse_amount(flat_match.group(1))

                # Detect bank name
                bank_name = self._detect_bank(text)

                # Detect offer type
                offer_type = self._detect_offer_type(text, bank_name)

                # Skip if we've seen this exact offer text
                offer_key = f"{discount_pct}:{max_discount}:{bank_name}"
                if offer_key in seen_offers:
                    continue
                seen_offers.add(offer_key)

                # Only add if we have some discount info
                if discount_pct or max_discount:
                    offers.append(RestaurantOffer(
                        platform=Platform.DISTRICT,
                        platform_display_name="District",
                        offer_type=offer_type,
                        discount_text=text[:200],
                        discount_percentage=discount_pct,
                        max_discount=max_discount,
                        bank_name=bank_name,
                        conditions=self._extract_conditions(text),
                        platform_url=source_url,
                        app_link=app_link,
                    ))

        # Deduplicate and sort by discount
        offers = self._dedupe_offers(offers)

        return offers

    def _detect_bank(self, text: str) -> Optional[str]:
        """Detect bank name from offer text."""
        return detect_bank(text)

    def _detect_offer_type(self, text: str, bank_name: Optional[str]) -> str:
        """Detect offer type from text."""
        text_lower = text.lower()

        if bank_name:
            return "bank_offer"
        elif 'pre-book' in text_lower or 'prebook' in text_lower or 'booking' in text_lower:
            return "pre-booked"
        elif 'walk-in' in text_lower or 'walkin' in text_lower:
            return "walk-in"
        elif 'coupon' in text_lower or 'code' in text_lower:
            return "coupon"
        else:
            return "general"

    def _extract_conditions(self, text: str) -> Optional[str]:
        """Extract conditions from offer text."""
        text_lower = text.lower()

        conditions = []

        # Min amount
        min_match = re.search(r'min(?:imum)?\s*(?:spend|order|bill)?\s*(?:of\s*)?₹?\s*(\d[\d,]*)', text_lower)
        if min_match:
            conditions.append(f"Min ₹{min_match.group(1).rstrip(',')}")

        # Valid days
        if 'weekday' in text_lower:
            conditions.append("Weekdays only")
        elif 'weekend' in text_lower:
            conditions.append("Weekends only")

        # Card type
        if 'credit' in text_lower and 'debit' not in text_lower:
            conditions.append("Credit cards only")
        elif 'debit' in text_lower and 'credit' not in text_lower:
            conditions.append("Debit cards only")

        return ", ".join(conditions) if conditions else None

    def _dedupe_offers(self, offers: List[RestaurantOffer]) -> List[RestaurantOffer]:
        """Remove duplicate offers, keeping the best one."""
        seen = {}

        for offer in offers:
            # Create a key based on bank and offer type
            key = f"{offer.bank_name or 'general'}:{offer.offer_type}"

            if key not in seen:
                seen[key] = offer
            else:
                # Keep the one with higher discount
                existing = seen[key]
                if (offer.discount_percentage or 0) > (existing.discount_percentage or 0):
                    seen[key] = offer
                elif (offer.max_discount or 0) > (existing.max_discount or 0):
                    seen[key] = offer

        return list(seen.values())


# Singleton instance
_district_scraper: Optional[DistrictScraper] = None


def get_district_scraper() -> DistrictScraper:
    """Get or create District scraper instance."""
    global _district_scraper
    if _district_scraper is None:
        _district_scraper = DistrictScraper()
    return _district_scraper
