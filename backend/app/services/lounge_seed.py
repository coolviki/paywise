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

from ..models.card import Card
from ..models.lounge import CardLoungeRule, LoungeProgram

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
        "card": "HDFC Diners Club Privilege", "program": "hdfc_voucher",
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
        "card": "HDFC Diners Club Privilege", "program": "hdfc_voucher",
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
        "notes": "Is yours Tata Neu Plus or Infinity? Their lounge rules differ.",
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
        "notes": "Only the IndianOil Axis Premium card is in Axis's lounge programme.",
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


def seed_lounge_data(db: Session) -> dict:
    """Insert missing programmes and seeded rules. Safe to run on every start."""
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

    fixed = fix_diners_networks(db)
    db.commit()
    return {"programs": added_programs, "rules": added_rules, "networks_fixed": fixed,
            "missing_cards": sorted(missing_cards)}


def run_lounge_seed(session_factory) -> None:
    """Startup hook: never lets a seeding problem stop the app from starting."""
    db = session_factory()
    try:
        result = seed_lounge_data(db)
        if result["programs"] or result["rules"] or result["networks_fixed"]:
            logger.info(f"[LOUNGE] Seeded {result}")
    except IntegrityError:
        # Another worker seeded at the same time; its rows are as good as ours
        db.rollback()
    except Exception:
        db.rollback()
        logger.exception("[LOUNGE] Seeding failed")
    finally:
        db.close()
