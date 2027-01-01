"""What the card-benefit scraper actually did: one row per run, one per page fetched,
and the last text seen per page (so unchanged pages skip AI extraction)."""
import uuid
from datetime import datetime

from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import relationship

from ..core.database import Base
from ..core.types import UUID
from .lounge import JSON_TYPE

# How a page fetch ended. "blocked" and "robots_disallowed" mean: check this bank by hand.
PAGE_OUTCOMES = ("ok", "not_found", "blocked", "robots_disallowed", "error", "timeout")


class ScraperRun(Base):
    __tablename__ = "scraper_runs"

    id = Column(UUID, primary_key=True, default=uuid.uuid4)
    started_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    finished_at = Column(DateTime, nullable=True)
    bank = Column(String(30), nullable=True)  # None = all banks
    status = Column(String(20), nullable=False, default="running")  # running | completed | failed
    summary = Column(JSON_TYPE, nullable=True)  # per-bank counts, see ScraperService

    pages = relationship("ScraperPageResult", back_populates="run", cascade="all, delete-orphan")


class ScraperPageResult(Base):
    __tablename__ = "scraper_page_results"

    id = Column(UUID, primary_key=True, default=uuid.uuid4)
    run_id = Column(UUID, ForeignKey("scraper_runs.id", ondelete="CASCADE"), nullable=False, index=True)
    bank = Column(String(30), nullable=False)
    card_id = Column(UUID, ForeignKey("cards.id", ondelete="SET NULL"), nullable=True)
    card_name = Column(String(255), nullable=True)
    url = Column(String(500), nullable=False)
    outcome = Column(String(30), nullable=False)
    http_status = Column(Integer, nullable=True)
    bytes = Column(Integer, nullable=True)
    changed = Column(Boolean, nullable=True)  # page text differs from the last run
    proposed = Column(Integer, default=0)      # benefits the AI proposed with a verified quote
    rejected = Column(Integer, default=0)      # proposals dropped (quote not on the page, etc.)
    error = Column(Text, nullable=True)
    fetched_at = Column(DateTime, default=datetime.utcnow)

    run = relationship("ScraperRun", back_populates="pages")


class ScraperPageSnapshot(Base):
    __tablename__ = "scraper_page_snapshots"

    id = Column(UUID, primary_key=True, default=uuid.uuid4)
    url = Column(String(500), unique=True, nullable=False)
    content_hash = Column(String(64), nullable=False)
    text = Column(Text, nullable=True)  # normalised page text, for quote checks and diffs
    fetched_at = Column(DateTime, default=datetime.utcnow)
    extracted_at = Column(DateTime, nullable=True)  # last successful AI extraction of this text
