"""Find a bank's credit-card product pages in its sitemap and match them to catalogue cards."""
import re
from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Optional, Set

from .fetcher import PoliteFetcher
from .sources import NOT_PRODUCT_WORDS, BankSource

MAX_SITEMAPS = 40
SKIP_SITEMAPS = re.compile(r"blog|news|nri|hindi|tamil|kannada|marathi|gujarati|bengali|telugu|malayalam|image|video",
                           re.I)
# Words that don't tell two cards of one bank apart
GENERIC = {"credit", "card", "cards", "bank", "the", "of", "and", "visa", "mastercard", "rupay", "ltd"}
BANK_WORDS = {"hdfc", "icici", "axis", "idfc", "first", "rbl", "federal", "hsbc", "sbi", "standard", "chartered",
              "sc", "kotak", "amex", "american", "express", "indusind", "yes", "au", "bob", "baroda"}


@dataclass
class Discovery:
    product_urls: List[str] = field(default_factory=list)
    sitemap_outcomes: Dict[str, str] = field(default_factory=dict)  # sitemap URL -> outcome

    @property
    def reachable(self) -> bool:
        return any(o == "ok" for o in self.sitemap_outcomes.values())


def tokens(text: str) -> List[str]:
    return [t for t in re.split(r"[^a-z0-9]+", text.lower()) if t and t not in GENERIC and t not in BANK_WORDS]


def _words(text: str) -> Set[str]:
    """All words, including network words like "visa": only used to break ties."""
    return {t for t in re.split(r"[^a-z0-9]+", text.lower()) if t} - {"credit", "card", "cards", "bank", "the", "of",
                                                                       "and", "ltd"}


def is_product_url(url: str, source: BankSource) -> bool:
    if not source.product_pattern or not re.match(source.product_pattern, url):
        return False
    slug = url.rstrip("/").rsplit("/", 1)[-1].lower()
    return not (set(re.split(r"[^a-z0-9]+", slug)) & NOT_PRODUCT_WORDS)


async def discover(fetcher: PoliteFetcher, source: BankSource) -> Discovery:
    found = Discovery()
    queue = list(source.sitemaps)
    urls: Set[str] = set()
    while queue and len(found.sitemap_outcomes) < MAX_SITEMAPS:
        sitemap = queue.pop(0)
        if sitemap in found.sitemap_outcomes:
            continue
        result = await fetcher.fetch(sitemap)
        found.sitemap_outcomes[sitemap] = result.outcome
        if result.outcome != "ok":
            continue
        locs = re.findall(r"<loc>\s*([^<\s]+)\s*</loc>", result.text)
        if "<sitemapindex" in result.text:
            queue += [l for l in locs if not SKIP_SITEMAPS.search(l)]
        else:
            urls |= {l for l in locs if is_product_url(l, source)}
    found.product_urls = sorted(urls)
    return found


def match_card(card_name: str, urls: Iterable[str]) -> Optional[str]:
    """The product page for a card, or None if no page fits or two fit equally well.

    Every distinctive word of the card's name must be in the page's slug, except that
    one may be missing from names of 3+ words (HDFC "Diners Club Privilege" is at
    /diners-privilege-credit-card) as long as the first word is there. Ties go to the
    slug with fewer words the name doesn't have, then to network words (Visa, RuPay) that
    match the name.
    """
    wanted = tokens(card_name)
    if not wanted:
        return None
    required = set(wanted)
    name_words = _words(card_name)
    allowed_missing = 1 if len(required) >= 3 else 0
    best, best_key, tie = None, None, False
    for url in urls:
        slug_text = url.rstrip("/").rsplit("/", 1)[-1]
        slug = set(tokens(slug_text))
        if wanted[0] not in slug:
            continue
        missing = len(required - slug)
        if missing > allowed_missing:
            continue
        slug_words = _words(slug_text)
        # Network words only break ties: "Visa Celesta" -> /visa-celesta-..., "Mastercard Celesta" -> /celesta-...
        key = (-missing, len(required & slug), -len(slug - required),
               len(name_words & slug_words), -len(slug_words - name_words))
        if best_key is None or key > best_key:
            best, best_key, tie = url, key, False
        elif key == best_key:
            tie = True
    return None if tie else best
