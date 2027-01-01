"""Starter lounge data, inserted on startup if missing.

Rules come from the Jan 2027 research in docs/design/lounge-access.md. Each
seeded rule has a `seed_key`, so a restart never duplicates it and never
overwrites an admin's later edit. Cards are matched by exact catalogue name;
a card that isn't in the catalogue is skipped.
"""
import logging
from datetime import date, datetime

from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..models.card import Bank, Card, CardEcosystemBenefit
from ..models.lounge import Airport, CardLoungeRule, Lounge, LoungeAcceptance, LoungeProgram
from .lounge_directory import AIRPORTS, LOUNGES, SOURCES

logger = logging.getLogger(__name__)

RESEARCHED_ON = datetime(2027, 1, 1)
REVIEW_DUE = date(2027, 4, 1)

AXIS_PROGRAMME_PDF = ("https://www.axis.bank.in/docs/default-source/default-document-library/"
                      "credit-cards/axis-bank-airport-lounge-access-program.pdf")
SBI_LOUNGE_PAGE = "https://www.sbicard.com/en/personal/benefits/airport-lounge-access.page"
SBI_SETS_EXCERPT = ("Set A: Air India SBI Platinum, BPCL SBI OCTANE, Doctor's SBI, Landmark Rewards SELECT, "
                    "PhonePe SELECT, SBI Card PULSE, Apollo SELECT, Club Vistara SBI, Etihad Guest SBI, "
                    "Paytm SELECT, SBI Card MILES. Set B: the PRIME cards, Krisflyer, Titan, Tata SELECT cards "
                    "(w.e.f. 10 Jan'26).")

TATA_NEU_NOTE = ("Is yours Tata Neu Plus or Infinity? Their lounge rules differ. "
                 "If it's Infinity, switch it in My Cards to the Tata Neu Infinity card.")

INDIANOIL_NOTE = ("Only the IndianOil Axis Premium card is in Axis's lounge programme. "
                  "If your card says Premium, switch it in My Cards.")

# Cards the lounge rules need that weren't in the catalogue
CATALOGUE_CARDS = [
    {"bank_code": "axis", "bank_name": "Axis Bank", "name": "IndianOil Axis Bank Premium Credit Card",
     "card_type": "credit", "annual_fee": 1000, "reward_type": "miles",
     "terms_url": "https://www.axis.bank.in/cards/credit-card/indianoil-premium-credit-card"},
    {"bank_code": "hdfc", "bank_name": "HDFC Bank", "name": "Tata Neu Infinity HDFC Bank Credit Card",
     "card_type": "credit", "annual_fee": 1499, "reward_type": "points", "base_reward_rate": 1.5,
     "terms_url": "https://www.hdfc.bank.in/credit-cards/tata-neu-infinity-hdfc-bank-credit-card",
     # Keep the Tata brand rewards users had on the generic card, so switching doesn't lose them
     "copy_benefits_from": "Tata Neu HDFC Bank Credit Card"},
]

# Corrections to rules seeded by an earlier release. Applied only to rows no admin has
# touched (verified_by is empty); an admin's version always wins.
SEED_UPDATES = {
    "hdfc-diners-privilege-domestic-2026-07": {"lounge_set": "hdfc_diners_privilege"},
    "hdfc-diners-privilege-international-2026-07": {"lounge_set": "hdfc_diners_privilege"},
    "axis-indianoil-none": {"notes": INDIANOIL_NOTE},
    "tata-neu-hdfc-domestic-variant": {"notes": TATA_NEU_NOTE},
}

