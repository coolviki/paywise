"""
Restaurant page index for dine-out platforms, built from their public sitemaps.

Platform URLs can't be guessed from a restaurant name: District calls "Social CP"
connaught-place-social-connaught-place-new-delhi, EazyDiner appends a numeric id,
Swiggy nests it under an area. Each platform's sitemaps list every restaurant
page, so we index those paths per city and match user queries against them by token.
"""

import asyncio
import gzip
import logging
import re
import time
from dataclasses import dataclass
from typing import Callable, Dict, List, Optional, Tuple

import httpx

from .base import Platform

logger = logging.getLogger(__name__)

REFRESH_SECONDS = 24 * 3600
MAX_CONCURRENT_FETCHES = 6

# Short forms users type -> the words platforms use in slugs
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

# Canonical city -> words that name it. A city word in a query helps ranking but
# is never required to match.
CITIES: Dict[str, List[str]] = {
    "ncr": ["delhi", "new delhi", "ncr", "delhi ncr", "gurgaon", "gurugram", "noida",
            "faridabad", "ghaziabad"],
    "mumbai": ["mumbai", "bombay", "navi mumbai", "thane"],
    "bangalore": ["bangalore", "bengaluru"],
    "hyderabad": ["hyderabad", "secunderabad"],
    "chennai": ["chennai", "madras"],
    "pune": ["pune"],
    "kolkata": ["kolkata", "calcutta"],
    "ahmedabad": ["ahmedabad"],
    "jaipur": ["jaipur"],
    "chandigarh": ["chandigarh", "mohali", "panchkula"],
    "goa": ["goa"],
    "lucknow": ["lucknow"],
    "indore": ["indore"],
    "kochi": ["kochi", "cochin"],
}

CITY_WORDS = {w for names in CITIES.values() for name in names for w in name.split()} | {"india"}

# Canonical city -> each platform's own city keys, where they differ from the canonical name
PLATFORM_CITY_KEYS: Dict[Platform, Dict[str, List[str]]] = {
    Platform.DISTRICT: {},
    Platform.EAZYDINER: {
        "ncr": ["delhi-ncr"],
        "bangalore": ["bengaluru"],
        "chandigarh": ["chandigarh-tricity"],
    },
    Platform.SWIGGY_DINEOUT: {
        "ncr": ["delhi", "gurgaon", "noida", "noida-1", "faridabad", "ghaziabad"],
        "goa": ["north-goa", "central-goa", "south-goa"],
    },
}


def tokenize(text: str) -> List[str]:
    text = text.lower().replace("'", "").replace("’", "").replace("&", " and ")
    tokens: List[str] = []
    for word in re.split(r"[^a-z0-9]+", text):
        if not word:
            continue
        tokens.extend(ALIASES.get(word, [word]))
    return tokens


def resolve_city(city: str) -> Tuple[str, List[str]]:
    """Split a free-text city ("Connaught Place, New Delhi") into a canonical city
    and the remaining location words (["connaught", "place"])."""
    text = " ".join(tokenize(city or ""))
    canonical = None
    # Longest names first so "navi mumbai" wins over "mumbai"
    for name, key in sorted(((n, k) for k, ns in CITIES.items() for n in ns), key=lambda x: -len(x[0])):
        if re.search(rf"\b{re.escape(name)}\b", text):
            canonical = key
            break
    city_words = set(CITY_WORDS)
    if canonical is None:
        city_part = tokenize((city or "").split(",")[-1])
        canonical = "-".join(city_part) or "ncr"
        city_words.update(city_part)
    location = [t for t in text.split() if t not in city_words and t not in STOPWORDS]
    return canonical, location


def platform_city_keys(platform: Platform, canonical: str) -> List[str]:
    return PLATFORM_CITY_KEYS.get(platform, {}).get(canonical, [canonical])


def _path_tokens(path: str) -> List[str]:
    tokens = re.split(r"[^a-z0-9]+", path)
    # Drop a trailing numeric page id (EazyDiner, Swiggy): it never names anything
    if tokens and tokens[-1].isdigit() and len(tokens[-1]) >= 4:
        tokens = tokens[:-1]
    return [t for t in tokens if t]


def rank_paths(paths: List[str], restaurant_name: str, location: List[str], limit: int = 3) -> List[str]:
    """Best-matching paths for a restaurant, best first.

    Every name word the user typed should appear in the path (city words are
    optional). If nothing matches them all, one word may be missing (e.g. "Cyber
    Hub" outlets are slugged "dlf-cyber-city"), but the first word - usually the
    restaurant name - must still match, so we never jump to an unrelated
    restaurant that merely shares the location. Location words from the city
    field only help ranking. Ties go to the path matching the most query words,
    then to the one with the fewest words the query didn't ask for.
    """
    query = [t for t in tokenize(restaurant_name) if t not in STOPWORDS]
    name_words = [t for t in query if t not in CITY_WORDS]
    if not name_words:
        return []
    required = set(name_words)
    wanted = required | set(query) | set(location)
    allowed_missing = 1 if len(required) >= 3 else 0

    scored = []
    for path in paths:
        tokens = _path_tokens(path)
        token_set = set(tokens)
        if name_words[0] not in token_set:
            continue
        missing = len(required - token_set)
        if missing > allowed_missing:
            continue
        matched = len(wanted & token_set)
        unasked = sum(1 for t in tokens if t not in wanted)
        scored.append(((-missing, matched, -unasked), path))
    scored.sort(key=lambda x: x[0], reverse=True)
    return [path for _, path in scored[:limit]]


