"""add_lounge_directory

Airports, lounges and which programme / bank lounge lists name each lounge
(lounge access, Phase 2).

Revision ID: 20270102_lounge_dir
Revises: 20270101_lounge
Create Date: 2027-01-02 00:00:00.000000

"""
from alembic import op
import sqlalchemy as sa

from app.core.types import UUID
from app.models.lounge import JSON_TYPE

# revision identifiers, used by Alembic.
revision = '20270102_lounge_dir'
down_revision = '20270101_lounge'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'airports',
        sa.Column('id', UUID, primary_key=True),
        sa.Column('iata', sa.String(3), nullable=False, unique=True),
        sa.Column('name', sa.String(200), nullable=False),
        sa.Column('city', sa.String(100), nullable=False),
        sa.Column('country', sa.String(2), nullable=False, server_default='IN'),
        sa.Column('lat', sa.Float, nullable=False),
        sa.Column('lng', sa.Float, nullable=False),
        sa.Column('aliases', JSON_TYPE, nullable=True),
        sa.Column('is_active', sa.Boolean, nullable=False, server_default=sa.true()),
        sa.Column('created_at', sa.DateTime, nullable=True),
        sa.Column('updated_at', sa.DateTime, nullable=True),
    )
    op.create_table(
        'lounges',
        sa.Column('id', UUID, primary_key=True),
        sa.Column('key', sa.String(80), nullable=False, unique=True),
        sa.Column('airport_id', UUID, sa.ForeignKey('airports.id', ondelete='CASCADE'), nullable=False),
        sa.Column('terminal', sa.String(20), nullable=False),
        sa.Column('side', sa.String(20), nullable=False),
        sa.Column('name', sa.String(120), nullable=False),
        sa.Column('operator', sa.String(80), nullable=True),
        sa.Column('status', sa.String(20), nullable=False, server_default='active'),
        sa.Column('effective_from', sa.Date, nullable=True),
        sa.Column('effective_to', sa.Date, nullable=True),
        sa.Column('created_at', sa.DateTime, nullable=True),
        sa.Column('updated_at', sa.DateTime, nullable=True),
    )
    op.create_index('ix_lounges_airport_id', 'lounges', ['airport_id'])
    op.create_table(
        'lounge_acceptance',
        sa.Column('id', UUID, primary_key=True),
        sa.Column('lounge_id', UUID, sa.ForeignKey('lounges.id', ondelete='CASCADE'), nullable=False),
        sa.Column('program_id', UUID, sa.ForeignKey('lounge_programs.id', ondelete='CASCADE'), nullable=True),
        sa.Column('lounge_set', sa.String(50), nullable=True),
        sa.Column('effective_from', sa.Date, nullable=True),
        sa.Column('effective_to', sa.Date, nullable=True),
        sa.Column('confidence', sa.String(30), nullable=False),
        sa.Column('source_url', sa.String(500), nullable=False),
        sa.Column('source_excerpt', sa.Text, nullable=False),
        sa.Column('notes', sa.Text, nullable=True),
        sa.Column('seed_key', sa.String(120), nullable=True, unique=True),
        sa.Column('created_at', sa.DateTime, nullable=True),
    )
    op.create_index('ix_lounge_acceptance_lounge_id', 'lounge_acceptance', ['lounge_id'])


def downgrade() -> None:
    op.drop_index('ix_lounge_acceptance_lounge_id', table_name='lounge_acceptance')
    op.drop_table('lounge_acceptance')
    op.drop_index('ix_lounges_airport_id', table_name='lounges')
    op.drop_table('lounges')
    op.drop_table('airports')
