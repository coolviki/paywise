"""Airport / railway lounge access: programmes and versioned per-card rules.

Rules are shared catalogue data (one set per card, used by every user who holds
that card). They are never overwritten in place when a bank changes a benefit:
the old version gets an `effective_to` date and a new version starts on
`effective_from`. See docs/design/lounge-access.md.
"""
import uuid
from datetime import datetime

from sqlalchemy import JSON, Boolean, Column, Date, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import relationship

from ..core.database import Base
from ..core.types import UUID

JSON_TYPE = JSON().with_variant(JSONB(), "postgresql")

SCOPES = ("domestic_airport", "international_airport", "railway")
PERIODS = ("month", "quarter", "year", "card_year", "lifetime")
ACCESS_METHODS = ("card_swipe", "voucher_prebooked", "membership_card", "app_qr")
UNLOCK_MODELS = ("none", "spend_gated", "milestone_voucher")
CONFIDENCE_LEVELS = ("official_verified", "official_unverified", "official_conflicting", "secondary_only")
RULE_STATUSES = ("active", "superseded", "retired")


class LoungeProgram(Base):
    """How you get in, independent of any card: Priority Pass, LoungeKey,
    Mastercard's India programme, HDFC's lounge vouchers, ..."""
    __tablename__ = "lounge_programs"

    id = Column(UUID, primary_key=True, default=uuid.uuid4)
    code = Column(String(50), unique=True, nullable=False)
    name = Column(String(120), nullable=False)
    access_method = Column(String(30), nullable=False)
    how_to_use = Column(Text, nullable=True)  # shown to users, one step per line
    lounge_finder_url = Column(String(500), nullable=True)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    rules = relationship("CardLoungeRule", back_populates="program")

    def __repr__(self):
        return f"<LoungeProgram {self.code}>"


