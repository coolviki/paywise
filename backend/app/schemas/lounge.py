from datetime import date, datetime
from typing import List, Literal, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, model_validator

Scope = Literal["domestic_airport", "international_airport", "railway"]
Period = Literal["month", "quarter", "year", "card_year", "lifetime"]
AccessMethod = Literal["card_swipe", "voucher_prebooked", "membership_card", "app_qr"]
UnlockModel = Literal["none", "spend_gated", "milestone_voucher"]
Confidence = Literal["official_verified", "official_unverified", "official_conflicting", "secondary_only"]


class SpendCondition(BaseModel):
    amount: int = Field(gt=0)
    window: Literal["previous_period", "current_period", "rolling_months", "previous_calendar_months"] = "previous_period"
    months: Optional[int] = Field(default=None, ge=1, le=12)
    offset_day: Optional[int] = Field(default=None, ge=2, le=28)
    excludes: List[str] = []

    @model_validator(mode="after")
    def _months_for_rolling(self):
        if self.window in ("rolling_months", "previous_calendar_months") and not self.months:
            raise ValueError(f"months is required for a {self.window} window")
        return self


class LoungeProgramBase(BaseModel):
    code: str = Field(min_length=2, max_length=50, pattern=r"^[a-z0-9_]+$")
    name: str = Field(min_length=2, max_length=120)
    access_method: AccessMethod
    how_to_use: Optional[str] = None
    lounge_finder_url: Optional[HttpUrl] = None
    is_active: bool = True


class LoungeProgramResponse(LoungeProgramBase):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    lounge_finder_url: Optional[str] = None


class LoungeRuleFields(BaseModel):
    """Everything an admin sets on a rule version. Source and quote are required:
    no rule goes live without evidence."""
    program_id: Optional[UUID] = None
    scope: Scope
    visits: Optional[int] = Field(default=None, ge=0, description="null = unlimited, 0 = no access")
    period: Optional[Period] = None
    spend_condition: Optional[SpendCondition] = None
    unlock_model: UnlockModel = "none"
    guest_visits: Optional[int] = Field(default=None, ge=0)
    guest_note: Optional[str] = None
    addon_eligible: Optional[bool] = None
    lounge_set: Optional[str] = Field(default=None, max_length=50)
    effective_from: Optional[date] = None
    effective_to: Optional[date] = None
    confidence: Confidence
    needs_check: bool = False
    source_url: HttpUrl
    source_excerpt: str = Field(min_length=10)
    source_fetched_at: Optional[datetime] = None
    review_due: Optional[date] = None
    notes: Optional[str] = None

    @model_validator(mode="after")
    def _consistent(self):
        if self.effective_from and self.effective_to and self.effective_to <= self.effective_from:
            raise ValueError("effective_to must be after effective_from")
        if self.visits == 0 and self.spend_condition:
            raise ValueError("a rule with no access (visits = 0) can't have a spend condition")
        if self.visits != 0 and not self.needs_check and self.period is None:
            raise ValueError("period is required when the card has lounge visits")
        if self.spend_condition and self.unlock_model == "none":
            self.unlock_model = "spend_gated"
        return self


class LoungeRuleCreate(LoungeRuleFields):
    card_id: UUID


class LoungeRuleSupersede(LoungeRuleFields):
    """A new version replacing an existing rule from `effective_from`."""
    effective_from: date


class LoungeRuleResponse(LoungeRuleFields):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    card_id: UUID
    status: str
    source_url: str
    spend_condition: Optional[dict] = None
    verified_at: Optional[datetime] = None
    verified_by: Optional[UUID] = None
    seed_key: Optional[str] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    @model_validator(mode="after")
    def _consistent(self):  # stored rows were validated on the way in
        return self


class LoungeCoverageItem(BaseModel):
    card_id: UUID
    card_name: str
    bank: Optional[str] = None
    network: Optional[str] = None
    holders: int
    rules: int
    state: Literal["checked", "needs_check", "conflicting", "review_overdue", "not_checked"]
    review_due: Optional[date] = None


# ------------------------------------------------------------ airport visits

Side = Literal["domestic", "international"]
VisitOutcome = Literal["let_in_free", "refused", "charged"]


class LoungeCreate(BaseModel):
    """A lounge missing from the directory, added after seeing it at the airport."""
    iata: str = Field(min_length=3, max_length=3)
    terminal: str = Field(min_length=1, max_length=20)
    side: Side
    name: str = Field(min_length=2, max_length=120)
    operator: Optional[str] = Field(default=None, max_length=80)


class LoungeVisitCreate(BaseModel):
    lounge_id: UUID
    card_id: UUID
    outcome: VisitOutcome
    visited_on: date
    notes: Optional[str] = Field(default=None, max_length=1000)


# ------------------------------------------------------------- user reports

class LoungeReportUpdate(BaseModel):
    card_id: UUID
    outcome: VisitOutcome
    visited_on: date
    notes: Optional[str] = Field(default=None, max_length=500)


class LoungeReportCreate(LoungeReportUpdate):
    lounge_id: UUID


class LoungeReportReject(BaseModel):
    revision: int


class LoungeReportApprove(LoungeReportReject):
    notes: Optional[str] = Field(default=None, max_length=500)  # the note others will see
