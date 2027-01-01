"""
Base class and types for LLM search providers.
"""

from abc import ABC, abstractmethod
from typing import List, Optional, AsyncIterator
from pydantic import BaseModel
from enum import Enum


class Platform(str, Enum):
    """Supported restaurant/dineout platforms."""
    SWIGGY_DINEOUT = "swiggy_dineout"
    EAZYDINER = "eazydiner"
    DISTRICT = "district"
    UNKNOWN = "unknown"


# Platform metadata with URLs and display names
PLATFORM_INFO = {
    Platform.SWIGGY_DINEOUT: {
        "display_name": "Swiggy Dineout",
        "website": "https://www.swiggy.com/dineout",
        "app_link": "swiggy://dineout/search?query={restaurant}",
        "search_url": "https://www.swiggy.com/dineout/search?query={restaurant}",
    },
    Platform.EAZYDINER: {
        "display_name": "EazyDiner",
        "website": "https://www.eazydiner.com",
        "app_link": "eazydiner://search?q={restaurant}",
        "search_url": "https://www.eazydiner.com/search?q={restaurant}&city={city_slug}",
    },
    Platform.DISTRICT: {
        "display_name": "District",
        "website": "https://www.district.in/dining/",
        "app_link": "district://dining/{city_slug}",
        "search_url": "https://www.district.in/dining/{city_slug}",
    },
    Platform.UNKNOWN: {
        "display_name": "Unknown",
        "website": None,
        "app_link": None,
        "search_url": None,
    },
}


# Each platform's own domains, for restricting LLM web search to them
PLATFORM_DOMAINS = {
    Platform.SWIGGY_DINEOUT: ["swiggy.com"],
    Platform.EAZYDINER: ["eazydiner.com"],
    Platform.DISTRICT: ["district.in"],
}


def platform_domains(platforms: Optional[List[Platform]]) -> List[str]:
    chosen = platforms or list(PLATFORM_DOMAINS)
    return [d for p in chosen for d in PLATFORM_DOMAINS.get(p, [])]


def parse_amount(text: str) -> float:
    """Rupee amount as written on offer pages: "1,500" -> 1500.0."""
    return float(text.replace(",", ""))


# Checked in order: a card named after a partner ("HSBC Taj") belongs to the bank,
# and specific names must come before the generic ones they contain.
def detect_bank(text: str) -> Optional[str]:
    """Detect bank name from offer text."""
    text_lower = text.lower()

    bank_patterns = {
        # Before 'indian bank' / 'citi', which they contain or resemble
        'south indian bank': 'South Indian Bank',
        'central bank': 'Central Bank of India',
        'city union': 'City Union Bank',
        'hdfc': 'HDFC',
        'icici': 'ICICI',
        'axis': 'Axis',
        'sbi': 'SBI',
        'kotak': 'Kotak',
        'amex': 'American Express',
        'american express': 'American Express',
        'hsbc': 'HSBC',
        # District lists HSBC Premier offers as just "Premier Credit Cards"
        'premier credit card': 'HSBC',
        'rbl': 'RBL',
        'idfc': 'IDFC First',
        'yes bank': 'Yes Bank',
        'au bank': 'AU Bank',
        'au small finance': 'AU Bank',
        'cheq au': 'AU Bank',
        ' au credit': 'AU Bank',
        ' au debit': 'AU Bank',
        'federal': 'Federal Bank',
        'indusind': 'IndusInd',
        'pnb': 'PNB',
        'punjab national': 'PNB',
        'bob': 'Bank of Baroda',
        'bank of baroda': 'Bank of Baroda',
        'canara': 'Canara Bank',
        'union bank': 'Union Bank',
        'indian bank': 'Indian Bank',
        'citi': 'Citi',
        'citibank': 'Citi',
        'standard chartered': 'Standard Chartered',
        'sc bank': 'Standard Chartered',
        'dbs': 'DBS',
        'taj': 'Taj (IHCL)',
        'tide': 'Tide',
        'bandhan': 'Bandhan Bank',
        'deutsche': 'Deutsche Bank',
        'idbi': 'IDBI Bank',
        'onecard': 'OneCard',
    }

    for pattern, name in bank_patterns.items():
        if pattern in text_lower:
            return name

    return None


