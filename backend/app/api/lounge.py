"""Lounge access: the signed-in user's cards, plus admin curation of the shared rules
and the airport directory (including visits admins report from the airport)."""
import re
from datetime import date, datetime, timedelta
from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload

from ..core.database import get_db
from ..core.security import get_current_admin, get_current_user
from ..models.card import Card, PaymentMethod
from ..models.lounge import Airport, CardLoungeRule, Lounge, LoungeProgram, LoungeReport, LoungeVisit
from ..models.user import User
from ..schemas.lounge import (
    LoungeCoverageItem,
    LoungeCreate,
    LoungeProgramBase,
    LoungeProgramResponse,
    LoungeReportApprove,
    LoungeReportCreate,
    LoungeReportReject,
    LoungeReportUpdate,
    LoungeRuleCreate,
    LoungeRuleFields,
    LoungeRuleResponse,
    LoungeRuleSupersede,
    LoungeVisitCreate,
)
from ..services import lounge_reports as reports
from ..services.lounge_service import (
    SIDE_SCOPES,
    VISIT_LABELS,
    airport_lounges_for_user,
    evaluate_card,
    in_force,
    lounge_status_for_user,
    nearest_airports,
    search_airports,
)

router = APIRouter()
admin_router = APIRouter()

REVIEW_INTERVAL = timedelta(days=90)


