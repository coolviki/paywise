"""Read a bank's card page and propose brand-specific benefits, each with a word-for-word
quote from the page. A proposal whose quote isn't on the page is dropped: this is the
guard against the AI inventing benefits. Nothing here goes live; proposals become
pending changes an admin approves."""
import hashlib
import json
import logging
import re
from dataclasses import dataclass
from typing import List, Optional, Tuple

import httpx
from bs4 import BeautifulSoup

logger = logging.getLogger(__name__)

GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
MAX_PAGE_CHARS = 60000
BENEFIT_TYPES = {"cashback", "points", "miles", "neucoins", "discount"}

PROMPT = """You read an Indian bank's credit card page and list the card's BRAND-SPECIFIC rewards:
an accelerated reward at a named merchant or brand (e.g. "5% cashback on Swiggy",
"10X reward points on SmartBuy", "5% NeuCoins on Tata Neu").

Card: {card} ({bank})

Rules:
- Only rewards tied to a named brand, merchant or the bank's own shopping portal.
- Skip the card's base reward rate, fees, lounge access, insurance, fuel surcharge waivers,
  welcome gifts, and milestone vouchers.
- `quote` must be copied EXACTLY from the page text below (one sentence or phrase that states
  the reward). Do not paraphrase, fix typos or join separate sentences.
- `benefit_rate` is the number from the quote (5 for "5%", 10 for "10X").
- If the page has no such rewards, return {{"benefits": []}}.

Return JSON: {{"benefits": [{{"brand": "Swiggy", "benefit_rate": 5, "benefit_type":
"cashback|points|miles|neucoins|discount", "quote": "..."}}]}}

Page text:
{text}"""


class ExtractionError(Exception):
    """The AI call failed; the page is recorded with this reason and the run continues."""


@dataclass
class Proposal:
    brand: str
    benefit_rate: float
    benefit_type: str
    quote: str


def page_text(html: str) -> str:
    """Readable text of a page: no scripts, styles, navigation or footers; whitespace collapsed."""
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "noscript", "svg", "nav", "footer", "header", "form", "iframe"]):
        tag.decompose()
    return re.sub(r"\s+", " ", soup.get_text(" ")).strip()


def content_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _normalise(s: str) -> str:
    s = s.lower().replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
    s = s.replace("–", "-").replace("—", "-").replace("₹", "rs ").replace("rs.", "rs ")
    return re.sub(r"\s+", " ", s).strip()


def quote_on_page(quote: str, text: str) -> bool:
    q = _normalise(quote)
    return len(q) >= 12 and q in _normalise(text)


def rate_in_quote(rate: float, quote: str) -> bool:
    numbers = {float(n) for n in re.findall(r"\d+(?:\.\d+)?", quote.replace(",", ""))}
    return float(rate) in numbers


def validate(raw: dict, text: str) -> Tuple[List[Proposal], List[str]]:
    """Keep proposals whose quote is on the page and contains the rate. Returns (kept, reasons dropped)."""
    kept, dropped = [], []
    for item in (raw or {}).get("benefits") or []:
        try:
            brand = str(item["brand"]).strip()
            rate = float(item["benefit_rate"])
            kind = str(item.get("benefit_type") or "points").strip().lower()
            quote = str(item["quote"]).strip()
        except (KeyError, TypeError, ValueError):
            dropped.append("malformed proposal")
            continue
        if not brand or rate <= 0 or rate > 100:
            dropped.append(f"implausible rate or brand: {brand!r} {rate}")
        elif not quote_on_page(quote, text):
            dropped.append(f"quote not on the page: {quote[:80]!r}")
        elif not rate_in_quote(rate, quote):
            dropped.append(f"rate {rate:g} not in the quote: {quote[:80]!r}")
        else:
            kept.append(Proposal(brand=brand, benefit_rate=rate,
                                 benefit_type=kind if kind in BENEFIT_TYPES else "points", quote=quote))
    return kept, dropped


class GeminiExtractor:
    def __init__(self, api_key: str, model: str, client: Optional[httpx.AsyncClient] = None):
        self.api_key = api_key
        self.model = model
        self.client = client or httpx.AsyncClient(timeout=90.0)

    async def close(self):
        await self.client.aclose()

    async def propose(self, card: str, bank: str, text: str) -> dict:
        body = {
            "contents": [{"parts": [{"text": PROMPT.format(card=card, bank=bank, text=text[:MAX_PAGE_CHARS])}]}],
            "generationConfig": {"responseMimeType": "application/json", "temperature": 0},
        }
        try:
            r = await self.client.post(GEMINI_URL.format(model=self.model), params={"key": self.api_key}, json=body)
        except httpx.HTTPError as e:
            raise ExtractionError(f"Gemini unreachable: {type(e).__name__}") from e
        if r.status_code == 402:
            raise ExtractionError("Gemini credits depleted (HTTP 402); add credits in Google AI Studio")
        if r.status_code == 429:
            raise ExtractionError("Gemini rate limit (HTTP 429)")
        if r.status_code >= 400:
            raise ExtractionError(f"Gemini error HTTP {r.status_code}: {r.text[:150]}")
        try:
            content = r.json()["candidates"][0]["content"]["parts"][0]["text"]
            return json.loads(content)
        except (KeyError, IndexError, ValueError) as e:
            raise ExtractionError("Gemini returned no usable JSON") from e