class RestaurantOffer(BaseModel):
    """Structured restaurant offer from a platform."""
    platform: Platform
    platform_display_name: str  # "Swiggy Dineout", "Zomato Pay", etc.
    offer_type: str  # "pre-booked", "walk-in", "bank_offer", "coupon"
    discount_text: str  # "40% off on pre-booked meals"
    discount_percentage: Optional[float] = None
    max_discount: Optional[float] = None
    min_order: Optional[float] = None
    bank_name: Optional[str] = None  # If it's a bank-specific offer
    card_type: Optional[str] = None  # "credit", "debit", etc.
    conditions: Optional[str] = None  # "Valid on weekdays only"
    coupon_code: Optional[str] = None
    valid_days: Optional[str] = None  # "Mon-Thu", "All days"
    source_url: Optional[str] = None  # Link to the offer/restaurant on platform
    platform_url: Optional[str] = None  # Deep link to app/website
    app_link: Optional[str] = None  # App deep link

    class Config:
        use_enum_values = True

    @classmethod
    def with_platform_links(
        cls,
        platform: Platform,
        restaurant_name: str,
        city: str,
        **kwargs
    ) -> "RestaurantOffer":
        """Create offer with platform links auto-populated."""
        info = PLATFORM_INFO.get(platform, PLATFORM_INFO[Platform.UNKNOWN])

        # Map city to platform-specific city slugs
        city_slug_map = {
            # Swiggy/EazyDiner city slugs
            "delhi": "delhi-ncr",
            "new delhi": "delhi-ncr",
            "gurgaon": "delhi-ncr",
            "gurugram": "delhi-ncr",
            "noida": "delhi-ncr",
            "cyber hub": "delhi-ncr",
            "dlf cyber city": "delhi-ncr",
            "mumbai": "mumbai",
            "bangalore": "bangalore",
            "bengaluru": "bangalore",
            "hyderabad": "hyderabad",
            "chennai": "chennai",
            "pune": "pune",
            "kolkata": "kolkata",
        }
        city_slug = city_slug_map.get(city.lower().strip(), city.lower().replace(" ", "-"))

        # For District, use different city codes
        if platform == Platform.DISTRICT:
            district_city_map = {
                "delhi": "ncr", "new delhi": "ncr", "gurgaon": "ncr",
                "gurugram": "ncr", "noida": "ncr", "cyber hub": "ncr",
                "mumbai": "mumbai", "bangalore": "bangalore",
                "bengaluru": "bangalore", "hyderabad": "hyderabad",
            }
            city_slug = district_city_map.get(city.lower().strip(), "ncr")

        # URL-encode restaurant name
        import urllib.parse
        restaurant_encoded = urllib.parse.quote(restaurant_name)

        # Build search URL
        platform_url = None
        if info.get("search_url"):
            platform_url = info["search_url"].format(
                restaurant=restaurant_encoded,
                city_slug=city_slug,
            )

        # Build app link
        app_link = None
        if info.get("app_link"):
            app_link = info["app_link"].format(
                restaurant=restaurant_encoded,
                city_slug=city_slug,
            )

        return cls(
            platform=platform,
            platform_display_name=info["display_name"],
            platform_url=platform_url,
            app_link=app_link,
            **kwargs
        )


class SearchResult(BaseModel):
    """Result from LLM search."""
    restaurant_name: str
    city: str
    offers: List[RestaurantOffer]
    summary: Optional[str] = None  # AI-generated summary
    sources: List[str] = []  # URLs used for info
    cached: bool = False
    provider: str = "unknown"


