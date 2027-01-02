# PaymentRecommender (PayWise)

A smart payment recommendation app that helps users maximize savings on every purchase by suggesting the best credit card, wallet, or payment method to use.

## Project Structure

```
PaymentRecommender/
├── backend/                    # FastAPI Python backend
│   ├── app/
│   │   ├── api/               # API routes
│   │   ├── core/              # Config, security, database
│   │   ├── models/            # SQLAlchemy models
│   │   ├── schemas/           # Pydantic schemas
│   │   └── services/          # Business logic
│   │       ├── llm_search/    # Dine-out offers (direct page reads + LLM fallback)
│   │       └── scraper/       # Bank website scrapers
│   └── requirements.txt
├── frontend/                   # React + Vite frontend
│   ├── src/
│   │   ├── components/        # React components
│   │   ├── pages/             # Page components
│   │   ├── services/          # API services
│   │   └── types/             # TypeScript types
│   └── package.json
└── CLAUDE.md                   # This file
```

## Key Features

1. **Card Benefits Tracking** - Track cashback/rewards for credit cards at specific brands
2. **Dine-Out Offers** - Real-time offers from Swiggy Dineout, EazyDiner, District
3. **Payment Recommendations** - Suggest best card/wallet for any merchant
4. **Admin Dashboard** - Manage cards, brands, benefits, campaigns

---

## Dine-Out Offers Architecture

### Overview

The app fetches real-time dine-in offers from multiple platforms:
- **Swiggy Dineout** - Pre-booking and walk-in discounts
- **EazyDiner** - Table reservations with discounts
- **District** - Dining offers and bank card deals

### Architecture Decision: Direct Page Reads, LLM Fallback

> **Current Strategy (as of January 2027):**
> - Read offers **directly from each platform's restaurant page** - Swiggy Dineout,
>   EazyDiner and District alike
> - Use **LLM web search** (Perplexity/Tavily) only as a per-platform fallback
>
> **Rationale:** LLM search answered from whatever the web index had - coupon
> aggregators, other outlets of a chain, stale pages. For Social CP it returned a
> "no offer was verified" placeholder for Swiggy and 3 vague bank offers for
> EazyDiner, while the real pages list 4 HDFC offers and 42 payment offers
> (including 30% off with HSBC Premier). Every platform embeds its offers as
> structured data on the restaurant page and lists every restaurant in its sitemap.

| Platform | Finds the page via | Reads offers from |
|----------|--------------------|-------------------|
| Swiggy Dineout | `swiggy.com/dineout/sitemap/sitemap.xml.gz` (~600k pages) | `__NEXT_DATA__` → `DealAndOfferInfo` widget (pre-book, walk-in, bank add-ons) |
| EazyDiner | `eazydiner.com/sitemap.xml` → `details-{city}-N.xml` (loaded per city) | `__NEXT_DATA__` → `detailPageV2.data.offers` (`best_deals`, `best_walkin`, `payment_offers.coupons`) |
| District | `cdn.district.in/sitemap/sitemap-dining.xml` (~450k pages) | Escaped JSON in the HTML (`allOffers`, bank offer titles) |

### Data Flow

```
get_llm_search_provider() -> DirectFirstProvider(llm=Perplexity | Tavily | None)

for each requested platform, in parallel:
    sitemap_index.find()      restaurant + city -> up to 3 candidate page URLs
    direct_scrapers.scrape_platform()
        fetch candidate, parse offers (a delisted page -> try the next one)
    page found with offers  -> return them (source = page URL)
    not found / no offers /
    fetch or parse failed   -> LLM fallback for that platform only, given the page
                               URL when known; placeholder offers are dropped
```

**Files** (`backend/app/services/llm_search/`):
- `direct_search.py` - `DirectFirstProvider`: direct read first, LLM fallback, streaming
- `sitemap_index.py` - per-platform sitemap index, city resolution, name matching
- `direct_scrapers.py` - Swiggy / EazyDiner parsers and the fetch loop
- `district_scraper.py` - District offer parsing
- `perplexity.py`, `tavily.py` - LLM fallback providers (no platform special cases)

### Finding the Restaurant Page

Platform URLs can't be guessed from the name ("Social CP" is
`connaught-place-social-connaught-place-new-delhi` on District and
`delhi/connaught-place/connaught-place-social-998797` on Swiggy), so each platform's
sitemap is indexed in memory on first use and refreshed daily (~47MB for all three;
first load takes a few seconds).

