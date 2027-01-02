"""add_lounge_reports

What users say happened with their card at a lounge. Private to the reporter until an
admin approves it, which creates an anonymous lounge_visits row.

Revision ID: 20270105_lounge_reports
Revises: 20270104_lounge_visits
Create Date: 2027-01-05 00:00:00.000000

"""
from alembic import op
import sqlalchemy as sa

from app.core.types import UUID

# revision identifiers, used by Alembic.
revision = '20270105_lounge_reports'
down_revision = '20270104_lounge_visits'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'lounge_reports',
        sa.Column('id', UUID, primary_key=True),
        sa.Column('user_id', UUID, sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('lounge_id', UUID, sa.ForeignKey('lounges.id', ondelete='CASCADE'), nullable=False),
        sa.Column('card_id', UUID, sa.ForeignKey('cards.id', ondelete='CASCADE'), nullable=False),
        sa.Column('outcome', sa.String(20), nullable=False),
        sa.Column('visited_on', sa.Date, nullable=False),
        sa.Column('notes', sa.Text, nullable=True),
        sa.Column('status', sa.String(20), nullable=False),
        sa.Column('revision', sa.Integer, nullable=False),
        sa.Column('visit_id', UUID, sa.ForeignKey('lounge_visits.id', ondelete='SET NULL'), nullable=True),
        sa.Column('created_at', sa.DateTime, nullable=False),
        sa.Column('updated_at', sa.DateTime, nullable=False),
        sa.Column('reviewed_at', sa.DateTime, nullable=True),
        sa.UniqueConstraint('user_id', 'lounge_id', 'card_id', 'visited_on', name='uq_lounge_report_per_visit'),
    )
    op.create_index('ix_lounge_reports_user_id', 'lounge_reports', ['user_id'])
    op.create_index('ix_lounge_reports_lounge_id', 'lounge_reports', ['lounge_id'])
    op.create_index('ix_lounge_reports_status', 'lounge_reports', ['status'])
    op.create_table(
        'lounge_report_usage',
        sa.Column('user_id', UUID, sa.ForeignKey('users.id', ondelete='CASCADE'), primary_key=True),
        sa.Column('day', sa.Date, primary_key=True),
        sa.Column('count', sa.Integer, nullable=False),
    )


def downgrade() -> None:
    op.drop_table('lounge_report_usage')
    op.drop_index('ix_lounge_reports_status', table_name='lounge_reports')
    op.drop_index('ix_lounge_reports_lounge_id', table_name='lounge_reports')
    op.drop_index('ix_lounge_reports_user_id', table_name='lounge_reports')
    op.drop_table('lounge_reports')