class LLMSearchProvider(ABC):
    """
    Abstract base class for LLM-powered search providers.
    Implement this to add new providers (Perplexity, Tavily, OpenAI, etc.)
    """

    @property
    @abstractmethod
    def provider_name(self) -> str:
        """Return the provider name (e.g., 'perplexity', 'tavily')."""
        pass

    @abstractmethod
    async def search_restaurant_offers(
        self,
        restaurant_name: str,
        city: str,
        platforms: Optional[List[Platform]] = None,
        parallel: bool = True,
    ) -> SearchResult:
        """
        Search for restaurant offers across dineout platforms.

        Args:
            restaurant_name: Name of the restaurant
            city: City where the restaurant is located
            platforms: Optional list of platforms to search (default: all)
            parallel: If True and multiple platforms, make parallel calls per platform

        Returns:
            SearchResult with structured offers
        """
        pass

    @abstractmethod
    async def search_restaurant_offers_stream(
        self,
        restaurant_name: str,
        city: str,
        platforms: Optional[List[Platform]] = None,
        parallel: bool = True,
    ) -> AsyncIterator[RestaurantOffer]:
        """
        Stream restaurant offers as they are found.
        Useful for SSE endpoints.

        Args:
            parallel: If True and multiple platforms, make parallel calls per platform

        Yields:
            RestaurantOffer objects as they are extracted
        """
        pass

    def _build_search_prompt(
        self,
        restaurant_name: str,
        city: str,
        platforms: Optional[List[Platform]] = None,
        page_url: Optional[str] = None,
    ) -> str:
        """Build the search prompt for the LLM.

        This runs as the fallback when the platform's page couldn't be found or
        read directly, so it steers the model to the platform's own page for the
        exact outlet and away from aggregator sites and other outlets of a chain.
        """
        platforms = platforms or [Platform.SWIGGY_DINEOUT, Platform.EAZYDINER, Platform.DISTRICT]
        platform_lines = "\n".join(
            f"- {PLATFORM_INFO[p]['display_name']}: {', '.join(PLATFORM_DOMAINS[p])}" for p in platforms
        )
        page_hint = (
            f"\nThe restaurant's page on the platform is {page_url} - read the offers from that page.\n"
            if page_url else ""
        )

        return f"""Find current dine-in offers for "{restaurant_name}" in {city} on these platforms:
{platform_lines}
{page_hint}
WHERE TO LOOK:
- Only the platform's own restaurant page for this exact outlet (the domains above).
- Chains have many outlets: use the outlet in the location the user gave ("{city}").
  Never mix in offers from another outlet or another restaurant.
- Ignore coupon/aggregator sites (GrabOn, CouponDunia, etc.), news articles and
  platform-wide promotions that the restaurant's page doesn't show.

There are TWO types of offers that can be COMBINED/STACKED:

**TYPE 1: RESTAURANT OFFERS** (base discount from the restaurant)
- Pre-booking discount (e.g., "40% off when you pre-book via Swiggy Dineout")
- Walk-in discount (e.g., "10% off on Food & Soft Beverages")
- These are available to ALL customers regardless of payment method

**TYPE 2: BANK/PAYMENT OFFERS** (additional discount with specific bank cards)
- HDFC, ICICI, Axis, SBI, Kotak, IndusInd, RBL, IDFC, Yes Bank, Amex, HSBC offers
- Example: "25% off up to ₹1000 with IndusInd Bank Credit Card"
- These are ADDITIONAL and can be STACKED with restaurant offers

IMPORTANT RULES:
1. List restaurant offers and bank offers SEPARATELY (not combined)
2. Do NOT include loyalty points (like "EazyPoints", "Dineout Coins") - only actual discounts
3. Do NOT include cashback or rewards - only instant discounts on bill
4. For EazyDiner: "Payeazy" is the payment method, not an offer - look for actual % discounts
5. Be specific with numbers: "25% off up to ₹500" not just "discount available"
6. If you cannot find this restaurant's page or it shows no offers, return NO offers.
   Never return a placeholder such as "no offer was verified" - an empty list is the right answer.

For each offer, provide:
- Platform name
- Whether it's a "restaurant" offer or "bank_offer"
- Discount percentage and max cap in ₹
- Bank name (only for bank offers)
- Conditions (min bill, valid days, validity date)"""

    def _parse_offer_text(self, text: str, platform: Platform, restaurant_name: str = "", city: str = "") -> Optional[RestaurantOffer]:
        """
        Parse raw offer text into a structured RestaurantOffer.
        Override in subclasses for provider-specific parsing.
        """
        import re
        import urllib.parse

        # Extract discount percentage
        discount_match = re.search(r'(\d+(?:\.\d+)?)\s*%', text)
        discount_pct = float(discount_match.group(1)) if discount_match else None

        # Extract max discount
        max_match = re.search(r'(?:max|upto|up to|capped at)[:\s]*₹?\s*(\d[\d,]*)', text.lower())
        max_discount = parse_amount(max_match.group(1)) if max_match else None

        # Detect bank offers
        bank_patterns = {
            'hdfc': 'HDFC',
            'icici': 'ICICI',
            'axis': 'Axis',
            'sbi': 'SBI',
            'kotak': 'Kotak',
            'amex': 'American Express',
            'american express': 'American Express',
            'rbl': 'RBL',
            'idfc': 'IDFC First',
            'yes bank': 'Yes Bank',
        }
        bank_name = None
        for pattern, name in bank_patterns.items():
            if pattern in text.lower():
                bank_name = name
                break

        # Detect offer type
        offer_type = "general"
        text_lower = text.lower()
        if 'pre-book' in text_lower or 'pre book' in text_lower:
            offer_type = "pre-booked"
        elif 'walk-in' in text_lower or 'walkin' in text_lower or 'pay via app' in text_lower:
            offer_type = "walk-in"
        elif bank_name:
            offer_type = "bank_offer"
        elif 'coupon' in text_lower or 'code' in text_lower:
            offer_type = "coupon"
        elif 'food' in text_lower or 'beverage' in text_lower or 'restaurant offer' in text_lower:
            # Base restaurant discount (not bank-specific)
            offer_type = "restaurant"

        # Extract coupon code
        coupon_match = re.search(r'\b([A-Z0-9]{4,15})\b', text)
        coupon_code = None
        if coupon_match and offer_type == "coupon":
            potential_code = coupon_match.group(1)
            # Filter out common non-codes
            if potential_code not in ['HDFC', 'ICICI', 'AXIS', 'SBI']:
                coupon_code = potential_code

        platform_names = {
            Platform.SWIGGY_DINEOUT: "Swiggy Dineout",
            Platform.EAZYDINER: "EazyDiner",
            Platform.DISTRICT: "District",
            Platform.UNKNOWN: "Unknown",
        }

        # Build platform URLs
        platform_url, app_link = None, None
        if restaurant_name:
            platform_info = PLATFORM_INFO.get(platform, {})
            restaurant_encoded = urllib.parse.quote(restaurant_name)

            # Map city to slug
            city_lower = city.lower().strip() if city else ""
            city_slug_map = {
                "delhi": "delhi-ncr", "new delhi": "delhi-ncr",
                "gurgaon": "delhi-ncr", "gurugram": "delhi-ncr",
                "noida": "delhi-ncr", "cyber hub": "delhi-ncr",
                "mumbai": "mumbai", "bangalore": "bangalore",
            }
            city_slug = city_slug_map.get(city_lower, "delhi-ncr")

            if platform_info.get("search_url"):
                try:
                    platform_url = platform_info["search_url"].format(
                        restaurant=restaurant_encoded, city_slug=city_slug
                    )
                except KeyError:
                    platform_url = platform_info.get("website")

            if platform_info.get("app_link"):
                try:
                    app_link = platform_info["app_link"].format(
                        restaurant=restaurant_encoded, city_slug=city_slug
                    )
                except KeyError:
                    pass

        return RestaurantOffer(
            platform=platform,
            platform_display_name=platform_names.get(platform, platform.value),
            offer_type=offer_type,
            discount_text=text.strip(),
            discount_percentage=discount_pct,
            max_discount=max_discount,
            bank_name=bank_name,
            coupon_code=coupon_code,
            platform_url=platform_url,
            app_link=app_link,
        )
