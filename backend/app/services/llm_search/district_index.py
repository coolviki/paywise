"""
Restaurant URL index for District.in, built from District's public sitemaps.

District slugs can't be guessed from a restaurant name: outlets are named like
"connaught-place-social-connaught-place-new-delhi" for "Social CP". District's
restaurant sitemaps list every restaurant page, so we index those slugs per city
and match user queries against them by token.
"""

import asyncio
import logging
import re
import time
from typing import Dict, List, Optional

import httpx

logger = logging.getLogger(__name__)

SITEMAP_INDEX_URL = "https://cdn.district.in/sitemap/sitemap-dining.xml"
REFRESH_SECONDS = 24 * 3600
MAX_CONCURRENT_FETCHES = 6

# Short forms users type -> the words District uses in slugs
ALIASES = {
    "cp": ["connaught", "place"],
    "gk": ["greater", "kailash"],
    "hkv": ["hauz", "khas", "village"],
    "cyberhub": ["cyber", "hub"],
    "bkc": ["bandra", "kurla", "complex"],
    "blr": ["bangalore"],
    "bengaluru": ["bangalore"],
    "gurugram": ["gurgaon"],
}

STOPWORDS = {"the", "and", "at", "in", "of", "restaurant", "restaurants"}

# Words that only say which city the user means; slugs often include them, so
# they help ranking but are not required to match.
CITY_WORDS = {
    "delhi", "new", "ncr", "gurgaon", "noida", "mumbai", "bangalore", "hyderabad",
    "chennai", "pune", "kolkata", "ahmedabad", "jaipur", "india",
}

_LOC_RE = re.compile(r"<loc>https://www\.district\.in/dining/([a-z0-9-]+)/([a-z0-9-]+)</loc>")


def tokenize(text: str) -> List[str]:
    text = text.lower().replace("'", "").replace("’", "").replace("&", " and ")
    tokens: List[str] = []
    for word in re.split(r"[^a-z0-9]+", text):
        if not word:
            continue
        tokens.extend(ALIASES.get(word, [word]))
    return tokens


class DistrictIndex:
    """City -> restaurant slugs, loaded from District's sitemaps and refreshed daily."""

    def __init__(self):
        self._slugs: Dict[str, List[str]] = {}
        self._loaded_at: float = 0.0
        self._lock: Optional[asyncio.Lock] = None

    async def _ensure_loaded(self, client: httpx.AsyncClient) -> bool:
        if self._slugs and time.monotonic() - self._loaded_at < REFRESH_SECONDS:
            return True
        if self._lock is None:
            self._lock = asyncio.Lock()
        async with self._lock:
            if self._slugs and time.monotonic() - self._loaded_at < REFRESH_SECONDS:
                return True
            try:
                self._slugs = await self._load(client)
                self._loaded_at = time.monotonic()
            except Exception as e:
                # Keep serving a stale index rather than nothing
                logger.warning(f"[DISTRICT] Failed to load sitemap index: {e}")
        return bool(self._slugs)

    async def _load(self, client: httpx.AsyncClient) -> Dict[str, List[str]]:
        started = time.monotonic()
        index = await client.get(SITEMAP_INDEX_URL)
        index.raise_for_status()
        files = re.findall(r"<loc>([^<]*sitemap-restaurant-pages\d+\.xml)</loc>", index.text)
        if not files:
            raise ValueError("no restaurant sitemaps listed")

        semaphore = asyncio.Semaphore(MAX_CONCURRENT_FETCHES)

        async def fetch(url: str) -> str:
            async with semaphore:
                response = await client.get(url)
                response.raise_for_status()
                return response.text

        slugs: Dict[str, List[str]] = {}
        for text in await asyncio.gather(*(fetch(f) for f in files)):
            for city, slug in _LOC_RE.findall(text):
                slugs.setdefault(city, []).append(slug)

        total = sum(len(v) for v in slugs.values())
        logger.info(f"[DISTRICT] Indexed {total} restaurants in {len(slugs)} cities "
                    f"from {len(files)} sitemaps in {time.monotonic() - started:.1f}s")
        return slugs

    async def find(self, client: httpx.AsyncClient, restaurant_name: str, district_city: str) -> Optional[str]:
        """Return the best-matching slug in the city, or None.

        Every name/location word the user typed should appear in the slug (city
        words are optional). If nothing matches them all, one word may be missing
        (e.g. "Cyber Hub" outlets are slugged "dlf-cyber-city"), but the first word
        - usually the restaurant name - must still match, so we never jump to an
        unrelated restaurant that merely shares the location. Ties go to the slug
        matching the most query words, then to the one with the fewest extra words.
        """
        if not await self._ensure_loaded(client):
            return None

        query = [t for t in tokenize(restaurant_name) if t not in STOPWORDS]
        name_words = [t for t in query if t not in CITY_WORDS]
        if not name_words:
            return None
        required = set(name_words)
        allowed_missing = 1 if len(required) >= 3 else 0

        best: Optional[str] = None
        best_key = None
        for slug in self._slugs.get(district_city, []):
            slug_tokens = slug.split("-")
            slug_set = set(slug_tokens)
            if name_words[0] not in slug_set:
                continue
            missing = len(required - slug_set)
            if missing > allowed_missing:
                continue
            matched = sum(1 for t in set(query) if t in slug_set)
            key = (-missing, matched, -len(slug_tokens))
            if best_key is None or key > best_key:
                best, best_key = slug, key
        return best


_district_index: Optional[DistrictIndex] = None


def get_district_index() -> DistrictIndex:
    global _district_index
    if _district_index is None:
        _district_index = DistrictIndex()
    return _district_index