Matching (`rank_paths`):
- Query words are matched against slug words; aliases expand (cp → connaught place,
  gk, hkv, cyberhub, bkc); trailing numeric page ids are ignored.
- Every name word must match, except one may be missing when there are 3+ (Cyber Hub
  outlets are slugged `dlf-cyber-city`) - but the first word must always match, so an
  unrelated restaurant at the same location never wins.
- Location words in the city field ("Connaught Place, New Delhi") only help ranking.
- Ties go to the slug with fewer words the user didn't ask for.

**City keys** (`resolve_city` / `PLATFORM_CITY_KEYS`):
| User Input | District | EazyDiner | Swiggy |
|------------|----------|-----------|--------|
| Delhi, New Delhi, Gurgaon, Noida, Faridabad, Ghaziabad | ncr | delhi-ncr | delhi, gurgaon, noida, noida-1, faridabad, ghaziabad |
| Bangalore, Bengaluru | bangalore | bengaluru | bangalore |
| Chandigarh, Mohali | chandigarh | chandigarh-tricity | chandigarh |
| Other cities | slug of the name (mumbai, pune, ...) | same | same |

### Offer Rules (all platforms)

- `offer_type`: `pre-booked`, `walk-in`, `restaurant` (e.g. a free reservation's
  discount), `bank_offer` (sets `bank_name`), `coupon`
- Cashback, loyalty points and reward-point redemptions are excluded - only instant
  discounts on the bill
- `bank_name` comes from `base.detect_bank()`, which the MCP server matches against the
  user's cards (`matches_your_cards`)

### LLM Fallback Providers

**Providers:**
1. **Perplexity** (`perplexity.py`) - Sonar model with built-in web search
2. **Tavily** (`tavily.py`) - Search API + Gemini for extraction

The shared prompt (`base._build_search_prompt`) restricts the model to the platform's
own restaurant page for the exact outlet (Perplexity `search_domain_filter` / Tavily
`include_domains`), passes the page URL when it was found, and asks for an empty list
instead of placeholder "no offer found" entries.

**Configuration:** Set in `.env` (optional - without keys, direct page reads still work):
```
LLM_SEARCH_PROVIDER=perplexity  # or "tavily"
PERPLEXITY_API_KEY=pplx-xxx
TAVILY_API_KEY=tvly-xxx
GEMINI_API_KEY=xxx  # Required for Tavily
```

---

## Card Benefits Scraper

### Overview

Finds each bank's credit-card pages, reads the ones that changed, and queues brand-specific
benefits as pending changes for admin approval. Nothing goes live without approval.

**Location:** `backend/app/services/scraper/`

| File | Job |
|------|-----|
| `sources.py` | Per bank: sitemaps + product-page URL pattern, or a `manual_reason` ("check by hand") |
| `discovery.py` | Reads the sitemaps, keeps product pages, matches each page to a catalogue card (ties, e.g. generic "Tata Neu" vs Plus/Infinity pages, are skipped, not guessed) |
| `fetcher.py` | Honest `PayWiseBot` user agent, robots.txt, 1s per-host delay; classifies every fetch: `ok`, `not_found`, `blocked`, `robots_disallowed`, `error`, `timeout` |
| `extractor.py` | Page text → Gemini (`SCRAPER_LLM_MODEL`, default `gemini-2.5-flash`) → proposals; **a proposal is kept only if its quote is word for word on the page and contains the rate** |
| `service.py` | Runs it all, records `ScraperRun` / `ScraperPageResult`, skips AI for pages whose text hasn't changed (`ScraperPageSnapshot`), feeds the approval queue |

**Rules of the road:**
- Don't try to get past bot protection (no disguised user agents, no proxies). A site that
  refuses us is shown to admins as "check by hand".
- No hardcoded or made-up benefits/campaigns: the old per-bank scrapers (with fallback data and
  invented "festive" campaigns) were removed.
- Admin → Scraper shows the latest run per bank and per page (status code, changed, proposed,
  rejected with the reason).

**Status (Jan 2027, from a home connection):** HDFC, ICICI, IDFC, RBL, HSBC, Federal readable via
sitemaps. Check by hand: SBI, Kotak, Amex (no usable sitemap), Axis (406), IndusInd (406),
AU (403), Bank of Baroda (captcha), Yes Bank (timeout). Railway's data-centre IPs may be
refused more often; the latest run in Admin → Scraper shows what production gets.

