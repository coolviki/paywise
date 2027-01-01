"""add_lounge_access

Lounge programmes and versioned per-card lounge rules (lounge access, Phase 1).

Revision ID: 20270101_lounge
Revises: 20261107_mcp_keys
Create Date: 2027-01-01 00:00:00.000000

"""
from alembic import op
import sqlalchemy as sa

from app.core.types import UUID
from app.models.lounge import JSON_TYPE

# revision identifiers, used by Alembic.
revision = '20270101_lounge'
down_revision = '20261107_mcp_keys'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'lounge_programs',
        sa.Column('id', UUID, primary_key=True),
        sa.Column('code', sa.String(50), nullable=False, unique=True),
        sa.Column('name', sa.String(120), nullable=False),
        sa.Column('access_method', sa.String(30), nullable=False),
        sa.Column('how_to_use', sa.Text, nullable=True),
        sa.Column('lounge_finder_url', sa.String(500), nullable=True),
        sa.Column('is_active', sa.Boolean, nullable=False, server_default=sa.true()),
        sa.Column('created_at', sa.DateTime, nullable=True),
        sa.Column('updated_at', sa.DateTime, nullable=True),
    )
    op.create_table(
        'card_lounge_rules',
        sa.Column('id', UUID, primary_key=True),
        sa.Column('card_id', UUID, sa.ForeignKey('cards.id', ondelete='CASCADE'), nullable=False),
        sa.Column('program_id', UUID, sa.ForeignKey('lounge_programs.id', ondelete='SET NULL'), nullable=True),
        sa.Column('scope', sa.String(30), nullable=False),
        sa.Column('visits', sa.Integer, nullable=True),
        sa.Column('period', sa.String(20), nullable=True),
        sa.Column('spend_condition', JSON_TYPE, nullable=True),
        sa.Column('unlock_model', sa.String(30), nullable=False, server_default='none'),
        sa.Column('guest_visits', sa.Integer, nullable=True),
        sa.Column('guest_note', sa.Text, nullable=True),
        sa.Column('addon_eligible', sa.Boolean, nullable=True),
        sa.Column('lounge_set', sa.String(50), nullable=True),
        sa.Column('effective_from', sa.Date, nullable=True),
        sa.Column('effective_to', sa.Date, nullable=True),
        sa.Column('status', sa.String(20), nullable=False, server_default='active'),
        sa.Column('confidence', sa.String(30), nullable=False),
        sa.Column('needs_check', sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column('source_url', sa.String(500), nullable=False),
        sa.Column('source_excerpt', sa.Text, nullable=False),
        sa.Column('source_fetched_at', sa.DateTime, nullable=True),
        sa.Column('verified_at', sa.DateTime, nullable=True),
        sa.Column('verified_by', UUID, sa.ForeignKey('users.id', ondelete='SET NULL'), nullable=True),
        sa.Column('review_due', sa.Date, nullable=True),
        sa.Column('notes', sa.Text, nullable=True),
        sa.Column('seed_key', sa.String(100), nullable=True, unique=True),
        sa.Column('created_at', sa.DateTime, nullable=True),
        sa.Column('updated_at', sa.DateTime, nullable=True),
    )
    op.create_index('ix_card_lounge_rules_card_id', 'card_lounge_rules', ['card_id'])


def downgrade() -> None:
    op.drop_index('ix_card_lounge_rules_card_id', table_name='card_lounge_rules')
    op.drop_table('card_lounge_rules')
    op.drop_table('lounge_programs')