PROGRAMS = [
    {
        "code": "mastercard_in_domestic",
        "name": "Mastercard lounge programme (India)",
        "access_method": "card_swipe",
        "how_to_use": "Show your card and boarding pass at the lounge desk.\n"
                      "A ₹25 hold checks the card. You're not charged.",
    },
    {
        "code": "visa_in_domestic",
        "name": "Visa lounge programme (India)",
        "access_method": "card_swipe",
        "how_to_use": "Show your card and boarding pass at the lounge desk.\n"
                      "A ₹2 charge checks the card.",
    },
    {
        "code": "rupay_domestic",
        "name": "RuPay lounge programme",
        "access_method": "card_swipe",
        "how_to_use": "Show your card and boarding pass at the lounge desk.\n"
                      "A small charge checks the card.",
    },
    {
        "code": "loungekey",
        "name": "LoungeKey",
        "access_method": "card_swipe",
        "how_to_use": "Show your card and boarding pass at the lounge desk.\n"
                      "Guests beyond your free guest visits are charged to the card.",
        "lounge_finder_url": "https://www.loungekey.com/en/hsbcpremierindia/our-lounges",
    },
    {
        "code": "priority_pass",
        "name": "Priority Pass",
        "access_method": "membership_card",
        "how_to_use": "Show your Priority Pass (card or app) and boarding pass at the lounge desk.",
        "lounge_finder_url": "https://www.prioritypass.com/lounges",
    },
    {
        "code": "hdfc_voucher",
        "name": "HDFC lounge vouchers",
        "access_method": "voucher_prebooked",
        "how_to_use": "Claim a lounge voucher from HDFC before you travel. It can't be done at the lounge.\n"
                      "Show the voucher and your boarding pass at the lounge desk.",
    },
    {
        "code": "bank_direct",
        "name": "Bank's own lounge list",
        "access_method": "card_swipe",
        "how_to_use": "Show your card and boarding pass at a lounge on your bank's list.",
    },
]

# Catalogue names of HDFC's Diners Club cards, stored as "rupay" before lounge access existed
DINERS_CARDS = ["HDFC Diners Club Privilege", "HDFC Diners Club Black Metal Edition", "HDFC Diners ClubMiles"]

