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
│   │       ├── llm_search/    # LLM-powered offer search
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

### Architecture Decision: Hybrid Approach (LLM + Direct Scraping)

> **Current Strategy (as of March 2026):**
> - Use **LLM-powered web search** (Perplexity/Tavily) for Swiggy Dineout and EazyDiner
> - Use **direct HTML scraping** for District.in
>
> **Rationale:** District.in pages are poorly indexed by search engines. When querying LLM search providers about District offers, they return no results even when offers clearly exist on the District website. Direct scraping ensures reliable offer retrieval.

#### Decision Matrix

| Platform | Indexing Quality | Method Used | Reliability |
|----------|------------------|-------------|-------------|
| Swiggy Dineout | ✅ Well-indexed | LLM Search | High - search engines have current data |
| EazyDiner | ✅ Well-indexed | LLM Search | High - search engines have current data |
| District | ❌ Poorly indexed | Direct Scraping | High - fetches directly from source |

#### Future Considerations

When District.in becomes better indexed by search engines (or provides a public API), we can:
1. Switch to LLM search for consistency
2. Keep direct scraping as a fallback
3. Use direct scraping for validation/accuracy checks

For now, the hybrid approach ensures we capture offers from all platforms reliably.

### Data Flow

```
User searches "Wok in the Clouds, Delhi"
            │
            ▼
┌─────────────────────────────────────────────────────────┐
│                   LLM Search Service                     │
│  (backend/app/services/llm_search/)                     │
├─────────────────────────────────────────────────────────┤
│                                                          │
│  ┌─────────────────┐  ┌─────────────────┐               │
│  │ Swiggy/EazyDiner│  │    District     │               │
│  │   (LLM Search)  │  │ (Direct Scrape) │               │
│  └────────┬────────┘  └────────┬────────┘               │
│           │                     │                        │
│           ▼                     ▼                        │
│  ┌─────────────────┐  ┌─────────────────┐               │
│  │ Perplexity API  │  │ district_scraper│               │
│  │   or Tavily +   │  │   .py           │               │
│  │   Gemini        │  │ (HTML parsing)  │               │
│  └────────┬────────┘  └────────┬────────┘               │
│           │                     │                        │
│           └──────────┬──────────┘                        │
│                      ▼                                   │
│              Combined Offers                             │
└─────────────────────────────────────────────────────────┘
            │
            ▼
    SSE Stream to Frontend
```

### Why Different Approaches?

| Platform | Method | Reason |
|----------|--------|--------|
| **Swiggy Dineout** | LLM Search (Perplexity/Tavily) | Well-indexed by search engines, LLM can find offers |
| **EazyDiner** | LLM Search (Perplexity/Tavily) | Well-indexed by search engines, LLM can find offers |
| **District** | Direct HTML Scraping | Poorly indexed by search engines, LLM search returns nothing |

### District Scraper Details

**Location:** `backend/app/services/llm_search/district_scraper.py`

**Why Direct Scraping for District?**

District.in is a dining app that isn't well-crawled by search engines. When we query Perplexity or Tavily for "District offers for [restaurant]", they return nothing—even when the restaurant clearly has offers on District's website. This is likely because:
- District uses client-side rendering (JavaScript)
- Pages are behind app/login walls for some content
- Search engine crawlers don't prioritize this domain

**Integration with LLM Providers:**

Both `perplexity.py` and `tavily.py` automatically invoke the District scraper:

```python
# In perplexity.py and tavily.py:
if platforms is None or Platform.DISTRICT in platforms:
    district_offers = await self._get_district_offers(restaurant_name, city)
    offers.extend(district_offers)
```

This means:
- If user selects "All Platforms" → LLM search + District scraper run in parallel
- If user selects only "District" → Only District scraper runs (no LLM call)
- If user selects "Swiggy + EazyDiner" → Only LLM search runs (no scraper)

**How it works:**
1. Maps city names to District's city codes (e.g., "Delhi" → "ncr")
2. Finds the restaurant slug in a sitemap index (`district_index.py`): District's
   restaurant sitemaps (`cdn.district.in/sitemap/sitemap-dining.xml`, ~450k URLs) are
   loaded into memory on first use and refreshed daily. Slugs can't be guessed from the
   name ("Social CP" → `connaught-place-social-connaught-place-new-delhi`), so the query
   is matched by token, with aliases like cp → connaught place. The old listing-page
   search and slug guessing still run as a fallback when the index finds no match.
3. Fetches HTML directly from district.in
4. Parses offers using BeautifulSoup:
   - Flat discounts (e.g., "25% OFF", "₹400 OFF")
   - Bank-specific offers (HDFC, ICICI, etc.)
   - Conditions (min spend, valid days)

**URL Pattern:**
```
https://www.district.in/dining/ncr/wok-in-the-clouds-khan-market-new-delhi
                              ▲                    ▲
                           city code          restaurant slug
```

**Supported Cities:**
| User Input | District Code |
|------------|---------------|
| Delhi, New Delhi, Gurgaon, Noida | ncr |
| Mumbai | mumbai |
| Bangalore, Bengaluru | bangalore |
| Hyderabad | hyderabad |
| Chennai | chennai |
| Pune | pune |
| Kolkata | kolkata |

### LLM Search Providers

**Location:** `backend/app/services/llm_search/`

**Providers:**
1. **Perplexity** (`perplexity.py`) - Uses Sonar model with built-in web search
2. **Tavily** (`tavily.py`) - Search API + Gemini for extraction

**Configuration:** Set in `.env`:
```
LLM_SEARCH_PROVIDER=perplexity  # or "tavily"
PERPLEXITY_API_KEY=pplx-xxx
TAVILY_API_KEY=tvly-xxx
GEMINI_API_KEY=xxx  # Required for Tavily
```

### Parallel vs Single Search Mode

Users can toggle between:
- **Thorough (Parallel)** - Makes separate LLM calls for each platform, merges results
- **Quick (Single)** - Single LLM call asking about all platforms at once

Parallel mode is more reliable but slower/costlier.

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

1. **Pre-scrape dine-out offers** - Instead of real-time LLM search, periodically scrape all platforms and store in database for faster queries
2. **More platforms** - Add Zomato, Magicpin, etc.
3. **More banks** - Add Axis, Kotak, IDFC scrapers
4. **Push notifications** - Alert users when new offers match their cards
