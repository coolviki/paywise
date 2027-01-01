"""add_scraper_log

What the card-benefit scraper did: runs, per-page results, and page snapshots
(so unchanged pages skip AI extraction).

Revision ID: 20270103_scraper_log
Revises: 20270102_lounge_dir
Create Date: 2027-01-03 00:00:00.000000

"""
from alembic import op
import sqlalchemy as sa

from app.core.types import UUID
from app.models.lounge import JSON_TYPE

# revision identifiers, used by Alembic.
revision = '20270103_scraper_log'
down_revision = '20270102_lounge_dir'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'scraper_runs',
        sa.Column('id', UUID, primary_key=True),
        sa.Column('started_at', sa.DateTime, nullable=False),
        sa.Column('finished_at', sa.DateTime, nullable=True),
        sa.Column('bank', sa.String(30), nullable=True),
        sa.Column('status', sa.String(20), nullable=False, server_default='running'),
        sa.Column('summary', JSON_TYPE, nullable=True),
    )
    op.create_table(
        'scraper_page_results',
        sa.Column('id', UUID, primary_key=True),
        sa.Column('run_id', UUID, sa.ForeignKey('scraper_runs.id', ondelete='CASCADE'), nullable=False),
        sa.Column('bank', sa.String(30), nullable=False),
        sa.Column('card_id', UUID, sa.ForeignKey('cards.id', ondelete='SET NULL'), nullable=True),
        sa.Column('card_name', sa.String(255), nullable=True),
        sa.Column('url', sa.String(500), nullable=False),
        sa.Column('outcome', sa.String(30), nullable=False),
        sa.Column('http_status', sa.Integer, nullable=True),
        sa.Column('bytes', sa.Integer, nullable=True),
        sa.Column('changed', sa.Boolean, nullable=True),
        sa.Column('proposed', sa.Integer, nullable=True),
        sa.Column('rejected', sa.Integer, nullable=True),
        sa.Column('error', sa.Text, nullable=True),
        sa.Column('fetched_at', sa.DateTime, nullable=True),
    )
    op.create_index('ix_scraper_page_results_run_id', 'scraper_page_results', ['run_id'])
    op.create_table(
        'scraper_page_snapshots',
        sa.Column('id', UUID, primary_key=True),
        sa.Column('url', sa.String(500), nullable=False, unique=True),
        sa.Column('content_hash', sa.String(64), nullable=False),
        sa.Column('text', sa.Text, nullable=True),
        sa.Column('fetched_at', sa.DateTime, nullable=True),
        sa.Column('extracted_at', sa.DateTime, nullable=True),
    )


def downgrade() -> None:
    op.drop_table('scraper_page_snapshots')
    op.drop_index('ix_scraper_page_results_run_id', table_name='scraper_page_results')
    op.drop_table('scraper_page_results')
    op.drop_table('scraper_runs')
