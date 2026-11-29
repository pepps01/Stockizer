"""market snapshots: precomputed market page responses

Revision ID: b8e3f51a9d24
Revises: a4d92e6b1c07
Create Date: 2026-11-29 10:00:00.000000

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import mysql


# revision identifiers, used by Alembic.
revision = 'b8e3f51a9d24'
down_revision = 'a4d92e6b1c07'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'market_snapshots',
        sa.Column('key', sa.String(length=160), nullable=False),
        sa.Column('payload', sa.Text().with_variant(mysql.LONGTEXT(), 'mysql'), nullable=False),
        sa.Column('computed_at', sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint('key'),
    )


def downgrade():
    op.drop_table('market_snapshots')