@router.get("/my-cards")
async def my_cards_lounge_access(
    travel_date: Optional[date] = Query(None, description="Defaults to today"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Lounge access for each of the signed-in user's cards, best first."""
    return lounge_status_for_user(db, current_user.id, travel_date=travel_date)


@router.get("/airports/nearby")
async def airports_nearby(
    lat: float = Query(..., ge=-90, le=90),
    lng: float = Query(..., ge=-180, le=180),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Closest airports with lounge data. `at_airport` is true within 3 km. Not stored."""
    return {"airports": nearest_airports(db, lat, lng)}


@router.get("/airports/search")
async def airports_search(
    q: str = Query(..., min_length=2, max_length=80),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return {"airports": search_airports(db, q)}


@router.get("/airports/{iata}")
async def airport_lounges(
    iata: str,
    side: str = Query("domestic", pattern="^(domestic|international)$"),
    terminal: Optional[str] = Query(None, max_length=20),
    travel_date: Optional[date] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Lounges at an airport, each with the signed-in user's cards ranked."""
    result = airport_lounges_for_user(db, current_user.id, iata, side=side, terminal=terminal,
                                      travel_date=travel_date)
    if result is None:
        raise HTTPException(status_code=404, detail="We don't have lounge data for that airport yet")
    mine = {}
    for r in reports.user_reports(db, current_user.id, [UUID(l["id"]) for l in result["lounges"]]):
        mine.setdefault(str(r.lounge_id), []).append(reports.report_dict(r))
    for lounge in result["lounges"]:
        lounge["my_reports"] = mine.get(lounge["id"], [])
    result["my_cards"] = reports.saved_cards(db, current_user.id)
    return result


@router.post("/reports", status_code=status.HTTP_201_CREATED)
async def report_lounge_visit(body: LoungeReportCreate, current_user: User = Depends(get_current_user),
                              db: Session = Depends(get_db)):
    """"Did your card work here?" Only the reporter sees it until an admin approves it."""
    return reports.report_dict(reports.create_report(db, current_user.id, body))


@router.put("/reports/{report_id}")
async def edit_lounge_report(report_id: UUID, body: LoungeReportUpdate,
                             current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Change your own report. If it was already shared, that stops until it's approved again."""
    return reports.report_dict(reports.edit_report(db, current_user.id, report_id, body))


@router.delete("/reports/{report_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_lounge_report(report_id: UUID, current_user: User = Depends(get_current_user),
                               db: Session = Depends(get_db)):
    """Delete your own report, and the shared copy if there is one."""
    reports.delete_report(db, current_user.id, report_id)


# ----------------------------------------------------------------- admin

def _rule_values(body: LoungeRuleFields) -> dict:
    values = body.model_dump()
    values["source_url"] = str(body.source_url)
    if body.spend_condition:
        values["spend_condition"] = body.spend_condition.model_dump(exclude_none=True)
    return values


def _check_program(db: Session, program_id: Optional[UUID]):
    if program_id and not db.get(LoungeProgram, program_id):
        raise HTTPException(status_code=422, detail="Unknown lounge programme")


def _get_rule(db: Session, rule_id: UUID) -> CardLoungeRule:
    rule = db.get(CardLoungeRule, rule_id)
    if not rule:
        raise HTTPException(status_code=404, detail="Rule not found")
    return rule


def _overlaps(a_from, a_to, b_from, b_to) -> bool:
    """Do two [from, to) date ranges overlap? None means open-ended."""
    return (a_to is None or b_from is None or b_from < a_to) and (b_to is None or a_from is None or a_from < b_to)


def _reject_overlap(db: Session, card_id, scope: str, eff_from, eff_to, ignore_id=None):
    """One rule per card, scope and date: two would make the answer depend on row order."""
    query = db.query(CardLoungeRule).filter(
        CardLoungeRule.card_id == card_id, CardLoungeRule.scope == scope, CardLoungeRule.status != "retired")
    for other in query:
        if other.id != ignore_id and _overlaps(eff_from, eff_to, other.effective_from, other.effective_to):
            raise HTTPException(
                status_code=409,
                detail="This card already has a rule for that lounge type and dates. Edit it, "
                       "or use \"Bank changed it\" to add a new version from a later date.",
            )


def _stamp_verified(rule: CardLoungeRule, admin: User):
    rule.verified_at = datetime.utcnow()
    rule.verified_by = admin.id
    if rule.review_due is None or rule.review_due <= date.today():
        rule.review_due = date.today() + REVIEW_INTERVAL


@admin_router.get("/programs", response_model=List[LoungeProgramResponse])
async def list_programs(db: Session = Depends(get_db), admin: User = Depends(get_current_admin)):
    return db.query(LoungeProgram).order_by(LoungeProgram.name).all()


@admin_router.post("/programs", response_model=LoungeProgramResponse, status_code=status.HTTP_201_CREATED)
async def create_program(body: LoungeProgramBase, db: Session = Depends(get_db),
                         admin: User = Depends(get_current_admin)):
    if db.query(LoungeProgram).filter(LoungeProgram.code == body.code).first():
        raise HTTPException(status_code=409, detail="A programme with this code already exists")
    values = body.model_dump()
    values["lounge_finder_url"] = str(body.lounge_finder_url) if body.lounge_finder_url else None
    program = LoungeProgram(**values)
    db.add(program)
    db.commit()
    db.refresh(program)
    return program


@admin_router.get("/rules", response_model=List[LoungeRuleResponse])
async def list_rules(
    card_id: Optional[UUID] = None,
    include_retired: bool = False,
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin),
):
    query = db.query(CardLoungeRule)
    if card_id:
        query = query.filter(CardLoungeRule.card_id == card_id)
    if not include_retired:
        query = query.filter(CardLoungeRule.status != "retired")
    return query.order_by(CardLoungeRule.scope, CardLoungeRule.effective_from.nullsfirst()).all()


@admin_router.post("/rules", response_model=LoungeRuleResponse, status_code=status.HTTP_201_CREATED)
async def create_rule(body: LoungeRuleCreate, db: Session = Depends(get_db),
                      admin: User = Depends(get_current_admin)):
    if not db.get(Card, body.card_id):
        raise HTTPException(status_code=404, detail="Card not found")
    _check_program(db, body.program_id)
    _reject_overlap(db, body.card_id, body.scope, body.effective_from, body.effective_to)
    rule = CardLoungeRule(**_rule_values(body))
    _stamp_verified(rule, admin)
    db.add(rule)
    db.commit()
    db.refresh(rule)
    return rule


@admin_router.put("/rules/{rule_id}", response_model=LoungeRuleResponse)
async def correct_rule(rule_id: UUID, body: LoungeRuleFields, db: Session = Depends(get_db),
                       admin: User = Depends(get_current_admin)):
    """Fix a mistake in a rule. When the bank changes a benefit, supersede instead."""
    rule = _get_rule(db, rule_id)
    _check_program(db, body.program_id)
    _reject_overlap(db, rule.card_id, body.scope, body.effective_from, body.effective_to, ignore_id=rule.id)
    for key, value in _rule_values(body).items():
        setattr(rule, key, value)
    _stamp_verified(rule, admin)
    db.commit()
    db.refresh(rule)
    return rule


@admin_router.post("/rules/{rule_id}/supersede", response_model=LoungeRuleResponse,
                   status_code=status.HTTP_201_CREATED)
async def supersede_rule(rule_id: UUID, body: LoungeRuleSupersede, db: Session = Depends(get_db),
                         admin: User = Depends(get_current_admin)):
    """The bank changed the benefit: end the old version and start a new one, keeping history."""
    old = _get_rule(db, rule_id)
    if old.status == "retired":
        raise HTTPException(status_code=409, detail="This rule is retired")
    if old.effective_from and body.effective_from <= old.effective_from:
        raise HTTPException(status_code=422, detail="The new version must start after the current one")
    if body.scope != old.scope:
        raise HTTPException(status_code=422, detail="A new version must keep the same scope")
    _check_program(db, body.program_id)

    if old.effective_to and body.effective_from >= old.effective_to:
        raise HTTPException(status_code=409, detail="This version has already ended; add a new rule instead")
    _reject_overlap(db, old.card_id, body.scope, body.effective_from, body.effective_to, ignore_id=old.id)
    old.effective_to = body.effective_from
    old.status = "superseded"
    new = CardLoungeRule(card_id=old.card_id, **_rule_values(body))
    _stamp_verified(new, admin)
    db.add(new)
    db.commit()
    db.refresh(new)
    return new


@admin_router.post("/rules/{rule_id}/verify", response_model=LoungeRuleResponse)
async def verify_rule(rule_id: UUID, db: Session = Depends(get_db), admin: User = Depends(get_current_admin)):
    """Re-checked against the source and still correct."""
    rule = _get_rule(db, rule_id)
    rule.verified_at = datetime.utcnow()
    rule.verified_by = admin.id
    rule.review_due = date.today() + REVIEW_INTERVAL
    db.commit()
    db.refresh(rule)
    return rule


@admin_router.delete("/rules/{rule_id}", status_code=status.HTTP_204_NO_CONTENT)
async def retire_rule(rule_id: UUID, db: Session = Depends(get_db), admin: User = Depends(get_current_admin)):
    """Retire a rule entered by mistake. It stays in the history but never applies."""
    rule = _get_rule(db, rule_id)
    rule.status = "retired"
    db.commit()


def _coverage_state(rules: List[CardLoungeRule], today: date) -> str:
    current = [r for r in rules if in_force(r, today)]
    if not current:
        return "not_checked"
    if any(r.needs_check or r.confidence == "secondary_only" for r in current):
        return "needs_check"
    if any(r.confidence == "official_conflicting" for r in current):
        return "conflicting"
    if any(r.review_due and r.review_due < today for r in current):
        return "review_overdue"
    return "checked"


@admin_router.get("/coverage", response_model=List[LoungeCoverageItem])
async def coverage(
    include_unheld: bool = False,
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin),
):
    """Cards ranked by how many users hold them, with whether their lounge rules are in
    place. Work the list from the top: each fix helps every holder."""
    holders = dict(
        db.query(PaymentMethod.card_id, func.count(func.distinct(PaymentMethod.user_id)))
        .filter(PaymentMethod.is_active == True, PaymentMethod.card_id.isnot(None))  # noqa: E712
        .group_by(PaymentMethod.card_id)
        .all()
    )
    cards_query = db.query(Card).options(joinedload(Card.bank)).filter(Card.is_active == True)  # noqa: E712
    if not include_unheld:
        if not holders:
            return []
        cards_query = cards_query.filter(Card.id.in_(list(holders)))
    cards = cards_query.all()

    rules_by_card = {}
    for r in db.query(CardLoungeRule).filter(CardLoungeRule.status != "retired").all():
        rules_by_card.setdefault(r.card_id, []).append(r)

    today = date.today()
    items = []
    for card in cards:
        rules = rules_by_card.get(card.id, [])
        dues = [r.review_due for r in rules if r.review_due and in_force(r, today)]
        items.append(LoungeCoverageItem(
            card_id=card.id, card_name=card.name, bank=card.bank.name if card.bank else None,
            network=card.card_network, holders=holders.get(card.id, 0), rules=len(rules),
            state=_coverage_state(rules, today), review_due=min(dues) if dues else None,
        ))
    order = {"not_checked": 0, "needs_check": 1, "conflicting": 2, "review_overdue": 3, "checked": 4}
    return sorted(items, key=lambda i: (-i.holders, order[i.state], i.card_name))


@admin_router.get("/cards/{card_id}/preview")
async def preview_card(
    card_id: UUID,
    travel_date: Optional[date] = None,
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin),
):
    """What a user holding this card would see."""
    card = db.query(Card).options(joinedload(Card.bank)).filter(Card.id == card_id).first()
    if not card:
        raise HTTPException(status_code=404, detail="Card not found")
    rules = (db.query(CardLoungeRule).options(joinedload(CardLoungeRule.program))
             .filter(CardLoungeRule.card_id == card_id, CardLoungeRule.status != "retired").all())
    return evaluate_card(card, rules, date.today(), travel_date)


# ------------------------------------------------------- directory and visits

def _lounge_dict(lounge: Lounge) -> dict:
    return {"id": str(lounge.id), "key": lounge.key, "terminal": lounge.terminal, "side": lounge.side,
            "name": lounge.name, "operator": lounge.operator, "status": lounge.status}


@admin_router.get("/airports")
async def admin_airports(db: Session = Depends(get_db), admin: User = Depends(get_current_admin)):
    """Every airport with its lounges, for the visit form."""
    airports = db.query(Airport).options(joinedload(Airport.lounges)).order_by(Airport.city).all()
    return [{"iata": a.iata, "name": a.name, "city": a.city,
             "lounges": sorted((_lounge_dict(l) for l in a.lounges if l.status == "active"),
                               key=lambda l: (l["side"], l["terminal"], l["name"]))}
            for a in airports]


@admin_router.post("/lounges", status_code=status.HTTP_201_CREATED)
async def add_lounge(body: LoungeCreate, db: Session = Depends(get_db), admin: User = Depends(get_current_admin)):
    """Add a lounge the directory is missing. No card is confirmed there until a visit
    (or an official list) says so."""
    airport = db.query(Airport).filter(Airport.iata == body.iata.upper()).first()
    if not airport:
        raise HTTPException(status_code=404, detail="Unknown airport")
    terminal = body.terminal.strip()
    terminal = f"T{terminal}" if terminal.isdigit() else terminal.upper() if re.fullmatch(r"t\d+\w?", terminal, re.I) else terminal
    slug = re.sub(r"[^a-z0-9]+", "-", body.name.lower()).strip("-")
    key = f"{airport.iata}-{terminal}-{'D' if body.side == 'domestic' else 'I'}-{slug}"[:80]
    if db.query(Lounge).filter(Lounge.key == key).first():
        raise HTTPException(status_code=409, detail="That lounge is already in the directory")
    lounge = Lounge(key=key, airport_id=airport.id, terminal=terminal, side=body.side,
                    name=body.name.strip(), operator=(body.operator or "").strip() or None)
    db.add(lounge)
    db.commit()
    db.refresh(lounge)
    return _lounge_dict(lounge)


def _visit_out(v: LoungeVisit) -> dict:
    lounge = v.lounge
    return {
        "id": str(v.id), "outcome": v.outcome, "outcome_label": VISIT_LABELS[v.outcome],
        "visited_on": v.visited_on.isoformat(), "notes": v.notes,
        "created_at": v.created_at.isoformat() if v.created_at else None,
        "card_id": str(v.card_id), "card_name": v.card.name if v.card else None,
        "lounge": _lounge_dict(lounge),
        "airport": {"iata": lounge.airport.iata, "city": lounge.airport.city},
    }


def _rule_hint(db: Session, card: Card, lounge: Lounge, outcome: str) -> Optional[str]:
    """What the visit says about the card's shared rule, if anything needs an admin."""
    rules = (db.query(CardLoungeRule).options(joinedload(CardLoungeRule.program))
             .filter(CardLoungeRule.card_id == card.id, CardLoungeRule.status != "retired").all())
    result = evaluate_card(card, rules, date.today())
    if not result["checked"]:
        return ("PayWise hasn't checked this card's lounge rules yet. Add one under Card rules so "
                "holders also see how many visits they get and any spend condition.")
    item = next((a for a in result["access"] if a["scope"] == SIDE_SCOPES[lounge.side]), None)
    if outcome == "let_in_free" and (item is None or item["status"] == "not_offered"):
        return (f"PayWise's rule says this card has no {lounge.side} lounge access, so holders won't see "
                "this lounge. If that changed, use \"Bank changed it…\" on the card's rule.")
    if outcome != "let_in_free" and item is not None and item["status"] in ("eligible", "conditional"):
        return ("If the desk said the card's benefit changed (fewer visits, a new spend condition), "
                "use \"Bank changed it…\" on the card's rule so every holder sees it.")
    return None


@admin_router.get("/visits")
async def list_visits(
    limit: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin),
):
    visits = (db.query(LoungeVisit)
              .options(joinedload(LoungeVisit.lounge).joinedload(Lounge.airport), joinedload(LoungeVisit.card))
              .order_by(LoungeVisit.visited_on.desc(), LoungeVisit.created_at.desc())
              .limit(limit).all())
    return [_visit_out(v) for v in visits]


