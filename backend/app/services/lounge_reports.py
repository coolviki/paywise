"""Users' own reports of whether a card worked at a lounge.

A report is private to its author until an admin approves it. Approval creates a
LoungeVisit with no link to the author. Editing or deleting an approved report takes that
visit down again, so what others see is always something an admin approved."""
from datetime import date, datetime, timedelta, timezone
from typing import Iterable, List, Optional
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from ..models.lounge import Lounge, LoungeReport, LoungeReportUsage, LoungeVisit
from ..models.user import User
from .lounge_service import VISIT_LABELS
from .recommendation_service import load_user_payment_methods

DAILY_LIMIT = 10  # new reports plus edits
MAX_AGE_DAYS = 365
IST = timezone(timedelta(hours=5, minutes=30))  # every lounge we list is in India


def india_today() -> date:
    return datetime.now(IST).date()


def report_dict(r: LoungeReport) -> dict:
    """For the author and for admin review. Never says who wrote it."""
    return {"id": str(r.id), "card_id": str(r.card_id), "card_name": r.card.name, "outcome": r.outcome,
            "outcome_label": VISIT_LABELS[r.outcome], "visited_on": r.visited_on.isoformat(),
            "notes": r.notes, "status": r.status}


def user_reports(db: Session, user_id: UUID, lounge_ids: Iterable) -> List[LoungeReport]:
    return (db.query(LoungeReport).options(joinedload(LoungeReport.card))
            .filter(LoungeReport.user_id == user_id, LoungeReport.lounge_id.in_(list(lounge_ids)))
            .order_by(LoungeReport.visited_on.desc(), LoungeReport.created_at.desc()).all())


def saved_cards(db: Session, user_id: UUID) -> List[dict]:
    cards = {pm.card_id: pm.card for pm in load_user_payment_methods(db, user_id)}
    return sorted(({"card_id": str(c.id), "card_name": c.name} for c in cards.values()),
                  key=lambda c: c["card_name"])


def _use_quota(db: Session, user_id: UUID):
    # Locking the user's row makes simultaneous requests count one after another
    db.query(User.id).filter(User.id == user_id).with_for_update().one()
    day = india_today()
    usage = db.get(LoungeReportUsage, (user_id, day), populate_existing=True)
    if usage is None:
        usage = LoungeReportUsage(user_id=user_id, day=day, count=0)
        db.add(usage)
    if usage.count >= DAILY_LIMIT:
        raise HTTPException(status_code=429, detail=f"You can send {DAILY_LIMIT} lounge reports or edits a day. "
                                                    "Please try again tomorrow.")
    usage.count += 1


def _check(db: Session, user_id: UUID, body, current_card_id: Optional[UUID] = None):
    held = {pm.card_id for pm in load_user_payment_methods(db, user_id)}
    if body.card_id not in held and body.card_id != current_card_id:
        raise HTTPException(status_code=422, detail="Choose one of your saved cards")
    today = india_today()
    if body.visited_on > today:
        raise HTTPException(status_code=422, detail="The visit date can't be in the future")
    if body.visited_on < today - timedelta(days=MAX_AGE_DAYS):
        raise HTTPException(status_code=422, detail="Please report visits from the past year only")


def _commit(db: Session):
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="You've already reported this card here for that day. "
                                                    "Edit that report instead.")


def _unpublish(db: Session, report: LoungeReport):
    visit = db.get(LoungeVisit, report.visit_id) if report.visit_id else None
    report.visit_id = None
    if visit:
        db.flush()
        db.delete(visit)


def _own(db: Session, user_id: UUID, report_id: UUID) -> LoungeReport:
    report = (db.query(LoungeReport).filter(LoungeReport.id == report_id, LoungeReport.user_id == user_id)
              .with_for_update().first())
    if not report:
        raise HTTPException(status_code=404, detail="Report not found")
    return report


def create_report(db: Session, user_id: UUID, body) -> LoungeReport:
    lounge = db.get(Lounge, body.lounge_id)
    if not lounge or lounge.status != "active":
        raise HTTPException(status_code=404, detail="Lounge not found")
    _check(db, user_id, body)
    _use_quota(db, user_id)
    report = LoungeReport(user_id=user_id, lounge_id=lounge.id, card_id=body.card_id, outcome=body.outcome,
                          visited_on=body.visited_on, notes=(body.notes or "").strip() or None)
    db.add(report)
    _commit(db)
    return report


def edit_report(db: Session, user_id: UUID, report_id: UUID, body) -> LoungeReport:
    report = _own(db, user_id, report_id)
    _check(db, user_id, body, current_card_id=report.card_id)
    new = {"card_id": body.card_id, "outcome": body.outcome, "visited_on": body.visited_on,
           "notes": (body.notes or "").strip() or None}
    if all(getattr(report, k) == v for k, v in new.items()):
        return report
    _use_quota(db, user_id)
    _unpublish(db, report)
    for key, value in new.items():
        setattr(report, key, value)
    report.status, report.reviewed_at = "pending", None
    report.revision += 1
    _commit(db)
    return report


def delete_report(db: Session, user_id: UUID, report_id: UUID):
    report = _own(db, user_id, report_id)
    _unpublish(db, report)
    db.delete(report)
    db.commit()


# ----------------------------------------------------------------- admin review

def pending_reports(db: Session, limit: int) -> List[LoungeReport]:
    return (db.query(LoungeReport)
            .options(joinedload(LoungeReport.lounge).joinedload(Lounge.airport), joinedload(LoungeReport.card))
            .filter(LoungeReport.status == "pending")
            .order_by(LoungeReport.created_at).limit(limit).all())


def _reviewable(db: Session, report_id: UUID, revision: int) -> LoungeReport:
    report = db.query(LoungeReport).filter(LoungeReport.id == report_id).with_for_update().first()
    if not report:
        raise HTTPException(status_code=404, detail="This report was deleted")
    if report.status != "pending" or report.revision != revision:
        raise HTTPException(status_code=409, detail="This report changed or was already reviewed. Refresh the list.")
    return report


def approve_report(db: Session, report_id: UUID, revision: int, notes: Optional[str]) -> LoungeVisit:
    """Share it with every holder of the card. `notes` is what others will see; the
    author's own copy keeps their wording."""
    report = _reviewable(db, report_id, revision)
    # reported_by stays empty: nothing on the shared visit points to the author
    visit = LoungeVisit(lounge_id=report.lounge_id, card_id=report.card_id, outcome=report.outcome,
                        visited_on=report.visited_on, notes=(notes or "").strip() or None)
    db.add(visit)
    db.flush()
    report.visit_id, report.status, report.reviewed_at = visit.id, "approved", datetime.utcnow()
    db.commit()
    return visit


def reject_report(db: Session, report_id: UUID, revision: int):
    report = _reviewable(db, report_id, revision)
    report.status, report.reviewed_at = "rejected", datetime.utcnow()
    db.commit()