### Data Types Scraped

1. **Benefits** (`ScrapedBenefit`) - Brand-specific card benefits, with the page quote as description
2. **Campaigns** (`ScrapedCampaign`) - Time-bound offers (the approval flow exists; no source currently produces them)

### Approval Workflow

```
Scraper finds new benefit
        │
        ▼
Creates PendingEcosystemChange / PendingCampaign
        │
        ▼
Admin reviews in dashboard
        │
        ├── Approve → Creates/updates actual record
        │
        └── Reject → Discarded
```

### Duplicate Card Detection

The scraper includes logic to detect duplicate cards (e.g., "ICICI Coral" vs "ICICI Coral Credit Card"):

```python
# Normalization removes common suffixes
"ICICI Coral Credit Card" → "Coral"
"ICICI Coral" → "Coral"
# These are detected as duplicates
```

**Admin endpoints:**
- `GET /admin/cards/duplicates` - Find duplicate groups
- `POST /admin/cards/merge` - Merge duplicates
- `POST /admin/cards/auto-dedupe` - Auto-merge all duplicates

## Lounge Access

Tells each signed-in user which of their saved cards get them into airport lounges.
Full design (phases 1–5, data model, refresh policy): `docs/design/lounge-access.md`.
**Live:** Phase 1 (rules, evaluator, `/lounge` page, admin tab, MCP tool) and Phase 2
(airports + lounge directory: "which of my cards get me into *this* lounge").

**Files:**
- `backend/app/models/lounge.py` - `LoungeProgram` (how you get in: Mastercard/Visa
  programmes, LoungeKey, HDFC vouchers, ...) and `CardLoungeRule` (one *version* of a card's
  entitlement per scope: visits, period, spend condition, `effective_from/to`, source URL +
  verbatim quote, confidence, `needs_check`, `review_due`)
- `backend/app/services/lounge_service.py` - pure evaluator: rules + dates → `eligible` /
  `conditional` (spend-gated) / `unknown` / `not_offered`, with headline, how-to-use, warnings
- `backend/app/services/lounge_seed.py` - researched starter rules, inserted on startup if
  missing (`seed_key`, never overwrites admin edits); also fixes HDFC Diners cards' network
- `backend/app/api/lounge.py` - `GET /api/lounge/my-cards`; admin `/api/admin/lounge/*`
  (coverage, rules CRUD, supersede, verify, retire, preview)
- `backend/app/services/lounge_directory.py` - Phase 2 starter data: 15 airports
  (OurAirports coords), ~50 departure lounges, and which official list names each lounge
  (Mastercard India, Visa India, HDFC Diners, Axis Set A/B, SBI Set A), with the lounge's line
  from that list. `Airport` / `Lounge` / `LoungeAcceptance` models in `models/lounge.py`
- At a lounge a card is **confirmed** when its rule's `program` or `lounge_set` has a
  `LoungeAcceptance` row there, **not_confirmed** when it has lounge access but the lounge isn't
  on its list ("ask at the desk"), **unknown** when the card isn't checked
- MCP tools `get_lounge_access` (optional `airport`, `terminal`, `international`) and
  `find_airport` in `backend/app/mcp/server.py`; card view `app/mcp/ui/src/lounge-access.js`
  (`npm run build` in `app/mcp/ui`, commit `dist/`)
- Frontend: `pages/LoungeAccess.tsx` (`/lounge`, tile + at-airport banner on Home),
  `pages/AirportLounges.tsx` (`/lounge/airport/:iata`), `pages/admin/LoungeTab.tsx`
- Seed corrections to already-seeded rules go in `SEED_UPDATES` (applied only while no admin
  has reviewed the rule)
- **Airport visits** (`LoungeVisit`, Admin → Lounges → Airport visits,
  `pages/admin/LoungeVisits.tsx`): an admin records a card used at a lounge as let in free /
  refused / charged. The latest visit per card and lounge beats the official lists for every
  holder (free → `confirmed`, refused/charged → `not_confirmed`), shown as `last_visit`. A card
  whose rule says no access stays hidden (the form says to fix the rule). Admins can add a
  lounge missing from the directory; the startup seed never touches visits or added lounges

