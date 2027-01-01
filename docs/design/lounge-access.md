# Lounge Access Module — Design

**Status:** Phases 1–2 implemented (Jan 2027) · **Date:** 1 January 2027 · **Scope:** PayWise backend, web app, MCP connector · **Mockups:** https://claude.ai/artifact/AE8o6tvBe8nnCvzMzdMMi7

For any logged-in user, tell them which of their saved cards get them into an airport
(or railway) lounge for free, right now and for a given trip — how many visits are
left, what they must spend to unlock access, and how to use it at the lounge.

---

## 1. What the research says (and why it drives the design)

Lounge access in India stopped being a static card feature in 2024–26. Every design
decision below answers one of these facts:

| # | Finding (as of Jan 2027) | Evidence | Design consequence |
|---|---|---|---|
| F1 | **Access is spend-gated with a one-period lag.** Spend in one quarter unlocks the next. ICICI: ₹75,000 per quarter. HDFC Diners Privilege: ₹60,000 in the previous calendar quarter, from 1 Jul 2026. Axis: ₹50,000 in the last 3 calendar months. | ICICI changes page, HDFC Diners Privilege page, Axis reports | A rule is a *condition over a spend window*, not a yes/no flag. The answer depends on the date and on user spend we usually don't know. |
| F2 | **Spend windows don't all follow calendar quarters.** ICICI counts 26 Jun–25 Sep for Oct–Dec access. | ICICI upcoming-changes page | The period model needs an anchor and offset, not just "quarter". |
| F3 | **Benefits are removed or changed often, with dated notices.** Flipkart Axis lost lounge access on 20 Jun 2025; Airtel Axis on 12 Apr 2026. SBI cut visits from 10 Jan 2026. HDFC moved to vouchers on 10 Jun 2025, then changed Diners Privilege on 1 Jul 2026. Axis drops Priority Pass for domestic lounges on 28 Aug 2026. | Airtel Axis T&C (Mar 2026), SBI notices, Business Standard | Rules must be versioned, with `effective_from` and `effective_to`. We must warn about *upcoming* changes. |
| F4 | **The banks' own documents are stale and contradict each other.** The Axis lounge-programme PDF (Aug 2024) still lists Flipkart and Airtel Axis. HSBC's LoungeKey T&C says "applicable till 31 December 2023" and mentions "2 complimentary visits", while the product page says "unlimited". | PDFs read directly | There's no single source of truth. Each rule needs its own source, quoted evidence, a verification date and a confidence level. Conflicts are flagged, never silently resolved. |
| F5 | **Third-party sites disagree on almost every card.** Tata Neu Plus visits, the Swiggy HDFC "4 lounges" claim, Amex MRCC lounge access. | Search results | Blogs and LLM search are *signals*, never a rule source. |
| F6 | **The lounge network has fragmented.** DreamFolks stopped domestic access on 16 Sep 2025. Banks moved to direct contracts, Adani LoungeOne, Encalm, Travel Club, and Elite Assist (IDFC). Priority Pass no longer works for domestic lounges on HDFC or Axis. RuPay Platinum debit lost access on 1 Apr 2026. | Business Standard, IDFC news, Axis T&C | "Programme" is its own entity, separate from the card. Which lounges accept which programme is separate data again. |
| F7 | **How you get in differs by card.** Swiping the card (₹2 check on Visa and RuPay, ₹25 hold on Mastercard), an HDFC voucher claimed in advance, a Priority Pass or LoungeKey membership, or bank-specific lounge "sets". | HDFC, HSBC, SBI, Axis terms | Every verdict must include *how to use it*. Voucher cards have to be claimed *before* the trip. |
| F8 | **Card variants matter.** IndianOil Axis has no lounge access, but IndianOil Axis *Premium* does. Tata Neu Plus and Infinity differ. RuPay and Visa variants differ. | Axis programme PDF | Matching must be exact to the variant, and we may need to ask the user which variant they hold. |
| F9 | **Some issuers block automated fetching.** All of HDFC's pages returned 403 to our fetcher. Axis pages are over 220 KB of menus. PDFs are often compressed. | Fetch attempts | Scraping can't be the backbone. It can detect changes where it works, with a manual fallback everywhere else. |
| F10 | **We can't see user spend.** There's no bank API. Account Aggregator credit-card data isn't confirmed to be available. | Sahamati / DFS pages | Spend is *user-declared*, or the answer is conditional ("free if you spent ₹X by D"). |

