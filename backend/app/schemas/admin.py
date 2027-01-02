from pydantic import BaseModel
from typing import Optional, List
from uuid import UUID
from datetime import datetime, date
from decimal import Decimal


# ============================================
# Brand Schemas
# ============================================

class KeywordCreate(BaseModel):
    keyword: str


class KeywordResponse(BaseModel):
    id: UUID
    keyword: str
    created_at: datetime

    class Config:
        from_attributes = True


class BrandCreate(BaseModel):
    name: str
    code: str
    description: Optional[str] = None
    keywords: Optional[List[str]] = []


class BrandUpdate(BaseModel):
    name: Optional[str] = None
    code: Optional[str] = None
    description: Optional[str] = None


class BrandResponse(BaseModel):
    id: UUID
    name: str
    code: str
    description: Optional[str] = None
    is_active: bool = True
    created_at: Optional[datetime] = None
    keywords: List[KeywordResponse] = []

    class Config:
        from_attributes = True


class BrandListResponse(BaseModel):
    id: UUID
    name: str
    code: str
    description: Optional[str] = None
    is_active: bool = True
    keyword_count: int = 0

    class Config:
        from_attributes = True


# ============================================
# Ecosystem Benefit Schemas
# ============================================

class EcosystemBenefitCreate(BaseModel):
    card_id: UUID
    brand_id: UUID
    benefit_rate: Decimal
    benefit_type: str
    description: Optional[str] = None


class EcosystemBenefitUpdate(BaseModel):
    benefit_rate: Optional[Decimal] = None
    benefit_type: Optional[str] = None
    description: Optional[str] = None


class EcosystemBenefitResponse(BaseModel):
    id: UUID
    card_id: UUID
    card_name: str
    bank_name: str
    brand_id: UUID
    brand_name: str
    benefit_rate: Decimal
    benefit_type: str
    description: Optional[str] = None
    is_active: bool = True  # Default to True if None in database
    created_at: Optional[datetime] = None

    class Config:
        from_attributes = True


# ============================================
# Card Schemas (for dropdowns)
# ============================================

class CardSimple(BaseModel):
    id: UUID
    name: str
    bank_name: str

    class Config:
        from_attributes = True


# ============================================
# Card CRUD Schemas
# ============================================

class BankSimple(BaseModel):
    id: UUID
    name: str
    code: str

    class Config:
        from_attributes = True


class CardCreate(BaseModel):
    bank_id: UUID
    name: str
    card_type: str = "credit"  # credit, debit
    card_network: Optional[str] = None  # visa, mastercard, rupay, amex, diners
    annual_fee: Optional[Decimal] = None
    reward_type: Optional[str] = None  # cashback, points, miles
    base_reward_rate: Optional[Decimal] = None
    terms_url: Optional[str] = None  # Link to card T&C page


class CardUpdate(BaseModel):
    name: Optional[str] = None
    card_type: Optional[str] = None
    card_network: Optional[str] = None
    annual_fee: Optional[Decimal] = None
    reward_type: Optional[str] = None
    base_reward_rate: Optional[Decimal] = None
    terms_url: Optional[str] = None
    is_active: Optional[bool] = None


class CardResponse(BaseModel):
    id: UUID
    bank_id: UUID
    bank_name: str
    name: str
    card_type: str
    card_network: Optional[str] = None
    annual_fee: Optional[Decimal] = None
    reward_type: Optional[str] = None
    base_reward_rate: Optional[Decimal] = None
    terms_url: Optional[str] = None
    is_active: bool = True
    created_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class MergeCardsRequest(BaseModel):
    keep_card_id: UUID
    duplicate_card_ids: List[UUID]


# ============================================
# Pending Changes Schemas (for scraper)
# ============================================

class PendingChangeResponse(BaseModel):
    id: UUID
    card_id: Optional[UUID] = None
    card_name: Optional[str] = None
    brand_id: Optional[UUID] = None
    brand_name: Optional[str] = None
    benefit_rate: Optional[Decimal] = None
    benefit_type: Optional[str] = None
    description: Optional[str] = None
    source_url: Optional[str] = None
    change_type: str  # 'new', 'update', 'delete'
    old_values: Optional[dict] = None
    status: str  # 'pending', 'approved', 'rejected'
    scraped_at: datetime
    reviewed_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class PendingChangeUpdate(BaseModel):
    benefit_rate: Optional[Decimal] = None
    benefit_type: Optional[str] = None
    description: Optional[str] = None


class ScraperStatusResponse(BaseModel):
    status: str  # 'idle', 'running', 'completed', 'failed'
    last_run: Optional[datetime] = None
    last_bank: Optional[str] = None
    pending_count: int = 0
    error: Optional[str] = None


# ============================================
# Pending Brand Schemas
# ============================================

