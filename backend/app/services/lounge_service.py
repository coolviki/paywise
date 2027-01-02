"""Which of a user's cards get them into an airport lounge, on a given date.

`evaluate_card` is a pure function of (card, its rule versions, dates): no
database, no network, no LLM, so answers are reproducible and unit-tested.
`lounge_status_for_user` loads one user's cards and rules and evaluates each.
"""
import math
import re
from calendar import monthrange
from datetime import date, datetime, timedelta
from typing import Dict, Iterable, List, Optional, Tuple
from uuid import UUID

from sqlalchemy.orm import Session, joinedload

from ..models.lounge import Airport, CardLoungeRule, Lounge, LoungeAcceptance, LoungeReport, LoungeVisit
from .recommendation_service import load_user_payment_methods

ELIGIBLE = "eligible"
CONDITIONAL = "conditional"
UNKNOWN = "unknown"
NOT_OFFERED = "not_offered"

# Best first: how a card's overall status is picked from its scopes, and how cards are ranked
STATUS_RANK = {ELIGIBLE: 0, CONDITIONAL: 1, UNKNOWN: 2, NOT_OFFERED: 3}
SCOPE_LABELS = {"domestic_airport": "domestic", "international_airport": "international", "railway": "railway"}
PERIOD_LABELS = {"month": "month", "quarter": "quarter", "year": "year", "card_year": "card year"}
UPCOMING_CHANGE_DAYS = 120


# --------------------------------------------------------------------- dates

def _add_months(d: date, months: int) -> date:
    month_index = d.month - 1 + months
    year, month = d.year + month_index // 12, month_index % 12 + 1
    return date(year, month, min(d.day, monthrange(year, month)[1]))