class CardLoungeRule(Base):
    """One version of one card's lounge entitlement for one scope."""
    __tablename__ = "card_lounge_rules"

    id = Column(UUID, primary_key=True, default=uuid.uuid4)
    card_id = Column(UUID, ForeignKey("cards.id", ondelete="CASCADE"), nullable=False, index=True)
    program_id = Column(UUID, ForeignKey("lounge_programs.id", ondelete="SET NULL"), nullable=True)
    scope = Column(String(30), nullable=False)

    # NULL = unlimited, 0 = the card has no lounge access in this scope
    visits = Column(Integer, nullable=True)
    period = Column(String(20), nullable=True)
    # {"amount": 60000, "window": "previous_period" | "current_period" | "rolling_months",
    #  "months": 3, "offset_day": 26, "excludes": ["rent", "fuel"]}
    spend_condition = Column(JSON_TYPE, nullable=True)
    unlock_model = Column(String(30), nullable=False, default="none")
    guest_visits = Column(Integer, nullable=True)
    guest_note = Column(Text, nullable=True)
    addon_eligible = Column(Boolean, nullable=True)
    lounge_set = Column(String(50), nullable=True)

    effective_from = Column(Date, nullable=True)  # NULL = since before we started tracking
    effective_to = Column(Date, nullable=True)    # exclusive; NULL = open-ended
    status = Column(String(20), nullable=False, default="active")

    # Evidence. An answer is only as good as its source.
    confidence = Column(String(30), nullable=False)
    # True when we can't give an answer yet (card variant unclear, sources disagree)
    needs_check = Column(Boolean, nullable=False, default=False)
    source_url = Column(String(500), nullable=False)
    source_excerpt = Column(Text, nullable=False)
    source_fetched_at = Column(DateTime, nullable=True)
    verified_at = Column(DateTime, nullable=True)
    verified_by = Column(UUID, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    review_due = Column(Date, nullable=True)
    notes = Column(Text, nullable=True)  # user-facing caveat, e.g. why it needs a check

    # Set on rules created by the startup seed, so a re-run never duplicates them
    seed_key = Column(String(100), unique=True, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    card = relationship("Card")
    program = relationship("LoungeProgram", back_populates="rules")

    def __repr__(self):
        return f"<CardLoungeRule {self.card_id} {self.scope} visits={self.visits}>"


LOUNGE_SIDES = ("domestic", "international")


class Airport(Base):
    __tablename__ = "airports"

    id = Column(UUID, primary_key=True, default=uuid.uuid4)
    iata = Column(String(3), unique=True, nullable=False)
    name = Column(String(200), nullable=False)
    city = Column(String(100), nullable=False)
    country = Column(String(2), nullable=False, default="IN")
    lat = Column(Float, nullable=False)
    lng = Column(Float, nullable=False)
    aliases = Column(JSON_TYPE, nullable=True)  # ["delhi", "new delhi", "igi"] for search
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    lounges = relationship("Lounge", back_populates="airport")

    def __repr__(self):
        return f"<Airport {self.iata}>"


class Lounge(Base):
    """A lounge at an airport terminal. Which cards it takes lives in LoungeAcceptance."""
    __tablename__ = "lounges"

    id = Column(UUID, primary_key=True, default=uuid.uuid4)
    key = Column(String(80), unique=True, nullable=False)  # e.g. "DEL-T3-D-encalm"
    airport_id = Column(UUID, ForeignKey("airports.id", ondelete="CASCADE"), nullable=False, index=True)
    terminal = Column(String(20), nullable=False)  # "T1", "T1B", "Main"
    side = Column(String(20), nullable=False)      # domestic | international (departures)
    name = Column(String(120), nullable=False)
    operator = Column(String(80), nullable=True)
    status = Column(String(20), nullable=False, default="active")  # active | closed
    effective_from = Column(Date, nullable=True)
    effective_to = Column(Date, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    airport = relationship("Airport", back_populates="lounges")
    acceptances = relationship("LoungeAcceptance", back_populates="lounge", cascade="all, delete-orphan")
    visits = relationship("LoungeVisit", back_populates="lounge", cascade="all, delete-orphan")

    def __repr__(self):
        return f"<Lounge {self.key}>"


class LoungeAcceptance(Base):
    """A lounge appears on a programme's list (e.g. Mastercard India) or on a bank's own
    lounge list (e.g. Axis 'Set B'). A card is confirmed at a lounge when its rule's
    programme or lounge set has an acceptance row here."""
    __tablename__ = "lounge_acceptance"

    id = Column(UUID, primary_key=True, default=uuid.uuid4)
    lounge_id = Column(UUID, ForeignKey("lounges.id", ondelete="CASCADE"), nullable=False, index=True)
    program_id = Column(UUID, ForeignKey("lounge_programs.id", ondelete="CASCADE"), nullable=True)
    lounge_set = Column(String(50), nullable=True)
    effective_from = Column(Date, nullable=True)
    effective_to = Column(Date, nullable=True)
    confidence = Column(String(30), nullable=False)
    source_url = Column(String(500), nullable=False)
    source_excerpt = Column(Text, nullable=False)  # the lounge's line in that list
    notes = Column(Text, nullable=True)
    seed_key = Column(String(120), unique=True, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    lounge = relationship("Lounge", back_populates="acceptances")
    program = relationship("LoungeProgram")


VISIT_OUTCOMES = ("let_in_free", "refused", "charged")


class LoungeVisit(Base):
    """What happened when someone from PayWise used a card at a lounge. The latest visit
    for a card and lounge beats the official lists: let in free -> confirmed there,
    refused or charged -> not confirmed there. Recorded by admins; the startup seed
    never touches these."""
    __tablename__ = "lounge_visits"

    id = Column(UUID, primary_key=True, default=uuid.uuid4)
    lounge_id = Column(UUID, ForeignKey("lounges.id", ondelete="CASCADE"), nullable=False, index=True)
    card_id = Column(UUID, ForeignKey("cards.id", ondelete="CASCADE"), nullable=False, index=True)
    outcome = Column(String(20), nullable=False)
    visited_on = Column(Date, nullable=False)
    notes = Column(Text, nullable=True)
    reported_by = Column(UUID, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    lounge = relationship("Lounge", back_populates="visits")
    card = relationship("Card")

    def __repr__(self):
        return f"<LoungeVisit {self.lounge_id} {self.card_id} {self.outcome}>"


REPORT_STATUSES = ("pending", "approved", "rejected")


class LoungeReport(Base):
    """What a user says happened with their own card at a lounge. Only they see it until an
    admin approves it; approval copies it to an anonymous LoungeVisit, which is the only
    thing other users' answers are built from."""
    __tablename__ = "lounge_reports"
    __table_args__ = (
        UniqueConstraint("user_id", "lounge_id", "card_id", "visited_on", name="uq_lounge_report_per_visit"),
    )

    id = Column(UUID, primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    lounge_id = Column(UUID, ForeignKey("lounges.id", ondelete="CASCADE"), nullable=False, index=True)
    card_id = Column(UUID, ForeignKey("cards.id", ondelete="CASCADE"), nullable=False)
    outcome = Column(String(20), nullable=False)
    visited_on = Column(Date, nullable=False)
    notes = Column(Text, nullable=True)
    status = Column(String(20), nullable=False, default="pending", index=True)
    revision = Column(Integer, nullable=False, default=1)  # so an admin can't approve text they haven't seen
    visit_id = Column(UUID, ForeignKey("lounge_visits.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)
    reviewed_at = Column(DateTime, nullable=True)

    lounge = relationship("Lounge")
    card = relationship("Card")
    visit = relationship("LoungeVisit")


class LoungeReportUsage(Base):
    """Reports and edits a user sent per day. Kept apart from the reports so that deleting
    one doesn't win back quota."""
    __tablename__ = "lounge_report_usage"

    user_id = Column(UUID, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    day = Column(Date, primary_key=True)
    count = Column(Integer, nullable=False, default=0)