class PendingBrandResponse(BaseModel):
    id: UUID
    name: str
    code: str
    description: Optional[str] = None
    keywords: Optional[List[str]] = []
    source_url: Optional[str] = None
    source_bank: Optional[str] = None
    status: str  # 'pending', 'approved', 'rejected'
    scraped_at: datetime
    reviewed_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class PendingBrandUpdate(BaseModel):
    name: Optional[str] = None
    code: Optional[str] = None
    description: Optional[str] = None
    keywords: Optional[List[str]] = None


# ============================================
# Pending Card Schemas
# ============================================

class PendingCardResponse(BaseModel):
    id: UUID
    bank_id: UUID
    bank_name: str
    existing_card_id: Optional[UUID] = None
    name: str
    card_type: str
    card_network: Optional[str] = None
    annual_fee: Optional[Decimal] = None
    reward_type: Optional[str] = None
    base_reward_rate: Optional[Decimal] = None
    terms_url: Optional[str] = None
    change_type: str  # 'new', 'update'
    old_values: Optional[dict] = None
    source_url: Optional[str] = None
    source_bank: Optional[str] = None
    status: str  # 'pending', 'approved', 'rejected'
    scraped_at: datetime
    reviewed_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class PendingCardUpdate(BaseModel):
    name: Optional[str] = None
    card_type: Optional[str] = None
    card_network: Optional[str] = None
    annual_fee: Optional[Decimal] = None
    reward_type: Optional[str] = None
    base_reward_rate: Optional[Decimal] = None
    terms_url: Optional[str] = None


class PendingCardCreate(BaseModel):
    """For manually adding a pending card (e.g., from scraper)."""
    bank_id: UUID
    name: str
    card_type: str = "credit"
    card_network: Optional[str] = None
    annual_fee: Optional[Decimal] = None
    reward_type: Optional[str] = None
    base_reward_rate: Optional[Decimal] = None
    terms_url: Optional[str] = None
    source_url: Optional[str] = None


# ============================================
# Campaign Schemas
# ============================================

class CampaignCreate(BaseModel):
    card_id: UUID
    brand_id: UUID
    benefit_rate: Decimal
    benefit_type: str
    description: Optional[str] = None
    terms_url: Optional[str] = None
    start_date: date
    end_date: date


class CampaignUpdate(BaseModel):
    benefit_rate: Optional[Decimal] = None
    benefit_type: Optional[str] = None
    description: Optional[str] = None
    terms_url: Optional[str] = None
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    is_active: Optional[bool] = None


class CampaignResponse(BaseModel):
    id: UUID
    card_id: UUID
    card_name: str
    bank_name: str
    brand_id: UUID
    brand_name: str
    benefit_rate: Decimal
    benefit_type: str
    description: Optional[str] = None
    terms_url: Optional[str] = None
    start_date: date
    end_date: date
    is_active: bool = True
    is_currently_active: bool = False
    created_at: Optional[datetime] = None

    class Config:
        from_attributes = True


# ============================================
# Pending Campaign Schemas
# ============================================

class PendingCampaignCreate(BaseModel):
    card_id: UUID
    brand_id: UUID
    benefit_rate: Decimal
    benefit_type: str
    description: Optional[str] = None
    terms_url: Optional[str] = None
    start_date: date
    end_date: date
    source_url: Optional[str] = None


class PendingCampaignUpdate(BaseModel):
    benefit_rate: Optional[Decimal] = None
    benefit_type: Optional[str] = None
    description: Optional[str] = None
    terms_url: Optional[str] = None
    start_date: Optional[date] = None
    end_date: Optional[date] = None


class PendingCampaignResponse(BaseModel):
    id: UUID
    card_id: UUID
    card_name: str
    brand_id: UUID
    brand_name: str
    benefit_rate: Decimal
    benefit_type: str
    description: Optional[str] = None
    terms_url: Optional[str] = None
    start_date: date
    end_date: date
    source_url: Optional[str] = None
    change_type: str  # 'new', 'update', 'delete'
    existing_campaign_id: Optional[UUID] = None
    status: str  # 'pending', 'approved', 'rejected'
    scraped_at: datetime
    reviewed_at: Optional[datetime] = None

    class Config:
        from_attributes = True


# ============================================
# Active Users Schemas
# ============================================

class ActiveUserCard(BaseModel):
    name: Optional[str] = None
    bank: Optional[str] = None
    type: str  # 'credit_card', 'debit_card', 'upi', 'wallet'


class ActiveUser(BaseModel):
    id: UUID
    name: Optional[str] = None
    email_masked: str  # the full address is never sent
    is_admin: bool
    joined_at: Optional[datetime] = None
    last_login: Optional[datetime] = None
    connector_last_used: Optional[datetime] = None
    last_active: Optional[datetime] = None
    cards: List[ActiveUserCard]


class ActiveUsersResponse(BaseModel):
    days: int
    total_users: int
    users: List[ActiveUser]
