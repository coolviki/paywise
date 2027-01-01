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

Scrapes credit card benefits from bank websites and creates pending changes for admin approval.

**Location:** `backend/app/services/scraper/`

### Supported Banks

| Bank | Scraper | Cards Tracked |
|------|---------|---------------|
| HDFC | `hdfc.py` | Infinia, Regalia, Diners Club, Tata Neu, Swiggy, etc. |
| ICICI | `icici.py` | Amazon Pay, Emeralde, Sapphiro, Coral, etc. |
| SBI | `sbi.py` | SimplyCLICK, Ola Money, BPCL, IRCTC, etc. |

### Data Types Scraped

1. **Benefits** (`ScrapedBenefit`) - Permanent card benefits at specific brands
2. **Campaigns** (`ScrapedCampaign`) - Time-bound promotional offers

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

---

## API Endpoints

### Restaurant Offers

```
POST /api/restaurant-offers
GET  /api/restaurant-offers/stream  # SSE streaming
GET  /api/restaurant-offers/test    # Debug endpoint
```

### Admin

```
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
