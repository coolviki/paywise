"""add_lounge_visits

Airport visits recorded by admins: which card was used at which lounge, and whether
it got them in free. The latest visit overrides the official lists for that card.

Revision ID: 20270104_lounge_visits
Revises: 20270103_scraper_log
Create Date: 2027-01-04 00:00:00.000000

"""
from alembic import op
import sqlalchemy as sa

from app.core.types import UUID

# revision identifiers, used by Alembic.
revision = '20270104_lounge_visits'
down_revision = '20270103_scraper_log'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'lounge_visits',
        sa.Column('id', UUID, primary_key=True),
        sa.Column('lounge_id', UUID, sa.ForeignKey('lounges.id', ondelete='CASCADE'), nullable=False),
        sa.Column('card_id', UUID, sa.ForeignKey('cards.id', ondelete='CASCADE'), nullable=False),
        sa.Column('outcome', sa.String(20), nullable=False),
        sa.Column('visited_on', sa.Date, nullable=False),
        sa.Column('notes', sa.Text, nullable=True),
        sa.Column('reported_by', UUID, sa.ForeignKey('users.id', ondelete='SET NULL'), nullable=True),
        sa.Column('created_at', sa.DateTime, nullable=True),
    )
    op.create_index('ix_lounge_visits_lounge_id', 'lounge_visits', ['lounge_id'])
    op.create_index('ix_lounge_visits_card_id', 'lounge_visits', ['card_id'])


def downgrade() -> None:
    op.drop_index('ix_lounge_visits_card_id', table_name='lounge_visits')
    op.drop_index('ix_lounge_visits_lounge_id', table_name='lounge_visits')
    op.drop_table('lounge_visits')