def period_bounds(period: Optional[str], d: date) -> Optional[Tuple[date, date]]:
    """Calendar period containing `d`, as (first day, last day). None when the
    period isn't on the calendar (card year, lifetime)."""
    if period == "month":
        return date(d.year, d.month, 1), date(d.year, d.month, monthrange(d.year, d.month)[1])
    if period == "quarter":
        first_month = 3 * ((d.month - 1) // 3) + 1
        start = date(d.year, first_month, 1)
        return start, _add_months(start, 3) - timedelta(days=1)
    if period == "year":
        return date(d.year, 1, 1), date(d.year, 12, 31)
    return None


def spend_window(rule, access_date: date) -> Optional[Tuple[date, date]]:
    """The dates whose spend decides access on `access_date` (inclusive)."""
    cond = rule.spend_condition or {}
    window = cond.get("window", "previous_period")
    if window == "rolling_months":
        months = int(cond.get("months") or 3)
        return _add_months(access_date, -months), access_date - timedelta(days=1)
    if window == "previous_calendar_months":
        # e.g. Axis: "the last three calendar months" before the month you travel
        month_start = date(access_date.year, access_date.month, 1)
        months = int(cond.get("months") or 3)
        return _add_months(month_start, -months), month_start - timedelta(days=1)

    bounds = period_bounds(rule.period or "quarter", access_date)
    if bounds is None:
        return None
    if window == "current_period":
        return bounds
    # previous_period: the period before the one containing access_date
    prev_start, prev_end = period_bounds(rule.period or "quarter", bounds[0] - timedelta(days=1))
    offset_day = cond.get("offset_day")
    if offset_day:
        # e.g. ICICI: Oct-Dec access needs spend from 26 Jun to 25 Sep
        start_month = _add_months(prev_start, -1)
        return (date(start_month.year, start_month.month, int(offset_day)),
                date(prev_end.year, prev_end.month, int(offset_day) - 1))
    return prev_start, prev_end


def _fmt(d: date) -> str:
    return f"{d.day} {d.strftime('%b %Y')}"


def _inr(amount) -> str:
    return f"₹{int(amount):,}"


# ------------------------------------------------------------------- verdicts

def in_force(rule, on: date) -> bool:
    if rule.status == "retired":
        return False
    if rule.effective_from and on < rule.effective_from:
        return False
    if rule.effective_to and on >= rule.effective_to:
        return False
    return True


def visits_label(visits: Optional[int], period: Optional[str]) -> str:
    if visits is None:
        return "Unlimited"
    if period == "lifetime":
        return f"{visits} in total"
    return f"{visits} per {PERIOD_LABELS.get(period, period or 'period')}"


def _rule_status(rule) -> str:
    if rule.needs_check or rule.confidence == "secondary_only":
        return UNKNOWN
    if rule.visits == 0:
        return NOT_OFFERED
    if rule.spend_condition:
        return CONDITIONAL
    return ELIGIBLE


def _spend_text(rule, window: Tuple[date, date], today: date) -> str:
    amount = _inr(rule.spend_condition["amount"])
    start, end = window
    if end < today:
        return f"Free if you spent {amount} between {_fmt(start)} and {_fmt(end)}"
    if start > today:
        return f"Free if you spend {amount} between {_fmt(start)} and {_fmt(end)}"
    return f"Free if you spend {amount} by {_fmt(end)} (from {_fmt(start)})"


def _access_item(rule, today: date, travel: date) -> dict:
    status = _rule_status(rule)
    program = rule.program
    item = {
        "scope": rule.scope,
        "scope_label": SCOPE_LABELS.get(rule.scope, rule.scope),
        "status": status,
        "program": program.code if program else None,
        "lounge_set": rule.lounge_set,
        "program_name": program.name if program else None,
        "access_method": program.access_method if program else None,
        "how_to_use": [s for s in (program.how_to_use or "").splitlines() if s.strip()] if program else [],
        "visits": rule.visits,
        "period": rule.period,
        "visits_label": visits_label(rule.visits, rule.period) if status in (ELIGIBLE, CONDITIONAL) else None,
        "guest_visits": rule.guest_visits,
        "guest_note": rule.guest_note,
        "notes": rule.notes,
        "confidence": rule.confidence,
        "effective_from": rule.effective_from.isoformat() if rule.effective_from else None,
        "verified_at": rule.verified_at.date().isoformat() if rule.verified_at else None,
        "source_url": rule.source_url,
    }
    if status == CONDITIONAL:
        window = spend_window(rule, travel)
        cond = rule.spend_condition
        item["spend"] = {
            "amount": cond["amount"],
            "window_start": window[0].isoformat() if window else None,
            "window_end": window[1].isoformat() if window else None,
            "excludes": cond.get("excludes") or [],
            "text": _spend_text(rule, window, today) if window
            else f"Free after spending {_inr(cond['amount'])} in a card year",
        }
        if rule.unlock_model == "milestone_voucher":
            item["spend"]["text"] += ". Vouchers are issued after the spend"
    return item


def _headline(status: str, items: List[dict], not_offered_rule) -> str:
    live = [i for i in items if i["status"] == status]
    if status == ELIGIBLE:
        labels = {i["visits_label"] for i in live}
        if len(labels) == 1:
            return f"{labels.pop()} {' and '.join(i['scope_label'] for i in live)} lounge visits"
        return "; ".join(f"{i['scope_label'].capitalize()}: {i['visits_label'].lower()}" for i in live)
    if status == CONDITIONAL:
        return live[0]["spend"]["text"]
    if status == UNKNOWN:
        return next((i["notes"] for i in live if i["notes"]), "We're checking this card's lounge access")
    if not_offered_rule is not None and not_offered_rule.effective_from:
        return f"Lounge access removed from {_fmt(not_offered_rule.effective_from)}"
    if not_offered_rule is not None and not_offered_rule.notes:
        return not_offered_rule.notes
    return "No lounge access"


def _describe_rule(rule) -> str:
    scope = SCOPE_LABELS.get(rule.scope, rule.scope)
    if rule.visits == 0:
        return f"{scope} lounge access ends"
    text = f"{visits_label(rule.visits, rule.period)} {scope}"
    if rule.spend_condition:
        text += f", with {_inr(rule.spend_condition['amount'])} spend"
    return text


def evaluate_card(card, rules: Iterable, today: date, travel_date: Optional[date] = None) -> dict:
    """Lounge verdict for one card. `today` decides spend-window wording and
    warnings; `travel_date` (default today) decides which rules apply."""
    travel = travel_date or today
    rules = list(rules)
    current = [r for r in rules if in_force(r, travel)]

    result = {
        "card_id": str(card.id),
        "card_name": card.name,
        "bank": card.bank.name if getattr(card, "bank", None) else None,
        "network": card.card_network,
        "checked": bool(rules),
        "access": [],
        "warnings": [],
    }
    if not current:
        result["status"] = UNKNOWN
        result["headline"] = ("This card's lounge rule doesn't cover that date yet" if rules
                              else "We haven't checked this card's lounge access yet")
        return result

    # One rule per scope; if two overlap by mistake, the most recently effective
    # (then most recently created) wins
    by_scope: Dict[str, object] = {}
    for r in sorted(current, key=lambda r: (r.effective_from or date.min,
                                            getattr(r, "created_at", None) or datetime.min)):
        by_scope[r.scope] = r
    items = [_access_item(r, today, travel) for r in sorted(by_scope.values(), key=lambda r: r.scope)]
    status = min((i["status"] for i in items), key=STATUS_RANK.get)

    result["status"] = status
    result["access"] = items
    removed = next((r for r in by_scope.values() if r.visits == 0), None)
    result["headline"] = _headline(status, items, removed)

    warnings = result["warnings"]
    horizon = today + timedelta(days=UPCOMING_CHANGE_DAYS)
    for r in sorted(rules, key=lambda r: r.effective_from or date.min):
        if r.status != "retired" and r.effective_from and today < r.effective_from <= horizon:
            warnings.append(f"Changes on {_fmt(r.effective_from)}: {_describe_rule(r)}")
    if any(r.confidence == "official_conflicting" and not r.needs_check for r in by_scope.values()):
        warnings.append("The bank's own documents disagree on this card; we're re-checking")
    if any(r.review_due and r.review_due < today for r in by_scope.values()):
        warnings.append("Not re-verified recently. Confirm with your bank before you travel")
    return result


def _sort_key(card_result: dict):
    eligible = [a for a in card_result["access"] if a["status"] == card_result["status"]]
    unlimited = any(a["visits"] is None for a in eligible)
    visits = sum(a["visits"] or 0 for a in eligible)
    return STATUS_RANK[card_result["status"]], not unlimited, -visits, card_result["card_name"]


def lounge_status_for_user(db: Session, user_id: UUID, today: Optional[date] = None,
                           travel_date: Optional[date] = None) -> dict:
    """Lounge verdicts for every active card one user holds, best first."""
    today = today or date.today()
    cards = {}
    for pm in load_user_payment_methods(db, user_id):
        cards.setdefault(pm.card.id, pm.card)  # a user may save the same card twice

    rules_by_card: Dict[object, list] = {card_id: [] for card_id in cards}
    if cards:
        rules = (
            db.query(CardLoungeRule)
            .options(joinedload(CardLoungeRule.program))
            .filter(CardLoungeRule.card_id.in_(list(cards)), CardLoungeRule.status != "retired")
            .all()
        )
        for r in rules:
            rules_by_card[r.card_id].append(r)

    results = sorted(
        (evaluate_card(card, rules_by_card[card_id], today, travel_date) for card_id, card in cards.items()),
        key=_sort_key,
    )
    summary = {s: sum(1 for r in results if r["status"] == s) for s in STATUS_RANK}
    return {
        "as_of": today.isoformat(),
        "travel_date": (travel_date or today).isoformat(),
        "summary": summary,
        "cards": results,
    }


# ------------------------------------------------------------------- airports

SIDE_SCOPES = {"domestic": "domestic_airport", "international": "international_airport"}
AT_AIRPORT_KM = 3.0
MATCH_RANK = {"confirmed": 0, "not_confirmed": 1, "unknown": 2}


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = math.radians(lat2 - lat1), math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def _airport_dict(a: Airport, distance_km: Optional[float] = None) -> dict:
    d = {"iata": a.iata, "name": a.name, "city": a.city, "lat": a.lat, "lng": a.lng}
    if distance_km is not None:
        d["distance_km"] = round(distance_km, 1)
        d["at_airport"] = distance_km <= AT_AIRPORT_KM
    return d


def nearest_airports(db: Session, lat: float, lng: float, limit: int = 3, max_km: float = 150) -> List[dict]:
    """Closest airports we have lounge data for. The location isn't stored."""
    airports = db.query(Airport).filter(Airport.is_active == True).all()  # noqa: E712 - small table
    ranked = sorted(((haversine_km(lat, lng, a.lat, a.lng), a) for a in airports), key=lambda x: x[0])
    return [_airport_dict(a, d) for d, a in ranked if d <= max_km][:limit]


def search_airports(db: Session, query: str, limit: int = 5) -> List[dict]:
    """Match an IATA code, airport name, city or alias ("DEL", "Delhi", "Kempegowda", "bombay")."""
    q = re.sub(r"\s+", " ", (query or "").strip().lower())
    q = re.sub(r"\b(airport|international|intl|terminal|t\d\w?)\b", "", q).strip()
    if not q:
        return []
    scored = []
    for a in db.query(Airport).filter(Airport.is_active == True).all():  # noqa: E712
        names = [a.iata.lower(), a.name.lower(), a.city.lower(), *(x.lower() for x in a.aliases or [])]
        if q == a.iata.lower():
            score = 0
        elif any(n == q for n in names):
            score = 1
        elif any(q in n for n in names) or any(n in q for n in names[2:]):
            score = 2
        else:
            continue
        scored.append((score, a.iata, a))
    return [_airport_dict(a) for _, _, a in sorted(scored)[:limit]]


def _terminal_sort_key(t: str):
    m = re.match(r"T?(\d+)(.*)", t)
    return (0, int(m.group(1)), m.group(2)) if m else (1, 0, t)


def _acceptance_in_force(acc: LoungeAcceptance, on: date) -> bool:
    return (acc.effective_from is None or acc.effective_from <= on) and (acc.effective_to is None or on < acc.effective_to)


def _accepting(lounge: Lounge, item: dict, on: date) -> Optional[LoungeAcceptance]:
    for acc in lounge.acceptances:
        if not _acceptance_in_force(acc, on):
            continue
        if acc.lounge_set and acc.lounge_set == item.get("lounge_set"):
            return acc
        if acc.lounge_set is None and acc.program is not None and acc.program.code == item.get("program"):
            return acc
    return None


VISIT_LABELS = {"let_in_free": "Let in free", "refused": "Refused", "charged": "Charged"}


def _visit_dict(visit) -> Optional[dict]:
    """A shared LoungeVisit, or the user's own LoungeReport."""
    if visit is None:
        return None
    source = "your report" if isinstance(visit, LoungeReport) else "a PayWise visit"
    return {"outcome": visit.outcome, "visited_on": visit.visited_on.isoformat(), "notes": visit.notes,
            "text": f"{VISIT_LABELS[visit.outcome]} on {_fmt(visit.visited_on)} ({source})"}


def latest_visits(db: Session, lounge_ids: Iterable, card_ids: Iterable) -> Dict[tuple, LoungeVisit]:
    """The most recent visit per (lounge, card)."""
    lounge_ids, card_ids = list(lounge_ids), list(card_ids)
    if not lounge_ids or not card_ids:
        return {}
    visits = (db.query(LoungeVisit)
              .filter(LoungeVisit.lounge_id.in_(lounge_ids), LoungeVisit.card_id.in_(card_ids))
              .order_by(LoungeVisit.visited_on, LoungeVisit.created_at)
              .all())
    return {(v.lounge_id, v.card_id): v for v in visits}  # later rows win


def _with_own_reports(db: Session, user_id: UUID, lounge_ids: Iterable, visits: Dict[tuple, LoungeVisit]) -> dict:
    """The user's own reports count for them straight away, reviewed or not, unless there is
    a shared visit from a later day."""
    merged = dict(visits)
    own = (db.query(LoungeReport)
           .filter(LoungeReport.user_id == user_id, LoungeReport.lounge_id.in_(list(lounge_ids)))
           .order_by(LoungeReport.visited_on, LoungeReport.created_at))
    for report in own:
        key = (report.lounge_id, report.card_id)
        if key not in merged or report.visited_on >= merged[key].visited_on:
            merged[key] = report
    return merged


def _card_at_lounge(card: dict, lounge: Lounge, on: date, visit=None) -> Optional[dict]:
    """How one of the user's cards fares at one lounge, or None if it has no access there.

    The latest visit with this card (shared, or the user's own report) beats the official lists: let in free ->
    confirmed, refused or charged -> not confirmed. A card whose rule says it has no
    access stays hidden; an admin fixes the rule."""
    base = {"card_id": card["card_id"], "card_name": card["card_name"], "bank": card["bank"],
            "last_visit": _visit_dict(visit)}
    free_visit = visit is not None and visit.outcome == "let_in_free"
    if not card["checked"]:
        return {**base, "status": UNKNOWN, "match": "confirmed" if free_visit else "unknown",
                "headline": base["last_visit"]["text"] if free_visit else card["headline"],
                "visits_label": None, "how_to_use": [], "program_name": None, "spend_text": None,
                "accepted_via": None, "warnings": []}
    item = next((a for a in card["access"] if a["scope"] == SIDE_SCOPES[lounge.side]), None)
    if item is None or item["status"] == NOT_OFFERED:
        return None
    entry = {**base, "status": item["status"], "visits_label": item["visits_label"],
             "how_to_use": item["how_to_use"], "program_name": item["program_name"],
             "spend_text": (item.get("spend") or {}).get("text"), "warnings": card["warnings"],
             "accepted_via": None}
    if item["status"] == UNKNOWN:
        if free_visit:
            return {**entry, "match": "confirmed", "headline": base["last_visit"]["text"]}
        return {**entry, "match": "unknown", "headline": item["notes"] or card["headline"]}
    acc = _accepting(lounge, item, on)
    if acc:
        entry["accepted_via"] = {"source_url": acc.source_url, "excerpt": acc.source_excerpt,
                                 "notes": acc.notes, "confidence": acc.confidence}
    if visit is not None:
        entry["match"] = "confirmed" if free_visit else "not_confirmed"
    else:
        entry["match"] = "confirmed" if acc else "not_confirmed"
    if item["status"] == ELIGIBLE:
        entry["headline"] = f"Free · {item['visits_label'].lower() if item['visits_label'] != 'Unlimited' else 'unlimited'}"
    else:
        entry["headline"] = entry["spend_text"]
    return entry


def _entry_sort_key(e: dict):
    return (MATCH_RANK[e["match"]], STATUS_RANK[e["status"]], e["visits_label"] != "Unlimited", e["card_name"])


def airport_lounges_for_user(db: Session, user_id: UUID, iata: str, side: Optional[str] = None,
                             terminal: Optional[str] = None, today: Optional[date] = None,
                             travel_date: Optional[date] = None) -> Optional[dict]:
    """The lounges at one airport, each with the user's cards ranked: confirmed there
    first, then cards with lounge access that this lounge's lists don't confirm, then
    cards we haven't checked. None if the airport isn't known."""
    airport = db.query(Airport).filter(Airport.iata == iata.upper()).first()
    if airport is None:
        return None
    today = today or date.today()
    travel = travel_date or today
    side = side if side in SIDE_SCOPES else "domestic"

    lounges = (
        db.query(Lounge)
        .options(joinedload(Lounge.acceptances).joinedload(LoungeAcceptance.program))
        .filter(Lounge.airport_id == airport.id, Lounge.status == "active")
        .all()
    )
    lounges = [l for l in lounges if (l.effective_from is None or l.effective_from <= travel)
               and (l.effective_to is None or travel < l.effective_to)]
    terminals = sorted({l.terminal for l in lounges if l.side == side}, key=_terminal_sort_key)
    if terminal:
        wanted = terminal.strip().lower()
        wanted = f"t{wanted}" if wanted.isdigit() else wanted  # "3" -> "t3"
        terminal = {t.lower(): t for t in terminals}.get(wanted)  # unknown terminal -> all
    shown = [l for l in lounges if l.side == side and (terminal is None or l.terminal == terminal)]

    status = lounge_status_for_user(db, user_id, today=today, travel_date=travel)
    visits = latest_visits(db, [l.id for l in shown], [UUID(c["card_id"]) for c in status["cards"]])
    visits = _with_own_reports(db, user_id, [l.id for l in shown], visits)
    results = []
    for lounge in shown:
        entries = [e for e in (_card_at_lounge(c, lounge, travel, visits.get((lounge.id, UUID(c["card_id"]))))
                               for c in status["cards"]) if e]
        entries.sort(key=_entry_sort_key)
        results.append({
            "id": str(lounge.id), "key": lounge.key, "name": lounge.name, "terminal": lounge.terminal,
            "side": lounge.side, "operator": lounge.operator,
            "cards": entries,
            "counts": {m: sum(1 for e in entries if e["match"] == m) for m in MATCH_RANK},
            "cards_without_access": len(status["cards"]) - len(entries),
        })
    results.sort(key=lambda r: (-r["counts"]["confirmed"], _terminal_sort_key(r["terminal"]), r["name"]))
    return {
        "airport": _airport_dict(airport),
        "side": side,
        "terminal": terminal,
        "terminals": terminals,
        "travel_date": travel.isoformat(),
        "lounges": results,
        "your_cards": len(status["cards"]),
    }