@dataclass
class SitemapSource:
    """Where a platform lists its restaurant pages."""
    index_url: str
    # Sitemap files to read from the index; city-filtered when the platform splits files by city
    file_pattern: Callable[[Optional[str]], str]
    # Captures (city_key, path) from a sitemap file
    entry_re: re.Pattern
    url_template: str
    split_by_city: bool = False


SOURCES: Dict[Platform, SitemapSource] = {
    Platform.DISTRICT: SitemapSource(
        index_url="https://cdn.district.in/sitemap/sitemap-dining.xml",
        file_pattern=lambda city: r"<loc>([^<]*sitemap-restaurant-pages\d+\.xml)</loc>",
        entry_re=re.compile(r"<loc>https://www\.district\.in/dining/(([a-z0-9-]+)/[a-z0-9-]+)</loc>"),
        url_template="https://www.district.in/dining/{path}",
    ),
    Platform.EAZYDINER: SitemapSource(
        index_url="https://www.eazydiner.com/sitemap.xml",
        file_pattern=lambda city: rf"<loc>([^<]*/sitemap/details-{re.escape(city or '')}-\d+\.xml)</loc>",
        entry_re=re.compile(r"<loc>https://www\.eazydiner\.com/(([a-z0-9-]+)/[a-z0-9-]+)</loc>"),
        url_template="https://www.eazydiner.com/{path}",
        split_by_city=True,
    ),
    Platform.SWIGGY_DINEOUT: SitemapSource(
        index_url="https://www.swiggy.com/dineout/sitemap/sitemap.xml.gz",
        file_pattern=lambda city: r"<loc>([^<]*/dineout/sitemap/sitemap-\d+\.xml\.gz)</loc>",
        entry_re=re.compile(r"<loc>https://www\.swiggy\.com/restaurants/(([a-z0-9-]+)/[a-z0-9-]+/[a-z0-9-]+)/dineout</loc>"),
        url_template="https://www.swiggy.com/restaurants/{path}/dineout",
    ),
}


class SitemapIndex:
    """City key -> restaurant page paths for one platform, refreshed daily.

    Paths are stored newline-joined per city to keep ~1M entries compact.
    """

    def __init__(self, platform: Platform, source: SitemapSource):
        self.platform = platform
        self.source = source
        self._paths: Dict[str, str] = {}
        self._loaded_at: Dict[Optional[str], float] = {}
        self._lock: Optional[asyncio.Lock] = None

    def _fresh(self, key: Optional[str]) -> bool:
        loaded = self._loaded_at.get(key)
        return loaded is not None and time.monotonic() - loaded < REFRESH_SECONDS

    async def _ensure_loaded(self, client: httpx.AsyncClient, city_keys: List[str]) -> None:
        keys = city_keys if self.source.split_by_city else [None]
        if all(self._fresh(k) for k in keys):
            return
        if self._lock is None:
            self._lock = asyncio.Lock()
        async with self._lock:
            for key in keys:
                if self._fresh(key):
                    continue
                try:
                    self._paths.update(await self._load(client, key))
                    self._loaded_at[key] = time.monotonic()
                except Exception as e:
                    # Keep serving a stale index rather than nothing
                    logger.warning(f"[SITEMAP:{self.platform.value}] Failed to load index ({key}): {e}")

    async def _fetch_text(self, client: httpx.AsyncClient, url: str) -> str:
        response = await client.get(url)
        response.raise_for_status()
        if url.endswith(".gz") and response.content[:2] == b"\x1f\x8b":
            return gzip.decompress(response.content).decode("utf-8", "replace")
        return response.text

    async def _load(self, client: httpx.AsyncClient, city_key: Optional[str]) -> Dict[str, str]:
        started = time.monotonic()
        index = await self._fetch_text(client, self.source.index_url)
        files = list(dict.fromkeys(re.findall(self.source.file_pattern(city_key), index)))
        if not files:
            if self.source.split_by_city:
                return {city_key: ""}  # platform doesn't cover this city
            raise ValueError("no restaurant sitemaps listed")

        semaphore = asyncio.Semaphore(MAX_CONCURRENT_FETCHES)
        by_city: Dict[str, Dict[str, None]] = {}

        async def fetch_and_index(url: str) -> None:
            # Parse each file as it arrives so only a few raw sitemaps (~10MB each) are held at once
            async with semaphore:
                text = await self._fetch_text(client, url)
            for m in self.source.entry_re.finditer(text):
                by_city.setdefault(m.group(2), {})[m.group(1)] = None

        await asyncio.gather(*(fetch_and_index(f) for f in files))

        total = sum(len(v) for v in by_city.values())
        logger.info(f"[SITEMAP:{self.platform.value}] Indexed {total} restaurants in {len(by_city)} cities "
                    f"from {len(files)} sitemaps in {time.monotonic() - started:.1f}s")
        return {city: "\n".join(paths) for city, paths in by_city.items()}

    async def find(self, client: httpx.AsyncClient, restaurant_name: str, city: str, limit: int = 3) -> List[str]:
        """Page URLs most likely to be this restaurant, best first."""
        canonical, location = resolve_city(city)
        city_keys = platform_city_keys(self.platform, canonical)
        await self._ensure_loaded(client, city_keys)

        paths: List[str] = []
        for key in city_keys:
            if self._paths.get(key):
                paths.extend(self._paths[key].split("\n"))
        return [self.source.url_template.format(path=p) for p in rank_paths(paths, restaurant_name, location, limit)]


_indexes: Dict[Platform, SitemapIndex] = {}


def get_sitemap_index(platform: Platform) -> SitemapIndex:
    if platform not in _indexes:
        _indexes[platform] = SitemapIndex(platform, SOURCES[platform])
    return _indexes[platform]