- **User reports** (`LoungeReport`, `services/lounge_reports.py`, `components/LoungeReports.tsx`,
  reviewed in Admin → Lounges → Airport visits): "Did your card work here?" on the airport page.
  The reporter's own answers use it at once; everyone else only after approval, which creates a
  `LoungeVisit` with no link to the reporter and the note as the admin edited it. Editing an
  approved report unshares it until re-approved; deleting it deletes the shared visit.
  10 reports/edits per user per day (`LoungeReportUsage`). API responses, including admin ones,
  never include who reported

**Rules of the road:**
- Rules are shared by every holder of a card; user input never changes them.
- When a bank changes a benefit, *supersede* the rule (keeps history, old version ends on the
  new one's start date). Use Edit only to fix mistakes. Overlapping rules for the same card,
  scope and dates are rejected (409).
- `unknown` is never shown as "no access". Unchecked cards say so.
- Every rule needs a source URL and a quote from it.

---

## API Endpoints

### Lounge Access

```
GET  /api/lounge/my-cards?travel_date=YYYY-MM-DD
GET  /api/lounge/airports/nearby?lat=&lng=   # not stored; at_airport within 3 km
GET  /api/lounge/airports/search?q=
GET  /api/lounge/airports/{iata}?side=domestic|international&terminal=&travel_date=
POST /api/lounge/reports                  # "Did your card work here?"
PUT|DELETE /api/lounge/reports/{id}        # own report only
GET  /api/admin/lounge/reports            # waiting for review, reporter not shown
POST /api/admin/lounge/reports/{id}/approve|reject
GET  /api/admin/lounge/coverage            # cards ranked by holders, rule state
GET|POST /api/admin/lounge/rules           # list / create
PUT  /api/admin/lounge/rules/{id}          # fix a mistake
POST /api/admin/lounge/rules/{id}/supersede  # bank changed it: new version
POST /api/admin/lounge/rules/{id}/verify
DELETE /api/admin/lounge/rules/{id}        # retire
GET  /api/admin/lounge/airports           # airports with their lounges (visit form)
POST /api/admin/lounge/lounges             # add a lounge missing from the directory
GET|POST /api/admin/lounge/visits          # list / record an airport visit
DELETE /api/admin/lounge/visits/{id}
```

### Restaurant Offers

```
POST /api/restaurant-offers
GET  /api/restaurant-offers/stream  # SSE streaming
GET  /api/restaurant-offers/test    # Debug endpoint
```

### Admin

```
# Active users (signed in or used the Claude connector; emails masked on the server)
GET  /admin/users/active?days=30          # days=0 = all users

# Scraper
POST /admin/scraper/run
GET  /admin/scraper/status

# Pending Changes
GET  /admin/pending
POST /admin/pending/{id}/approve
POST /admin/pending/{id}/reject

# Pending Campaigns
GET  /admin/pending-campaigns
POST /admin/pending-campaigns/{id}/approve

# Duplicate Cards
GET  /admin/cards/duplicates
POST /admin/cards/merge
POST /admin/cards/auto-dedupe
```

---

## Environment Variables

### Backend (.env)

```bash
# Database
DATABASE_URL=postgresql://user:pass@localhost/dbname

# Auth
JWT_SECRET_KEY=xxx
GOOGLE_CLIENT_ID=xxx
GOOGLE_CLIENT_SECRET=xxx

# LLM Search
LLM_SEARCH_PROVIDER=perplexity
PERPLEXITY_API_KEY=pplx-xxx
TAVILY_API_KEY=tvly-xxx
GEMINI_API_KEY=xxx

# Optional
REDIS_URL=redis://localhost:6379
```

### Frontend (.env)

```bash
VITE_API_URL=http://localhost:8000
VITE_GOOGLE_CLIENT_ID=xxx
```

---

## Running Locally

### Backend

```bash
cd backend
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

### Frontend

```bash
cd frontend
npm install
npm run dev
```

---

## Deployment

Deployed on Railway:
- Backend: Python FastAPI service
- Frontend: Static site (Vite build)
- Database: PostgreSQL

---

## Future Improvements

1. **Pre-scrape dine-out offers** - Periodically read all platforms' pages and store offers in the database for faster queries
2. **More platforms** - Add Zomato, Magicpin, etc.
3. **More banks** - Add Axis, Kotak, IDFC scrapers
4. **Push notifications** - Alert users when new offers match their cards