RULES = [
    # --- HSBC Premier: unlimited, no spend condition ---------------------------------------
    {
        "seed_key": "hsbc-premier-domestic-2027",
        "card": "HSBC Premier Credit Card", "program": "mastercard_in_domestic",
        "scope": "domestic_airport", "visits": None, "period": "year",
        "confidence": "official_conflicting",
        "source_url": "https://www.hsbc.bank.in/credit-cards/airport-lounge-access-credit-card/",
        "source_excerpt": "the HSBC Premier Credit Card comes with the Mastercard lounge access programme "
                          "within India. It also includes complimentary membership to the LoungeKey programme.",
        "notes": "HSBC's LoungeKey terms PDF still says \"applicable till 31 December 2023\"; "
                 "the product page says unlimited.",
    },
    {
        "seed_key": "hsbc-premier-international-2027",
        "card": "HSBC Premier Credit Card", "program": "loungekey",
        "scope": "international_airport", "visits": None, "period": "year",
        "guest_visits": 8, "guest_note": "8 free guest visits a year at international lounges, primary cardholder only",
        "confidence": "official_conflicting",
        "source_url": "https://www.hsbc.bank.in/credit-cards/products/premier/",
        "source_excerpt": "Enjoy unlimited domestic and international airport lounge access for cardholders, "
                          "plus 8 international guest visits",
        "notes": "HSBC's LoungeKey terms PDF still says \"applicable till 31 December 2023\"; "
                 "the product page says unlimited.",
    },
    # --- HDFC Diners Club Privilege: vouchers unlocked by last quarter's spend -------------
    {
        "seed_key": "hdfc-diners-privilege-domestic-2026-07",
        "card": "HDFC Diners Club Privilege", "program": "hdfc_voucher", "lounge_set": "hdfc_diners_privilege",
        "scope": "domestic_airport", "visits": 2, "period": "quarter",
        "spend_condition": {"amount": 60000, "window": "previous_period"},
        "unlock_model": "spend_gated", "effective_from": date(2026, 7, 1),
        "confidence": "official_unverified",
        "source_url": "https://www.hdfc.bank.in/credit-cards/diners-privilege-credit-card",
        "source_excerpt": "Starting 01 July 2026, customer will be able to avail 3 Airport Lounge Access Vouchers "
                          "in a calendar quarter on Rs. 60,000 eligible spends in previous calendar quarter. "
                          "2 Domestic Lounge Vouchers & 1 International Lounge Voucher",
        "notes": "HDFC's site blocks automatic checks; taken from the page text shown in search results.",
    },
    {
        "seed_key": "hdfc-diners-privilege-international-2026-07",
        "card": "HDFC Diners Club Privilege", "program": "hdfc_voucher", "lounge_set": "hdfc_diners_privilege",
        "scope": "international_airport", "visits": 1, "period": "quarter",
        "spend_condition": {"amount": 60000, "window": "previous_period"},
        "unlock_model": "spend_gated", "effective_from": date(2026, 7, 1),
        "confidence": "official_unverified",
        "source_url": "https://www.hdfc.bank.in/credit-cards/diners-privilege-credit-card",
        "source_excerpt": "Starting 01 July 2026, customer will be able to avail 3 Airport Lounge Access Vouchers "
                          "in a calendar quarter on Rs. 60,000 eligible spends in previous calendar quarter. "
                          "2 Domestic Lounge Vouchers & 1 International Lounge Voucher",
        "notes": "HDFC's site blocks automatic checks; taken from the page text shown in search results.",
    },
    # --- Need a check ------------------------------------------------------------------------
    {
        "seed_key": "tata-neu-hdfc-domestic-variant",
        "card": "Tata Neu HDFC Bank Credit Card", "program": "hdfc_voucher",
        "scope": "domestic_airport", "visits": None, "period": "quarter",
        "confidence": "secondary_only", "needs_check": True,
        "source_url": "https://www.businesstoday.in/personal-finance/banking/story/"
                      "hdfc-bank-tata-neu-infinity-credit-card-lounge-access-revised-spend-milestones-476982-2025-05-20",
        "source_excerpt": "cumulative retail spends of ₹50,000 or more within a single calendar quarter",
        "notes": TATA_NEU_NOTE,
    },
    {
        "seed_key": "tata-neu-infinity-domestic-2025-06",
        "card": "Tata Neu Infinity HDFC Bank Credit Card", "program": "hdfc_voucher",
        "scope": "domestic_airport", "visits": 2, "period": "quarter",
        "spend_condition": {"amount": 50000, "window": "previous_period"},
        "unlock_model": "spend_gated", "effective_from": date(2025, 6, 10),
        "confidence": "official_unverified",
        "source_url": "https://www.businesstoday.in/personal-finance/banking/story/"
                      "hdfc-bank-tata-neu-infinity-credit-card-lounge-access-revised-spend-milestones-476982-2025-05-20",
        "source_excerpt": "cumulative retail spends of ₹50,000 or more within a single calendar quarter",
        "notes": "From press reports of HDFC's June 2025 change; HDFC's site blocks automatic checks. "
                 "Vouchers arrive by SMS and email after the quarter in which you spend ₹50,000.",
    },
    {
        "seed_key": "tata-neu-infinity-international-pp",
        "card": "Tata Neu Infinity HDFC Bank Credit Card", "program": "priority_pass",
        "scope": "international_airport", "visits": 4, "period": "year",
        "confidence": "secondary_only", "needs_check": True,
        "source_url": "https://blog.monzy.co/benefits/tata-neu-infinity-hdfc-credit-card-lounge-access",
        "source_excerpt": "Priority Pass, on request; about 4 international lounge visits a year "
                          "(third-party guides differ on the exact number).",
        "notes": "International lounges abroad via a Priority Pass you request from HDFC (Visa variant). "
                 "Not yet confirmed from HDFC's own terms.",
    },
    {
        "seed_key": "swiggy-hdfc-domestic-unconfirmed",
        "card": "Swiggy HDFC Bank Credit Card", "program": None,
        "scope": "domestic_airport", "visits": None, "period": None,
        "confidence": "secondary_only", "needs_check": True,
        "source_url": "https://cardtrail.in/vs/hdfc-swiggy-vs-icici-amazon-pay/",
        "source_excerpt": "No lounge benefit on HDFC's own pages; a third-party comparison site lists "
                          "4 domestic lounge visits.",
        "notes": "Only third-party sites mention lounges. Not confirmed by HDFC.",
    },
    {
        "seed_key": "amex-mrcc-domestic-conflicting",
        "card": "American Express Membership Rewards Credit Card", "program": None,
        "scope": "domestic_airport", "visits": None, "period": None,
        "confidence": "official_conflicting", "needs_check": True,
        "source_url": "https://www.americanexpress.com/in/credit-cards/membership-rewards-card/",
        "source_excerpt": "Complimentary access to international and domestic airport lounges across India.",
        "notes": "Amex's own pages disagree on whether this card includes lounges. We're verifying.",
    },
    # --- No lounge access --------------------------------------------------------------------
    {
        "seed_key": "airtel-axis-domestic-until-2026-04",
        "card": "Airtel Axis Bank Credit Card", "program": "bank_direct", "lounge_set": "axis_set_a",
        "scope": "domestic_airport", "visits": 4, "period": "year",
        "effective_to": date(2026, 4, 12), "status": "superseded",
        "confidence": "official_verified",
        "source_url": AXIS_PROGRAMME_PDF,
        "source_excerpt": "Airtel Axis Bank Credit Card (4 complimentary lounge access per year)",
    },
    {
        "seed_key": "airtel-axis-domestic-removed-2026-04",
        "card": "Airtel Axis Bank Credit Card", "program": None,
        "scope": "domestic_airport", "visits": 0, "period": None,
        "effective_from": date(2026, 4, 12),
        "confidence": "official_verified",
        "source_url": "https://www.axis.bank.in/docs/default-source/default-document-library/"
                      "terms-and-conditions-for-airtel-cbcc-cvp.pdf",
        "source_excerpt": "effective 12-April-2026 the following revisions will ... "
                          "4 complimentary domestic lounge access will be discontinued",
    },
    {
        "seed_key": "flipkart-axis-domestic-until-2025-06",
        "card": "Flipkart Axis Bank Credit Card", "program": "bank_direct", "lounge_set": "axis_set_a",
        "scope": "domestic_airport", "visits": 4, "period": "year",
        "effective_to": date(2025, 6, 20), "status": "superseded",
        "confidence": "official_verified",
        "source_url": AXIS_PROGRAMME_PDF,
        "source_excerpt": "Flipkart Axis Bank Credit Card (4 complimentary lounge access per year)",
    },
    {
        "seed_key": "flipkart-axis-domestic-removed-2025-06",
        "card": "Flipkart Axis Bank Credit Card", "program": None,
        "scope": "domestic_airport", "visits": 0, "period": None,
        "effective_from": date(2025, 6, 20),
        "confidence": "official_unverified",
        "source_url": "https://www.axisbank.com/docs/default-source/default-document-library/"
                      "credit-card-tnc/terms-and-conditions-for-flipkart-credit-card.pdf",
        "source_excerpt": "4 Complimentary domestic airport lounge access will be discontinued",
    },
    {
        "seed_key": "axis-indianoil-none",
        "card": "Axis Bank Indian Oil Credit Card", "program": None,
        "scope": "domestic_airport", "visits": 0, "period": None,
        "confidence": "official_unverified",
        "source_url": AXIS_PROGRAMME_PDF,
        "source_excerpt": "Indian Oil Axis Bank Premium Credit Card (2 complimentary lounge access per quarter)",
        "notes": INDIANOIL_NOTE,
    },
    {
        "seed_key": "axis-indianoil-premium-domestic",
        "card": "IndianOil Axis Bank Premium Credit Card", "program": "bank_direct", "lounge_set": "axis_set_b",
        "scope": "domestic_airport", "visits": 2, "period": "quarter",
        "spend_condition": {"amount": 50000, "window": "previous_calendar_months", "months": 3},
        "unlock_model": "spend_gated",
        "confidence": "official_unverified",
        "source_url": AXIS_PROGRAMME_PDF,
        "source_excerpt": "Indian Oil Axis Bank Premium Credit Card (2 complimentary lounge access per quarter)",
        "notes": "The ₹50,000 spend in the previous 3 calendar months is Axis's general rule as reported "
                 "in the press; it isn't on the card's own page.",
    },
    {
        "seed_key": "sbi-simplyclick-none",
        "card": "SimplyCLICK SBI Card", "program": None,
        "scope": "domestic_airport", "visits": 0, "period": None,
        "confidence": "official_unverified",
        "source_url": SBI_LOUNGE_PAGE, "source_excerpt": SBI_SETS_EXCERPT,
        "notes": "Not in either of SBI's lounge lists.",
    },
    {
        "seed_key": "sbi-ola-money-none",
        "card": "Ola Money SBI Credit Card", "program": None,
        "scope": "domestic_airport", "visits": 0, "period": None,
        "confidence": "official_unverified",
        "source_url": SBI_LOUNGE_PAGE, "source_excerpt": SBI_SETS_EXCERPT,
        "notes": "Not in either of SBI's lounge lists. SBI stopped issuing this card on 8 Dec 2025.",
    },
    {
        "seed_key": "icici-amazon-pay-none",
        "card": "Amazon Pay ICICI Bank Credit Card", "program": None,
        "scope": "domestic_airport", "visits": 0, "period": None,
        "confidence": "official_unverified",
        "source_url": "https://www.icici.bank.in/personal-banking/cards/credit-card/amazon-pay-credit-card",
        "source_excerpt": "No lounge benefit on the card page or in its terms and conditions "
                          "(last updated 12 Oct 2026).",
        "notes": "Past lounge offers on this card were one-off spend promotions, now ended.",
    },
]