@admin_router.post("/visits", status_code=status.HTTP_201_CREATED)
async def add_visit(body: LoungeVisitCreate, db: Session = Depends(get_db), admin: User = Depends(get_current_admin)):
    """Record what happened at a lounge with a card. The latest visit decides whether the
    card shows as confirmed there for every holder."""
    lounge = db.query(Lounge).options(joinedload(Lounge.airport)).filter(Lounge.id == body.lounge_id).first()
    if not lounge:
        raise HTTPException(status_code=404, detail="Lounge not found")
    card = db.query(Card).options(joinedload(Card.bank)).filter(Card.id == body.card_id).first()
    if not card:
        raise HTTPException(status_code=404, detail="Card not found")
    if body.visited_on > date.today():
        raise HTTPException(status_code=422, detail="The visit date can't be in the future")
    visit = LoungeVisit(lounge_id=lounge.id, card_id=card.id, outcome=body.outcome, visited_on=body.visited_on,
                        notes=(body.notes or "").strip() or None, reported_by=admin.id)
    db.add(visit)
    db.commit()
    db.refresh(visit)
    return {**_visit_out(visit), "rule_hint": _rule_hint(db, card, lounge, body.outcome)}


@admin_router.delete("/visits/{visit_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_visit(visit_id: UUID, db: Session = Depends(get_db), admin: User = Depends(get_current_admin)):
    visit = db.get(LoungeVisit, visit_id)
    if not visit:
        raise HTTPException(status_code=404, detail="Visit not found")
    # If it came from a user's report, that report is no longer shared
    db.query(LoungeReport).filter(LoungeReport.visit_id == visit.id).update(
        {"status": "rejected", "visit_id": None}, synchronize_session=False)
    db.delete(visit)
    db.commit()


@admin_router.get("/reports")
async def list_pending_reports(limit: int = Query(100, ge=1, le=200), db: Session = Depends(get_db),
                               admin: User = Depends(get_current_admin)):
    """Users' reports waiting for review, oldest first. Who sent them is not included."""
    return [{**reports.report_dict(r), "revision": r.revision, "lounge": _lounge_dict(r.lounge),
             "airport": {"iata": r.lounge.airport.iata, "city": r.lounge.airport.city}}
            for r in reports.pending_reports(db, limit)]


@admin_router.post("/reports/{report_id}/approve")
async def approve_lounge_report(report_id: UUID, body: LoungeReportApprove, db: Session = Depends(get_db),
                                admin: User = Depends(get_current_admin)):
    """Share the report, anonymously, with every holder of the card."""
    visit = reports.approve_report(db, report_id, body.revision, body.notes)
    return {**_visit_out(visit), "rule_hint": _rule_hint(db, visit.card, visit.lounge, visit.outcome)}


@admin_router.post("/reports/{report_id}/reject", status_code=status.HTTP_204_NO_CONTENT)
async def reject_lounge_report(report_id: UUID, body: LoungeReportReject, db: Session = Depends(get_db),
                               admin: User = Depends(get_current_admin)):
    """Don't share it. The reporter still sees their own report."""
    reports.reject_report(db, report_id, body.revision)