> **Data-quality bug found while researching:** PayWise stores *HDFC Diners Club
> Privilege* with `card_network = "rupay"`, but it's a Diners Club card. The network
> decides which lounge programme applies, so catalogue networks need an audit (Phase 1).

---

## 2. Principles

1. **Rules are data, not code.** They are versioned, dated and sourced. Admins edit them, and users never see a change nobody reviewed.
2. **Unknown is not the same as No.** A verdict has several states (eligible, conditional, locked, exhausted, not offered, unknown), each with a confidence level. We never say "no lounge access" when we mean "we're not sure".
3. **Every claim carries its evidence.** That means a source URL, a *verbatim* excerpt, when it was fetched and when someone verified it. The UI shows "Verified 12 Dec 2026 from hdfc.bank.in".
4. **Deterministic evaluation.** A pure function of (rules, user state, date, trip). There's no LLM at answer time, so results are reproducible and testable.
5. **The LLM helps extract; humans approve.** The LLM turns a changed bank page into a *proposed* rule diff. It lands in the existing pending-approval workflow, like scraped benefits do today.
6. **Fail safe.** If data is stale, a source is blocked, or a change is pending review, the answer says so. It never asserts access it can't support.
7. **Per user, built on what exists.** The module starts from the logged-in user's `payment_methods → cards`, the same way `list_my_cards`, `recommend_card` and dine-out offers work.

---

## 3. Domain model

```
LoungeProgram ──< CardLoungeRule >── Card ──< PaymentMethod >── User
      │                 │                           │
      └──< LoungeSetMembership >── Lounge           └──< UserLoungeState
                        (Phase 4)                    (variant, spend, visits)
                              RuleSource ──< SourceSnapshot (change detection)
                              PendingLoungeRuleChange (admin approval)
```

### 3.1 `lounge_programs`
The mechanism that gets you in, independent of any card.

| column | example |
|---|---|
| `code` | `priority_pass`, `loungekey`, `mastercard_in_domestic`, `visa_in_domestic`, `rupay_domestic`, `diners_club_intl`, `hdfc_voucher`, `amex_lounges`, `bank_direct` (Axis/SBI sets), `railway_irctc` |
| `scope` | `domestic_airport` · `international_airport` · `railway` |
| `access_method` | `card_swipe` · `voucher_prebooked` · `membership_card` · `app_qr` |
| `how_to_use` | Steps shown to the user, e.g. "Show card + boarding pass; ₹2 validation charge" |
| `validation_charge` | `{"amount": 2, "currency": "INR", "refunded": false}` / Mastercard ₹25 hold |
| `lounge_finder_url` | e.g. `loungekey.com/en/hsbcpremierindia/our-lounges` |

### 3.2 `card_lounge_rules` (versioned; the core table)
One row per (card, programme, scope) per version. A new version never overwrites an
old one. The old row gets an `effective_to` date.