def _find_card(db: Session, name: str):
    return db.query(Card).filter(func.lower(Card.name) == name.lower()).first()


def fix_diners_networks(db: Session) -> int:
    """HDFC's Diners Club cards run on the Diners Club network, not RuPay."""
    cards = db.query(Card).filter(Card.name.in_(DINERS_CARDS), Card.card_network == "rupay").all()
    for card in cards:
        card.card_network = "diners"
    return len(cards)


def seed_catalogue_cards(db: Session) -> int:
    added = 0
    for data in CATALOGUE_CARDS:
        if _find_card(db, data["name"]):
            continue
        bank = (db.query(Bank).filter(func.lower(Bank.code) == data["bank_code"]).first()
                or db.query(Bank).filter(func.lower(Bank.name) == data["bank_name"].lower()).first())
        if bank is None:
            continue
        fields = {k: v for k, v in data.items() if k not in ("bank_code", "bank_name", "copy_benefits_from")}
        card = Card(bank_id=bank.id, **fields)
        db.add(card)
        db.flush()
        source = _find_card(db, data["copy_benefits_from"]) if data.get("copy_benefits_from") else None
        for benefit in (source.ecosystem_benefits if source else []):
            if benefit.is_active:
                db.add(CardEcosystemBenefit(card_id=card.id, brand_id=benefit.brand_id,
                                            benefit_rate=benefit.benefit_rate, benefit_type=benefit.benefit_type,
                                            description=benefit.description, is_active=True))
        added += 1
    db.flush()
    return added


