"""user plans: free / investor (Optimizer and Adviser); existing accounts keep full access

Revision ID: c3f7a2d91e05
Revises: b8e3f51a9d24
Create Date: 2026-12-14 10:00:00.000000

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'c3f7a2d91e05'
down_revision = 'b8e3f51a9d24'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('users') as batch_op:
        batch_op.add_column(sa.Column('plan', sa.Enum('free', 'investor', name='user_plan'), nullable=False, server_default='free'))
        batch_op.add_column(sa.Column('plan_expires_at', sa.DateTime(), nullable=True))
    # Everyone who signed up before plans existed keeps the Optimizer and Adviser.
    op.execute("UPDATE users SET plan = 'investor'")


def downgrade():
    with op.batch_alter_table('users') as batch_op:
        batch_op.drop_column('plan_expires_at')
        batch_op.drop_column('plan')