| column | type | notes |
|---|---|---|
| `card_id` | FK | exact variant (see 3.5) |
| `program_id` | FK | |
| `scope` | enum | domestic / international / railway |
| `visits` | int, NULL = unlimited | `0` = benefit explicitly removed (we know it's gone) |
| `period` | enum | `month`, `quarter`, `year`, `card_year`, `lifetime` |
| `period_anchor` | jsonb | `{"type":"calendar"}` or `{"type":"offset","start_day":26}` (ICICI), `{"type":"card_anniversary"}` |
| `spend_condition` | jsonb, NULL = none | `{"amount":60000,"window":"previous_period","excludes":["rent","fuel","wallet","emi"]}` or `{"window":"rolling_months","months":3}` |
| `unlock_model` | enum | `none` · `spend_gated` (lagged) · `milestone_voucher` (vouchers issued after spend) |
| `guest_visits` | int / NULL | and `guest_scope` (e.g. HSBC: 8 international guest visits, primary card only) |
| `addon_eligible` | bool | |
| `lounge_set` | text / NULL | bank-specific lounge list, e.g. `axis_set_b`, `sbi_set_a` |
| `effective_from`, `effective_to` | date | a future `effective_from` means an **upcoming change** |
| `status` | enum | `active`, `superseded`, `retired` |
| `confidence` | enum | `official_verified` · `official_unverified` · `official_conflicting` · `secondary_only` |
| `source_url`, `source_excerpt` | text | the excerpt must be **verbatim** from the source |
| `source_fetched_at`, `verified_at`, `verified_by` | | |
| `review_due` | date | default `verified_at + 90 days`, or the next quarter boundary if sooner |
| `notes` | text | conflicts and caveats, shown to admins |

### 3.3 `user_lounge_state` (per payment method, per period)
Only what the user tells us. None of it is required: without it, verdicts come back conditional.

| column | notes |
|---|---|
| `payment_method_id` | |
| `variant_confirmed_card_id` | when the catalogue card is ambiguous (Tata Neu → Plus or Infinity) |
| `network_override` | the user's card is the RuPay variant while the catalogue says Visa |
| `period_key` | e.g. `2027Q1`, or `ICICI:2026-12-26..2027-03-25` |
| `declared_spend` | ₹ so far in that window, plus `source` (`user`, `statement`, future `aa`) and `as_of` |
| `visits_used` | logged by the user, or counted when they claim a voucher |
| `has_membership` | e.g. has activated the Priority Pass / LoungeKey / HDFC voucher |

### 3.4 Sources, snapshots and pending changes
- `rule_sources`: the official URLs we watch per bank. That's the product page, the MITC/T&C PDF, the bank's lounge-programme PDF, and its customer-notices or "upcoming changes" page (e.g. `sbicard.com/en/customer-notices.page`, ICICI `upcoming-changes-features-and-charges`). Each has a `fetch_status` of `ok`, `blocked`, `unparseable` or `moved`.
- `source_snapshots`: `(source_id, fetched_at, content_hash, normalized_text, http_status)`.
- `pending_lounge_rule_changes`: the proposed new rule version plus a diff against the current one. It includes the evidence excerpts with character offsets into the snapshot, and the reviewer's decision. This mirrors `PendingEcosystemChange`, so the admin UI pattern is reused.

### 3.5 Card catalogue fixes this module needs
- **Variants are separate `Card` rows** (Tata Neu *Plus* vs *Infinity*, IndianOil Axis vs *Premium*). If a user's saved card is ambiguous, the verdict is `unknown: which variant do you have?` with a one-tap fix.
- **Audit `card_network`** (the Diners Privilege bug above). Lounge programmes follow the network.
- Reuse the existing duplicate-card detection so rules attach to the canonical card.

---

## 4. The evaluator

A pure function, fully unit-tested:

```python
evaluate(card, rules, user_state, on_date, trip) -> LoungeVerdict
# trip = {airport: "BLR", terminal: "T1", kind: "domestic" | "international", date}
```

**Steps**
1. **Pick the rule versions in force** on `trip.date`, using `effective_from ≤ date < effective_to`. Also collect any version that starts between today and the trip date (an *upcoming change*).
2. **Work out the access period** that contains the trip date, using `period` and `period_anchor`, and, for spend-gated rules, the **qualifying spend window** before it.
3. **Check the spend condition:**
   - no condition → unlocked;
   - declared spend ≥ the threshold → unlocked;
   - the window is still open (the trip is in a future period) → `conditional`, with "spend ₹X more by D" based on what the user has declared;
   - the window has closed and spend is short → `locked`, giving the next possible unlock date;
   - spend unknown → `conditional`, with "free if you spent ₹60,000 between 1 Oct and 31 Dec 2026".
4. **Check the quota.** Remaining visits = `visits − visits_used`. If none are left → `exhausted`, with the paid fee if known.
5. **Check the lounge set** (Phase 4). Is there a participating lounge at that airport and terminal for this programme or set?
6. **Build the verdict.**

```python
LoungeVerdict(
  card, status,            # eligible | conditional | locked | exhausted | not_offered | unknown
  scope, program, visits_remaining, period=(start, end),
  unlock={"needed": 60000, "declared": 48000, "by": "2027-03-31"},
  how_to_use=[...], guest=..., lounges_here=[...],
  confidence, verified_at, source_url,
  warnings=["Rule changes on 2027-04-01: ...", "Not re-verified in 120 days", "HDFC site blocks checks; verified manually"],
)
```

**Ranking cards for a trip** (used by MCP and the trip view):
1. `eligible` + high confidence + a lounge at that terminal;
2. among eligible cards, **save scarce visits**. Prefer unlimited cards, or visits that expire at the end of this period, over cards with few visits that carry over;
3. voucher cards need claiming ahead of time, so they drop in the ranking when the trip is less than about 24 hours away;
4. `conditional` cards, then `unknown`, each with its reason. `not_offered` is listed last, collapsed.

**Edge cases to test (table-driven):** quarter boundaries; ICICI's 26–25 windows;
a trip that crosses an `effective_from` date; the benefit removed mid-quarter with
visits already unlocked; unlimited vs 0; add-on cards; an international trip from an Indian
international terminal (HDFC/Axis Priority Pass still works there); leap years; the
card-anniversary period.

---

## 5. Keeping the data right

This is where the module either stays trustworthy or rots. There are three tiers, and
**only Tier 1 writes rules.**

### Tier 1 — curated rules (the source of truth)
- An admin adds or edits a rule version in the admin dashboard. **The source URL and a verbatim excerpt are required fields.** The form also captures effective dates and confidence.
- Seed order: first **every card at least one user holds** (`SELECT DISTINCT card_id FROM payment_methods`), then the top cards per bank.
- Cards with **no lounge access** get an explicit `visits = 0` rule with its evidence. "Axis removed it on 12 Apr 2026" is a fact worth showing the user, and it's different from "we have no data".

### Tier 2 — change detection on official sources (automated, proposes only)
```
scheduled per source type (see §9 for the cadence)
  for each rule_source:
    fetch (polite UA, robots.txt respected, no bot-protection evasion)
    → 403/challenge: mark `blocked`, move its rules to manual-review cadence
    → extract text (HTML → main content; PDF via pypdf), normalise, hash
    → unchanged: touch `last_checked_at`
    → changed: diff against the last snapshot; if the diff mentions lounge/airport/visit/spend words:
         LLM extraction (Claude, structured output) → proposed rule versions + evidence spans
         validate: every evidence excerpt must be an exact substring of the snapshot
                   (reject and alert otherwise — this is the guard against made-up rules)
         create PendingLoungeRuleChange for admin review
```
- **Notice pages matter most.** Issuers post "revision of terms… effective DD-MMM-YYYY" notices weeks in advance (SBI customer notices, ICICI upcoming changes, Axis revision PDFs). Catching these lets us warn users *before* a change.
- **Date the documents themselves.** Prefer the newest dated document. Conflicting official sources (e.g. the Axis programme PDF vs the Airtel revision) mark the rule `official_conflicting` and open a review, rather than choosing one.

### Tier 3 — market signals (never rule sources)
- A monthly LLM web search, as part of the refresh run (Perplexity/Tavily, as the dine-out fallback already does) for "<bank> credit card lounge access change". It only opens **"needs review" flags** on matching cards, with links.
- Optional: user reports ("I was denied at BLR T1") open a flag. Several reports on the same card escalate it.

### Freshness and monitoring
- Every rule has a `review_due` date. An admin dashboard lists overdue rules, blocked sources, pending changes older than 7 days, and flagged cards.
- User-facing: a rule older than its `review_due` adds a warning to the verdict and lowers its confidence. It still answers.
- Alert if a source has been `blocked` or `unparseable` for more than 14 days.

---

## 6. Interfaces

### REST (web app)
| endpoint | purpose |
|---|---|
| `GET /api/lounge/my-cards?date=&airport=&terminal=&kind=` | verdicts for the logged-in user's cards, ranked |
| `GET /api/lounge/cards/{payment_method_id}` | detail: rule history, upcoming changes, how to use |
| `PUT /api/lounge/cards/{payment_method_id}/state` | variant, network override, declared spend, membership flags |
| `POST /api/lounge/cards/{payment_method_id}/visits` | log a visit (decrements remaining) |
| `POST /api/lounge/reports` | "I was denied / rules changed" feedback |
| `admin: /admin/lounge/rules, /admin/lounge/pending, /admin/lounge/sources` | curation, approval, source health |

### MCP tool (read-only, alongside `recommend_card` / `get_restaurant_offers`)
```python
get_lounge_access(airport: str | None = None, terminal: str | None = None,
                  travel_date: str | None = None, international: bool = False) -> dict
```
Added to the server instructions: *"For airport lounge questions call get_lounge_access.
Lead with the best eligible card and how to use it. Always state conditions (spend
needed, vouchers to claim in advance) and the `verified_at` date. Treat `unknown` as
unknown, never as no. Tell the user to confirm with the bank for anything
`official_conflicting` or stale."* An MCP Apps card view (like the dine-out card) can show the same result.

### Web UI
A **Lounge access** page with one tile per card. Each tile shows a status chip
(Free now / Spend ₹12k more / Locked until Apr / Not offered / Check variant), visits
left this period, a spend progress bar toward unlock, "how to use", and a
"verified on" date. It also has an optional trip bar (airport and date) that re-ranks
the tiles.

### Notifications (later)
- "Spend ₹12,000 more on Diners Privilege by 31 Mar to unlock 3 lounge vouchers next quarter."
- "Your Tata Neu card's lounge rule changes on 1 Apr. Here's what's different."
- "Claim your HDFC lounge voucher before your flight tomorrow."

---

## 7. Worked example: the current user's 11 cards (research snapshot, Jan 2027)

| Card (as saved) | Verdict | Rule / reason | Confidence |
|---|---|---|---|
| HSBC Premier (Mastercard) | ✅ **Eligible** | Unlimited domestic (Mastercard India programme) + international via LoungeKey; 8 international guest visits, primary card only; no spend condition on the product page | official, **conflicting**: the T&C PDF says "applicable till 31 December 2023" / "2 complimentary visits" |
| HDFC Diners Club Privilege | 🟡 **Conditional** | From 1 Jul 2026: 3 vouchers per quarter (2 domestic + 1 international) on ₹60,000 of eligible spend in the *previous calendar quarter*. Jan–Mar 2027 depends on Oct–Dec 2026 spend. Voucher has to be claimed in advance | official (from search excerpt; HDFC blocks fetching, so this needs manual verification). Catalogue network wrong (`rupay`) |
| Tata Neu HDFC (Visa) | ❓ **Unknown: which variant?** | Infinity: 2 domestic vouchers per quarter on ₹50,000 quarterly spend (voucher system since 10 Jun 2025). Plus: fewer visits, and sources conflict. International via Priority Pass (Infinity, Visa) | secondary + conflicting |
| Swiggy HDFC | ❓ Unknown → likely none | Only a comparison site claims "4 domestic"; not confirmed officially | secondary_only |
| Amex Membership Rewards | ❓ Unknown | The product page appears to list no lounge benefit; one search excerpt says it does. Amex India's lounge page has moved | official_conflicting |
| Airtel Axis | ⛔ Not offered | "4 complimentary domestic lounge access will be discontinued", effective 12 Apr 2026 (Axis T&C) | official_verified |
| Flipkart Axis | ⛔ Not offered | Discontinued 20 Jun 2025 (Axis revised T&C); the Aug 2024 Axis programme PDF still lists it | official (stale document superseded) |
| Axis IndianOil | ⛔ Not offered | Only "Indian Oil Axis Bank **Premium**" is in the Axis programme | official (variant trap) |
| SimplyCLICK SBI | ⛔ Not offered | Not in SBI Set A or B (w.e.f. 10 Jan 2026) | official |
| Ola Money SBI | ⛔ Not offered | Not in SBI sets; issuance discontinued 8 Dec 2025 | official |
| Amazon Pay ICICI | ⛔ Not offered | No lounge clause in the T&C (updated 12 Oct 2026); 2025 one-off spend promos expired | official |

**Answer today:** one card is free with no conditions (HSBC Premier). One is free if last
quarter's spend qualified (Diners Privilege). Three need a variant or a manual check. Six
have no lounge access. That mix is exactly why the verdict needs several states.

---

## 8. Built for every user, not one

Nothing in the module is specific to one person. It splits cleanly into **shared catalogue
data** and **per-user state**:

| Layer | Shared by all users | Per user |
|---|---|---|
| Cards | `cards` (one row per variant) | `payment_methods` (which cards they saved) |
| Rules | `card_lounge_rules`, `lounge_programs` | — |
| Lounges | `airports`, `terminals`, `lounges`, `lounge_acceptance` | — |
| State | — | `user_lounge_state`: variant pick, network override, declared spend, visits used |
| Feedback | aggregated denial reports per (lounge, card) | the report they filed |

- **One fix helps everyone.** When an admin approves "Airtel Axis: lounge access removed",
  every user holding that card gets the new answer on their next request. Nothing is copied per user.
- **Verdicts are computed on request,** from `current_user → payment_methods → cards → rules`,
  the same path `list_my_cards`, `recommend_card` and `get_restaurant_offers` use today. The
  rule set is small (about 1,000 rows), so it's cached in memory and refreshed when a change
  is approved. Each request is a few milliseconds of pure computation.
- **Coverage is driven by what people hold.** The admin coverage view ranks cards by how many
  users hold them (`COUNT(DISTINCT user_id)` over `payment_methods`) and shows cards with no rule yet.
  A card a new user adds that has no rule shows **"Unknown: we haven't checked this card yet"**,
  never "no access", and goes into the admin coverage queue automatically.
- **User input never changes shared rules.** A user's "I was turned away" report only adds to
  an aggregate. If several different users report the same lounge and card within 30 days, the
  verdict's confidence drops and an admin review opens (see §9).
- **Privacy.** Spend and visit counts belong to the user, and location is used once and never
  stored (§10). Admin views only show aggregate counts.

## 9. Refresh cadence and approval

### How often: one monthly refresh
**Decision:** every source is refreshed **once a month**, in a single scheduled run. The run
goes in the **last week of each month** (e.g. the 24th) so that it picks up changes banks have
announced for the 1st of the next month, which is when most changes (especially quarterly
ones) take effect.

| What the monthly run covers | How |
|---|---|
| Bank notice / "upcoming changes" pages, card product pages, MITC/T&C PDFs | Fetch, hash, diff; the LLM runs only on changed text |
| Bank and network lounge lists (Axis Set A/B, SBI Set A/B, HDFC lounge list, LoungeKey/Priority Pass finders) | Fetch, diff per lounge |
| Airports and terminals (OurAirports open data) | Reload |
| Blocked sources (HDFC) and rules past `review_due` | Listed in the same run for a manual check |
| News and market signals (LLM web search) | Opens review flags only |

**What keeps a monthly cadence safe between runs:**
- **Dated rules switch by themselves.** A change caught in advance is stored with its
  `effective_from`, so it takes effect on the right day without another run.
- **Users can trigger a review.** Turned-away reports (below) flag a card or lounge straight away,
  without waiting for the next run.
- **Admins can re-run one source** from the source-health screen, e.g. after a news story.
- **Verdicts show their age.** Each verdict says when it was last verified.

*Trade-off accepted:* a change that is announced and takes effect within the same month
(rare, but Flipkart Axis and Airtel Axis gave about 2–6 weeks' notice) may show the old rule for
up to a month. User reports and the "verified on" date cover that gap. If it becomes a problem,
the easiest step up is a second run mid-quarter.

### Does an admin approve every run? No. Only real changes, and only risky ones
Most runs change nothing. Approval work scales with *changes*, not with runs:

| What a run finds | What happens | Admin needed? |
|---|---|---|
| Source text unchanged | Update `last_checked_at` on its rules | No |
| Changed text, nothing lounge-related in the diff | Keep the snapshot, no proposal | No |
| A rule version reaching its `effective_to` / `effective_from` | Switches automatically, as already approved | No |
| **Card rule change** (visits, spend condition, removal, new programme) | Pending change with verified quotes | **Yes, always.** It changes answers for every holder |
| **Lounge removed** from an official list | Applied automatically and marked "removed pending review" | Review later (failing safe: we stop sending people there) |
| **Lounge added, renamed or moved terminal** | Applied automatically if **two** sources agree (e.g. the bank list and the network finder), otherwise queued | Only when sources disagree |
| Several users report being turned away at the same lounge with the same card (any time, not just during a run) | Confidence drops to "reported issues", review opens | Yes |

Reviews are **batched per source diff**: one click can approve "Axis Set B list: 3 lounges
added, 1 removed" instead of 4 reviews. Target: card rule changes reviewed within 3 days,
lounge changes within 7. The admin dashboard tracks both, along with overdue `review_due` rules.

## 10. Airport section: lounges near me

The airport flow starts from a place, not a card: *"I'm at DEL T3. Which lounge, and which
card?"* It needs a **lounge directory**, which moves forward to Phase 2.

### Data model
| table | columns (key ones) | source |
|---|---|---|
| `airports` | `iata`, `name`, `city`, `lat`, `lng`, `country` | OurAirports open dataset (monthly) |
| `terminals` | `airport_id`, `code` (T1/T2/T3), `kind` (domestic/international/mixed) | curated |
| `lounges` | `terminal_id`, `name`, `operator` (Encalm, Travel Club, Adani…), `side` (domestic/international), `airside`, `location_note`, `status`, `effective_from/to` | bank and network lounge lists |
| `lounge_acceptance` | `lounge_id` × (`program_id` **or** bank `lounge_set`), `scope`, `effective_from/to`, `source_url`, `source_excerpt`, `confidence` | e.g. the Axis "Set A" PDF, SBI Set lists, HDFC lounge list, LoungeKey finder |

A card works at a lounge when its rule in force is **eligible** (from §4) **and** the lounge
accepts that rule's programme or lounge set on the travel date.

### Finding the airport
1. **"Near me"**: the browser or app asks for location once. The backend finds the nearest
   airports by distance (`airports` is small, so a simple distance query is enough) and returns
   the top 3 within 50 km. The location is not stored.
2. **Search**: the existing home search bar also matches airports ("DEL", "Delhi airport",
   "Kempegowda"), so typing an airport opens the airport screen.
3. **Automatic**: the home screen already asks for location for "Nearby places". When the nearest
   place is an airport, the home screen shows the **"You're at Delhi airport"** banner.

### API
| endpoint | purpose |
|---|---|
| `GET /api/lounge/airports/nearby?lat=&lng=` | nearest airports (not stored) |
| `GET /api/lounge/airports/search?q=` | airport search |
| `GET /api/lounge/airports/{iata}/lounges?terminal=&kind=&date=` | lounges at that airport, each with **the user's cards ranked** for that lounge |
| `GET /api/lounge/lounges/{id}` | one lounge: how to get in with each card, last verified, report button |

### As built (Phase 2, Jan 2027)
- Terminals are a column on `lounges` rather than their own table; the terminal picker is
  derived from the lounges at the airport.
- Starter data: 15 airports (DEL, BOM, BLR, HYD, MAA, CCU, AMD, PNQ, GOI, GOX, COK, JAI, LKO,
  GAU, IXC), 49 departure lounges, 134 listings from six official lists (Mastercard India via
  Utkarsh Bank, 29 Jan 2026; Visa India; HDFC Diners Club Privilege; Axis Set A / Set B; SBI
  Set A, w.e.f. 10 Jan 2026). Arrival-only lounges are left out. India only.
- Cards not on a lounge's list are shown as "not confirmed here" (user decision), below the
  confirmed ones; unchecked cards last.
- The Axis list says its programme ran until 31 Aug 2025 and HDFC's Diners list predates the
  July 2026 voucher switch; both are kept with that caveat in their notes.

## 11. How users get into the lounge flow

There's a **dedicated entry**, plus contextual ones. Lounges matter occasionally and at
specific moments, so the flow should find the user at those moments rather than rely on a
tile alone:

| Entry point | When it shows | Opens |
|---|---|---|
| **"Lounge access" tile** in Quick actions on the home screen | Always | My cards: lounge status (screen 1) |
| **Airport banner** on the home screen | Only when the nearest place is an airport | That airport's lounges (screen 2) |
| **Search** "DEL", "Bangalore airport" | When a query matches an airport | Airport screen |
| **Reminder card** on the home screen and push notification | The last 3 weeks of a quarter, if a card is within reach of its spend target | Card detail (screen 4) |
| **Voucher reminder** | Evening before a trip, if the best card needs a pre-claimed voucher (needs a trip date from the user) | Card detail, claim steps |
| **My cards → card → "Lounge access" row** | Always | Card detail |
| **Claude connector** | When the user asks about lounges | Chat answer + lounge card (§12) |

The mockups show these as screen 0 (home) and screens 1–4.

## 12. Claude connector (MCP)

Lounges become part of the existing PayWise MCP server, which is read-only, uses personal API
keys, and already has MCP Apps cards for dine-out offers and card ranking.

### Tools
```python
@paywise_mcp.tool(annotations=READ_ONLY, meta=_ui_meta(LOUNGE_UI))
def get_lounge_access(ctx, airport: str | None = None, terminal: str | None = None,
                      travel_date: str | None = None, international: bool = False) -> dict:
    """Which of the user's saved cards give free airport lounge access.
    Without an airport: every card's lounge status. With an airport (IATA or name):
    the lounges there and the user's cards ranked for each, with how to get in."""

@paywise_mcp.tool(annotations=READ_ONLY)
def find_airport(ctx, query: str) -> dict:
    """Resolve "Delhi", "Bangalore T1", "BOM" to an airport and its terminals."""
```
The response reuses the `LoungeVerdict` shape (§4): `status`, `visits_remaining`, `unlock`,
`how_to_use`, `confidence`, `verified_at` and `warnings`, plus `lounges[]` when an airport is given.

### Server instructions (added to the existing block)
> For airport lounge questions call `get_lounge_access` (use `find_airport` first if the airport
> is ambiguous). Lead with the best eligible card and how to get in. Always state conditions:
> spend needed, a voucher to claim *before* travelling, guest charges. Say when the rules were
> verified. `unknown` means unknown, never no. If a card's variant is unknown, ask the user which
> one they hold and tell them to set it in PayWise.

### MCP Apps card
A `lounge_access_view` resource, built the same way as `restaurant_offers_view`. It shows the
lounge, ranked cards with status chips, a "cards that don't work here" count, the verified date
and "Open in PayWise". Screen 6 in the mockups.

### Writes stay in the app for now
Setting a variant, declaring spend and logging a visit stay in the PayWise app, so the connector
remains read-only. A later `update_lounge_state` tool could do these from chat, behind MCP's
confirmation prompts.

## 13. Delivery plan

| Phase | Scope | Exit criteria |
|---|---|---|
| **1. MVP** (1–2 wks) | `lounge_programs`, `card_lounge_rules` (versioned, evidence required), admin CRUD + coverage view, evaluator, `GET /api/lounge/my-cards`, MCP `get_lounge_access` (no airport), "Lounge access" tile + screen 1. Seed every card users hold. Audit `card_network`. | The worked example (§7) matches; evaluator test suite green |
| **2. Airports + lounge directory** | `airports` (OurAirports), `terminals`, `lounges`, `lounge_acceptance` for the top 15 Indian airports; nearby/search APIs; airport banner + screens 2–3; MCP `find_airport` + airport mode + `lounge_access_view` card | "I'm at DEL T3" returns the lounges there with the user's cards ranked |
| **3. User state** | Variant pick, network override, declared spend, visit log, spend windows (incl. ICICI offsets), upcoming-change warnings, screen 4, quarter-end reminders | A conditional verdict becomes eligible or locked once spend is entered |
| **4. Change detection** | `rule_sources`, snapshots, the monthly refresh run (§9) + per-source re-run, LLM diff → pending changes with verified quotes, batched approvals, auto-apply rules for lounge changes, source-health dashboard (screen 5), user denial reports | A simulated T&C change produces a correct pending diff; a blocked source raises an alert; an unchanged run needs no admin |
| **5. Automatic spend** (optional) | Statement upload parsing; Account Aggregator if card issuers go live as data providers | Spend fills in without manual entry |

---

## 14. Risks and open questions

- **Accuracy liability:** being wrong at a lounge counter is worse than saying nothing. We mitigate with confidence levels, "verified on" dates and explicit conditions, and we never claim certainty we don't have. *Open:* should verdicts below `official_verified` always include "confirm with your bank"?
- **Spend visibility:** until statements or Account Aggregator data are available, spend-gated cards stay conditional unless the user enters spend. *Open:* is manual spend entry acceptable UX, or should we prompt quarterly?
- **Curation load:** about 15 banks × 10–30 cards each, changing quarterly. Tier 2 cuts the work to reviewing diffs, but someone has to own the review queue. *Open:* who? What's the review target (e.g. 7 days)?
- **Scraping ethics and ToS:** we respect robots.txt and never evade bot protection (HDFC). Blocked sources get checked manually instead.
- **Debit cards:** the same model works (HDFC debit has been voucher-only since 10 Jan 2026; RuPay Platinum debit lost access on 1 Apr 2026). *Open:* in scope for v1?
- **Add-on cards and guests:** modelled in the rule, but we don't know which family members hold add-ons. Out of scope for v1.