def apply_seed_updates(db: Session) -> int:
    changed = 0
    rows = db.query(CardLoungeRule).filter(CardLoungeRule.seed_key.in_(list(SEED_UPDATES))).all()
    for row in rows:
        if row.verified_by is not None:
            continue  # an admin has reviewed this rule; leave it alone
        for field, value in SEED_UPDATES[row.seed_key].items():
            if getattr(row, field) != value:
                setattr(row, field, value)
                changed += 1
    return changed


def seed_directory(db: Session, programs: dict) -> dict:
    """Airports, lounges and which lists name each lounge. Inserts only what's missing."""
    airports = {a.iata: a for a in db.query(Airport).all()}
    added_airports = 0
    for iata, name, city, lat, lng, aliases in AIRPORTS:
        if iata not in airports:
            airports[iata] = Airport(iata=iata, name=name, city=city, lat=lat, lng=lng, aliases=aliases)
            db.add(airports[iata])
            added_airports += 1
    db.flush()

    lounges = {l.key: l for l in db.query(Lounge).all()}
    existing = {k for (k,) in db.query(LoungeAcceptance.seed_key).filter(LoungeAcceptance.seed_key.isnot(None))}
    added_lounges = added_acceptance = 0
    for key, iata, terminal, side, name, operator, listed_in in LOUNGES:
        if key not in lounges:
            lounges[key] = Lounge(key=key, airport_id=airports[iata].id, terminal=terminal, side=side,
                                  name=name, operator=operator)
            db.add(lounges[key])
            added_lounges += 1
            db.flush()
        for source_key, excerpt in listed_in.items():
            seed_key = f"{key}:{source_key}"
            if seed_key in existing:
                continue
            source = SOURCES[source_key]
            program = programs.get(source.get("program")) if source.get("program") else None
            db.add(LoungeAcceptance(
                lounge_id=lounges[key].id, program_id=program.id if program else None,
                lounge_set=source.get("lounge_set"), effective_from=source.get("effective_from"),
                confidence=source["confidence"], source_url=source["url"], source_excerpt=excerpt,
                notes=source["notes"], seed_key=seed_key,
            ))
            added_acceptance += 1
    return {"airports": added_airports, "lounges": added_lounges, "acceptance": added_acceptance}


