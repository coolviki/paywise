"""
Dine-out offer search that reads each platform's restaurant page first and asks
the LLM provider only when that fails.

Perplexity/Tavily answer from whatever the web index has - coupon aggregators,
other outlets of a chain, stale pages - so they miss most offers and sometimes
return placeholders like "no offer was verified". The platforms' own pages list
every offer as structured data, so those are the primary source. The LLM is the
fallback when the restaurant isn't in the platform's sitemap, its page can't be
read, or the page parses to no offers (which may mean the page layout changed).
"""

import asyncio
import logging
import re
from typing import AsyncIterator, List, Optional

from .base import PLATFORM_INFO, LLMSearchProvider, Platform, RestaurantOffer, SearchResult
from .direct_scrapers import scrape_platform

logger = logging.getLogger(__name__)

ALL_PLATFORMS = [Platform.SWIGGY_DINEOUT, Platform.EAZYDINER, Platform.DISTRICT]

_NON_OFFER_RE = re.compile(
    r"\b(no (?:\w+[- ]){0,4}(?:offers?|deals?|discounts?)|not (?:publicly )?(?:verified|found|available)"
    r"|could not (?:find|verify)|unable to (?:find|verify))\b",
    re.IGNORECASE,
)


def is_real_offer(offer: RestaurantOffer) -> bool:
    """False for LLM placeholders such as "No restaurant discount was verified"."""
    text = offer.discount_text or ""
    if _NON_OFFER_RE.search(text):
        return False
    has_amount = bool(offer.discount_percentage) or bool(offer.max_discount) or bool(re.search(r"\d", text))
    return has_amount


def _platform_value(offer: RestaurantOffer) -> str:
    return offer.platform.value if hasattr(offer.platform, "value") else str(offer.platform)


class DirectFirstProvider(LLMSearchProvider):
    def __init__(self, llm: Optional[LLMSearchProvider] = None):
        self.llm = llm

    @property
    def provider_name(self) -> str:
        return f"direct+{self.llm.provider_name}" if self.llm else "direct"

    async def _search_platform(self, restaurant_name: str, city: str, platform: Platform) -> SearchResult:
        display = PLATFORM_INFO[platform]["display_name"]
        scraped = None
        try:
            scraped = await scrape_platform(platform, restaurant_name, city)
        except Exception as e:  # noqa: BLE001 - fall back to the LLM
            logger.warning(f"[DIRECT:{platform.value}] Scrape failed: {type(e).__name__}: {e}")

        if scraped and scraped.offers:
            return SearchResult(
                restaurant_name=restaurant_name, city=city, offers=scraped.offers,
                summary=f"{len(scraped.offers)} offers listed on {display}",
                sources=[scraped.url], provider="direct",
            )

        if not self.llm:
            return SearchResult(restaurant_name=restaurant_name, city=city, offers=[],
                                sources=[scraped.url] if scraped else [], provider="direct")

        page_url = scraped.url if scraped else None
        logger.info(f"[DIRECT:{platform.value}] Falling back to {self.llm.provider_name} (page={page_url})")
        result = await self.llm.search_restaurant_offers(
            restaurant_name=restaurant_name, city=city, platforms=[platform], page_url=page_url)
        offers = [o for o in result.offers if _platform_value(o) == platform.value and is_real_offer(o)]
        dropped = len(result.offers) - len(offers)
        if dropped:
            logger.info(f"[DIRECT:{platform.value}] Dropped {dropped} placeholder/mislabelled LLM offers")
        return result.model_copy(update={"offers": offers})

    async def search_restaurant_offers(
        self,
        restaurant_name: str,
        city: str,
        platforms: Optional[List[Platform]] = None,
        parallel: bool = True,
    ) -> SearchResult:
        platforms = platforms or ALL_PLATFORMS
        results = await asyncio.gather(
            *(self._search_platform(restaurant_name, city, p) for p in platforms), return_exceptions=True)

        offers, sources, summaries = [], [], []
        for platform, result in zip(platforms, results):
            if isinstance(result, Exception):
                if len(platforms) == 1:
                    raise result  # let the caller report and retry this platform
                logger.warning(f"[DIRECT] {platform.value} failed: {type(result).__name__}: {result}")
                continue
            offers.extend(result.offers)
            sources.extend(result.sources)
            if result.summary:
                summaries.append(result.summary)

        return SearchResult(
            restaurant_name=restaurant_name, city=city, offers=offers,
            summary=" | ".join(summaries) if summaries else None,
            sources=list(dict.fromkeys(sources)), provider=self.provider_name,
        )

    async def search_restaurant_offers_stream(
        self,
        restaurant_name: str,
        city: str,
        platforms: Optional[List[Platform]] = None,
        parallel: bool = True,
    ) -> AsyncIterator[RestaurantOffer]:
        """Yield each platform's offers as soon as that platform finishes."""
        tasks = [asyncio.ensure_future(self._search_platform(restaurant_name, city, p))
                 for p in platforms or ALL_PLATFORMS]
        try:
            for next_done in asyncio.as_completed(tasks):
                try:
                    result = await next_done
                except Exception as e:  # noqa: BLE001 - other platforms still stream
                    logger.warning(f"[DIRECT] Stream platform failed: {type(e).__name__}: {e}")
                    continue
                for offer in result.offers:
                    yield offer
        finally:
            for task in tasks:
                task.cancel()
