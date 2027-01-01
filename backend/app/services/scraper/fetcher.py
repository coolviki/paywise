"""Polite fetching with an honest identity, robots.txt, and a recorded outcome per page.

We identify as PayWiseBot and respect robots.txt. A site that refuses us
(403/406/429, a captcha page) is recorded as `blocked` so an admin checks that bank
by hand; we never disguise the client to get past it.
"""
import asyncio
import gzip
import re
import time
from dataclasses import dataclass
from typing import Dict, Optional
from urllib.parse import urlparse
from urllib.robotparser import RobotFileParser

import httpx

USER_AGENT = "PayWiseBot/1.0 (+https://paywise.vikramkumar.org; checks credit card benefit pages)"
MIN_DELAY_S = 1.0  # between requests to the same host
BLOCK_STATUSES = {401, 403, 406, 429, 451}
CAPTCHA_MARKERS = re.compile(r"captcha|are you a robot|access denied|request unsuccessful", re.I)


@dataclass
class FetchResult:
    url: str
    outcome: str  # ok | not_found | blocked | robots_disallowed | error | timeout
    http_status: Optional[int] = None
    text: str = ""
    final_url: Optional[str] = None
    error: Optional[str] = None

    @property
    def bytes(self) -> int:
        return len(self.text.encode("utf-8")) if self.text else 0


def classify(status: int, final_url: str, text: str) -> str:
    if status in BLOCK_STATUSES:
        return "blocked"
    if status in (404, 410):
        return "not_found"
    if status >= 400:
        return "error"
    # Some sites answer 200 with a challenge or an error page
    if "captcha" in final_url.lower() or "/error/" in final_url.lower():
        return "blocked" if "captcha" in final_url.lower() else "not_found"
    if len(text) < 20000 and CAPTCHA_MARKERS.search(text[:5000]):
        return "blocked"
    return "ok"


class PoliteFetcher:
    def __init__(self, client: Optional[httpx.AsyncClient] = None, min_delay: float = MIN_DELAY_S):
        self.client = client or httpx.AsyncClient(
            timeout=30.0, follow_redirects=True,
            headers={"User-Agent": USER_AGENT, "Accept": "text/html,application/xhtml+xml,application/xml"},
        )
        self.min_delay = min_delay
        self._robots: Dict[str, Optional[RobotFileParser]] = {}
        self._last_request: Dict[str, float] = {}

    async def close(self):
        await self.client.aclose()

    async def _wait_turn(self, host: str):
        elapsed = time.monotonic() - self._last_request.get(host, 0)
        if elapsed < self.min_delay:
            await asyncio.sleep(self.min_delay - elapsed)
        self._last_request[host] = time.monotonic()

    async def allowed(self, url: str) -> bool:
        parts = urlparse(url)
        host = f"{parts.scheme}://{parts.netloc}"
        if host not in self._robots:
            parser = None
            try:
                await self._wait_turn(parts.netloc)
                r = await self.client.get(f"{host}/robots.txt")
                if r.status_code == 200:
                    parser = RobotFileParser()
                    parser.parse(r.text.splitlines())
            except httpx.HTTPError:
                parser = None  # no readable robots.txt: treat as allowed, like most crawlers
            self._robots[host] = parser
        parser = self._robots[host]
        return parser is None or parser.can_fetch(USER_AGENT, url)

    async def fetch(self, url: str) -> FetchResult:
        if not await self.allowed(url):
            return FetchResult(url=url, outcome="robots_disallowed")
        await self._wait_turn(urlparse(url).netloc)
        try:
            r = await self.client.get(url)
        except httpx.TimeoutException:
            return FetchResult(url=url, outcome="timeout")
        except httpx.HTTPError as e:
            return FetchResult(url=url, outcome="error", error=f"{type(e).__name__}: {e}"[:300])
        body = r.content
        if body[:2] == b"\x1f\x8b":
            body = gzip.decompress(body)
        text = body.decode(r.encoding or "utf-8", errors="replace")
        final_url = str(r.url)
        return FetchResult(url=url, outcome=classify(r.status_code, final_url, text), http_status=r.status_code,
                           text=text, final_url=final_url)