def seed_lounge_data(db: Session) -> dict:
    """Insert missing programmes and seeded rules. Safe to run on every start."""
    added_cards = seed_catalogue_cards(db)
    programs = {p.code: p for p in db.query(LoungeProgram).all()}
    added_programs = 0
    for data in PROGRAMS:
        if data["code"] not in programs:
            program = LoungeProgram(**data)
            db.add(program)
            programs[data["code"]] = program
            added_programs += 1
    db.flush()

    existing_keys = {k for (k,) in db.query(CardLoungeRule.seed_key).filter(CardLoungeRule.seed_key.isnot(None))}
    added_rules, missing_cards = 0, set()
    for data in RULES:
        if data["seed_key"] in existing_keys:
            continue
        card = _find_card(db, data["card"])
        if card is None:
            missing_cards.add(data["card"])
            continue
        fields = {k: v for k, v in data.items() if k not in ("card", "program")}
        fields.setdefault("verified_at", RESEARCHED_ON)
        fields.setdefault("review_due", REVIEW_DUE)
        db.add(CardLoungeRule(
            card_id=card.id,
            program_id=programs[data["program"]].id if data["program"] else None,
            **fields,
        ))
        added_rules += 1

    db.flush()
    updated = apply_seed_updates(db)
    fixed = fix_diners_networks(db)
    directory = seed_directory(db, programs)
    db.commit()
    return {"cards": added_cards, "programs": added_programs, "rules": added_rules, "rules_updated": updated,
            "networks_fixed": fixed, "missing_cards": sorted(missing_cards), **directory}


def run_lounge_seed(session_factory) -> None:
    """Startup hook: never lets a seeding problem stop the app from starting."""
    db = session_factory()
    try:
        result = seed_lounge_data(db)
        if any(v for k, v in result.items() if k != "missing_cards"):
            logger.info(f"[LOUNGE] Seeded {result}")
    except IntegrityError:
        # Another worker seeded at the same time; its rows are as good as ours
        db.rollback()
    except Exception:
        db.rollback()
        logger.exception("[LOUNGE] Seeding failed")
    finally:
        db.close()
